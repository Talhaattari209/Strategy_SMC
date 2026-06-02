import os
import sys
import uuid
import json
import argparse
from datetime import datetime, timedelta
import pytz
import numpy as np
import pandas as pd

# Add project root to sys.path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.append(project_root)

# Resolve imports from us30-master dynamically
us30_master_path = os.path.join(project_root, 'us30-master')
if us30_master_path not in sys.path:
    sys.path.append(us30_master_path)

from src.core.types.trading import Candle, Position, StrategySignal, RegimeState
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.contracts.spec import InstrumentSpec, AssetClass
from src.core.contracts.instrument_registry import InstrumentRegistry
from src.infra.database.db_manager import db_manager
from src.infra.database.repositories.market_data_repo import MarketDataRepository
from src.infra.database.repositories.backtest_repo import BacktestRepository
from src.strategies.neural_trading_strategy import NeuralTradingStrategy
from src.risk.asset_aware_risk import MultiAssetRiskEngine
from feature_engine import FeatureEngine

def get_ny_time(dt):
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    return dt.astimezone(pytz.timezone('America/New_York'))

def main():
    parser = argparse.ArgumentParser(description="Multi-Asset PyTorch Neural Strategy Backtester")
    parser.add_argument("--symbol", default="DJI", help="Symbol to backtest (DJI, NASDAQ, GOLD)")
    parser.add_argument("--timeframe", default="H1", help="Timeframe (H1, D1, M15)")
    parser.add_argument("--epochs", type=int, default=30, help="Number of training epochs")
    parser.add_argument("--model-type", default="LSTM", choices=["LSTM", "GRU"], help="Neural network engine")
    parser.add_argument("--retrain-every", type=int, default=500, help="Frequency of online retraining in bars (0 to disable)")
    parser.add_argument("--retrain-epochs", type=int, default=5, help="Number of epochs for online retraining updates")
    parser.add_argument("--train-window", type=int, default=2000, help="Size of rolling window of history for training")
    parser.add_argument("--tp-atr", type=float, default=3.0, help="Take Profit ATR multiplier")
    parser.add_argument("--sl-atr", type=float, default=1.5, help="Stop Loss ATR multiplier")
    parser.add_argument("--min-move", type=float, default=0.002, help="Minimum predicted movement threshold pct")
    args = parser.parse_args()

    print("=" * 70)
    print(f"    INITIALIZING DYNAMIC NEURAL {args.model_type.upper()} SYSTEM BACKTESTER")
    print("=" * 70)

    # 1. Register appropriate Instrument Profile based on Symbol
    from src.core.contracts.asset_profile import AssetProfileFactory
    
    if args.symbol == "NASDAQ":
        spec = AssetProfileFactory.get_index_profile("US100")
        spec.name = "US100 Nasdaq CFD"
    elif args.symbol == "GOLD":
        spec = AssetProfileFactory.get_gold_profile()
        spec.name = "Gold Spot CFD"
    else:
        spec = AssetProfileFactory.get_index_profile("US30")
        spec.name = "US30 Dow Jones Industrial Average"
        
    spec.symbol = args.symbol
    InstrumentRegistry.register(spec)
    
    spec = InstrumentRegistry.get_spec(args.symbol)

    # Save instrument metadata to SQLite
    MarketDataRepository.save_instrument({
        "symbol": spec.symbol,
        "name": spec.name,
        "asset_class": spec.asset_class.name,
        "archetype": spec.behavior.archetype.name if spec.behavior.archetype else "TREND",
        "point_value": spec.point_value,
        "tick_size": spec.tick_size,
        "contract_size": spec.contract_size,
        "currency": spec.base_currency
    })

    # 2. Load Historical Data from Local DB
    print(f"\n[Step 1] Loading {args.symbol} Data ({args.timeframe}) from SQLite...")
    db_candles = MarketDataRepository.get_candles(args.symbol, args.timeframe, limit=25000)
    
    if not db_candles:
        print(f"[Error] No candles found in database for {args.symbol} ({args.timeframe}). Ingest candles first!")
        return
        
    print(f"Loaded {len(db_candles)} candles from SQLite.")
    
    # Reconstruct Candle Objects
    candles = []
    for c in db_candles:
        ts_val = c["timestamp"]
        try:
            if isinstance(ts_val, (int, float)):
                dt_obj = datetime.fromtimestamp(ts_val, pytz.utc)
            elif "T" in ts_val:
                dt_obj = datetime.fromisoformat(ts_val)
            else:
                try:
                    ts_num = float(ts_val)
                    dt_obj = datetime.fromtimestamp(ts_num, pytz.utc)
                except ValueError:
                    dt_obj = datetime.strptime(ts_val, "%Y-%m-%d %H:%M:%S")
        except Exception:
            dt_obj = datetime.now()
            
        candles.append(Candle(
            ts=dt_obj,
            open=c["open"],
            high=c["high"],
            low=c["low"],
            close=c["close"],
            volume=c["volume"],
            symbol=args.symbol,
            timeframe=args.timeframe
        ))

    # Purge old DB rows to isolate backtest run metrics
    print(f"\n[Safety] Purging old fills, orders, and candidates for {args.symbol}...")
    db_manager.execute("DELETE FROM fills WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM orders WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM trade_candidates WHERE symbol = ?", (args.symbol,))

    # Instantiate Neural Strategy Class
    strategy = NeuralTradingStrategy(
        spec=spec,
        model_type=args.model_type,
        sequence_length=60,
        prediction_horizon=12,
        train_epochs=args.epochs,
        tp_atr=args.tp_atr,
        sl_atr=args.sl_atr,
        min_move=args.min_move
    )

    # 3. Temporal chronological split (80% training / 20% backtest)
    split_idx = int(0.8 * len(db_candles))
    print(f"\n[Step 2] Executing In-Sample Slicing (Train: {split_idx} candles, Test/Backtest: {len(db_candles) - split_idx} candles)...")
    
    # Pre-calculate features on strategy for the entire candle dataset once to optimize speed and align columns
    all_data = []
    for c in candles:
        all_data.append({
            'timestamp': c.ts,
            'open': float(c.open),
            'high': float(c.high),
            'low': float(c.low),
            'close': float(c.close),
            'volume': float(c.volume)
        })
    df_all = pd.DataFrame(all_data)
    strategy.precalculate_features(df_all)
    
    # Slices the training set from our cached DataFrame (aligns features and normalizers 100%)
    df_train = strategy._cached_df.iloc[:split_idx].reset_index()
    df_train = df_train.dropna().reset_index(drop=True)
    
    # Train PyTorch model
    X_train, y_train = strategy.model_wrapper.prepare_data(df_train, target_column='close')
    
    val_split = int(0.85 * len(X_train))
    X_tr, X_val = X_train[:val_split], X_train[val_split:]
    y_tr, y_val = y_train[:val_split], y_train[val_split:]
    
    print("[Neural Engine] Starting PyTorch neural network training...")
    strategy.model_wrapper.train(X_tr, y_tr, validation_data=(X_val, y_val))
    print("[Neural Engine] PyTorch neural network training complete.")

    # 4. Instantiate Dynamic Multi-Asset Risk Engine
    risk_engine = MultiAssetRiskEngine(specs={args.symbol: spec}, risk_per_trade=0.005)

    # Backtest State Parameters
    initial_capital = 10000.0
    equity = initial_capital
    position = None
    trades_history = []
    equity_curve = [initial_capital]
    
    pending_limit_order = None
    
    # Daily Circuit Breaker state
    last_day_str = ""
    day_start_equity = initial_capital
    daily_realized_pnl = 0.0
    daily_breaker_tripped = False
    
    dummy_regime = RegimeState(
        symbol=args.symbol,
        regime_type=RegimeType.CONFIRMED_TREND.value,
        lifecycle_stage=3,
        probabilities={"trend": 0.8},
        volatility=0.02,
        trend_strength=0.7,
        direction=1
    )
    print("\n[Step 3] Executing Out-of-Sample Event-Driven Backtest Loop...")
    bars_since_retrain = 0
    for i in range(split_idx, len(candles)):
        # Online walk-forward retraining check
        if args.retrain_every > 0 and bars_since_retrain >= args.retrain_every:
            print(f"\n[Online Retraining] {args.symbol} - Retraining model at bar {i} ({candles[i].ts})...")
            # 1. Get history slice of size args.train_window ending at current index i
            start_train_idx = max(0, i - args.train_window)
            
            # Slices the training set from our cached DataFrame (aligns features and normalizers 100%)
            df_train_slice = strategy._cached_df.iloc[start_train_idx:i].reset_index()
            df_train_slice = df_train_slice.dropna().reset_index(drop=True)
            
            # 4. Scale inputs and targets & update the model (transfer learning/warm start)
            X_train_slice, y_train_slice = strategy.model_wrapper.prepare_data(df_train_slice, target_column='close')
            
            if len(X_train_slice) > 10:
                val_split_slice = int(0.85 * len(X_train_slice))
                X_tr_slice, X_val_slice = X_train_slice[:val_split_slice], X_train_slice[val_split_slice:]
                y_tr_slice, y_val_slice = y_train_slice[:val_split_slice], y_train_slice[val_split_slice:]
                
                # Update model using smaller epoch count
                prev_epochs = strategy.model_wrapper.epochs
                strategy.model_wrapper.epochs = args.retrain_epochs
                strategy.model_wrapper.train(X_tr_slice, y_tr_slice, validation_data=(X_val_slice, y_val_slice))
                strategy.model_wrapper.epochs = prev_epochs
                
                # Re-precalculate features on the whole dataset to ensure any dynamic adjustments are updated
                strategy.precalculate_features(df_all)
                
            print(f"[Online Retraining] Retraining complete.\n")
            bars_since_retrain = 0
            
        current_candle = candles[i]
        lookback = candles[max(0, i - 300):i+1]  # Slice with indicators warmup
        bars_since_retrain += 1
        
        current_ny = get_ny_time(current_candle.ts)
        current_day_str = current_ny.strftime("%Y-%m-%d")
        
        # A. Start of a new trading day: reset daily circuit breaker
        if current_day_str != last_day_str:
            day_start_equity = equity_curve[-1]
            daily_realized_pnl = 0.0
            daily_breaker_tripped = False
            last_day_str = current_day_str

        # B. Macroeconomic event blackout simulation (FOMC, CPI, NFP Jobs)
        # NFP (First Friday of the month at 08:30)
        is_nfp = (current_ny.weekday() == 4) and (1 <= current_ny.day <= 7)
        # CPI (Second Wednesday of the month at 08:30)
        is_cpi = (current_ny.weekday() == 2) and (8 <= current_ny.day <= 14)
        # FOMC (Third Wednesday of the month at 14:00)
        is_fomc = (current_ny.weekday() == 2) and (15 <= current_ny.day <= 21)
        
        is_macro_blackout = False
        if is_nfp and (current_ny.hour == 8 or current_ny.hour == 9):
            is_macro_blackout = True
        elif is_cpi and (current_ny.hour == 8 or current_ny.hour == 9):
            is_macro_blackout = True
        elif is_fomc and (current_ny.hour == 14 or current_ny.hour == 15):
            is_macro_blackout = True
            
        # Update event cache for EventRiskOverlay
        from src.core.contracts.event_state import EventState, EventType, EventImportance
        from src.data.news.cache import GlobalEventCache
        cache = GlobalEventCache()
        if is_macro_blackout:
            state = EventState(
                event_available=True,
                event_type=EventType.MACRO,
                event_importance=EventImportance.CRITICAL,
                event_time=current_candle.ts,
                time_to_event_minutes=0.0,
                trade_blocked=True,
                risk_multiplier=0.0
            )
            cache.update_state(args.symbol, state)
        else:
            cache.update_state(args.symbol, EventState.default_safe())

        # C. Update Active Position & Exits
        if position is not None:
            entry_price = position.entry_price
            r_dist = position.metadata.get("r_dist", abs(entry_price - position.stop_loss))
            direction = 1 if position.size > 0 else -1
            
            curr_high = current_candle.high
            curr_low = current_candle.low
            
            max_fav = max(position.metadata.get("max_favorable_price", entry_price), curr_high) if direction == 1 else \
                      min(position.metadata.get("max_favorable_price", entry_price), curr_low)
            position.metadata["max_favorable_price"] = max_fav
            
            # Standard exit milestones
            hit_sl = (direction == 1 and curr_low <= position.stop_loss) or \
                     (direction == -1 and curr_high >= position.stop_loss)
                     
            # TP1: +1.0R (scale out 50%, stop to breakeven + cost buffer)
            if not position.metadata.get("tp1_hit", False):
                tp1_condition = (direction == 1 and curr_high >= entry_price + 1.0 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 1.0 * r_dist)
                if tp1_condition:
                    position.metadata["tp1_hit"] = True
                    close_qty = abs(position.size) * 0.5
                    slip = 0.15 * 0.5
                    cost_buffer = slip + 2.0
                    position.stop_loss = (entry_price + cost_buffer) if direction == 1 else (entry_price - cost_buffer)
                    _execute_partial_close(position, (entry_price + 1.0 * r_dist * direction), current_candle.ts, "PARTIAL_TP1_50%", close_qty, spec, equity_curve, trades_history)
                    position.size = position.size * 0.5
                    daily_realized_pnl += (1.0 * r_dist * close_qty * spec.contract_size)
                    
            # TP2: +2.5R (scale out 30%, remaining 20% trailing)
            elif not position.metadata.get("tp2_hit", False):
                tp2_condition = (direction == 1 and curr_high >= entry_price + 2.5 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 2.5 * r_dist)
                if tp2_condition:
                    position.metadata["tp2_hit"] = True
                    close_qty = abs(position.size) * 0.6
                    position.take_profit = (entry_price + 4.0 * r_dist * direction)
                    _execute_partial_close(position, (entry_price + 2.5 * r_dist * direction), current_candle.ts, "PARTIAL_TP2_30%", close_qty, spec, equity_curve, trades_history)
                    position.size = position.size * 0.4
                    daily_realized_pnl += (2.5 * r_dist * close_qty * spec.contract_size)
                    
            # TP3: +4.0R trailing activation
            if position.metadata.get("tp2_hit", False) and not position.metadata.get("tp3_hit", False):
                tp3_condition = (direction == 1 and curr_high >= entry_price + 4.0 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 4.0 * r_dist)
                if tp3_condition:
                    position.metadata["tp3_hit"] = True

            # Trailing stop ATR (1.5 * ATR)
            if position.metadata.get("tp3_hit", False):
                # Simple 14 ATR calculation
                closes_lb = np.array([c.close for c in lookback[-30:]])
                highs_lb = np.array([c.high for c in lookback[-30:]])
                lows_lb = np.array([c.low for c in lookback[-30:]])
                tr_lb = np.maximum(highs_lb - lows_lb, np.maximum(abs(highs_lb - np.roll(closes_lb, 1)), abs(lows_lb - np.roll(closes_lb, 1))))
                tr_lb[0] = tr_lb[1] if len(tr_lb) > 1 else 0.0
                current_atr = float(np.mean(tr_lb[-14:]))
                
                trail_stop = (max_fav - 1.5 * current_atr) if direction == 1 else (max_fav + 1.5 * current_atr)
                if direction == 1:
                    if trail_stop > position.stop_loss:
                        position.stop_loss = trail_stop
                else:
                    if trail_stop < position.stop_loss:
                        position.stop_loss = trail_stop

            # Evaluate final exits
            if hit_sl:
                exit_price = position.stop_loss
                _close_position(position, exit_price, current_candle.ts, "STOP_LOSS", spec, equity_curve, trades_history)
                
                final_pnl = (exit_price - entry_price) * position.size * spec.contract_size
                daily_realized_pnl += final_pnl
                risk_engine.update_performance("NeuralTradingStrategy", args.symbol, is_win=False, now=current_candle.ts)
                position = None
            elif not position.metadata.get("tp3_hit", False) and ((direction == 1 and curr_high >= position.take_profit) or (direction == -1 and curr_low <= position.take_profit)):
                exit_price = position.take_profit
                _close_position(position, exit_price, current_candle.ts, "TAKE_PROFIT", spec, equity_curve, trades_history)
                
                final_pnl = (exit_price - entry_price) * position.size * spec.contract_size
                daily_realized_pnl += final_pnl
                risk_engine.update_performance("NeuralTradingStrategy", args.symbol, is_win=True, now=current_candle.ts)
                position = None

            # Evaluate Daily circuit breaker on remaining open position or realized daily loss
            if position is not None:
                floating_pnl = (current_candle.close - entry_price) * position.size * spec.contract_size
                daily_total_pnl = daily_realized_pnl + floating_pnl
                
                # 2.5% max daily loss limit
                if daily_total_pnl <= -0.025 * day_start_equity:
                    daily_breaker_tripped = True
                    exit_price = current_candle.close
                    # Realize loss
                    _close_position(position, exit_price, current_candle.ts, "DAILY_BREAKER_KILL_SWITCH", spec, equity_curve, trades_history)
                    daily_realized_pnl += floating_pnl
                    position = None
                    pending_limit_order = None
                    print(f"[{current_ny.strftime('%m-%d %H:%M')}] [BREAKER] Daily Max-Loss circuit breaker tripped! Suspended for today.")
                    continue
            else:
                if daily_realized_pnl <= -0.025 * day_start_equity:
                    daily_breaker_tripped = True
                    pending_limit_order = None
                    print(f"[{current_ny.strftime('%m-%d %H:%M')}] [BREAKER] Daily Max-Loss circuit breaker tripped via realized loss! Suspended for today.")

        # D. Check Pending Limit Order
        elif pending_limit_order is not None:
            limit_price = pending_limit_order["price"]
            direction = pending_limit_order["direction"]
            
            triggered = (direction == "long" and current_candle.low <= limit_price) or \
                        (direction == "short" and current_candle.high >= limit_price)
                        
            if triggered:
                size = pending_limit_order["size"]
                pos_size = size if direction == "long" else -size
                
                position = Position(
                    id="NeuralTradingStrategy",
                    symbol=args.symbol,
                    asset_class=spec.asset_class.name,
                    size=pos_size,
                    entry_price=limit_price,
                    avg_price=limit_price,
                    stop_loss=pending_limit_order["stop_loss"],
                    take_profit=pending_limit_order["take_profit"],
                    entry_ts=current_candle.ts,
                    strategy_name="NeuralTradingStrategy",
                    metadata={
                        "r_dist": abs(limit_price - pending_limit_order["stop_loss"]),
                        "tp1_hit": False,
                        "tp2_hit": False,
                        "tp3_hit": False,
                        "max_favorable_price": limit_price
                    }
                )
                
                _persist_fill(position, "LIMIT_FILL")
                pending_limit_order = None
            else:
                # Cancel limit order after 4 candles if unmitigated
                candles_since_order = i - pending_limit_order["bar_index"]
                if candles_since_order >= 4:
                    pending_limit_order = None

        # E. Scan for Setup detection
        if position is None and pending_limit_order is None and not daily_breaker_tripped:
            setup = strategy.detect_setup(lookback, dummy_regime)
            if setup:
                confirmed = strategy.confirm_entry(lookback, dummy_regime)
                if confirmed:
                    idea = strategy.build_trade_idea(args.symbol, lookback, dummy_regime)
                    if idea:
                        stop_dist = abs(idea.entry_price - idea.stop_loss)
                        
                        # Validate trade using risk_engine
                        risk_engine.set_equity(equity_curve[-1])
                        is_valid, reason = risk_engine.validate_trade(
                            idea=idea,
                            size=spec.min_lot,
                            equity=equity_curve[-1],
                            regime_state=dummy_regime,
                            now=current_candle.ts,
                            candles=lookback
                        )
                        
                        if not is_valid:
                            print(f"[{current_candle.ts}] Trade rejected by risk engine: {reason}")
                            
                        if is_valid:
                            # Calculate strict anchored risk (0.5% or 0.25% with feedback)
                            risk_pct = 0.005 # Standard 0.5%
                            if len(trades_history) >= 20:
                                recent_eq = [equity_curve[-j] for j in range(1, 21)]
                                if equity_curve[-1] < np.mean(recent_eq):
                                    risk_pct = 0.0025 # Throttle risk to 0.25%
                            
                            risk_amount = equity_curve[-1] * risk_pct
                            base_size = risk_amount / (stop_dist * spec.contract_size + 1e-9)
                            
                            # Retrieve sizing from risk engine
                            engine_size = risk_engine.get_position_sizing(
                                symbol=args.symbol,
                                volatility=0.02,
                                equity=equity_curve[-1],
                                stop_dist=stop_dist,
                                regime_state=dummy_regime,
                                idea=idea,
                                confidence_score=idea.confidence_score,
                                rr=idea.risk_reward_ratio,
                                candles=lookback
                            )
                            
                            # Retrieve sizing parameters to isolate from Kelly scale-ups
                            from src.core.math_engine.finance_models import KellyCriterion
                            base_risk_pct = min(risk_engine.risk_per_trade, risk_engine.max_risk_per_trade)
                            kelly_fraction = KellyCriterion.calculate_fraction(idea.confidence_score, idea.risk_reward_ratio, fraction_cap=0.1)
                            guided_risk_pct = 0.6 * base_risk_pct + 0.4 * kelly_fraction
                            
                            adjusted_stop_dist = stop_dist * (spec.stop_widening_factor if hasattr(spec, "stop_widening_factor") and spec.stop_widening_factor else 1.0)
                            raw_engine_size = (equity_curve[-1] * guided_risk_pct) / (adjusted_stop_dist * spec.point_value + 1e-9)
                            multiplier = engine_size / (raw_engine_size + 1e-9)
                            
                            # Final lot size strictly scaled
                            size_lots = base_size * multiplier
                            size_lots = max(spec.min_lot, round(size_lots, 2))
                            
                            pending_limit_order = {
                                "price": idea.entry_price,
                                "direction": idea.direction,
                                "size": size_lots,
                                "stop_loss": idea.stop_loss,
                                "take_profit": idea.take_profit,
                                "bar_index": i
                            }
                            _persist_candidate(idea)

    # Close open position at end
    if position is not None:
        last_price = candles[-1].close
        _close_position(position, last_price, candles[-1].ts, "BACKTEST_END", spec, equity_curve, trades_history)

    # Print Report metrics
    print("\n" + "=" * 50)
    print(f"         {args.symbol} NEURAL {args.model_type} BACKTEST METRICS")
    print("=" * 50)
    total_trades = len(trades_history)
    final_equity = equity_curve[-1]
    net_pnl = final_equity - initial_capital
    win_trades = [t for t in trades_history if t["pnl"] > 0]
    win_rate = (len(win_trades) / total_trades * 100.0) if total_trades > 0 else 0.0
    
    pnl_array = np.array([t["pnl"] for t in trades_history])
    sharpe = 0.0
    if len(pnl_array) > 1 and np.std(pnl_array) > 0:
        sharpe = np.mean(pnl_array) / np.std(pnl_array) * np.sqrt(252)
        
    peak = initial_capital
    max_dd = 0.0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak * 100.0
        if dd > max_dd:
            max_dd = dd

    print(f"Initial Capital:   ${initial_capital:.2f}")
    print(f"Final Equity:      ${final_equity:.2f}")
    print(f"Net PnL:           ${net_pnl:.2f} ({net_pnl / initial_capital * 100.0:.2f}%)")
    print(f"Total Trades:      {total_trades}")
    print(f"Win Rate:          {win_rate:.2f}%")
    print(f"Sharpe Ratio:      {sharpe:.2f}")
    print(f"Max Drawdown:      {max_dd:.2f}%")
    print("=" * 50)

    # Save to SQLite database
    backtest_id = str(uuid.uuid4())
    BacktestRepository.save_backtest_run({
        "backtest_id": backtest_id,
        "name": f"{args.symbol} Neural {args.model_type} Engine",
        "config": {
            "symbol": args.symbol,
            "timeframe": args.timeframe,
            "model_type": args.model_type,
            "epochs": args.epochs,
            "scoring": "confidence_based"
        },
        "start_date": candles[split_idx].ts.isoformat(),
        "end_date": candles[-1].ts.isoformat(),
        "initial_capital": initial_capital,
        "final_equity": final_equity,
        "total_trades": total_trades,
        "sharpe_ratio": sharpe,
        "max_drawdown": max_dd
    })
    print(f"[OK] Backtest run saved to database: {backtest_id}")

