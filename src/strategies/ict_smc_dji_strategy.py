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

class IctSmcDjiStrategy(BaseStrategy):
    """
    Highly optimized SMC + ICT Strategy specifically for Dow Jones (DJI).
    Supports 4 regime classifiers (hma, hmm, engine, ema_swing) and 2 entry confirmation modes (early, late).
    Includes volatility filters (20-day ATR 30th percentile) and timezone-gated session edges.
    """
    
    def __init__(self, spec: InstrumentSpec, window: int = 20, regime_filter: str = "hma", entry_mode: str = "early", session_gating: bool = True):
        super().__init__("IctSmcDjiStrategy", StrategyFamily.TREND, spec)
        self.window = window
        self.regime_filter = regime_filter
        self.entry_mode = entry_mode
        self.session_gating = session_gating
        
        self.ny_tz = pytz.timezone('America/New_York')
        self._ny_time_cache = {}
        
        # Trade Lifecycle Manager
        self.lifecycle = TradeLifecycleManager(stale_candles_limit=4, max_candles_limit=16)
        
        # Touch tracker for retest limitations
        self.zone_touches: Dict[str, int] = {}
        
        # Setup signals in-memory cache
        self.last_bull_sweep_time: Optional[datetime] = None
        self.last_bear_sweep_time: Optional[datetime] = None
        self.last_bull_sweep_level: Optional[float] = None
        self.last_bear_sweep_level: Optional[float] = None
        
        # Pre-calculated HMM regimes mapped by timestamp ISO string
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
        if tf == "M15":
            lookback_limit = 400
        elif tf == "M30":
            lookback_limit = 200
        elif tf == "H1":
            lookback_limit = 100
        elif tf == "H4":
            lookback_limit = 40
            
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

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if len(candles) < self.window + 20:
            return False
            
        current_candle = candles[-1]
        
        # 1. Volatility Gating: ATR Percentile Filter
        closes = np.array([c.close for c in candles])
        highs = np.array([c.high for c in candles])
        lows = np.array([c.low for c in candles])
        
        # Calculate ATR(14)
        tr = np.maximum(highs - lows, np.maximum(abs(highs - np.roll(closes, 1)), abs(lows - np.roll(closes, 1))))
        tr[0] = tr[1] if len(tr) > 1 else 0.0
        atr_series = pd.Series(tr).rolling(window=14).mean().values
        current_atr = atr_series[-1]
        
        # Compute rolling 20-day ATR (480 candles) 30th percentile
        if len(atr_series) >= 480:
            rolling_20d_atr = atr_series[-480:]
            atr_30th_percentile = np.percentile(rolling_20d_atr, 30)
            if current_atr < atr_30th_percentile:
                return False  # Dead chop volatility protection!

        # 2. Session Hour Gating (UTC Allowed Windows)
        if self.session_gating:
            # Dow Jones candles are America/New_York. Convert current candle ts (which is NY time) to UTC
            dt_utc = current_candle.ts.astimezone(pytz.utc)
            # allowed windows: 07:00–10:00 UTC and 13:00–16:00 UTC
            is_london = 7 <= dt_utc.hour < 10
            is_ny = 13 <= dt_utc.hour < 16
            if not (is_london or is_ny):
                return False

        # 3. Market Regime Classification
        regime_bullish = False
        regime_bearish = False
        
        if self.regime_filter == "hma":
            volumes = np.array([c.volume for c in candles])
            hlc3 = (highs + lows + closes) / 3.0
            hma_hlc3 = self._calculate_hma(hlc3, 15)
            trend_val = 0
            for i in range(self.window + 1):
                if hma_hlc3[-1] > hma_hlc3[-1 - i]:
                    trend_val += 1
                else:
                    trend_val -= 1
            regime_bullish = trend_val > 0
            regime_bearish = trend_val < 0
            
        elif self.regime_filter == "hmm":
            ts_iso = current_candle.ts.isoformat()
            hmm_state = self.hmm_regimes.get(ts_iso, "Range-Bound")
            regime_bullish = hmm_state in ["Bullish Trend", "Range-Bound"]
            regime_bearish = hmm_state in ["Bearish Trend", "Range-Bound"]
            
        elif self.regime_filter == "engine":
            # Classify using structural RegimeEngine
            curr_state = self.regime_engine.classify(candles, self.spec.symbol)
            regime_bullish = curr_state.direction >= 0
            regime_bearish = curr_state.direction <= 0
            
        elif self.regime_filter == "ema_swing":
            # EMA 200
            ema_200 = pd.Series(closes).ewm(span=200, adjust=False).mean().values[-1]
            # Identify swing structure direction
            # Swing Low at i-1: lows[i-2] > lows[i-1] < lows[i]
            # Swing High at i-1: highs[i-2] < highs[i-1] > highs[i]
            swing_lows = []
            swing_highs = []
            for j in range(2, len(lows) - 1):
                if lows[j-1] > lows[j] < lows[j+1]:
                    swing_lows.append(lows[j])
                if highs[j-1] < highs[j] > highs[j+1]:
                    swing_highs.append(highs[j])
            
            is_uptrend = closes[-1] > ema_200
            if len(swing_lows) >= 2 and len(swing_highs) >= 2:
                hh_hl = swing_highs[-1] > swing_highs[-2] and swing_lows[-1] > swing_lows[-2]
                lh_ll = swing_highs[-1] < swing_highs[-2] and swing_lows[-1] < swing_lows[-2]
                is_uptrend = is_uptrend and hh_hl
                
            regime_bullish = is_uptrend
            regime_bearish = not is_uptrend

        # 4. Sweep Detection
        bounds = self._calculate_session_bounds(candles)
        levels_to_check = {
            "asia": (bounds["asia_high"], bounds["asia_low"]),
            "london": (bounds["london_high"], bounds["london_low"]),
            "london_mid": (bounds["london_mid"], bounds["london_mid"]),
            "ny": (bounds["ny_high"], bounds["ny_low"]),
            "ny_mid": (bounds["ny_mid"], bounds["ny_mid"]),
            "prior_day": (bounds["prior_day_high"], bounds["prior_day_low"])
        }
        
        # ATR for Sweep Depth
        atr = current_atr
        
        for name, (high_val, low_val) in levels_to_check.items():
            if low_val is not None and current_candle.low < low_val:
                sweep_depth = low_val - current_candle.low
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    self.last_bull_sweep_level = low_val
                    self.last_bull_sweep_time = current_candle.ts
                    
            if high_val is not None and current_candle.high > high_val:
                sweep_depth = current_candle.high - high_val
                if 0.1 * atr <= sweep_depth <= 0.4 * atr:
                    self.last_bear_sweep_level = high_val
                    self.last_bear_sweep_time = current_candle.ts

        # 5. Immediate Reclaim Confirmation (within 1-3 candles)
        reclaim_limit = 3 * 3600  # H1 candle scale: 3 hours
        
        if self.last_bull_sweep_time and (current_candle.ts - self.last_bull_sweep_time).total_seconds() <= reclaim_limit:
            if current_candle.close > self.last_bull_sweep_level:
                return regime_bullish
                
        if self.last_bear_sweep_time and (current_candle.ts - self.last_bear_sweep_time).total_seconds() <= reclaim_limit:
            if current_candle.close < self.last_bear_sweep_level:
                return regime_bearish
                
        return False

    def confirm_entry(self, candles: List[Candle], regime_state: Optional[RegimeState] = None, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        last = candles[-1]
        
        # Calculate candle details
        body = abs(last.close - last.open)
        lower_wick = min(last.open, last.close) - last.low
        upper_wick = last.high - max(last.open, last.close)
        candle_range = last.high - last.low + 1e-9
        
        is_bull_wick = lower_wick >= 1.5 * body and upper_wick < body * 0.5
        is_bear_wick = upper_wick >= 1.5 * body and lower_wick < body * 0.5
        
        close_pct = (last.close - last.low) / candle_range
        is_bull_reclaim = last.close > last.open and close_pct >= 0.6
        is_bear_reclaim = last.close < last.open and close_pct <= 0.4
        
        # Displacement: strong body > 60% of candle range
        is_displacement = body / candle_range > 0.6

        # Early entry confirmation: sweep boundary immediate reclaim
        if self.entry_mode == "early":
            if (is_bull_wick or is_bull_reclaim) and is_displacement:
                zone_key = f"bull_zone_{last.ts.strftime('%Y%m%d%H')}"
                self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
                return self.zone_touches[zone_key] <= 2
                
            if (is_bear_wick or is_bear_reclaim) and is_displacement:
                zone_key = f"bear_zone_{last.ts.strftime('%Y%m%d%H')}"
                self.zone_touches[zone_key] = self.zone_touches.get(zone_key, 0) + 1
                return self.zone_touches[zone_key] <= 2

        # Late entry confirmation: displacement + MSS + FVG mitigation
        elif self.entry_mode == "late":
            # Identify if there is a displacement candle and a FVG formed.
            # Long FVG: Low of candle i > High of candle i-2 (there is a gap between candle i-2 high and candle i low)
            # Short FVG: High of candle i < Low of candle i-2
            if len(candles) < 3:
                return False
                
            c_prev2 = candles[-3]
            c_prev1 = candles[-2]
            
            is_bull_fvg = last.low > c_prev2.high
            is_bear_fvg = last.high < c_prev2.low
            
            # Check displacement on the setup candle (must be strong body)
            if is_bull_fvg and is_displacement and last.close > last.open:
                # Triggers a structural shift by closing above previous short-term swing high
                swing_highs = []
                for j in range(2, len(candles) - 1):
                    if candles[j-1].high < candles[j].high > candles[j+1].high:
                        swing_highs.append(candles[j].high)
                
                if swing_highs and last.close > swing_highs[-1]:
                    # Confirmed Bullish MSS!
                    return True
                    
            if is_bear_fvg and is_displacement and last.close < last.open:
                # Triggers a structural shift by closing below previous short-term swing low
                swing_lows = []
                for j in range(2, len(candles) - 1):
                    if candles[j-1].low > candles[j].low < candles[j+1].low:
                        swing_lows.append(candles[j].low)
                
                if swing_lows and last.close < swing_lows[-1]:
                    # Confirmed Bearish MSS!
                    return True

        return False

    def define_stop(self, candles: List[Candle]) -> float:
        last = candles[-1]
        
        # Calculate standard ATR buffer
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

    def score_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> float:
        last = candles[-1]
        body = abs(last.close - last.open)
        candle_range = last.high - last.low + 1e-9
        wick_pct = max(min(last.open, last.close) - last.low, last.high - max(last.open, last.close)) / candle_range
        displacement_pct = body / candle_range
        score = wick_pct * 0.5 + displacement_pct * 0.5
        return min(1.0, max(0.1, score))

    def on_trade_update(self, candles: List[Candle], idea: TradeIdea, regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[Dict]:
        return self.lifecycle.on_trade_update(candles, idea, regime_state)

    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        last = candles[-1]
        entry = last.close
        
        # If entry mode is late, the entry price is the boundary of the displacement FVG
        if self.entry_mode == "late":
            c_prev2 = candles[-3]
            if last.close > last.open:
                # FVG boundary is high of candle i-2
                entry = c_prev2.high
            else:
                # FVG boundary is low of candle i-2
                entry = c_prev2.low

        stop = self.define_stop(candles)
        target = self.define_target(candles)
        rr = abs(target - entry) / (abs(entry - stop) + 1e-9)
        direction = "long" if last.close > last.open else "short"
        
        return TradeIdea(
            symbol=symbol,
            asset_class=self.spec.asset_class,
            timeframe=last.timeframe,
            strategy_name=self.name,
            strategy_family=self.family,
            strategy_subtype="dji_upgraded",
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
            timestamp=last.ts,
            metadata={
                "session_label": "london_or_ny",
                "rules_active": "dji_optimized"
            }
        )
