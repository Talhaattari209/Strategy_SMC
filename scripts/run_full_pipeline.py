import sys
import os
from datetime import datetime, timedelta

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.backtest.engine import BacktestEngine
from src.data.contracts import Timeframe

def main():
    print("Initializing Ruggedized SMC Strategy Engine...")
    
    # 1. Initialize Backtest Engine with MTF Support
    # Primary: H1, Secondary: M5
    engine = BacktestEngine(primary_tf=Timeframe.H1, secondary_tf=Timeframe.H1) # Using H1 for both for simple demo
    
    # 2. Run Backtest with Yahoo Data
    # Fetching last 30 days of BTC
    start_date = datetime.now() - timedelta(days=30)
    end_date = datetime.now()
    
    print(f"Starting backtest for BTC from {start_date.date()} to {end_date.date()}...")
    engine.run_with_yahoo(symbol="BTC-USD", timeframe=Timeframe.H1, start=start_date, end=end_date)
    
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
