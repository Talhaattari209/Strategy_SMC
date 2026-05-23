from typing import List, Dict, Any, Optional
from src.strategies.base import BaseLifecycleStrategy
from src.data.contracts import Candle, SMCContext, RegimeHealth, StrategyPhase, StrategyFamily, RegimeType
from src.features.technical_engine import TechnicalFeatureEngine

class BreakoutLifecycleEngine(BaseLifecycleStrategy):
    """
    Implements full lifecycle logic for Breakout strategies.
    Covers: compression breakout, false breakout detection.
    """
    
    def __init__(self):
        super().__init__("BreakoutLifecycle", StrategyFamily.BREAKOUT)
        self.direction = 0
        
    def detect_setup(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if len(candles) < 20: return False
        
        # Valid regimes for breakout prep
        if regime.regime_type not in [RegimeType.VOLATILITY_COMPRESSION, RegimeType.RANGE_BALANCED]:
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # Volatility Compression
        is_squeezed = features["bb_squeeze"][-1] > 0.5
        
        # SMC bias or neutral
        self.direction = smc_context.structure_bias if smc_context.structure_bias != 0 else 1 # Default check
        
        if is_squeezed:
            self.current_phase = StrategyPhase.SETUP_DETECTED
            return True
            
        return False
        
    def confirm_entry(self, candles: List[Candle], smc_context: SMCContext, regime: RegimeHealth) -> bool:
        if self.current_phase != StrategyPhase.SETUP_DETECTED:
            return False
            
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last_close = candles[-1].close
        
        # Breakout validation rules
        displacement = features["body_pct"][-1] > 0.6
        vol_expansion = features["rel_vol"][-1] > 1.5
        
        broken_upper = last_close > features["bb_upper"][-1]
        broken_lower = last_close < features["bb_lower"][-1]
        
        if broken_upper and displacement and vol_expansion:
            self.direction = 1
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
        elif broken_lower and displacement and vol_expansion:
            self.direction = -1
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            return True
            
        return False
        
    def manage_position(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Optional[Dict[str, Any]]:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        updates = {}
        
        if self.direction == 1:
            new_sl = max(position.stop_loss, features["bb_mid"][-1])
            if new_sl > position.stop_loss:
                updates["stop_loss"] = new_sl
        else:
            new_sl = min(position.stop_loss, features["bb_mid"][-1])
            if new_sl < position.stop_loss:
                updates["stop_loss"] = new_sl
                
        if updates:
            self.current_phase = StrategyPhase.TRAILING
            return updates
        return None
        
    def detect_exhaustion(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        if features["exhaustion_score"][-1] > 0.8:
            self.current_phase = StrategyPhase.EXHAUSTION
            return True
        return False
        
    def detect_failure(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> bool:
        # Fake Breakout Detection
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last_close = candles[-1].close
        mid = features["bb_mid"][-1]
        
        is_fake = (self.direction == 1 and last_close < mid) or (self.direction == -1 and last_close > mid)
        if is_fake or regime.acceleration < 0 or regime.hurst < 0.5:
            self.current_phase = StrategyPhase.FAILURE
            return True
            
        # Breakout into HTF liquidity without sweep
        if smc_context.liquidity_state != "swept" and smc_context.active_zones:
            # Simplified check
            self.current_phase = StrategyPhase.FAILURE
            return True
            
        return False
        
    def exit_logic(self, candles: List[Candle], position: Any, smc_context: SMCContext, regime: RegimeHealth) -> Dict[str, Any]:
        reason = "unknown"
        if self.current_phase == StrategyPhase.EXHAUSTION:
            reason = "breakout_exhaustion"
        elif self.current_phase == StrategyPhase.FAILURE:
            reason = "false_breakout"
        self.current_phase = StrategyPhase.CLOSED
        return {"action": "close", "reason": reason}
