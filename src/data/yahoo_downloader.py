import yfinance as yf
import pandas as pd
from datetime import datetime
from typing import Dict, Any, List, Optional
from src.data.contracts import Candle, Timeframe

class YahooDownloader:
    def __init__(self) -> None:
        self.yfinance_symbols = {
            "SPX": "^GSPC",
            "BTC": "BTC-USD",
            "GC": "GC=F",
            "NQ": "NQ=F",
            "CL": "CL=F",
            "ES": "ES=F",
            "DJI": "^DJI",
            "QQQ": "QQQ",
            "VIX": "^VIX",
            "DXY": "DX-Y.NYB",
        }
        self.timeframe_mapping = {
            Timeframe.M1: "1m",
            Timeframe.M5: "5m",
            Timeframe.M15: "15m",
            Timeframe.H1: "1h",
            Timeframe.D1: "1d",
            Timeframe.W1: "1wk",
        }

    def download_data(self, 
                      symbol: str, 
                      timeframe: Timeframe, 
                      start: datetime, 
                      end: datetime) -> List[Candle]:
        """Download historical data from Yahoo Finance and convert to Candle objects."""
        yf_symbol = self.yfinance_symbols.get(symbol, symbol)
        yf_interval = self.timeframe_mapping.get(timeframe, "1h")
        
        df = yf.download(
            tickers=yf_symbol,
            start=start,
            end=end,
            interval=yf_interval,
            auto_adjust=True,
            progress=False,
        )
        
        if df.empty:
            return []

        # Handle multi-index columns if necessary
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        candles = []
        for timestamp, row in df.iterrows():
            candles.append(Candle(
                timestamp=timestamp.to_pydatetime(),
                open=float(row['Open']),
                high=float(row['High']),
                low=float(row['Low']),
                close=float(row['Close']),
                volume=float(row['Volume']) if 'Volume' in row else 0.0,
                symbol=symbol,
                timeframe=timeframe
            ))
        return candles