def _close_position(pos: Position, exit_price: float, ts: datetime, reason: str, 
                    spec: InstrumentSpec, equity_curve: list, trades_history: list):
    raw_pnl = (exit_price - pos.entry_price) * pos.size * spec.contract_size
    commissions = abs(pos.size) * (spec.cost_model.commission_per_lot if hasattr(spec, "cost_model") and spec.cost_model else 7.0)
    net_pnl = raw_pnl - (commissions * 2)
    
    equity_curve.append(equity_curve[-1] + net_pnl)
    
    record = {
        "entry_ts": pos.entry_ts.isoformat(),
        "exit_ts": ts.isoformat(),
        "entry_price": pos.entry_price,
        "exit_price": exit_price,
        "pnl": net_pnl,
        "reason": reason,
        "size": pos.size
    }
    trades_history.append(record)
    print(f"[{ts.strftime('%m-%d %H:%M')}] Exit: {reason} | Entry: {pos.entry_price:.2f} | Exit: {exit_price:.2f} | PnL: ${net_pnl:.2f}")
    
    close_order_id = "ORD_CLOSE_" + str(uuid.uuid4())[:8]
    order_query = """
    INSERT INTO orders (order_id, symbol, order_type, direction, quantity, price, stop_loss, take_profit, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(order_query, (
        close_order_id, pos.symbol, "MARKET", -1 if pos.size > 0 else 1, abs(pos.size),
        exit_price, 0.0, 0.0, "FILLED"
    ))
    
    query = """
    INSERT INTO fills (fill_id, order_id, symbol, timestamp, fill_price, quantity, commission, slippage)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(query, (
        str(uuid.uuid4()), close_order_id, pos.symbol, ts.isoformat(),
        exit_price, abs(pos.size), commissions, 0.0
    ))

