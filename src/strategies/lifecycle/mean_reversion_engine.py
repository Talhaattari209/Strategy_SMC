from typing import List, Dict, Any, Optional
from src.strategies.base import BaseLifecycleStrategy
from src.data.contracts import Candle, SMCContext, RegimeHealth, StrategyPhase, StrategyFamily, RegimeType
from src.features.technical_engine import TechnicalFeatureEngine

class MeanReversionLifecycleEngine(BaseLifecycleStrategy):
    """
    Implements full lifecycle logic for Mean Reversion strategies.
    Covers: stretched away from mean, partial/full mean reversion.
    """
    
    def __init__(self):
        super().__init__("MeanReversionLifecycle", StrategyFamily.MEAN_REVERSION)
        self.direction = 0
        
    def detect_setup(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if len(candles) < 20: return False
        
        # Valid regimes for MR
        if regime.regime_type not in [RegimeType.RANGE_BALANCED, RegimeType.TREND_EXHAUSTION]:
            return False
            
        # Required conditions from rules
        if regime.hurst >= 0.45:
            return False
            
        if smc_context.liquidity_state != "swept":
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        zscore = features["zscore"][-1]
        
        if zscore > 2.0:
            self.direction = -1
            self.current_phase = StrategyPhase.SETUP_DETECTED
            return True
        elif zscore < -2.0:
            self.direction = 1
            self.current_phase = StrategyPhase.SETUP_DETECTED
            return True
            
        return False
        
    def confirm_entry(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if self.current_phase != StrategyPhase.SETUP_DETECTED:
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # Acceleration reversal (delta divergence simplified here as candle rejection)
        if self.direction == 1 and features["lower_wick_pct"][-1] > 0.4:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
        elif self.direction == -1 and features["upper_wick_pct"][-1] > 0.4:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
            
        return False
        
    def manage_position(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Optional[Dict[str, Any]]:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last_close = candles[-1].close
        updates = {}
        
        # Trail stop to entry if we moved halfway to target (bb_mid)
        target = features["bb_mid"][-1]
        if self.direction == 1 and last_close > (position.entry_price + target) / 2:
            if position.stop_loss < position.entry_price:
                updates["stop_loss"] = position.entry_price
        elif self.direction == -1 and last_close < (position.entry_price + target) / 2:
            if position.stop_loss > position.entry_price:
                updates["stop_loss"] = position.entry_price
                
        if updates:
            self.current_phase = StrategyPhase.TRAILING
            return updates
        return None
        
    def detect_exhaustion(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last_close = candles[-1].close
        target = features["bb_mid"][-1]
        
        # Full mean reversion (hit target)
        if (self.direction == 1 and last_close >= target) or (self.direction == -1 and last_close <= target):
            self.current_phase = StrategyPhase.EXHAUSTION
            return True
        return False
        
    def detect_failure(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        # Failure: Trend takes over
        features = TechnicalFeatureEngine.get_candle_features(candles)
        if features["adx"][-1] > 35 and features["adx"][-1] > features["adx"][-2] + 1.0:
            self.current_phase = StrategyPhase.FAILURE
            return True
        return False
        
    def exit_logic(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Dict[str, Any]:
        reason = "unknown"
        if self.current_phase == StrategyPhase.EXHAUSTION:
            reason = "full_mean_reversion_target_hit"
        elif self.current_phase == StrategyPhase.FAILURE:
            reason = "trend_takeover"
        self.current_phase = StrategyPhase.CLOSED
        return {"action": "close", "reason": reason}
