import os
import sys
from datetime import datetime, timedelta
import pytz
import pandas as pd
import yfinance as yf

# Set python path to project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.infra.database.repositories.market_data_repo import MarketDataRepository

def get_ny_time(dt):
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    return dt.astimezone(pytz.timezone('America/New_York'))

def sync_timeframe(symbol: str, yf_symbol: str, interval: str, db_tf: str, days_lookback: int):
    print(f"Syncing {db_tf} ({interval}) for {symbol} ({yf_symbol}) for last {days_lookback} days...")
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_lookback)
    
    # yfinance download
    df = yf.download(
        tickers=yf_symbol,
        start=start_date,
        end=end_date,
        interval=interval,
        auto_adjust=True,
        progress=False
    )
    
    if df.empty:
        print(f"[Warning] No data retrieved for {db_tf} from Yahoo Finance.")
        return
        
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
        
    normalized_candles = []
    for timestamp, row in df.iterrows():
        # yfinance timestamp is index
        # convert to timezone-aware datetime object in UTC or timezone returned by yfinance
        dt_obj = timestamp.to_pydatetime()
        # convert to NY time
        ny_ts = get_ny_time(dt_obj).isoformat()
        
        normalized_candles.append({
            "timestamp": ny_ts,
            "open": float(row['Open']),
            "high": float(row['High']),
            "low": float(row['Low']),
            "close": float(row['Close']),
            "volume": float(row['Volume']) if 'Volume' in row else 0.0
        })
        
    # Persist in SQLite
    MarketDataRepository.save_candles(symbol, db_tf, "YahooFinance", normalized_candles)
    print(f"[OK] Saved {len(normalized_candles)} candles for {db_tf} into SQLite DB from Yahoo Finance.")

def main():
    print("=" * 60)
    # yfinance symbol for gold futures is GC=F
    symbol = "XAUUSD"
    yf_symbol = "GC=F"
    
    # 5m: Max 59 days
    sync_timeframe(symbol, yf_symbol, "5m", "M5", 59)
    
    # 15m: Max 59 days
    sync_timeframe(symbol, yf_symbol, "15m", "M15", 59)
    
    # 1h: Max 729 days
    sync_timeframe(symbol, yf_symbol, "1h", "H1", 729)
    
    print("=" * 60)
    print("[OK] Historical data synchronization completed successfully.")

if __name__ == "__main__":
    main()