def _execute_partial_close(pos: Position, exit_price: float, ts: datetime, reason: str,
                           close_qty: float, spec: InstrumentSpec, equity_curve: list, trades_history: list):
    raw_pnl = (exit_price - pos.entry_price) * (close_qty if pos.size > 0 else -close_qty) * spec.contract_size
    commissions = close_qty * (spec.cost_model.commission_per_lot if hasattr(spec, "cost_model") and spec.cost_model else 7.0)
    net_pnl = raw_pnl - (commissions * 2)
    
    equity_curve.append(equity_curve[-1] + net_pnl)
    
    record = {
        "entry_ts": pos.entry_ts.isoformat(),
        "exit_ts": ts.isoformat(),
        "entry_price": pos.entry_price,
        "exit_price": exit_price,
        "pnl": net_pnl,
        "reason": reason,
        "size": close_qty if pos.size > 0 else -close_qty
    }
    trades_history.append(record)
    print(f"[{ts.strftime('%m-%d %H:%M')}] Partial Exit: {reason} | Entry: {pos.entry_price:.2f} | Exit: {exit_price:.2f} | PnL: ${net_pnl:.2f}")
    
    close_order_id = "ORD_CLOSE_PARTIAL_" + str(uuid.uuid4())[:8]
    order_query = """
    INSERT INTO orders (order_id, symbol, order_type, direction, quantity, price, stop_loss, take_profit, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(order_query, (
        close_order_id, pos.symbol, "MARKET", -1 if pos.size > 0 else 1, close_qty,
        exit_price, 0.0, 0.0, "FILLED"
    ))
    
    fill_query = """
    INSERT INTO fills (fill_id, order_id, symbol, timestamp, fill_price, quantity, commission, slippage)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(fill_query, (
        str(uuid.uuid4()), close_order_id, pos.symbol, ts.isoformat(),
        exit_price, close_qty, commissions, 0.0
    ))

