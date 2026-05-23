from typing import List, Optional, Dict
from src.strategies.base import BaseStrategy
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.features.technical_engine import TechnicalFeatureEngine
from src.core.contracts.spec import InstrumentSpec

class GapFill(BaseStrategy):
    """
    Fades gaps that show exhaustion, targeting the previous close.
    """
    def __init__(self, spec: InstrumentSpec, min_gap_pct: float = 0.003):
        super().__init__("GapFill", StrategyFamily.GAP, spec)
        self.min_gap_pct = min_gap_pct

    def is_valid_regime(self, regime: RegimeType) -> bool:
        return regime in [RegimeType.GAP_DRIVEN, RegimeType.MEAN_REVERTING, RegimeType.LATE_TREND]

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if len(candles) < 2: return False
        
        # HTF check: Better if HTF is not in a strong trend
        if mtf_state and mtf_state.confluence_score > 0.8:
             return False

        last = candles[-1]
        prev = candles[-2]
        
        gap = (last.open - prev.close) / (prev.close + 1e-9)
        self.gap_val = gap
        self.target_fill = prev.close
        
        # Detect gap and rejection of gap direction
        is_gap = abs(gap) >= self.min_gap_pct
        
        # We look for price moving BACK into the gap
        if gap > 0: # Gap Up
            self.is_short = last.close < last.open and last.close < last.high - (last.high - last.low) * 0.5
            self.is_long = False
        else: # Gap Down
            self.is_long = last.close > last.open and last.close > last.low + (last.high - last.low) * 0.5
            self.is_short = False
            
        return is_gap and (self.is_long or self.is_short)

    def confirm_entry(self, candles: List[Candle]) -> bool:
        # Cross back through the opening price
        last = candles[-1]
        if self.is_long:
            return last.close > last.open
        else:
            return last.close < last.open

    def define_stop(self, candles: List[Candle]) -> float:
        last = candles[-1]
        # Stop at the high/low of the day
        return last.high if self.is_short else last.low

    def define_target(self, candles: List[Candle]) -> float:
        return self.target_fill

    def score_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> float:
        score = 0.7
        if mtf_state and mtf_state.bias == "neutral":
            score = 0.85
        return score

    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        entry_price = candles[-1].close
        stop_loss = self.define_stop(candles)
        take_profit = self.define_target(candles)
        
        rr = abs(take_profit - entry_price) / (abs(entry_price - stop_loss) + 1e-9)
        if rr < 1.0: return None

        return TradeIdea(
            symbol=symbol,
            asset_class=self.spec.asset_class,
            strategy_name=self.name,
            strategy_family=self.family,
            direction="long" if self.is_long else "short",
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_reward_ratio=rr,
            confidence_score=self.score_setup(candles, regime_state, mtf_state),
            regime_tag=RegimeType(regime_state.regime_type),
            holding_period_hint="intraday",
            timestamp=candles[-1].ts
        )
