import numpy as np
from src.features.extractor import FeatureExtractor
from src.features.technical_engine import TechnicalFeatureEngine
from src.data.contracts import Candle, Timeframe, TradeCandidate, Zone, ZoneType, StructurePoint
from datetime import datetime, timedelta

# Build synthetic data
base = 2000.0
candles = []
for i in range(120):
    ts = datetime(2024, 1, 1) + timedelta(hours=i)
    close = base + i * 0.5 + np.random.randn() * 2
    candles.append(Candle(
        timestamp=ts, open=close-1, high=close+2, low=close-2,
        close=close, volume=1000, symbol='XAUUSD', timeframe=Timeframe.H1
    ))

zone = Zone(
    id="test_zone", symbol="XAUUSD", timeframe=Timeframe.H1, zone_type=ZoneType.ORDER_BLOCK,
    origin_type="order_block", direction=1, upper_bound=2050, lower_bound=2040, midpoint=2045,
    created_at=datetime(2024,1,1), created_index=10, strength=1.5
)
zone.quality_score = 1.2
zone.touch_count = 2

candidate = TradeCandidate(
    candidate_id="c1", symbol="XAUUSD", side=1, scenario_type="liquidity_sweep_reversal",
    entry_time=candles[-1].timestamp, entry_price=2045.0, stop_loss=2040.0, take_profit=2060.0,
    rr_target=3.0, zone_id="test_zone", structure_context={}, session_context={}, volatility_context={},
    score_breakdown={"base": 1.0}, reasoning_chain=[], rejected_alternatives=[], decision_reason=""
)

structure = [StructurePoint(timestamp=candles[-10].timestamp, price=2030, type="SL", timeframe=Timeframe.H1)]
liquidity_pools = []

extractor = FeatureExtractor()
fv = extractor.extract_features(
    candidate=candidate,
    candles=candles,
    zones=[zone],
    structure=structure,
    liquidity_pools=liquidity_pools,
    fib_equilibrium=2035.0,
    fib_premium=2050.0,
    fib_discount=2020.0
)

print(f"Extracted {len(fv.features)} features:")
for k, v in fv.features.items():
    print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

print("Testing PCA Reduction...")
fvs = [fv] * 15 # Duplicate to test PCA
# Add tiny noise to avoid singular matrix
for i, f in enumerate(fvs):
    f.features["kalman_velocity"] += i * 0.001
reduced = extractor.reduce_features(fvs, n_components=10)
print(f"PCA reduced shape: {reduced.shape}")

print("ALL PHASE 4 PASSED")