def _persist_candidate(idea: TradeIdea):
    query = """
    INSERT OR REPLACE INTO trade_candidates 
    (id, symbol, timestamp, strategy_name, direction, entry_price, stop_loss, take_profit, risk_reward_ratio, validation_score, raw_signal_json, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(query, (
        str(uuid.uuid4()), idea.symbol, idea.timestamp.isoformat(), idea.strategy_name,
        1 if idea.direction == "long" else -1, idea.entry_price, idea.stop_loss, idea.take_profit,
        idea.risk_reward_ratio, idea.confidence_score, json.dumps({"fvg_active": True}), "VALIDATED"
    ))

def _persist_fill(pos: Position, fill_reason: str):
    from src.core.contracts.instrument_registry import InstrumentRegistry
    spec = InstrumentRegistry.get_spec(pos.symbol)
    
    order_id = "ORD_" + str(uuid.uuid4())[:8]
    order_query = """
    INSERT INTO orders (order_id, symbol, order_type, direction, quantity, price, stop_loss, take_profit, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(order_query, (
        order_id, pos.symbol, "LIMIT", 1 if pos.size > 0 else -1, abs(pos.size),
        pos.entry_price, pos.stop_loss, pos.take_profit, "FILLED"
    ))
    
    fill_query = """
    INSERT INTO fills (fill_id, order_id, symbol, timestamp, fill_price, quantity, commission, slippage)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(fill_query, (
        str(uuid.uuid4()), order_id, pos.symbol, pos.entry_ts.isoformat(),
        pos.entry_price, abs(pos.size), abs(pos.size) * (spec.cost_model.commission_per_lot if hasattr(spec, "cost_model") and spec.cost_model else 7.0), 0.0
    ))

if __name__ == "__main__":
    main()
