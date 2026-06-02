from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import pytz
from src.strategies.base import BaseStrategy
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.core.contracts.instrument_spec import InstrumentSpec
from src.strategies.lifecycle.lifecycle_manager import TradeLifecycleManager

class IctSmcUs30Strategy(BaseStrategy):
    """
    Institutional SMC + ICT Strategy specifically for Dow Jones (US30 / DJI).
    Implements:
    1. Multi-Session Model (America/New_York timezone).
    2. Initial Balance (IB) cash open ranges and sweeps.
    3. Composite Scoring Engine replacing binary filters.
    4. Integration with Macro Event Blackouts.
    """
    
    def __init__(self, spec: InstrumentSpec, window: int = 20, session_gating: bool = True):
        super().__init__("IctSmcUs30Strategy", StrategyFamily.TREND, spec)
        self.window = window
        self.session_gating = session_gating
        
        self.ny_tz = pytz.timezone('America/New_York')
        self._ny_time_cache = {}
        
        # Trade Lifecycle Manager
        self.lifecycle = TradeLifecycleManager(stale_candles_limit=4, max_candles_limit=16)
        
        # Initial Balance bounds tracked per day (America/New_York local date string -> {"high": float, "low": float})
        self.daily_ib: Dict[str, Dict[str, float]] = {}
        
        # Touch tracker for zone retests
        self.zone_touches: Dict[str, int] = {}
        
        # Setup sweeps memory
        self.last_bull_sweep_time: Optional[datetime] = None
        self.last_bear_sweep_time: Optional[datetime] = None
        self.last_bull_sweep_level: Optional[float] = None
        self.last_bear_sweep_level: Optional[float] = None
        
        # In-memory HMM regimes dictionary (timestamp string -> state name)
        self.hmm_regimes: Dict[str, str] = {}
        
        # Structural Regime Engine
        from src.regime.engine import RegimeEngine
        self.regime_engine = RegimeEngine()

    def set_hmm_regimes(self, hmm_regimes: Dict[str, str]):
        self.hmm_regimes = hmm_regimes

    def is_valid_regime(self, regime: RegimeType) -> bool:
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
        for i in range(min(period - 1, len(prices))):
            wma[i] = prices[i]
        return wma

    def _calculate_session_bounds(self, candles: List[Candle]) -> Dict[str, Optional[float]]:
        asia_sessions = {}
        london_sessions = {}
        ny_sessions = {}
        daily_sessions = {}
        
        current_candle = candles[-1]
        current_ny = self._get_ny_time(current_candle.ts)
        
        tf = current_candle.timeframe
        lookback_limit = 1000
        if tf == "H1":
            lookback_limit = 100
        elif tf == "M15":
            lookback_limit = 400
            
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

    def _update_initial_balance(self, candles: List[Candle]):
        """
        Computes the Initial Balance (first hour of NY core session: 09:30-10:30 NY time).
        Uses the H1 candle at 10:00 NY time to determine daily opening-range boundaries.
        """
        for c in candles[-20:]: # Check recent history
            ny_dt = self._get_ny_time(c.ts)
            date_str = ny_dt.strftime("%Y-%m-%d")
            
            # On H1 chart, the candle timestamp 10:00 (covering 09:00 - 10:00 or 10:00 - 11:00) represents the open.
            # We will use the 10:00 H1 candle's High/Low as the daily cash Initial Balance.
            if ny_dt.hour == 10:
                if date_str not in self.daily_ib:
                    self.daily_ib[date_str] = {
                        "high": c.high,
                        "low": c.low
                    }

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if len(candles) < self.window + 20:
            return False
            
        current_candle = candles[-1]
        current_ny = self._get_ny_time(current_candle.ts)
        
        # 1. Volatility Gating: ATR Percentile Filter
        closes = np.array([c.close for c in candles])
        highs = np.array([c.high for c in candles])
        lows = np.array([c.low for c in candles])
        
        # ATR(14)
        tr = np.maximum(highs - lows, np.maximum(abs(highs - np.roll(closes, 1)), abs(lows - np.roll(closes, 1))))
        tr[0] = tr[1] if len(tr) > 1 else 0.0
        atr_series = pd.Series(tr).rolling(window=14).mean().values
        current_atr = atr_series[-1]
        
        # 20-day ATR 30th percentile
        if len(atr_series) >= 480:
            rolling_20d_atr = atr_series[-480:]
            if current_atr < np.percentile(rolling_20d_atr, 30):
                return False

        # 2. Session Model Hours (America/New_York local time)
        # allowed: Pre-NY (08:00-09:30), NY Core (09:30-12:00), NY Late (12:00-16:00)
        is_pre_ny = (current_ny.hour == 8) or (current_ny.hour == 9 and current_ny.minute < 30)
        is_ny_core = (current_ny.hour == 9 and current_ny.minute >= 30) or (10 <= current_ny.hour < 12)
        is_ny_late = (12 <= current_ny.hour < 16)
        
        if self.session_gating:
            if not (is_pre_ny or is_ny_core or is_ny_late):
                return False

        # Update and query Initial Balance core
        self._update_initial_balance(candles)
        
        # 3. Sweep Checks across London, Prior Day, and Initial Balance High/Low
        bounds = self._calculate_session_bounds(candles)
        
        # Get today's Initial Balance
        today_str = current_ny.strftime("%Y-%m-%d")
        ib_high = None
        ib_low = None
        if today_str in self.daily_ib:
            ib_high = self.daily_ib[today_str]["high"]
            ib_low = self.daily_ib[today_str]["low"]
            
        levels_to_check = {
            "prior_day_high": bounds["prior_day_high"],
            "prior_day_low": bounds["prior_day_low"],
            "london_high": bounds["london_high"],
            "london_low": bounds["london_low"],
            "ib_high": ib_high,
            "ib_low": ib_low
        }
        
        atr = current_atr
        for name, level in levels_to_check.items():
            if level is None:
                continue
                
            # Sweeping high (potential short)
            if "high" in name and current_candle.high > level:
                sweep_depth = current_candle.high - level
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    self.last_bear_sweep_level = level
                    self.last_bear_sweep_time = current_candle.ts
                    
            # Sweeping low (potential long)
            if "low" in name and current_candle.low < level:
                sweep_depth = level - current_candle.low
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    self.last_bull_sweep_level = level
                    self.last_bull_sweep_time = current_candle.ts

        # Check immediate reclaim (within 3 H1 candles)
        reclaim_limit = 3 * 3600
        setup_detected = False
        direction = None
        
        if self.last_bull_sweep_time and (current_candle.ts - self.last_bull_sweep_time).total_seconds() <= reclaim_limit:
            if current_candle.close > self.last_bull_sweep_level:
                setup_detected = True
                direction = "long"
                
        if self.last_bear_sweep_time and (current_candle.ts - self.last_bear_sweep_time).total_seconds() <= reclaim_limit:
            if current_candle.close < self.last_bear_sweep_level:
                setup_detected = True
                direction = "short"

        if not setup_detected:
            return False

        # 4. Score-based setup validation instead of binary filter
        score = self.score_setup(candles, regime_state, direction, is_ny_core, ib_high, ib_low)
        
        # Only trade when score exceeds 40 points threshold
        if score < 40:
            return False
            
        # Determine entry execution method dynamically based on score
        # Score >= 60 allows early sweep entry; otherwise, strictly require late MSS confirmation
        if score >= 60:
            self._target_entry_mode = "early"
        else:
            self._target_entry_mode = "late"
            
        return True

    def confirm_entry(self, candles: List[Candle], regime_state: Optional[RegimeState] = None, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        last = candles[-1]
        
        # Calculate candle parameters
        body = abs(last.close - last.open)
        lower_wick = min(last.open, last.close) - last.low
        upper_wick = last.high - max(last.open, last.close)
        candle_range = last.high - last.low + 1e-9
        
        is_bull_wick = lower_wick >= 1.5 * body and upper_wick < body * 0.5
        is_bear_wick = upper_wick >= 1.5 * body and lower_wick < body * 0.5
        
        close_pct = (last.close - last.low) / candle_range
        is_bull_reclaim = last.close > last.open and close_pct >= 0.6
        is_bear_reclaim = last.close < last.open and close_pct <= 0.4
        
        is_displacement = body / candle_range > 0.6

        # Early entry execution (high confidence score >= 60)
        if self._target_entry_mode == "early":
            if (is_bull_wick or is_bull_reclaim) and is_displacement:
                zone_key = f"bull_zone_{last.ts.strftime('%Y%m%d%H')}"
                self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
                return self.zone_touches[zone_key] <= 2
                
            if (is_bear_wick or is_bear_reclaim) and is_displacement:
                zone_key = f"bear_zone_{last.ts.strftime('%Y%m%d%H')}"
                self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
                return self.zone_touches[zone_key] <= 2

        # Late entry confirmation (MSS + FVG mitigation)
        elif self._target_entry_mode == "late":
            if len(candles) < 3:
                return False
                
            c_prev2 = candles[-3]
            is_bull_fvg = last.low > c_prev2.high
            is_bear_fvg = last.high < c_prev2.low
            
            if is_bull_fvg and is_displacement and last.close > last.open:
                # MSS close above previous short-term swing high
                swing_highs = []
                for j in range(2, len(candles) - 1):
                    if candles[j-1].high < candles[j].high > candles[j+1].high:
                        swing_highs.append(candles[j].high)
                if swing_highs and last.close > swing_highs[-1]:
                    return True
                    
            if is_bear_fvg and is_displacement and last.close < last.open:
                # MSS close below previous short-term swing low
                swing_lows = []
                for j in range(2, len(candles) - 1):
                    if candles[j-1].low > candles[j].low < candles[j+1].low:
                        swing_lows.append(candles[j].low)
                if swing_lows and last.close < swing_lows[-1]:
                    return True

        return False

    def score_setup(self, candles: List[Candle], regime_state: RegimeState, direction: str, is_ny_core: bool, ib_high: Optional[float], ib_low: Optional[float]) -> float:
        """
        Composite scoring model for US30 setups:
        - HTF Trend (EMA 200) alignment: +20 points
        - Economic Session open confluence (NY core open): +20 points
        - Sweep quality (London, prior day, or IB open boundary): +20 points
        - Displacement body-to-range ratio: up to +20 points
        - FVG Freshness (mitigated or unmitigated in the last 3 candles): +20 points
        """
        score = 0
        closes = np.array([c.close for c in candles])
        
        # 1. HTF Trend (EMA 200)
        ema_200 = pd.Series(closes).ewm(span=200, adjust=False).mean().values[-1]
        is_aligned = (direction == "long" and closes[-1] > ema_200) or (direction == "short" and closes[-1] < ema_200)
        if is_aligned:
            score += 20
            
        # 2. Session open Confluence
        if is_ny_core:
            score += 20
            
        # 3. Sweep quality
        last = candles[-1]
        bounds = self._calculate_session_bounds(candles)
        
        # Check sweep level high quality (including Initial Balance cash open bounds)
        sweep_level = self.last_bull_sweep_level if direction == "long" else self.last_bear_sweep_level
        if sweep_level is not None:
            is_premium_sweep = (sweep_level in [bounds["prior_day_high"], bounds["prior_day_low"], bounds["london_high"], bounds["london_low"], ib_high, ib_low])
            if is_premium_sweep:
                score += 20
            else:
                score += 10
                
        # 4. Displacement strength
        body = abs(last.close - last.open)
        range_val = last.high - last.low + 1e-9
        displacement_pct = body / range_val
        score += int(displacement_pct * 20)
        
        # 5. FVG Freshness (mitigated or unmitigated in the last 3 candles)
        is_fresh_fvg = False
        for offset in range(1, 4):
            if len(candles) >= offset + 2:
                c_trig = candles[-offset]
                c_prev = candles[-offset - 2]
                if direction == "long" and c_trig.low > c_prev.high:
                    is_fresh_fvg = True
                    break
                elif direction == "short" and c_trig.high < c_prev.low:
                    is_fresh_fvg = True
                    break
        if is_fresh_fvg:
            score += 20
            
        return score

    def define_stop(self, candles: List[Candle]) -> float:
        last = candles[-1]
        highs = np.array([c.high for c in candles[-14:]])
        lows = np.array([c.low for c in candles[-14:]])
        closes = np.array([c.close for c in candles[-14:]])
        tr = np.maximum(highs - lows, np.maximum(abs(highs - closes), abs(lows - closes)))
        atr = np.mean(tr)
        
        if last.close > last.open:
            sweep_low = min(c.low for c in candles[-3:])
            return sweep_low - 0.25 * atr
        else:
            sweep_high = max(c.high for c in candles[-3:])
            return sweep_high + 0.25 * atr

    def define_target(self, candles: List[Candle]) -> float:
        last = candles[-1]
        bounds = self._calculate_session_bounds(candles)
        
        highs = np.array([c.high for c in candles[-14:]])
        lows = np.array([c.low for c in candles[-14:]])
        closes = np.array([c.close for c in candles[-14:]])
        tr = np.maximum(highs - lows, np.maximum(abs(highs - closes), abs(lows - closes)))
        atr = float(np.mean(tr))
        
        entry = last.close
        stop_price = self.define_stop(candles)
        min_tp_dist = 1.5 * abs(entry - stop_price)
        
        if last.close > last.open:
            valid_targets = [
                v for v in [bounds["asia_high"], bounds["london_high"], bounds["ny_high"], bounds["prior_day_high"]] 
                if v is not None and v > entry and (v - entry) >= min_tp_dist
            ]
            if valid_targets:
                return min(valid_targets)
            return entry + 2.5 * atr
        else:
            valid_targets = [
                v for v in [bounds["asia_low"], bounds["london_low"], bounds["ny_low"], bounds["prior_day_low"]] 
                if v is not None and v < entry and (entry - v) >= min_tp_dist
            ]
            if valid_targets:
                return max(valid_targets)
            return entry - 2.5 * atr

    def on_trade_update(self, candles: List[Candle], idea: TradeIdea, regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[Dict]:
        return self.lifecycle.on_trade_update(candles, idea, regime_state)

    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        last = candles[-1]
        entry = last.close
        
        # In late confirmation mode, place entry limit order at the FVG boundary
        if self._target_entry_mode == "late" and len(candles) >= 3:
            c_prev2 = candles[-3]
            if last.close > last.open:
                entry = c_prev2.high
            else:
                entry = c_prev2.low

        stop = self.define_stop(candles)
        target = self.define_target(candles)
        rr = abs(target - entry) / (abs(entry - stop) + 1e-9)
        direction = "long" if last.close > last.open else "short"
        
        current_ny = self._get_ny_time(last.ts)
        today_str = current_ny.strftime("%Y-%m-%d")
        ib_high = None
        ib_low = None
        if today_str in self.daily_ib:
            ib_high = self.daily_ib[today_str]["high"]
            ib_low = self.daily_ib[today_str]["low"]

        return TradeIdea(
            symbol=symbol,
            asset_class=self.spec.asset_class,
            timeframe=last.timeframe,
            strategy_name=self.name,
            strategy_family=self.family,
            strategy_subtype="us30_liquid_engine",
            direction=direction,
            entry_price=entry,
            stop_loss=stop,
            take_profit=target,
            risk_reward_ratio=rr,
            confidence_score=self.score_setup(candles, regime_state, direction, True, ib_high, ib_low) / 100.0,
            regime_tag=RegimeType.CONFIRMED_TREND,
            lifecycle_phase=StrategyPhase.SETUP_DETECTED,
            invalidation_price=stop,
            holding_period_hint="intraday",
            timestamp=last.ts,
            metadata={
                "session_label": "ny_opening_or_reclaim",
                "rules_active": "us30_solution",
                "entry_style": self._target_entry_mode
            }
        )
