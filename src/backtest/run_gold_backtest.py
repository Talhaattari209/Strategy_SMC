import os
import sys
import uuid
import json
import argparse
from datetime import datetime, timedelta
import pytz
import numpy as np

# Set Python path to project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.core.types.trading import Candle, Position, StrategySignal, RegimeState
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.contracts.spec import InstrumentSpec, AssetClass
from src.core.contracts.instrument_registry import InstrumentRegistry
from src.infra.database.db_manager import db_manager
from src.infra.database.repositories.market_data_repo import MarketDataRepository
from src.infra.database.repositories.backtest_repo import BacktestRepository
from src.strategies.ict_smc_gold_strategy import IctSmcGoldStrategy
import src.execution.mt5_connector as mt5

def get_ny_time(dt):
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    return dt.astimezone(pytz.timezone('America/New_York'))

def main():
    parser = argparse.ArgumentParser(description="Professional Gold ICT/SMC Flat Backtester")
    parser.add_argument("--sync-only", action="store_true", help="Sync XAUUSD candles from MT5 and exit")
    parser.add_argument("--no-sync", action="store_true", help="Skip MT5 sync and use database candles directly")
    parser.add_argument("--dry-run", action="store_true", help="Run 1 month dry run backtest")
    parser.add_argument("--symbol", default="XAUUSD", help="Symbol to backtest")
    parser.add_argument("--timeframe", default="M5", help="Timeframe to backtest (M5, M15, M30, H1, H4)")
    args = parser.parse_args()

    print("=" * 60)
    print("      INITIALIZING FLAT SMC/ICT XAUUSD BACKTESTER")
    print("=" * 60)

    # Ensure DJI and NASDAQ specs are registered in the central registry
    from src.core.contracts.asset_profile import AssetProfileFactory
    from src.core.contracts.instrument_registry import InstrumentRegistry
    from src.core.contracts.instrument_spec import AssetClass
    
    # DJI: Dow Jones Index Spec
    dji_spec = AssetProfileFactory.get_index_profile("US30")
    dji_spec.symbol = "DJI"
    InstrumentRegistry.register(dji_spec)
    
    # NASDAQ: Nasdaq Index Spec
    nasdaq_spec = AssetProfileFactory.get_index_profile("US100")
    nasdaq_spec.symbol = "NASDAQ"
    InstrumentRegistry.register(nasdaq_spec)
    
    # Gold Spec
    gold_spec = AssetProfileFactory.get_gold_profile("XAUUSD")
    InstrumentRegistry.register(gold_spec)
    
    spec = InstrumentRegistry.get_spec(args.symbol)

    # Save to SQLite database instruments table
    MarketDataRepository.save_instrument({
        "symbol": spec.symbol,
        "name": f"{spec.symbol} Index" if spec.asset_class == AssetClass.INDEX else f"{spec.symbol} CFD",
        "asset_class": spec.asset_class.name,
        "archetype": spec.behavior.archetype.name if spec.behavior.archetype else "TREND",
        "point_value": spec.point_value,
        "tick_size": spec.tick_size,
        "contract_size": spec.contract_size,
        "currency": spec.base_currency
    })

    # 2. MT5 Ingestion
    if not args.no_sync:
        print("\n[Step 1] Initializing MetaTrader 5 Connection...")
        conn_res = mt5.connect()
        
        timeframe_mapping = {
            "M5": "5m",
            "M15": "15m",
            "M30": "30m",
            "H1": "1h",
            "H4": "4h"
        }

        if conn_res.get("connected"):
            print("[OK] MT5 Connected. Syncing specified timeframes: M5, M15, M30, H1, H4...")
            for db_tf, mt5_tf in timeframe_mapping.items():
                print(f"Syncing {db_tf} candles from MT5...")
                bars = mt5.get_bars(args.symbol, mt5_tf, count=5000)
                if "error" in bars or not bars:
                    print(f"[Warning] Error syncing {db_tf}: {bars}")
                    continue
                    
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
                
                # Persist to database candles table
                MarketDataRepository.save_candles(args.symbol, db_tf, "MT5", normalized_candles)
                print(f"[OK] Saved {len(normalized_candles)} candles for {db_tf} into SQLite DB.")
        else:
            print(f"[Warning] MT5 offline ({conn_res.get('error')}). Using existing candles in SQLite database.")
    else:
        print("\n[Step 1] Skipping MT5 sync as requested (--no-sync). Using existing candles in SQLite database.")

    # Automatically purge old fills, orders, and trade candidates for this symbol to prevent metrics contamination
    print(f"\n[Safety] Purging old database entries for {args.symbol} fills, orders, and trade candidates...")
    db_manager.execute("DELETE FROM fills WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM orders WHERE symbol = ?", (args.symbol,))
    db_manager.execute("DELETE FROM trade_candidates WHERE symbol = ?", (args.symbol,))

    # 3. Load Ingested Candles
    print(f"\n[Step 2] Loading {args.symbol} Data ({args.timeframe}) for Backtesting...")
    limit = 1000 if args.dry_run else 15000
    db_candles = MarketDataRepository.get_candles(args.symbol, args.timeframe, limit=limit)
    
    if not db_candles:
        print("[Error] No candles found in database. Ingest candles first using MT5 or a downloader!")
        return
        
    print(f"Loaded {len(db_candles)} candles from SQLite.")
    
    # Map to core Candle objects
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

    # 4. Instantiate Strategy
    strategy = IctSmcGoldStrategy(spec=spec)
    
    # 5. Backtest Simulation Parameters
    initial_capital = 10000.0
    equity = initial_capital
    position = None
    trades_history = []
    equity_curve = [initial_capital]
    
    pending_limit_order = None # Dictionary of limit order details
    
    # Pre-populate some dummy regime state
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
    for i in range(50, len(candles)):
        current_candle = candles[i]
        max_lookback = 100 if args.timeframe == "H1" else 500 if args.timeframe == "M15" else 1000
        lookback = candles[max(0, i - max_lookback):i+1]
        current_ny = get_ny_time(current_candle.ts)
        
        # A. Update Active Position Exits (Check Stop/Target & Time Stops)
        if position is not None:
            # Check Fills first
            hit_sl = (position.size > 0 and current_candle.low <= position.stop_loss) or \
                     (position.size < 0 and current_candle.high >= position.stop_loss)
                     
            hit_tp = (position.size > 0 and current_candle.high >= position.take_profit) or \
                     (position.size < 0 and current_candle.low <= position.take_profit)
                     
            # Evaluate time stops or dynamic stops via on_trade_update
            # Prepare TradeIdea matching active position
            trade_idea = TradeIdea(
                symbol=args.symbol, asset_class=spec.asset_class, timeframe=args.timeframe,
                strategy_name="IctSmcGoldStrategy", strategy_family=StrategyFamily.TREND,
                strategy_subtype="flat_quality", direction="long" if position.size > 0 else "short",
                entry_price=position.entry_price, stop_loss=position.stop_loss, take_profit=position.take_profit,
                risk_reward_ratio=2.5, confidence_score=0.8, regime_tag=RegimeType.CONFIRMED_TREND,
                lifecycle_phase=StrategyPhase.POSITION_OPEN, invalidation_price=position.stop_loss,
                holding_period_hint="intraday", timestamp=position.entry_ts
            )
            
            updates = strategy.on_trade_update(lookback, trade_idea, dummy_regime)
            
            if updates and updates.get("exit"):
                # Closed via Time Stop or exhaustion
                exit_price = current_candle.close
                _close_position(position, exit_price, current_candle.ts, updates.get("exit_reason", "TIME_STOP"), 
                                spec, equity_curve, trades_history)
                position = None
            elif hit_sl:
                # Slippage simulated on SL
                slip = (spec.cost_model.spread_fixed if hasattr(spec, "cost_model") and spec.cost_model else 0.15) * 0.5
                exit_price = position.stop_loss - (slip if position.size > 0 else -slip)
                _close_position(position, exit_price, current_candle.ts, "STOP_LOSS", 
                                spec, equity_curve, trades_history)
                position = None
            elif hit_tp:
                exit_price = position.take_profit
                _close_position(position, exit_price, current_candle.ts, "TAKE_PROFIT", 
                                spec, equity_curve, trades_history)
                position = None
            elif updates and updates.get("partial_close"):
                # Execute a partial scale-out
                partial_ratio = updates.get("partial_ratio", 0.5)
                close_qty = abs(position.size) * partial_ratio
                exit_price = current_candle.close
                
                # Execute partial close bookkeeping
                raw_pnl = (exit_price - position.entry_price) * (close_qty if position.size > 0 else -close_qty) * spec.contract_size
                commissions = close_qty * (spec.cost_model.commission_per_lot if hasattr(spec, "cost_model") and spec.cost_model else 7.0)
                net_pnl = raw_pnl - (commissions * 2)
                
                equity_curve.append(equity_curve[-1] + net_pnl)
                
                # Record partial trade
                record = {
                    "entry_ts": position.entry_ts.isoformat(),
                    "exit_ts": current_candle.ts.isoformat(),
                    "entry_price": position.entry_price,
                    "exit_price": exit_price,
                    "pnl": net_pnl,
                    "reason": f"PARTIAL_CLOSE_{int(partial_ratio*100)}%",
                    "size": close_qty if position.size > 0 else -close_qty
                }
                trades_history.append(record)
                print(f"[{current_candle.ts.strftime('%m-%d %H:%M')}] Trade Partial Exit ({int(partial_ratio*100)}%): Entry: {position.entry_price:.2f} | Exit: {exit_price:.2f} | PnL: ${net_pnl:.2f}")
                
                # Save order/fill to DB for reporting transparency
                import uuid
                close_order_id = "ORD_CLOSE_PARTIAL_" + str(uuid.uuid4())[:8]
                order_query = """
                INSERT INTO orders (order_id, symbol, order_type, direction, quantity, price, stop_loss, take_profit, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                db_manager.execute(order_query, (
                    close_order_id, position.symbol, "MARKET", -1 if position.size > 0 else 1, close_qty,
                    exit_price, 0.0, 0.0, "FILLED"
                ))
                
                fill_query = """
                INSERT INTO fills (fill_id, order_id, symbol, timestamp, fill_price, quantity, commission, slippage)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """
                db_manager.execute(fill_query, (
                    str(uuid.uuid4()), close_order_id, position.symbol, current_candle.ts.isoformat(),
                    exit_price, close_qty, commissions, 0.0
                ))
                
                # Shrink active position size
                position.size = position.size * (1.0 - partial_ratio)
                
                # Apply structural modifications from lifecycle update
                if "stop_loss" in updates:
                    position.stop_loss = updates["stop_loss"]
                if "take_profit" in updates:
                    position.take_profit = updates["take_profit"]
            elif updates and "stop_loss" in updates:
                # Update Stop Loss (Trailing stop)
                position.stop_loss = updates["stop_loss"]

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
                    id="IctSmcGoldStrategy",
                    symbol=args.symbol,
                    asset_class=spec.asset_class.name,
                    size=pos_size,
                    entry_price=limit_price,
                    avg_price=limit_price,
                    stop_loss=pending_limit_order["stop_loss"],
                    take_profit=pending_limit_order["take_profit"],
                    entry_ts=current_candle.ts,
                    strategy_name="IctSmcGoldStrategy"
                )
                
                # Persist order and fill to database
                _persist_fill(position, "LIMIT_FILL")
                pending_limit_order = None
            else:
                # Cancel limit order after 4 candles if unmitigated
                candles_since_order = i - pending_limit_order["bar_index"]
                if candles_since_order >= 4:
                    pending_limit_order = None

        # C. Scan for Setup detection
        if position is None and pending_limit_order is None:
            setup = strategy.detect_setup(lookback, dummy_regime)
            if setup:
                confirmed = strategy.confirm_entry(lookback, dummy_regime)
                if confirmed:
                    idea = strategy.build_trade_idea(args.symbol, lookback, dummy_regime)
                    if idea:
                        # Map size based on 0.5% risk (dynamic volatility targeting control)
                        stop_dist = abs(idea.entry_price - idea.stop_loss)
                        if stop_dist > 0:
                            risk_amount = equity_curve[-1] * 0.005
                            # Price moves per lot (100 ounces)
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
                            # Persist setup candidate
                            _persist_candidate(idea)

    # Close any open positions at the end of the backtest
    if position is not None:
        last_price = candles[-1].close
        _close_position(position, last_price, candles[-1].ts, "BACKTEST_END", 
                        spec, equity_curve, trades_history)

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
        sharpe = np.mean(pnl_array) / np.std(pnl_array) * np.sqrt(252) # Scaled
        
    # Drawdown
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

    # Persist Backtest Run Summary
    backtest_id = str(uuid.uuid4())
    BacktestRepository.save_backtest_run({
        "backtest_id": backtest_id,
        "name": f"{args.symbol} Flat SMC {args.timeframe}",
        "config": {
            "symbol": args.symbol,
            "timeframe": args.timeframe,
            "rules": "flat_25"
        },
        "start_date": candles[0].ts.isoformat(),
        "end_date": candles[-1].ts.isoformat(),
        "initial_capital": initial_capital,
        "final_equity": final_equity,
        "total_trades": total_trades,
        "sharpe_ratio": sharpe,
        "max_drawdown": max_dd
    })
    print(f"\n[OK] Backtest run persisted successfully in SQLite (Run ID: {backtest_id})")

def _close_position(pos: Position, exit_price: float, ts: datetime, reason: str, 
                    spec: InstrumentSpec, equity_curve: list, trades_history: list):
    # Standard Gold pnl calculation
    # PnL = (exit - entry) * size * contract_size
    raw_pnl = (exit_price - pos.entry_price) * pos.size * spec.contract_size
    commissions = abs(pos.size) * (spec.cost_model.commission_per_lot if hasattr(spec, "cost_model") and spec.cost_model else 7.0)
    net_pnl = raw_pnl - (commissions * 2) # round turn
    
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
    print(f"[{ts.strftime('%m-%d %H:%M')}] Trade Exit: {reason} | Entry: {pos.entry_price:.2f} | Exit: {exit_price:.2f} | PnL: ${net_pnl:.2f}")
    
    # 1. Create a close order inside the orders table first to satisfy foreign key!
    close_order_id = "ORD_CLOSE_" + str(uuid.uuid4())[:8]
    order_query = """
    INSERT INTO orders (order_id, symbol, order_type, direction, quantity, price, stop_loss, take_profit, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(order_query, (
        close_order_id, pos.symbol, "MARKET", -1 if pos.size > 0 else 1, abs(pos.size),
        exit_price, 0.0, 0.0, "FILLED"
    ))
    
    # 2. Store close fill in DB pointing to the close order ID!
    query = """
    INSERT INTO fills (fill_id, order_id, symbol, timestamp, fill_price, quantity, commission, slippage)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    db_manager.execute(query, (
        str(uuid.uuid4()), close_order_id, pos.symbol, ts.isoformat(),
        exit_price, abs(pos.size), commissions, 0.0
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
    
    # Store Order and Fill inside DB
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
