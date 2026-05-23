import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta
from src.backtest.engine import BacktestEngine
from src.core.contracts.spec import InstrumentSpec, AssetClass
from src.data.contracts import Timeframe

def run_master_test():
    print("--- Initializing Ruggedized Quant Hybrid SMC System ---")

    # 1. Setup Instrument Specification (XAUUSD Gold)
    gold_spec = InstrumentSpec(
        symbol="XAUUSD",
        asset_class=AssetClass.CFD,
        venue="Institutional",
        tick_size=0.01,
        point_value=1.0,
        contract_size=100.0,
        min_lot=0.01,
        lot_step=0.01,
        base_currency="USD",
        leverage_max=500,
        commission_per_lot=7.0,
        spread_base=0.15, # 1.5 pips
        swap_long=-5.0,
        swap_short=2.0,
        trading_hours={"mon": ["00:00-23:59"]}
    )

    # 2. Generate Realistic Synthetic Data
    np.random.seed(42)
    base_price = 2000.0
    
    # Consolidation
    p1 = [base_price + np.random.normal(0, 0.5) for _ in range(50)]
    
    # Bearish Breakdown with swings
    p2 = [p1[-1] - i*0.8 for i in range(20)]
    
    # V-Reversal / Sweep: Sharp spike up to sweep p1 consolidation then down
    # p1 max was ~2001.5. Let's spike to 2005.
    p3_spike = [p2[-1] + i*2.5 for i in range(10)] # spikes up
    p3_reverse = [p3_spike[-1] - i*1.2 for i in range(10)] # reverses slightly
    
    # Bullish Expansion with acceleration and pullbacks
    p4 = []
    curr = p3_reverse[-1]
    for i in range(100):
        curr += (i**0.6)*0.2
        if i % 10 == 0: curr -= 1.0
        p4.append(curr + np.random.normal(0, 0.5))
    
    prices = p1 + p2 + p3_spike + p3_reverse + p4
    dates = [datetime(2024,1,1, 8, 0) + timedelta(hours=i) for i in range(len(prices))]

    df = pd.DataFrame({
        'timestamp': dates,
        'open': [p - 0.2 for p in prices],
        'high': [p + 0.5 for p in prices],
        'low': [p - 0.5 for p in prices],
        'close': prices,
        'volume': [1000 + np.random.randint(0, 500) for _ in prices]
    })

    # 3. Execute Backtest
    print(f"Executing backtest on {len(df)} candles...")
    engine = BacktestEngine(primary_tf=Timeframe.H1)
    engine.run(df, gold_spec)

    # 4. Results
    print("\n" + "="*40)
    print("      BACKTEST RESULTS SUMMARY")
    print("="*40)
    print(f"Final Equity:      ${engine.equity_curve[-1]:.2f}")
    print(f"Gross PnL:         ${engine.pnl_stats['gross_pnl']:.2f}")
    print(f"Net PnL:           ${engine.pnl_stats['net_pnl']:.2f}")
    print(f"Commissions:       ${engine.pnl_stats['commissions']:.2f}")
    print(f"Slippage Paid:     ${engine.pnl_stats['slippage_total']:.2f}")
    print(f"Number of Trades:  {len(engine.trades_history)}")
    
    if engine.trades_history:
        print("\n--- Trade Sample ---")
        for t in engine.trades_history[:3]:
            print(f"Scenario: {t['scenario']} | PnL: ${t['pnl']:.2f} | Win: {t['win']}")

    # 5. Check Logs
    log_dir = "logs/trades"
    if os.path.exists(log_dir):
        files = os.listdir(log_dir)
        if files:
            print(f"\n✅ Deterministic JSON logs generated in {log_dir}")
            print(f"Latest log: {files[-1]}")

if __name__ == "__main__":
    run_master_test()
