from src.data.contracts import Candle, Timeframe
from src.market_model.engine import MarketModel
from src.zones.engine import ZoneEngine
from src.scenarios.engine import ScenarioEngine
from datetime import datetime

def test_pipeline():
    print("Initializing components...")
    mm = MarketModel("BTCUSDT", Timeframe.H1)
    ze = ZoneEngine()
    se = ScenarioEngine()
    
    # Create some dummy candles
    candles = [
        Candle(timestamp=datetime.now(), open=100, high=110, low=90, close=105, volume=10, symbol="BTC", timeframe=Timeframe.H1),
        Candle(timestamp=datetime.now(), open=105, high=115, low=100, close=112, volume=10, symbol="BTC", timeframe=Timeframe.H1),
        Candle(timestamp=datetime.now(), open=112, high=120, low=110, close=118, volume=10, symbol="BTC", timeframe=Timeframe.H1),
    ]
    
    print("Processing candles...")
    for c in candles:
        mm.update(c)
        ze.process_candle(c)
        
    print("Pipeline check passed!")

if __name__ == "__main__":
    test_pipeline()
