"""
Test script to check the actual US30 price from yfinance
"""

import yfinance as yf
import pandas as pd
from datetime import datetime

def test_us30_price():
    """Test fetching current US30 price"""
    
    print("🔍 Testing US30 Price Fetch")
    print("=" * 40)
    
    # Test different symbols
    symbols = ['^DJI', 'YM=F', 'DJI']  # Different ways to get Dow Jones data
    
    for symbol in symbols:
        try:
            print(f"\n📊 Testing symbol: {symbol}")
            ticker = yf.Ticker(symbol)
            
            # Get recent data
            data = ticker.history(period="5d", interval="1d")
            
            if not data.empty:
                latest_price = data['Close'].iloc[-1]
                latest_date = data.index[-1]
                
                print(f"   ✅ Latest Price: ${latest_price:,.2f}")
                print(f"   📅 Date: {latest_date}")
                print(f"   📈 Data points: {len(data)}")
                
                # Get intraday data if available
                try:
                    intraday = ticker.history(period="1d", interval="5m")
                    if not intraday.empty:
                        current_price = intraday['Close'].iloc[-1]
                        current_time = intraday.index[-1]
                        print(f"   🕐 Current (5m): ${current_price:,.2f} at {current_time}")
                except:
                    print("   ⚠️  No intraday data available")
                
            else:
                print(f"   ❌ No data available")
                
        except Exception as e:
            print(f"   ❌ Error: {str(e)}")
    
    # Test current info
    print(f"\n📋 Current Market Info:")
    try:
        dji = yf.Ticker('^DJI')
        info = dji.info
        if info:
            current_price = info.get('regularMarketPrice', info.get('previousClose', 'N/A'))
            print(f"   Current Price: ${current_price:,.2f}" if isinstance(current_price, (int, float)) else f"   Current Price: {current_price}")
            print(f"   Market State: {info.get('marketState', 'N/A')}")
            print(f"   Exchange: {info.get('exchange', 'N/A')}")
    except Exception as e:
        print(f"   ❌ Error getting info: {str(e)}")

if __name__ == "__main__":
    test_us30_price()