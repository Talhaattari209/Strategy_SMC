from typing import List, Optional, Dict
from src.strategies.mean_reversion.engine import MeanReversionLifecycleEngine
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.features.technical_engine import TechnicalFeatureEngine
from src.core.contracts.spec import InstrumentSpec
import numpy as np

class VWAPReversion(MeanReversionLifecycleEngine):
    """
    Mean reversion strategy targeting VWAP when price is overextended.
    """
    def __init__(self, spec: InstrumentSpec, dev_threshold: float = 2.5):
        super().__init__("VWAPReversion", spec)
        self.dev_threshold = dev_threshold

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if not super().detect_setup(candles, regime_state, mtf_state):
             return False
             
        features = TechnicalFeatureEngine.get_candle_features(candles)
        curr_price = candles[-1].close
        curr_vwap = features["vwap"][-1]
        
        # Calculate distance in ATR units
        atr = features["atr"][-1]
        dist_vwap = (curr_price - curr_vwap) / (atr + 1e-9)
        
        setup_valid = abs(dist_vwap) > self.dev_threshold
        if setup_valid:
            self.current_phase = StrategyPhase.SETUP_DETECTED
            
        return setup_valid

    def define_target(self, candles: List[Candle]) -> float:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        return features["vwap"][-1]

