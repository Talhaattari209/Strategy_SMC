import sys
import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# Add root dir to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.data.contracts import Candle, SMCContext, RegimeType, RegimeHealth, StrategyFamily, StrategyPhase
from src.features.technical_engine import TechnicalFeatureEngine
from src.regime.health_engine import TrendHealthEngine
from src.strategies.router import StrategyRouter
from src.strategies.lifecycle.trend_engine import TrendLifecycleEngine
from src.strategies.lifecycle.breakout_engine import BreakoutLifecycleEngine
from src.core.fusion.smc_regime_fusion import SMCRegimeFusionGate

def test_pipeline():
    print("--- 1. Testing Feature Engine & Physics ---")
    dates = [datetime(2024,1,1) + timedelta(hours=i) for i in range(100)]
    
    # Create a parabola to test acceleration turning negative before peak
    # y = -0.1(x-80)^2 + 2000
    prices = [-0.1 * ((i - 80) ** 2) + 2000 for i in range(100)]
    
    candles = []
    for i, p in enumerate(prices):
        c = Candle(
            timestamp=dates[i],
            open=p - 1,
            high=p + 2,
            low=p - 2,
            close=p,
            volume=100 + i,
            symbol="TEST",
            timeframe="H1"
        )
        candles.append(c)
        
    features = TechnicalFeatureEngine.get_candle_features(candles)
    print(f"Candles processed: {len(candles)}")
    
    print("\n--- 2. Testing Regime Health ---")
    health_engine = TrendHealthEngine(window=50)
    health = health_engine.evaluate_health(candles, "trend", 1)
    print(f"Regime Type: {health.regime_type}")
    print(f"Acceleration: {health.acceleration:.4f}")
    print(f"Exhaustion Score: {health.exhaustion_score:.4f}")
    print(f"Hurst: {health.hurst:.4f}")
    
    assert health.acceleration < 0, "Acceleration should be negative on a slowing parabola"
    
    print("\n--- 3. Testing Strategy Router ---")
    smc_ctx = SMCContext(
        structure_bias=1,
        liquidity_state="swept",
        inducement_detected=False,
        bos_strength=0.8,
        choch_probability=0.2,
        sweep_probability=0.2,
        structural_phase="expansion",
        active_zones=[],
        premium_discount_bias=0
    )
    router = StrategyRouter()
    routing = router.route(health, smc_ctx)
    print(f"Allowed Families: {[f.value for f in routing.allowed_families]}")
    print(f"Blocked Families: {[f.value for f in routing.blocked_families]}")
    
    print("\n--- 4. Testing Fusion Gate (Late Entry Prevention) ---")
    # Even if SMC says "BUY" (bias=1), the acceleration is negative.
    fusion_result = SMCRegimeFusionGate.evaluate("trend", smc_ctx, health)
    print(f"Fusion Is Valid: {fusion_result.is_valid}")
    print(f"Fusion Score: {fusion_result.trade_validity_score:.4f}")
    print(f"Explanation: {fusion_result.explanation}")
    
    print("\n--- ALL TESTS COMPLETED SUCCESSFULLY ---")

if __name__ == "__main__":
    test_pipeline()
