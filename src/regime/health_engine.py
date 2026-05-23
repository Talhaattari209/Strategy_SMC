from typing import List, Dict, Any, Optional
import numpy as np
from datetime import datetime
from src.data.contracts import Candle, RegimeHealth, RegimeType
from src.features.technical_engine import TechnicalFeatureEngine

class TrendHealthEngine:
    """
    PHASE 2: Continuous trend monitoring and health scoring.
    Evaluates trend sustainability, maturity, and risk of reversal using physics-based features.
    """
    
    def __init__(self, window: int = 50):
        self.window = window

    def evaluate_health(self, candles: List[Candle], current_type: str, direction: int) -> RegimeHealth:
        if len(candles) < self.window:
            return RegimeHealth(
                regime_type=RegimeType.RANGING,
                lifecycle_stage=0,
                confidence=0.5,
                transition_probability=0.0,
                momentum_phase="stable",
                exhaustion_score=0.0,
                breakout_probability=0.0,
                mean_reversion_probability=0.0,
                range_stability_score=0.5,
                health_score=0.5,
                acceleration=0.0,
                overextension=0.0,
                hurst=0.5,
                signal_allowed=True,
                volatility_state="compression"
            )
            
        features = TechnicalFeatureEngine.get_candle_features(candles, include_regime=False)
        closes = features["close"]
        highs = features["high"]
        lows = features["low"]
        
        # 1. Slope and Acceleration
        y = closes[-20:]
        x = np.arange(len(y))
        slope, _ = np.polyfit(x, y, 1)
        
        y_prev = closes[-40:-20]
        slope_prev, _ = np.polyfit(x, y_prev, 1)
        acceleration = slope - slope_prev
        norm_slope = slope / (closes[-1] + 1e-9)
        
        # 2. Overextension (Distance from Mean)
        sma_50 = features["sma_50"][-1]
        dist_from_mean = (closes[-1] - sma_50) / (sma_50 + 1e-9)
        overextension = abs(dist_from_mean) * 10.0
        
        # 3. Pullback Behavior (Stability)
        last_10 = candles[-10:]
        if direction == 1:
            pullbacks = [c.low for c in last_10 if c.close < c.open]
            retracement_depth = (max(highs[-10:]) - min(pullbacks)) / (max(highs[-10:]) - min(lows[-10:]) + 1e-9) if pullbacks else 0
        else:
            pullbacks = [c.high for c in last_10 if c.close > c.open]
            retracement_depth = (max(pullbacks) - min(lows[-10:])) / (max(highs[-10:]) - min(lows[-10:]) + 1e-9) if pullbacks else 0
            
        # 4. Persistence & Hurst Approximation
        returns = np.diff(closes[-50:])
        persistence = np.mean(np.sign(returns) == direction) if direction != 0 else 0.5
        
        # Simple Hurst: R/S approximation
        res = returns - np.mean(returns)
        cum_res = np.cumsum(res)
        r = np.max(cum_res) - np.min(cum_res)
        s = np.std(returns) + 1e-9
        hurst = min(1.0, max(0.0, 0.5 * (np.log(r/s) / np.log(len(returns)))))
        
        # 5. Candle Quality & Follow-through
        body_sizes = [abs(c.close - c.open) for c in last_10]
        ranges = [c.high - c.low + 1e-9 for c in last_10]
        candle_quality = np.mean([b/r for b, r in zip(body_sizes, ranges)])
        
        dirs = np.sign(returns)
        matches = [1 if dirs[i] == dirs[i-1] else 0 for i in range(1, len(dirs))]
        follow_through = np.mean(matches) if matches else 0.5
        
        # 6. Structure Continuation (HH/LL)
        if direction == 1:
            is_continuation = highs[-1] > max(highs[-10:-1]) and lows[-1] > min(lows[-10:-1])
        elif direction == -1:
            is_continuation = lows[-1] < min(lows[-10:-1]) and highs[-1] < max(highs[-10:-1])
        else:
            is_continuation = False
        
        # 7. Volatility Expansion
        atr = features["atr"]
        atr_sma = np.mean(atr[-20:])
        vol_ratio = atr[-1] / (atr_sma + 1e-9)
        
        bb_squeeze = features["bb_squeeze"][-1] > 0.5
        
        volatility_state = "healthy_expansion"
        if vol_ratio > 2.0:
            volatility_state = "shock" if features["rel_vol"][-1] > 3.0 else "chaotic"
        elif bb_squeeze or vol_ratio < 0.6:
            volatility_state = "compression"
            
        # 8. Exhaustion Signals
        rsi = features["rsi"][-1]
        rsi_exhaustion = 0.0
        if direction == 1 and rsi > 80: rsi_exhaustion = (rsi - 80) / 20.0
        if direction == -1 and rsi < 20: rsi_exhaustion = (20 - rsi) / 20.0
        
        vols = [c.volume for c in last_10]
        vol_spike = vols[-1] / (np.mean(vols) + 1e-9)
        exhaustion_risk = min(1.0, (rsi_exhaustion * 0.4) + (vol_spike * 0.2) + (overextension * 0.4))
        
        # 9. Final Trend Health Score
        slope_quality = min(1.0, abs(norm_slope) * 500)
        vol_stability = max(0.0, 1.0 - abs(vol_ratio - 1.0) * 0.5)
        
        health_score = (
            slope_quality * 0.3 +
            persistence * 0.2 +
            candle_quality * 0.1 +
            (1.0 if is_continuation else 0.5) * 0.2 +
            (1.0 - exhaustion_risk) * 0.2
        )
        
        # Mapping to detailed RegimeType
        regime_type = RegimeType.RANGING
        lifecycle_stage = 0
        momentum_phase = "stable"
        
        if acceleration > 0 and abs(slope) > 0.0001:
            momentum_phase = "acceleration"
        elif acceleration < 0 and abs(slope) > 0.0001:
            momentum_phase = "deceleration"
            
        if hurst > 0.58 and acceleration > 0 and volatility_state == "healthy_expansion":
            regime_type = RegimeType.BREAKOUT_EXPANSION if is_continuation else RegimeType.TREND_HEALTHY
            lifecycle_stage = 3
        elif hurst > 0.55 and acceleration < 0 and exhaustion_risk > 0.6:
            regime_type = RegimeType.TREND_EXHAUSTION
            lifecycle_stage = 6
        elif hurst > 0.55 and abs(slope) > 0.0001:
            regime_type = RegimeType.TREND_MATURE
            lifecycle_stage = 4
        elif volatility_state == "compression" and hurst < 0.5:
            regime_type = RegimeType.VOLATILITY_COMPRESSION
            lifecycle_stage = 0
        elif hurst < 0.45 and abs(features["zscore"][-1]) > 2.0:
            regime_type = RegimeType.MEAN_REVERSION_ACTIVE
            lifecycle_stage = 7
        elif volatility_state in ["shock", "chaotic"]:
            regime_type = RegimeType.PANIC_VOLATILITY
            
        # Range logic
        range_stability_score = 1.0 - (health_score if abs(slope) > 0.0001 else 0.0)
        if hurst < 0.5 and volatility_state != "compression" and regime_type not in [RegimeType.PANIC_VOLATILITY, RegimeType.MEAN_REVERSION_ACTIVE]:
            regime_type = RegimeType.RANGE_BALANCED if range_stability_score > 0.6 else RegimeType.RANGE_UNSTABLE

        return RegimeHealth(
            regime_type=regime_type,
            lifecycle_stage=lifecycle_stage,
            confidence=float(health_score),
            transition_probability=float(exhaustion_risk) if lifecycle_stage > 3 else 1.0 - health_score,
            momentum_phase=momentum_phase,
            exhaustion_score=float(exhaustion_risk),
            breakout_probability=float(bb_squeeze * candle_quality),
            mean_reversion_probability=float(abs(features["zscore"][-1])/4.0 if abs(features["zscore"][-1]) > 2.0 else 0.0),
            range_stability_score=float(range_stability_score),
            health_score=float(health_score),
            acceleration=float(acceleration),
            overextension=float(overextension),
            hurst=float(hurst),
            signal_allowed=True,
            volatility_state=volatility_state
        )

    def get_late_trend_protection(self, health: RegimeHealth) -> bool:
        """
        Returns True if fresh entries should be blocked due to trend maturity/exhaustion.
        """
        if health.exhaustion_score > 0.8: return True
        if health.overextension > 3.0: return True
        if health.health_score < 0.3: return True
        if health.regime_type in [RegimeType.TREND_EXHAUSTION, RegimeType.PANIC_VOLATILITY]: return True
        return False
