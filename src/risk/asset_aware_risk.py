import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any

from src.data.contracts import TradeCandidate, Zone
from src.core.math_engine.finance_models import KellyCriterion

# We will assume a minimal AssetClass / StrategyFamily spec mapping if not using the full one
class CrashProtectionModule:
    """
    Defensive layer to block trading during regime shifts or toxic volatility.
    Supports dynamic scaling and cooldown periods.
    """
    def __init__(self, vol_spike_threshold: float = 2.5, cooldown_minutes: int = 60):
        self.vol_spike_threshold = vol_spike_threshold
        self.cooldown_minutes = cooldown_minutes
        self.rolling_vol: Dict[str, List[float]] = {}
        self.cooldowns: Dict[str, datetime] = {}
        
    def get_scaling_factor(self, symbol: str, current_vol: float) -> float:
        if symbol not in self.rolling_vol or not self.rolling_vol[symbol]:
            return 1.0
        
        avg_vol = np.mean(self.rolling_vol[symbol])
        vol_ratio = current_vol / (avg_vol + 1e-9)
        
        if vol_ratio > self.vol_spike_threshold: return 0.0 # Hard block
        if vol_ratio > 1.5: return 0.5 # De-risk
        return 1.0

    def should_block(self, symbol: str, current_vol: float, now: datetime = None) -> Dict[str, Any]:
        if now and symbol in self.cooldowns:
            if now < self.cooldowns[symbol]:
                return {"block": True, "reason": "COOLDOWN_ACTIVE"}
        
        if symbol not in self.rolling_vol:
            self.rolling_vol[symbol] = []
        
        self.rolling_vol[symbol].append(current_vol)
        if len(self.rolling_vol[symbol]) > 20: 
            self.rolling_vol[symbol].pop(0)
        
        avg_vol = np.mean(self.rolling_vol[symbol]) if self.rolling_vol[symbol] else current_vol
        vol_ratio = current_vol / (avg_vol + 1e-9)
        
        if vol_ratio > self.vol_spike_threshold:
            if now: self.cooldowns[symbol] = now + timedelta(minutes=self.cooldown_minutes)
            return {"block": True, "reason": "VOLATILITY_SPIKE", "ratio": vol_ratio}
                
        return {"block": False}

class MultiAssetRiskEngine:
    """
    Asset-class-aware, crash-resistant logic.
    Incorporates SMC-specific risk rules and Scenario-based exposure limits.
    """
    def __init__(self):
        # Tracking concurrent trades and exposure
        self.active_trades: List[TradeCandidate] = []
        
        # Phase 7 Limits
        self.limit_per_scenario = {
            "liquidity_sweep_reversal": {"max_concurrent": 3, "max_exposure": 0.30},
            "range_mean_reversion": {"max_concurrent": 2, "max_exposure": 0.20},
            "default": {"max_concurrent": 5, "max_exposure": 0.50}
        }
        
    def validate_trade(self, 
                       candidate: TradeCandidate,
                       zone: Optional[Zone],
                       fib_zone: int,
                       session_type: int,
                       allow_overnight: bool,
                       equity: float,
                       meta_prob: float) -> Tuple[bool, str]:
                       
        # 1. SMC-Specific Risk Rules
        if zone:
            if zone.touch_count >= 3:
                return False, "ZONE_EXHAUSTED"
            if zone.freshness < 0.35:
                return False, "ZONE_TOO_WEAK"
                
        # fib_zone: 1 = Premium, -1 = Discount, 0 = Eq
        if candidate.side == 1 and fib_zone == 1:
            return False, "LONG_IN_PREMIUM"
        if candidate.side == -1 and fib_zone == -1:
            return False, "SHORT_IN_DISCOUNT"
            
        # session_type: 4 = Close
        if session_type == 4 and not allow_overnight:
            return False, "OVERNIGHT_FORBIDDEN"
            
        # 2. Per-Scenario Limits
        scenario = candidate.scenario_type
        limits = self.limit_per_scenario.get(scenario, self.limit_per_scenario["default"])
        
        concurrent_same_scenario = sum(1 for t in self.active_trades if t.scenario_type == scenario)
        if concurrent_same_scenario >= limits["max_concurrent"]:
            return False, f"SCENARIO_CONCURRENCY_LIMIT_REACHED"
            
        # Check equity exposure for this scenario
        # In this simplistic backtest context, we assume Kelly sizing determines exposure.
        # We'll just enforce the max concurrent for now, full exposure calc would need live margin.
        
        return True, "SUCCESS"

    def get_position_sizing(self, meta_prob: float, rr_target: float, equity: float) -> float:
        """
        Phase 7 Kelly Sizing: Replace fixed 1% risk with Kelly fraction.
        """
        # Full Kelly is aggressive, we usually use Half-Kelly or Quarter-Kelly.
        kelly_f = KellyCriterion.calculate_fraction(meta_prob, rr_target)
        
        # Apply a max cap to prevent catastrophic ruin, e.g., max 5% risk per trade
        safe_f = min(kelly_f * 0.5, 0.05) 
        
        # Ensure we don't return negative or zero if the edge is invalid
        if safe_f <= 0:
            return 0.0
            
        return safe_f
