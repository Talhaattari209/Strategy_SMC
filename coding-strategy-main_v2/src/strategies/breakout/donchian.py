from typing import List, Optional, Dict
from src.strategies.breakout.engine import BreakoutLifecycleEngine
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.features.technical_engine import TechnicalFeatureEngine
from src.core.contracts.spec import InstrumentSpec
import numpy as np

class DonchianBreakout(BreakoutLifecycleEngine):
    """
    Classic price breakout using Donchian Channels with volume and momentum validation.
    """
    def __init__(self, spec: InstrumentSpec, window: int = 20):
        super().__init__("DonchianBreakout", spec, "donchian")
        self.window = window

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if len(candles) < self.window + 1: return False
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # 1. Nearby check (Price near the upper or lower channel)
        dist_up = abs(features["breakout_dist_upper"][-1])
        dist_low = abs(features["breakout_dist_lower"][-1])
        
        setup_valid = dist_up < 0.3 or dist_low < 0.3
        
        if setup_valid:
            self.current_phase = StrategyPhase.SETUP_DETECTED
            
        return setup_valid

    def confirm_entry(self, candles: List[Candle]) -> bool:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last = candles[-1]
        
        # Cross above/below previous interval extreme
        broken_upper = last.close > features["donchian_upper"][-2]
        broken_lower = last.close < features["donchian_lower"][-2]
        
        # Confirmation filters
        vol_expansion = features["rel_vol"][-1] > 1.2
        strong_body = features["body_pct"][-1] > 0.5
        
        if (broken_upper or broken_lower) and vol_expansion and strong_body:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            self.ignition_candle = last
            return True
            
        return False
