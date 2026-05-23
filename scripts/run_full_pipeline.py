import sys
import os
from datetime import datetime, timedelta

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.backtest.engine import BacktestEngine
from src.data.contracts import Timeframe
from src.core.contracts.spec import InstrumentSpec, AssetClass

def main():
    print("Initializing Ruggedized SMC Strategy Engine...")
    
    # 1. Initialize Backtest Engine with MTF Support
    # Primary: H1, Secondary: M5
    engine = BacktestEngine(primary_tf=Timeframe.H1, secondary_tf=Timeframe.H1) # Using H1 for both for simple demo
    
    # 2. Run Backtest with Yahoo Data
    # Fetching last 30 days of BTC
    start_date = datetime.now() - timedelta(days=30)
    end_date = datetime.now()
    
    btc_spec = InstrumentSpec(
        symbol="BTC-USD",
        asset_class=AssetClass.CRYPTO,
        venue="Binance",
        tick_size=0.01,
        point_value=1.0,
        contract_size=1.0,
        min_lot=0.001,
        lot_step=0.001,
        base_currency="USD",
        leverage_max=100.0,
        commission_per_lot=0.0,
        spread_base=1.0,
        swap_long=0.0,
        swap_short=0.0,
        trading_hours={"mon": ["00:00-23:59"], "tue": ["00:00-23:59"], "wed": ["00:00-23:59"], "thu": ["00:00-23:59"], "fri": ["00:00-23:59"], "sat": ["00:00-23:59"], "sun": ["00:00-23:59"]}
    )
    
    print(f"Starting backtest for BTC from {start_date.date()} to {end_date.date()}...")
    engine.run_with_yahoo(symbol="BTC-USD", timeframe=Timeframe.H1, spec=btc_spec, start=start_date, end=end_date)
    
    # 3. Summary of results
    print("\n" + "="*30)
    print("BACKTEST SUMMARY")
    print("="*30)
    print(f"Trade Candidates Found: {len(engine.trades)}")
    
    if engine.trades:
        success_count = sum(1 for t in engine.trades if t['label'].binary_label == 1)
        print(f"Theoretical Win Rate: {success_count/len(engine.trades)*100:.2f}%")
        
        # Print a sample reasoning chain
        sample = engine.trades[0]['candidate']
        print(f"\nSample Setup: {sample.scenario_type}")
        print(f"Reasoning: {sample.score_breakdown.get('components', {})}")
    
    print("\nPipeline execution complete.")

if __name__ == "__main__":
    main()
