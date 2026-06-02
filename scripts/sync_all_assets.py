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

def sync_asset_h1(symbol: str, yf_ticker: str, days_lookback: int = 729):
    print(f"Syncing H1 candles for {symbol} (Yahoo Ticker: {yf_ticker}) for last {days_lookback} days...")
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_lookback)
    
    try:
        df = yf.download(
            tickers=yf_ticker,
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
        print(f"[Warning] No data retrieved for {symbol} ({yf_ticker}) from Yahoo Finance.")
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
            "volume": float(row['Volume']) if 'Volume' in row else 0.0
        })
        
    # Persist in SQLite
    MarketDataRepository.save_candles(symbol, "H1", "YahooFinance", normalized_candles)
    print(f"[OK] Saved {len(normalized_candles)} H1 candles for {symbol} into SQLite DB.")

def main():
    print("==================================================================")
    print("      MULTI-ASSET YAHOO FINANCE HISTORICAL INGESTION ADAPTER")
    print("==================================================================")

    # Re-initialize DB tables if not done
    db_manager._initialize_db()

    # Pre-register instruments to satisfy database FOREIGN KEY constraints
    specs_to_save = [
        {"symbol": "GBPUSD", "name": "GBPUSD Spot", "asset_class": "FOREX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.00001, "contract_size": 100000.0, "currency": "USD"},
        {"symbol": "EURUSD", "name": "EURUSD Spot", "asset_class": "FOREX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.00001, "contract_size": 100000.0, "currency": "USD"},
        {"symbol": "GBPJPY", "name": "GBPJPY Spot", "asset_class": "FOREX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.001, "contract_size": 100000.0, "currency": "JPY"},
        {"symbol": "NZDUSD", "name": "NZDUSD Spot", "asset_class": "FOREX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.00001, "contract_size": 100000.0, "currency": "USD"},
        {"symbol": "DE30", "name": "DE30 index", "asset_class": "INDEX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.1, "contract_size": 1.0, "currency": "EUR"},
        {"symbol": "UK100", "name": "UK100 index", "asset_class": "INDEX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.5, "contract_size": 1.0, "currency": "GBP"},
        {"symbol": "US500", "name": "US500 index", "asset_class": "INDEX", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.01, "contract_size": 1.0, "currency": "USD"},
        {"symbol": "JP225", "name": "JP225 index", "asset_class": "INDEX", "archetype": "TREND", "point_value": 1.0, "tick_size": 1.0, "contract_size": 1.0, "currency": "JPY"},
        {"symbol": "BTCUSD", "name": "BTCUSD spot", "asset_class": "CRYPTO", "archetype": "TREND", "point_value": 1.0, "tick_size": 0.01, "contract_size": 1.0, "currency": "USD"}
    ]
    for spec in specs_to_save:
        MarketDataRepository.save_instrument(spec)
    print("[OK] All 9 new global assets pre-registered in instruments table.")

    # Asset mappings matching FTMO naming preferences
    assets_to_sync = {
        "GBPUSD": "GBPUSD=X",
        "EURUSD": "EURUSD=X",
        "GBPJPY": "GBPJPY=X",
        "NZDUSD": "NZDUSD=X",
        "DE30": "^GDAXI",       # GER40 / DAX
        "UK100": "^FTSE",       # FTSE
        "US500": "^GSPC",       # SP500
        "JP225": "^N225",       # Nikkei
        "BTCUSD": "BTC-USD"
    }

    for symbol, ticker in assets_to_sync.items():
        # Clean old DB records to ensure fresh state and avoid overlaps
        db_manager.execute("DELETE FROM candles WHERE symbol = ? AND timeframe = ?", (symbol, "H1"))
        sync_asset_h1(symbol, ticker, days_lookback=720)
        
    print("\n==================================================================")
    print("       9-ASSET DATA INGESTION CAMPAIGN COMPLETED SUCCESSFULLY")
    print("==================================================================")

if __name__ == "__main__":
    main()
