from typing import List, Optional, Dict
from src.strategies.mean_reversion.engine import MeanReversionLifecycleEngine
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.features.technical_engine import TechnicalFeatureEngine
from src.core.contracts.spec import InstrumentSpec

class BollingerMeanReversion(MeanReversionLifecycleEngine):
    """
    Fades Bollinger Band extremes when RSI is overextended and volatility is stable.
    Targets the mean (SMA 20).
    """
    def __init__(self, spec: InstrumentSpec):
        super().__init__("BollingerMeanReversion", spec)

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if not super().detect_setup(candles, regime_state, mtf_state):
             return False
             
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last = candles[-1]
        bb_upper = features["bb_upper"][-1]
        bb_lower = features["bb_lower"][-1]
        rsi = features["rsi"][-1]
        
        # Overbought and touching upper band or Oversold and touching lower band
        setup_valid = (rsi > 70 and last.high >= bb_upper) or (rsi < 30 and last.low <= bb_lower)
        
        if setup_valid:
            self.current_phase = StrategyPhase.SETUP_DETECTED
            
        return setup_valid

