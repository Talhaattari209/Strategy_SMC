from typing import List, Dict, Any, Optional
from src.strategies.base import BaseLifecycleStrategy
from src.data.contracts import Candle, SMCContext, RegimeHealth, StrategyPhase, StrategyFamily, RegimeType
from src.features.technical_engine import TechnicalFeatureEngine

class TrendLifecycleEngine(BaseLifecycleStrategy):
    """
    Implements full lifecycle logic for Trend strategies.
    Covers: start, middle (pullback continuation), and late trend phases.
    """
    
    def __init__(self):
        super().__init__("TrendLifecycle", StrategyFamily.TREND)
        self.direction = 0 # 1 long, -1 short
        
    def detect_setup(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if len(candles) < 20: return False
        
        # Valid regimes for trend setups
        valid_regimes = [RegimeType.TREND_HEALTHY, RegimeType.BREAKOUT_EXPANSION]
        if regime.regime_type not in [rt.value for rt in valid_regimes] and regime.regime_type not in valid_regimes:
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # Determine intended direction from SMC context or MAs
        if smc_context.structure_bias != 0:
            self.direction = smc_context.structure_bias
        else:
            self.direction = 1 if features["sma_20_slope"][-1] > 0 else -1
            
        # Ensure HTF alignment
        if not self.check_htf_alignment(smc_context, self.direction):
            return False
            
        # Mid-trend Pullback continuation logic
        if regime.lifecycle_stage in [3, 4]:
            # Look for pullback to value (EMA20)
            dist_to_ema = features["dist_ema20"][-1]
            if self.direction == 1 and -1.5 < dist_to_ema < 0:
                self.current_phase = StrategyPhase.SETUP_DETECTED
                return True
            elif self.direction == -1 and 0 < dist_to_ema < 1.5:
                self.current_phase = StrategyPhase.SETUP_DETECTED
                return True
                
        # Early trend / Breakout expansion logic
        if regime.lifecycle_stage == 3:
            if smc_context.bos_strength > 0.6:
                self.current_phase = StrategyPhase.SETUP_DETECTED
                return True
                
        return False
        
    def confirm_entry(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if self.current_phase != StrategyPhase.SETUP_DETECTED:
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # Confirm momentum is resuming in trend direction
        acceleration = regime.acceleration
        if self.direction == 1 and acceleration > 0 and features["rsi"][-1] > 50:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
        elif self.direction == -1 and acceleration < 0 and features["rsi"][-1] < 50:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
            
        return False
        
    def manage_position(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Optional[Dict[str, Any]]:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        updates = {}
        
        # Trail stop logic using SMC active zones or EMA20
        # If SMC has a fresh OB, use it, else use EMA
        if self.direction == 1:
            new_sl = max(position.stop_loss, features["ema_20"][-1] - features["atr"][-1])
            if new_sl > position.stop_loss:
                updates["stop_loss"] = new_sl
        else:
            new_sl = min(position.stop_loss, features["ema_20"][-1] + features["atr"][-1])
            if new_sl < position.stop_loss:
                updates["stop_loss"] = new_sl
                
        if updates:
            self.current_phase = StrategyPhase.TRAILING
            return updates
        return None
        
    def detect_exhaustion(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if regime.exhaustion_score > 0.8 or regime.regime_type == RegimeType.TREND_EXHAUSTION:
            self.current_phase = StrategyPhase.EXHAUSTION
            return True
        return False
        
    def detect_failure(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        # Trend failure: structure breaks against us
        if self.direction == 1 and smc_context.structure_bias == -1:
            self.current_phase = StrategyPhase.FAILURE
            return True
        if self.direction == -1 and smc_context.structure_bias == 1:
            self.current_phase = StrategyPhase.FAILURE
            return True
        return False
        
    def exit_logic(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Dict[str, Any]:
        reason = "unknown"
        if self.current_phase == StrategyPhase.EXHAUSTION:
            reason = "trend_exhaustion"
        elif self.current_phase == StrategyPhase.FAILURE:
            reason = "structure_failure"
        self.current_phase = StrategyPhase.CLOSED
        return {"action": "close", "reason": reason}
