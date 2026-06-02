from abc import ABC, abstractmethod
from typing import List, Optional, Dict
from src.core.types.trading import Candle, Tick, RegimeState, MTFRegimeState
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily
from src.core.contracts.instrument_spec import InstrumentSpec
from src.core.contracts.parameter_registry import ParameterRegistry
from src.core.contracts.strategy_params import StrategyParameters

class BaseStrategy(ABC):
    def __init__(self, name: str, family: StrategyFamily, spec: InstrumentSpec):
        self.name = name
        self.family = family
        self.spec = spec
        self._ltf_cache = {}
        self._ltf_timestamps = {}

    def get_params(self, symbol: Optional[str] = None) -> StrategyParameters:
        """Retrieves instrument-specific parameters for this strategy family"""
        from src.core.contracts.instrument_registry import InstrumentRegistry
        sym = symbol or self.spec.symbol
        spec = InstrumentRegistry.get_spec(sym)
        return ParameterRegistry.get_params(spec.behavior.archetype, self.family)

    @abstractmethod
    def is_valid_regime(self, regime: RegimeType) -> bool:
        """Determines if the strategy should even look for setups in this regime."""
        pass

    @abstractmethod
    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """Initial signal scan for a potential setup."""
        pass

    @abstractmethod
    def confirm_entry(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """Secondary confirmation (e.g. candle close, retest, momentum)."""
        pass

    @abstractmethod
    def define_stop(self, candles: List[Candle]) -> float:
        """Calculates the stop loss price."""
        pass

    @abstractmethod
    def define_target(self, candles: List[Candle]) -> float:
        """Calculates the take profit price."""
        pass

    @abstractmethod
    def score_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> float:
        """Scores the quality of the setup (0.0 to 1.0)."""
        pass

    def invalidate_setup(self, candles: List[Candle], regime_state: RegimeState) -> bool:
        """Returns True if the setup is no longer valid before entry."""
        return False

    def check_ltf_lingering(self, symbol: str, level: float, start_time: datetime, end_time: datetime, ltf: str, direction: int, max_duration_mins: float) -> bool:
        """
        In-memory cached checker that returns True if price 'lingered' 
        beyond the level (violating the immediate reclaim condition of a sweep).
        Extremely fast: executes only one DB query per timeframe at the start of backtesting.
        """
        from src.infra.database.repositories.market_data_repo import MarketDataRepository
        
        import bisect
        cache_key = f"{symbol}_{ltf}"
        if cache_key not in self._ltf_cache:
            # Query ALL candles for this lower timeframe once and cache them
            # limit 100000 to cover full 2-year backtest
            print(f"[Core Cache] Initializing in-memory cache for {ltf} {symbol} candles...")
            candles_list = MarketDataRepository.get_candles(symbol, ltf, limit=100000)
            self._ltf_cache[cache_key] = candles_list
            self._ltf_timestamps[cache_key] = [c["timestamp"] for c in candles_list]
            print(f"[Core Cache] Successfully cached {len(candles_list)} candles for {ltf}.")
            
        ltf_candles = self._ltf_cache[cache_key]
        ltf_ts = self._ltf_timestamps[cache_key]
        
        # Convert start/end datetimes to ISO strings for fast string comparison
        start_iso = start_time.isoformat()
        end_iso = end_time.isoformat()
        
        # Binary search range for overlapping candles (blazing fast O(log N)!)
        start_idx = bisect.bisect_left(ltf_ts, start_iso)
        end_idx = bisect.bisect_right(ltf_ts, end_iso)
        overlapping = ltf_candles[start_idx:end_idx]
        
        if not overlapping:
            return False
            
        # Determine timeframe candle duration in minutes
        tf_mins = 5
        if ltf == "M15":
            tf_mins = 15
        elif ltf == "M1":
            tf_mins = 1
        elif ltf == "H1":
            tf_mins = 60
            
        # Count candles closed beyond the sweep level
        beyond_count = 0
        for c in overlapping:
            if direction == 1:  # LONG setup: swept low, we check if price closed BELOW the level
                if c["close"] < level:
                    beyond_count += 1
            else:  # SHORT setup: swept high, we check if price closed ABOVE the level
                if c["close"] > level:
                    beyond_count += 1
                    
        total_lingering_mins = beyond_count * tf_mins
        return total_lingering_mins > max_duration_mins


    def manage_trade(self, candles: List[Candle], idea: TradeIdea, regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[Dict]:
        """Alias for on_trade_update to match specified interface."""
        return self.on_trade_update(candles, idea, regime_state, mtf_state)

    def on_trade_update(self, candles: List[Candle], idea: TradeIdea, regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[Dict]:
        """
        Optional hook to monitor active trades.
        Can suggest stop adjustments or early exits.
        Returns a dict of updates (e.g. {'stop_loss': 123.4, 'exit': True})
        """
        return None

    @abstractmethod
    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        """Assembles the final TradeIdea object."""
        pass
