import os
import sys
import uuid
import json
import argparse
from datetime import datetime, timedelta
import pytz
import numpy as np
import pandas as pd

# Set Python path to project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Add HMM model path
sys.path.append(os.path.abspath("tradingVeiw_SMC_strategy/MarketRegimeTrader-main"))

from src.core.types.trading import Candle, Position, StrategySignal, RegimeState
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.contracts.spec import InstrumentSpec, AssetClass
from src.core.contracts.instrument_registry import InstrumentRegistry
from src.infra.database.db_manager import db_manager
from src.infra.database.repositories.market_data_repo import MarketDataRepository
from src.infra.database.repositories.backtest_repo import BacktestRepository
from src.strategies.ict_smc_dji_strategy import IctSmcDjiStrategy
import src.execution.mt5_connector as mt5

def get_ny_time(dt):
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    return dt.astimezone(pytz.timezone('America/New_York'))

def main():
    parser = argparse.ArgumentParser(description="Professional DJI ICT/SMC Upgraded Backtester")
    parser.add_argument("--sync-only", action="store_true", help="Sync DJI candles from MT5 and exit")
    parser.add_argument("--no-sync", action="store_true", help="Skip MT5 sync and use database candles directly")
    parser.add_argument("--dry-run", action="store_true", help="Run 1 month dry run backtest")
    parser.add_argument("--symbol", default="DJI", help="Symbol to backtest")
    parser.add_argument("--timeframe", default="H1", help="Timeframe to backtest (H1, M15, M30)")
    parser.add_argument("--regime-filter", default="hma", choices=["hma", "hmm", "engine", "ema_swing"], help="Regime classification method")
    parser.add_argument("--entry-mode", default="early", choices=["early", "late"], help="Entry confirmation mode")
    parser.add_argument("--session-gating", action="store_true", default=False, help="Enable allowed trading hours (UTC)")
    args = parser.parse_args()

    print("=" * 60)
    print("      INITIALIZING UPGRADED DJI SMC/ICT BACKTESTER")
    print(f"      Regime Filter: {args.regime_filter.upper()} | Entry Mode: {args.entry_mode.upper()} | Session Gating: {args.session_gating}")
    print("=" * 60)

    # 1. Register Instrument
    from src.core.contracts.asset_profile import AssetProfileFactory
    
    dji_spec = AssetProfileFactory.get_index_profile("US30")
    dji_spec.symbol = "DJI"
    InstrumentRegistry.register(dji_spec)
    
    spec = InstrumentRegistry.get_spec(args.symbol)

    # Save to SQLite database instruments table
    MarketDataRepository.save_instrument({
        "symbol": spec.symbol,
        "name": f"{spec.symbol} Index",
        "asset_class": spec.asset_class.name,
        "archetype": spec.behavior.archetype.name if spec.behavior.archetype else "TREND",
        "point_value": spec.point_value,
        "tick_size": spec.tick_size,
        "contract_size": spec.contract_size,
        "currency": spec.base_currency
    })

    # Sync from MT5
    if not args.no_sync:
        print("\n[Step 1] Initializing MetaTrader 5 Connection...")
        conn_res = mt5.connect()
        
        timeframe_mapping = {
            "H1": "1h",
            "M15": "15m",
            "M30": "30m",
            "M5": "5m"
        }

        if conn_res.get("connected"):
            print(f"[OK] MT5 Connected. Syncing {args.symbol} {args.timeframe}...")
            mt5_tf = timeframe_mapping.get(args.timeframe, "1h")
            bars = mt5.get_bars(args.symbol, mt5_tf, count=25000)
            if "error" in bars or not bars:
                print(f"[Warning] Error syncing {args.timeframe}: {bars}")
            else:
                normalized_candles = []
                for b in bars:
                    ts_val = b["timestamp"]
                    try:
                        ts_num = float(ts_val)
                        dt_obj = datetime.fromtimestamp(ts_num, pytz.utc)
                    except ValueError:
                        dt_obj = datetime.strptime(ts_val, "%Y-%m-%d %H:%M:%S")
                        dt_obj = pytz.utc.localize(dt_obj)
                        
                    ny_ts = get_ny_time(dt_obj).isoformat()
                    
                    normalized_candles.append({
                        "timestamp": ny_ts,
                        "open": b["open"],
                        "high": b["high"],
                        "low": b["low"],
                        "close": b["close"],
                        "volume": float(b["volume"])
                    })
                
                MarketDataRepository.save_candles(args.symbol, args.timeframe, "MT5", normalized_candles)
                print(f"[OK] Saved {len(normalized_candles)} candles for {args.timeframe} into SQLite DB.")
        else:
            print(f"[Warning] MT5 offline ({conn_res.get('error')}). Using existing candles in SQLite database.")

    if args.sync_only:
        return

    # Automatically purge old DJI fills, orders, and trade candidates to prevent metrics contamination
    print(f"\n[Safety] Purging old database entries for {args.symbol} fills, orders, and candidates...")
    db_manager.execute("DELETE FROM fills WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM orders WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM trade_candidates WHERE symbol = ?", (args.symbol,))

    # Load Data
    print(f"\n[Step 2] Loading {args.symbol} Data ({args.timeframe}) for Backtesting...")
    limit = 1000 if args.dry_run else 25000
    db_candles = MarketDataRepository.get_candles(args.symbol, args.timeframe, limit=limit)
    
    if not db_candles:
        print("[Error] No candles found in database. Ingest candles first using MT5 or a downloader!")
        return
        
    print(f"Loaded {len(db_candles)} candles from SQLite.")
    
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
        except Exception as e:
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

    # Instantiate Strategy
    strategy = IctSmcDjiStrategy(
        spec=spec,
        regime_filter=args.regime_filter,
        entry_mode=args.entry_mode,
        session_gating=args.session_gating
    )

    # 4. HMM Fitting (if selected)
    if args.regime_filter == "hmm":
        print("\n[HMM Engine] Fitting HMM model on historical returns...")
        from hmm_model import HMMRegimeDetector
        df_data = pd.DataFrame([{
            "Close": c.close,
            "High": c.high,
            "Low": c.low,
            "Volume": c.volume
        } for c in candles], index=[c.ts for c in candles])
        
        try:
            detector = HMMRegimeDetector(n_regimes=3, random_state=42)
            regime_series, _ = detector.fit_predict(df_data, selected_features=['returns'], lookback_window=20)
            hmm_regimes_dict = {}
            for ts, reg_idx in regime_series.items():
                reg_name = detector.regime_names.get(reg_idx, "Range-Bound")
                hmm_regimes_dict[ts.isoformat()] = reg_name
            strategy.set_hmm_regimes(hmm_regimes_dict)
            print(f"[HMM Engine] Successfully trained HMM. Assigned regimes to {len(hmm_regimes_dict)} candles.")
        except Exception as e:
            print(f"[Warning] HMM training failed: {e}. Defaulting all HMM regimes to Range-Bound.")

    # 5. Backtest Simulation Parameters
    initial_capital = 10000.0
    equity = initial_capital
    position = None
    trades_history = []
    equity_curve = [initial_capital]
    
    pending_limit_order = None 
    last_exit_candle_index = -10
    
    dummy_regime = RegimeState(
        symbol=args.symbol,
        regime_type=RegimeType.CONFIRMED_TREND.value,
        lifecycle_stage=3,
        probabilities={"trend": 0.8},
        volatility=0.02,
        trend_strength=0.7,
        direction=1
    )

    print("\n[Step 3] Executing Event-Driven Backtest Loop...")
    for i in range(100, len(candles)):
        current_candle = candles[i]
        lookback = candles[max(0, i - 500):i+1]
        
        # Calculate current ATR for trailing exits
        closes = np.array([c.close for c in lookback[-30:]])
        highs = np.array([c.high for c in lookback[-30:]])
        lows = np.array([c.low for c in lookback[-30:]])
        tr = np.maximum(highs - lows, np.maximum(abs(highs - np.roll(closes, 1)), abs(lows - np.roll(closes, 1))))
        tr[0] = tr[1] if len(tr) > 1 else 0.0
        current_atr = float(np.mean(tr[-14:]))

        # A. Update Active Position Exits (Asymmetric Exits State Machine)
        if position is not None:
            entry_price = position.entry_price
            r_dist = position.metadata.get("r_dist", abs(entry_price - position.stop_loss))
            direction = 1 if position.size > 0 else -1
            
            curr_high = current_candle.high
            curr_low = current_candle.low
            
            max_fav = max(position.metadata.get("max_favorable_price", entry_price), curr_high) if direction == 1 else \
                      min(position.metadata.get("max_favorable_price", entry_price), curr_low)
            position.metadata["max_favorable_price"] = max_fav
            
            hit_sl = (direction == 1 and curr_low <= position.stop_loss) or \
                     (direction == -1 and curr_high >= position.stop_loss)
            
            # Milestone 1: +1.0R (Scale out 50%, stop to breakeven + cost buffer)
            if not position.metadata.get("tp1_hit", False):
                tp1_condition = (direction == 1 and curr_high >= entry_price + 1.0 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 1.0 * r_dist)
                if tp1_condition:
                    position.metadata["tp1_hit"] = True
                    close_qty = abs(position.size) * 0.5
                    slip = (spec.cost_model.spread_fixed if hasattr(spec, "cost_model") and spec.cost_model else 0.15) * 0.5
                    cost_buffer = slip + 2.0
                    
                    # Move stop to breakeven + cost buffer
                    position.stop_loss = (entry_price + cost_buffer) if direction == 1 else (entry_price - cost_buffer)
                    _execute_partial_close(position, (entry_price + 1.0 * r_dist * direction), current_candle.ts, "PARTIAL_TP1_50%", close_qty, spec, equity_curve, trades_history)
                    position.size = position.size * 0.5
                    
            # Milestone 2: +2.5R (Scale out 30% of initial position size, move take profit of remaining 20% to +4.0R)
            elif not position.metadata.get("tp2_hit", False):
                tp2_condition = (direction == 1 and curr_high >= entry_price + 2.5 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 2.5 * r_dist)
                if tp2_condition:
                    position.metadata["tp2_hit"] = True
                    # Initial size was halved at TP1, so 30% of initial is 60% of the current remaining size
                    close_qty = abs(position.size) * 0.6
                    position.take_profit = (entry_price + 4.0 * r_dist * direction)
                    _execute_partial_close(position, (entry_price + 2.5 * r_dist * direction), current_candle.ts, "PARTIAL_TP2_30%", close_qty, spec, equity_curve, trades_history)
                    position.size = position.size * 0.4
                    
            # Milestone 3: +4.0R (Activate trailing stop)
            if position.metadata.get("tp2_hit", False) and not position.metadata.get("tp3_hit", False):
                tp3_condition = (direction == 1 and curr_high >= entry_price + 4.0 * r_dist) or \
                                (direction == -1 and curr_low <= entry_price - 4.0 * r_dist)
                if tp3_condition:
                    position.metadata["tp3_hit"] = True
            
            # Trail exit for Milestone 3 active
            if position.metadata.get("tp3_hit", False):
                trail_stop = (max_fav - 1.5 * current_atr) if direction == 1 else (max_fav + 1.5 * current_atr)
                if direction == 1:
                    if trail_stop > position.stop_loss:
                        position.stop_loss = trail_stop
                else:
                    if trail_stop < position.stop_loss:
                        position.stop_loss = trail_stop
            
            # Check Exit fills
            if hit_sl:
                # Slippage simulated on SL
                slip = (spec.cost_model.spread_fixed if hasattr(spec, "cost_model") and spec.cost_model else 0.15) * 0.5
                exit_price = position.stop_loss - (slip if direction == 1 else -slip)
                _close_position(position, exit_price, current_candle.ts, "STOP_LOSS", spec, equity_curve, trades_history)
                position = None
                last_exit_candle_index = i
            elif not position.metadata.get("tp3_hit", False) and ((direction == 1 and curr_high >= position.take_profit) or (direction == -1 and curr_low <= position.take_profit)):
                _close_position(position, position.take_profit, current_candle.ts, "TAKE_PROFIT", spec, equity_curve, trades_history)
                position = None
                last_exit_candle_index = i
                
        # B. Check Pending Limit Order
        elif pending_limit_order is not None:
            limit_price = pending_limit_order["price"]
            direction = pending_limit_order["direction"]
            
            triggered = (direction == "long" and current_candle.low <= limit_price) or \
                        (direction == "short" and current_candle.high >= limit_price)
                        
            if triggered:
                # Execute Limit Fill
                size = pending_limit_order["size"]
                pos_size = size if direction == "long" else -size
                
                position = Position(
                    id="IctSmcDjiStrategy",
                    symbol=args.symbol,
                    asset_class=spec.asset_class.name,
                    size=pos_size,
                    entry_price=limit_price,
                    avg_price=limit_price,
                    stop_loss=pending_limit_order["stop_loss"],
                    take_profit=pending_limit_order["take_profit"],
                    entry_ts=current_candle.ts,
                    strategy_name="IctSmcDjiStrategy",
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

        # C. Scan for Setup detection
        if position is None and pending_limit_order is None:
            # Check Cooldown of 3 candles
            if i - last_exit_candle_index >= 3:
                setup = strategy.detect_setup(lookback, dummy_regime)
                if setup:
                    confirmed = strategy.confirm_entry(lookback, dummy_regime)
                    if confirmed:
                        idea = strategy.build_trade_idea(args.symbol, lookback, dummy_regime)
                        if idea:
                            stop_dist = abs(idea.entry_price - idea.stop_loss)
                            if stop_dist > 0:
                                # Volatility & Capital feedback risk controls
                                risk_pct = 0.005 # Standard 0.5%
                                if len(trades_history) >= 20:
                                    recent_eq = [equity_curve[-j] for j in range(1, 21)]
                                    if equity_curve[-1] < np.mean(recent_eq):
                                        risk_pct = 0.0025 # Throttle risk to 0.25%
                                
                                risk_amount = equity_curve[-1] * risk_pct
                                size_lots = risk_amount / (stop_dist * spec.contract_size)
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

    # Close any open positions at the end of the backtest
    if position is not None:
        last_price = candles[-1].close
        _close_position(position, last_price, candles[-1].ts, "BACKTEST_END", spec, equity_curve, trades_history)

    # 6. Generate Metrics & Save Summary Run
    print("\n" + "=" * 50)
    print("             BACKTEST PERFORMANCE SUMMARY")
    print("=" * 50)
    
    total_trades = len(trades_history)
    final_equity = equity_curve[-1]
    net_pnl = final_equity - initial_capital
    win_trades = [t for t in trades_history if t["pnl"] > 0]
    win_rate = (len(win_trades) / total_trades * 100.0) if total_trades > 0 else 0.0
    
    pnl_array = np.array([t["pnl"] for t in trades_history])
    sharpe = 0.0
    if len(pnl_array) > 1 and np.std(pnl_array) > 0:
        sharpe = np.mean(pnl_array) / np.std(pnl_array) * np.sqrt(252) # Annualized
        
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

    # Save to backtests database
    backtest_id = str(uuid.uuid4())
    BacktestRepository.save_backtest_run({
        "backtest_id": backtest_id,
        "name": f"DJI SMC {args.regime_filter}_{args.entry_mode}_gating_{args.session_gating}",
        "config": {
            "symbol": args.symbol,
            "timeframe": args.timeframe,
            "regime_filter": args.regime_filter,
            "entry_mode": args.entry_mode,
            "session_gating": args.session_gating
        },
        "start_date": candles[0].ts.isoformat(),
        "end_date": candles[-1].ts.isoformat(),
        "initial_capital": initial_capital,
        "final_equity": final_equity,
        "total_trades": total_trades,
        "sharpe_ratio": sharpe,
        "max_drawdown": max_dd
    })
    print(f"[OK] Backtest run saved to database: {backtest_id}")
    
    # Return metrics dictionary
    return {
        "final_equity": final_equity,
        "net_pnl": net_pnl,
        "total_trades": total_trades,
        "win_rate": win_rate,
        "sharpe": sharpe,
        "max_drawdown": max_dd
    }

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
