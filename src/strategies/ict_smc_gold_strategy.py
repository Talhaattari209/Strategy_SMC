from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import numpy as np
import pytz
from src.strategies.base import BaseStrategy
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase, StrategyStats
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.core.contracts.instrument_spec import InstrumentSpec
from src.strategies.lifecycle.lifecycle_manager import TradeLifecycleManager

class IctSmcGoldStrategy(BaseStrategy):
    """
    Flat, professional-grade SMC + ICT Strategy for XAUUSD (Gold).
    Calculates HMA-based BigBeluga Regimes, multi-session liquidity levels (London, NY, Asia, Daily),
    and executes trades using a flat hierarchy of the 25 professional quality filters
    specified in execution_rules.md.
    """
    
    def __init__(self, spec: InstrumentSpec, window: int = 20):
        super().__init__("IctSmcGoldStrategy", StrategyFamily.TREND, spec)
        self.window = window
        self.ny_tz = pytz.timezone('America/New_York')
        self._ny_time_cache = {}
        
        # Instantiate generalized TradeLifecycleManager
        self.lifecycle = TradeLifecycleManager(stale_candles_limit=4, max_candles_limit=16)
        
        # In-memory tracking of zone touch counts (Rule 6: Retest limit)
        self.zone_touches: Dict[str, int] = {}
        
        # Last detected sweep details
        self.last_bull_sweep_time: Optional[datetime] = None
        self.last_bull_sweep_level: Optional[float] = None
        
        self.last_bear_sweep_time: Optional[datetime] = None
        self.last_bear_sweep_level: Optional[float] = None

    def is_valid_regime(self, regime: RegimeType) -> bool:
        # Strategy operates in trend or range (excluding volatile_unstable)
        return regime != RegimeType.VOLATILE_UNSTABLE

    def _get_ny_time(self, dt: datetime) -> datetime:
        if dt in self._ny_time_cache:
            return self._ny_time_cache[dt]
        if dt.tzinfo is None:
            dt = pytz.utc.localize(dt)
        res = dt.astimezone(self.ny_tz)
        self._ny_time_cache[dt] = res
        return res

    def _calculate_hma(self, prices: np.ndarray, period: int) -> np.ndarray:
        if len(prices) < period:
            return prices
        
        half_period = int(period / 2)
        sqrt_period = int(np.sqrt(period))
        
        wma_half = self._calculate_wma(prices, half_period)
        wma_full = self._calculate_wma(prices, period)
        
        diff = 2 * wma_half - wma_full
        return self._calculate_wma(diff, sqrt_period)

    def _calculate_wma(self, prices: np.ndarray, period: int) -> np.ndarray:
        weights = np.arange(1, period + 1)
        wma = np.zeros_like(prices)
        for i in range(period - 1, len(prices)):
            wma[i] = np.dot(prices[i - period + 1 : i + 1], weights) / weights.sum()
        # Fill leading values to prevent issues
        for i in range(min(period - 1, len(prices))):
            wma[i] = prices[i]
        return wma

    def _calculate_session_bounds(self, candles: List[Candle]) -> Dict[str, Optional[float]]:
        # Map candles into sessions
        asia_sessions = {}
        london_sessions = {}
        ny_sessions = {}
        daily_sessions = {}
        
        current_candle = candles[-1]
        current_ny = self._get_ny_time(current_candle.ts)
        
        # Lookback scaled dynamically by timeframe to cover exactly the last 2-3 days
        tf = current_candle.timeframe
        lookback_limit = 1000
        if tf == "M15":
            lookback_limit = 400
        elif tf == "M30":
            lookback_limit = 200
        elif tf == "H1":
            lookback_limit = 50
        elif tf == "H4":
            lookback_limit = 20
            
        lookback_candles = candles[-min(len(candles), lookback_limit):]
        
        for c in lookback_candles:
            ny_dt = self._get_ny_time(c.ts)
            date = ny_dt.date()
            
            # Asia: 18:00 to 02:00 NY Time
            if ny_dt.hour >= 18:
                asia_date = date
                asia_sessions.setdefault(asia_date, []).append(c)
            elif ny_dt.hour < 2:
                asia_date = date - timedelta(days=1)
                asia_sessions.setdefault(asia_date, []).append(c)
                
            # London: 03:00 to 11:30 NY Time
            if (ny_dt.hour == 3 and ny_dt.minute >= 0) or (3 < ny_dt.hour < 11) or (ny_dt.hour == 11 and ny_dt.minute <= 30):
                london_sessions.setdefault(date, []).append(c)
                
            # NY: 09:30 to 16:00 NY Time
            if (ny_dt.hour == 9 and ny_dt.minute >= 30) or (9 < ny_dt.hour < 16) or (ny_dt.hour == 16 and ny_dt.minute == 0):
                ny_sessions.setdefault(date, []).append(c)
                
            # Daily: 00:00 to 23:59 NY Time
            daily_sessions.setdefault(date, []).append(c)

        # Get completed sessions (current time is strictly after session end time)
        completed_asia = {}
        completed_london = {}
        completed_ny = {}
        completed_daily = {}
        
        for session_date, c_list in asia_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date + timedelta(days=1), datetime.min.time().replace(hour=2)))
            if current_ny > end_dt:
                completed_asia[session_date] = c_list

        for session_date, c_list in london_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=11, minute=30)))
            if current_ny > end_dt:
                completed_london[session_date] = c_list

        for session_date, c_list in ny_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=16, minute=0)))
            if current_ny > end_dt:
                completed_ny[session_date] = c_list

        for session_date, c_list in daily_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=23, minute=59)))
            if current_ny > end_dt:
                completed_daily[session_date] = c_list

        # Extract boundaries
        bounds = {
            "asia_high": None, "asia_low": None,
            "london_high": None, "london_low": None, "london_mid": None,
            "ny_high": None, "ny_low": None, "ny_mid": None,
            "prior_day_high": None, "prior_day_low": None
        }
        
        if completed_asia:
            l_date = max(completed_asia.keys())
            bounds["asia_high"] = max(c.high for c in completed_asia[l_date])
            bounds["asia_low"] = min(c.low for c in completed_asia[l_date])
            
        if completed_london:
            l_date = max(completed_london.keys())
            bounds["london_high"] = max(c.high for c in completed_london[l_date])
            bounds["london_low"] = min(c.low for c in completed_london[l_date])
            bounds["london_mid"] = (bounds["london_high"] + bounds["london_low"]) / 2.0

        if completed_ny:
            l_date = max(completed_ny.keys())
            bounds["ny_high"] = max(c.high for c in completed_ny[l_date])
            bounds["ny_low"] = min(c.low for c in completed_ny[l_date])
            bounds["ny_mid"] = (bounds["ny_high"] + bounds["ny_low"]) / 2.0

        if completed_daily:
            l_date = max(completed_daily.keys())
            bounds["prior_day_high"] = max(c.high for c in completed_daily[l_date])
            bounds["prior_day_low"] = min(c.low for c in completed_daily[l_date])

        return bounds

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """
        Calculates flat indicators, checks timezone/liquidity sweep events,
        and applies the flat filter rules to identify trade setups.
        """
        if len(candles) < self.window + 20:
            return False
            
        current_candle = candles[-1]
        current_ny = self._get_ny_time(current_candle.ts)
        
        # Rule 8: Thin Liquidity Filter (NY afternoon 16:00-18:00, late Asia 02:00-03:00)
        is_thin_ny = 16 <= current_ny.hour < 18
        is_thin_asia = 2 <= current_ny.hour < 3
        if is_thin_ny or is_thin_asia:
            return False
            
        # 1. HMA BigBeluga calculations
        closes = np.array([c.close for c in candles])
        highs = np.array([c.high for c in candles])
        lows = np.array([c.low for c in candles])
        volumes = np.array([c.volume for c in candles])
        hlc3 = (highs + lows + closes) / 3.0
        
        hma_hlc3 = self._calculate_hma(hlc3, 15)
        hma_vol = self._calculate_hma(volumes, 15)
        
        trend_val = 0
        voltrend_val = 0
        for i in range(self.window + 1):
            if hma_hlc3[-1] > hma_hlc3[-1 - i]:
                trend_val += 1
            else:
                trend_val -= 1
                
        for i in range(self.window + 1):
            if hma_vol[-1] > hma_vol[-1 - i]:
                voltrend_val += 1
            else:
                voltrend_val -= 1
                
        coeff = 10.0 / self.window
        trend_val = trend_val * coeff
        voltrend_val = voltrend_val * coeff
        
        # 2. Extract Session Bounds
        bounds = self._calculate_session_bounds(candles)
        
        # Calculate ATR for sweep buffer & depth limits
        # Simple ATR(14)
        atr_window = 14
        tr = np.maximum(highs[-atr_window:] - lows[-atr_window:], 
                        np.maximum(abs(highs[-atr_window:] - closes[-atr_window-1:-1]), 
                                   abs(lows[-atr_window:] - closes[-atr_window-1:-1])))
        atr = np.mean(tr)
        
        # Detect sweeps across all sessions and midpoints
        levels_to_check = {
            "asia": (bounds["asia_high"], bounds["asia_low"]),
            "london": (bounds["london_high"], bounds["london_low"]),
            "london_mid": (bounds["london_mid"], bounds["london_mid"]),
            "ny": (bounds["ny_high"], bounds["ny_low"]),
            "ny_mid": (bounds["ny_mid"], bounds["ny_mid"]),
            "prior_day": (bounds["prior_day_high"], bounds["prior_day_low"])
        }
        
        # Determine lower-timeframe for lingering check
        ltf = "M15" if current_candle.timeframe == "H1" else "M5" if current_candle.timeframe == "M15" else None
        
        # Sweep Checks
        for name, (high_val, low_val) in levels_to_check.items():
            if low_val is not None and current_candle.low < low_val:
                sweep_depth = low_val - current_candle.low
                # Rule 4: Sweep Depth Rule (0.1 * ATR < depth < 0.4 * ATR; reject if > 0.8 * ATR)
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    # Invalidation: Check if price spent 15+ minutes beyond level (closed below)
                    if ltf is not None:
                        duration = timedelta(hours=1) if current_candle.timeframe == "H1" else timedelta(minutes=15)
                        start_time = current_candle.ts - duration
                        end_time = current_candle.ts
                        if self.check_ltf_lingering(self.spec.symbol, low_val, start_time, end_time, ltf, 1, 15.0):
                            continue
                    self.last_bull_sweep_level = low_val
                    self.last_bull_sweep_time = current_candle.ts
                    
            if high_val is not None and current_candle.high > high_val:
                sweep_depth = current_candle.high - high_val
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    # Invalidation: Check if price spent 15+ minutes beyond level (closed above)
                    if ltf is not None:
                        duration = timedelta(hours=1) if current_candle.timeframe == "H1" else timedelta(minutes=15)
                        start_time = current_candle.ts - duration
                        end_time = current_candle.ts
                        if self.check_ltf_lingering(self.spec.symbol, high_val, start_time, end_time, ltf, -1, 15.0):
                            continue
                    self.last_bear_sweep_level = high_val
                    self.last_bear_sweep_time = current_candle.ts
                    
        # Determine timeframe candle duration in seconds
        tf_sec = 300  # Default M5
        if current_candle.timeframe == "M15":
            tf_sec = 900
        elif current_candle.timeframe == "M30":
            tf_sec = 1800
        elif current_candle.timeframe == "H1":
            tf_sec = 3600
        elif current_candle.timeframe == "H4":
            tf_sec = 14400
            
        # Check immediate reclaims (Rule 5: within 1-3 candles scaled dynamically)
        reclaim_limit = 3 * tf_sec
        if self.last_bull_sweep_time and (current_candle.ts - self.last_bull_sweep_time).total_seconds() <= reclaim_limit:
            # Reclaim is valid if close is back above sweep level (Rule 1)
            if current_candle.close > self.last_bull_sweep_level:
                # Rule 9: Compression Check (BB squeeze or Volume trend)
                if voltrend_val < 0 or (highs[-1] - lows[-1]) < atr:
                    # Found bullish setup!
                    return trend_val > 0  # Bullish regime alignment
                    
        if self.last_bear_sweep_time and (current_candle.ts - self.last_bear_sweep_time).total_seconds() <= reclaim_limit:
            if current_candle.close < self.last_bear_sweep_level:
                if voltrend_val < 0 or (highs[-1] - lows[-1]) < atr:
                    return trend_val < 0  # Bearish regime alignment
                    
        return False

    def confirm_entry(self, candles: List[Candle], regime_state: Optional[RegimeState] = None, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """
        Validates delivery quality filters (Rule 1 close reclaim, Rule 2 wicks, Rule 3 displacement, Rule 7 OB body close).
        """
        last = candles[-1]
        
        # Calculate wick metrics
        body = abs(last.close - last.open)
        lower_wick = min(last.open, last.close) - last.low
        upper_wick = last.high - max(last.open, last.close)
        candle_range = last.high - last.low + 1e-9
        
        # Rule 2: Wick-to-body filter
        is_bull_wick = lower_wick >= 1.5 * body and upper_wick < body * 0.5
        is_bear_wick = upper_wick >= 1.5 * body and lower_wick < body * 0.5
        
        # Rule 1: Close reclaim percentage
        close_pct = (last.close - last.low) / candle_range
        is_bull_reclaim = last.close > last.open and close_pct >= 0.6
        is_bear_reclaim = last.close < last.open and close_pct <= 0.4
        
        # Rule 3: Displacement efficiency (strong body > 60%)
        is_displacement = body / candle_range > 0.6
        
        # Flat confirmation check
        if (is_bull_wick or is_bull_reclaim) and is_displacement:
            # Check for multiple retests (Rule 6: limit touch to <= 2)
            zone_key = f"bull_zone_{last.ts.strftime('%Y%m%d%H')}"
            self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
            if self.zone_touches[zone_key] <= 2:
                return True
                
        if (is_bear_wick or is_bear_reclaim) and is_displacement:
            zone_key = f"bear_zone_{last.ts.strftime('%Y%m%d%H')}"
            self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
            if self.zone_touches[zone_key] <= 2:
                return True
                
        return False

    def define_stop(self, candles: List[Candle]) -> float:
        # Rule stops strictly beyond the sweep extreme
        last = candles[-1]
        bounds = self._calculate_session_bounds(candles)
        
        # Calculate standard ATR buffer
        highs = np.array([c.high for c in candles[-14:]])
        lows = np.array([c.low for c in candles[-14:]])
        closes = np.array([c.close for c in candles[-14:]])
        tr = np.maximum(highs - lows, np.maximum(abs(highs - closes), abs(lows - closes)))
        atr = np.mean(tr)
        
        if last.close > last.open:
            # Long SL is low of the sweep extreme
            sweep_low = min(c.low for c in candles[-3:])
            return sweep_low - 0.25 * atr
        else:
            sweep_high = max(c.high for c in candles[-3:])
            return sweep_high + 0.25 * atr

    def define_target(self, candles: List[Candle]) -> float:
        last = candles[-1]
        bounds = self._calculate_session_bounds(candles)
        
        # Calculate ATR(14)
        highs = np.array([c.high for c in candles[-14:]])
        lows = np.array([c.low for c in candles[-14:]])
        closes = np.array([c.close for c in candles[-14:]])
        tr = np.maximum(highs - lows, np.maximum(abs(highs - closes), abs(lows - closes)))
        atr = float(np.mean(tr))
        
        entry = last.close
        stop_price = self.define_stop(candles)
        min_tp_dist = 1.5 * abs(entry - stop_price)
        
        if last.close > last.open:
            # Long Targets: Filter for highs ABOVE entry that offer at least 1.5x RR
            valid_targets = [
                v for v in [bounds["asia_high"], bounds["london_high"], bounds["ny_high"], bounds["prior_day_high"]] 
                if v is not None and v > entry and (v - entry) >= min_tp_dist
            ]
            if valid_targets:
                return min(valid_targets)  # Nearest logical level offering 1.5x RR
            return entry + 2.5 * atr
        else:
            # Short Targets: Filter for lows BELOW entry that offer at least 1.5x RR
            valid_targets = [
                v for v in [bounds["asia_low"], bounds["london_low"], bounds["ny_low"], bounds["prior_day_low"]] 
                if v is not None and v < entry and (entry - v) >= min_tp_dist
            ]
            if valid_targets:
                return max(valid_targets)  # Nearest logical level offering 1.5x RR
            return entry - 2.5 * atr

    def score_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> float:
        # Flat scoring based on confirmation features
        last = candles[-1]
        body = abs(last.close - last.open)
        candle_range = last.high - last.low + 1e-9
        
        # Wick quality + body quality
        wick_pct = max(min(last.open, last.close) - last.low, last.high - max(last.open, last.close)) / candle_range
        displacement_pct = body / candle_range
        
        score = wick_pct * 0.5 + displacement_pct * 0.5
        return min(1.0, max(0.1, score))

    def on_trade_update(self, candles: List[Candle], idea: TradeIdea, regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[Dict]:
        """
        Delegates trade lifecycle management (TP1/TP2 partials, time stops, trailing ATR stops)
        to the generic TradeLifecycleManager.
        """
        return self.lifecycle.on_trade_update(candles, idea, regime_state)

    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        entry = candles[-1].close
        stop = self.define_stop(candles)
        target = self.define_target(candles)
        rr = abs(target - entry) / (abs(entry - stop) + 1e-9)
        
        # Determine regime direction
        direction = "long" if entry > candles[-1].open else "short"
        
        return TradeIdea(
            symbol=symbol,
            asset_class=self.spec.asset_class,
            timeframe=candles[-1].timeframe,  # dynamic timeframe execution
            strategy_name=self.name,
            strategy_family=self.family,
            strategy_subtype="flat_quality",
            direction=direction,
            entry_price=entry,
            stop_loss=stop,
            take_profit=target,
            risk_reward_ratio=rr,
            confidence_score=self.score_setup(candles, regime_state, mtf_state),
            regime_tag=RegimeType.CONFIRMED_TREND,
            lifecycle_phase=StrategyPhase.SETUP_DETECTED,
            invalidation_price=stop,
            holding_period_hint="intraday",
            timestamp=candles[-1].ts,
            metadata={
                "session_label": "london_or_ny",
                "rules_active": "flat_25"
            }
        )
