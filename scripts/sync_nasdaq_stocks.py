import os
import sys
from datetime import datetime, timedelta
import pytz
import pandas as pd
import yfinance as yf

# Set python path to project root
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.append(project_root)

from src.infra.database.repositories.market_data_repo import MarketDataRepository
from src.infra.database.db_manager import db_manager

# Reconfigure stdout/stderr to handle UTF-8 printing in Windows terminal
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

def get_ny_time(dt):
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    return dt.astimezone(pytz.timezone('America/New_York'))

def sync_stock_h1(symbol: str, days_lookback: int = 720):
    print(f"Syncing H1 candles for NASDAQ stock {symbol} for last {days_lookback} days...")
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_lookback)
    
    try:
        df = yf.download(
            tickers=symbol,
            start=start_date,
            end=end_date,
            interval="1h",
            auto_adjust=True,
            progress=False
        )
    except Exception as e:
        print(f"[Warning] Exception downloading {symbol} from Yahoo Finance: {e}")
        return
        
    if df.empty:
        print(f"[Warning] No data retrieved for {symbol} from Yahoo Finance.")
        return
        
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
        
    normalized_candles = []
    for timestamp, row in df.iterrows():
        dt_obj = timestamp.to_pydatetime()
        ny_ts = get_ny_time(dt_obj).isoformat()
        
        normalized_candles.append({
            "timestamp": ny_ts,
            "open": float(row['Open']),
            "high": float(row['High']),
            "low": float(row['Low']),
            "close": float(row['Close']),
            "volume": float(row['Volume']) if 'Volume' in row else 1.0
        })
        
    # Ensure volume doesn't have zeros
    for c in normalized_candles:
        if c["volume"] <= 0.0 or pd.isna(c["volume"]):
            c["volume"] = 1.0
            
    # Persist in SQLite
    MarketDataRepository.save_candles(symbol, "H1", "YahooFinance", normalized_candles)
    print(f"[OK] Saved {len(normalized_candles)} H1 candles for {symbol} into SQLite DB.")

def main():
    print("==================================================================")
    print("      NASDAQ TOP 20 EQUITIES YAHOO FINANCE INGESTION ADAPTER")
    print("==================================================================")

    # Re-initialize DB tables if not done
    db_manager._initialize_db()

    top_20_stocks = [
        "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AVGO", "COST", "NFLX",
        "AMD", "AZN", "QCOM", "PEP", "CSCO", "TMUS", "ADBE", "TXN", "AMGN", "INTC"
    ]

    # Pre-register stocks inside the instruments database table
    print("Pre-registering stock instruments in SQLite DB...")
    for symbol in top_20_stocks:
        MarketDataRepository.save_instrument({
            "symbol": symbol,
            "name": f"{symbol} Common Stock",
            "asset_class": "EQUITY",
            "archetype": "US_LARGE_CAP",
            "point_value": 1.0,
            "tick_size": 0.01,
            "contract_size": 1.0,
            "currency": "USD"
        })
    print("[OK] All 20 NASDAQ stock profiles pre-registered in instruments table.")

    # Ingest candles
    for symbol in top_20_stocks:
        # Clean old DB records to ensure fresh state and avoid overlaps
        db_manager.execute("DELETE FROM candles WHERE symbol = ? AND timeframe = ?", (symbol, "H1"))
        sync_stock_h1(symbol, days_lookback=720)
        
    print("\n==================================================================")
    print("     NASDAQ TOP 20 DATA INGESTION CAMPAIGN COMPLETED SUCCESSFULLY")
    print("==================================================================")

if __name__ == "__main__":
    main()
