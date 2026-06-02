import sys
import os
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import pytz

# Add us30-master to sys.path to resolve imports from the strategy folder
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
us30_master_path = os.path.join(project_root, 'us30-master')
if us30_master_path not in sys.path:
    sys.path.append(us30_master_path)

from src.strategies.base import BaseStrategy
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.core.contracts.instrument_spec import InstrumentSpec
from src.strategies.neural_system_pytorch import PyTorchModelWrapper
from feature_engine import FeatureEngine

class NeuralTradingStrategy(BaseStrategy):
    """
    Modular Neural Trading Strategy that wraps Keras/PyTorch models
    and FeatureEngine from us30-master.
    """
    def __init__(self, spec: InstrumentSpec, model_type: str = "LSTM", sequence_length: int = 60,
                 prediction_horizon: int = 12, train_epochs: int = 30,
                 tp_atr: float = 3.0, sl_atr: float = 1.5, min_move: float = 0.002):
        super().__init__("NeuralTradingStrategy", StrategyFamily.TREND, spec)
        self.sequence_length = sequence_length
        self.prediction_horizon = prediction_horizon
        self.model_type = model_type
        self.tp_atr = tp_atr
        self.sl_atr = sl_atr
        self.min_move = min_move
        
        self.ny_tz = pytz.timezone('America/New_York')
        self._ny_time_cache = {}
        self.daily_ib = {}
        self._target_entry_mode = "late"
        
        # Instantiate FeatureEngine and PyTorch model wrapper
        self.feature_engine = FeatureEngine()
        self.model_wrapper = PyTorchModelWrapper(
            model_type=model_type,
            sequence_length=sequence_length,
            prediction_horizon=prediction_horizon,
            epochs=train_epochs,
            dropout_rate=0.2,
            l2_regularization=1e-4
        )
        
        # Internal state to cache dynamic trade outputs
        self._target_direction = None
        self._target_entry = None
        self._target_stop = None
        self._target_profit = None
        self._target_confidence = 0.5
        self._cached_df = None
        
    def precalculate_features(self, df: pd.DataFrame):
        """Pre-calculates all features for the entire DataFrame once to avoid slow step-by-step feature calculation."""
        print("[Strategy] Pre-calculating indicators for the entire dataset once...")
        trend_indicators = self.feature_engine.calculate_trend_indicators(df)
        momentum_indicators = self.feature_engine.calculate_momentum_indicators(df)
        volatility_volume_indicators = self.feature_engine.calculate_volatility_volume_indicators(df)
        pattern_signals = self.feature_engine.calculate_pattern_signals(df)
        
        # Merge indicators into main DataFrame
        cached = df.copy()
        for name, series in trend_indicators.items():
            cached[name] = series
        for name, series in momentum_indicators.items():
            cached[name] = series
        for name, series in volatility_volume_indicators.items():
            cached[name] = series
        for name, series in pattern_signals.items():
            cached[name] = series
            
        # Add dynamic SMC/ICT structural features vectorially
        cached = self._add_smc_features(cached)
            
        # Set index to timestamp for fast lookup
        self._cached_df = cached.set_index('timestamp')
        print("[Strategy] Indicator pre-calculation complete.")
        
    def _add_smc_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Precomputes institutional SMC/ICT features vectorially on a DataFrame:
        - EMA 200 distance
        - Prior Day High/Low
        - London Session High/Low
        - Initial Balance High/Low
        - Fair Value Gaps (Bull/Bear)
        - Displacement body-to-range ratios
        - Dynamic sweep events and depths
        - Composite SMC score matching score_setup
        """
        df = df.copy()
        
        # 1. EMA 200 & Distance
        ema_200 = df['close'].ewm(span=200, adjust=False).mean()
        df['ema_200_dist'] = df['close'] - ema_200
        
        # 2. Timezone-aware date parsing for Americas session models
        import pytz
        ny_tz = pytz.timezone('America/New_York')
        
        # Parse timestamp column into NY time components
        timestamps = pd.to_datetime(df['timestamp'], utc=True)
        ny_times = timestamps.dt.tz_convert(ny_tz)
            
        df['ny_date'] = ny_times.dt.date
        df['ny_hour'] = ny_times.dt.hour
        df['ny_minute'] = ny_times.dt.minute
        
        # 3. Calculate Prior Day High/Low
        daily_hl = df.groupby('ny_date')[['high', 'low']].agg({'high': 'max', 'low': 'min'}).shift(1).rename(columns={'high': 'prior_day_high', 'low': 'prior_day_low'})
        df = df.merge(daily_hl, left_on='ny_date', right_index=True, how='left')
        
        # 4. Calculate London Session High/Low (03:00 to 11:30 NY time)
        london_candles = df[df['ny_hour'].between(3, 11)]
        london_hl = london_candles.groupby('ny_date')[['high', 'low']].agg({'high': 'max', 'low': 'min'}).shift(1).rename(columns={'high': 'london_high', 'low': 'london_low'})
        df = df.merge(london_hl, left_on='ny_date', right_index=True, how='left')
        
        # 5. Calculate Initial Balance (IB) (NY 10:00 H1 candle)
        ib_candles = df[df['ny_hour'] == 10]
        ib_hl = ib_candles.groupby('ny_date')[['high', 'low']].agg({'high': 'first', 'low': 'first'}).shift(1).rename(columns={'high': 'ib_high', 'low': 'ib_low'})
        df = df.merge(ib_hl, left_on='ny_date', right_index=True, how='left')
        
        # Fill missing boundaries
        boundary_cols = ['prior_day_high', 'prior_day_low', 'london_high', 'london_low', 'ib_high', 'ib_low']
        for col in boundary_cols:
            df[col] = df[col].ffill().bfill()
            
        # Fallback for completely NaN columns (e.g. assets with session mismatches like JP225)
        if df['prior_day_high'].isna().all():
            df['prior_day_high'] = df['high']
        if df['prior_day_low'].isna().all():
            df['prior_day_low'] = df['low']
            
        if df['london_high'].isna().all():
            df['london_high'] = df['prior_day_high']
        if df['london_low'].isna().all():
            df['london_low'] = df['prior_day_low']
            
        if df['ib_high'].isna().all():
            df['ib_high'] = df['prior_day_high']
        if df['ib_low'].isna().all():
            df['ib_low'] = df['prior_day_low']
            
        # Final pass fillna just in case
        for col in boundary_cols:
            df[col] = df[col].fillna(df['high'] if 'high' in col else df['low'])
            
        # 6. Fair Value Gaps (FVG)
        df['is_fvg_bull'] = (df['low'] > df['high'].shift(2)).astype(float)
        df['is_fvg_bear'] = (df['high'] < df['low'].shift(2)).astype(float)
        
        # 7. Displacement strength
        body = (df['close'] - df['open']).abs()
        candle_range = df['high'] - df['low'] + 1e-9
        df['displacement_ratio'] = body / candle_range
        
        # 8. Volatility & session core flags
        df['is_ny_core'] = df['ny_hour'].isin([9, 10, 11]).astype(float)
        
        # 9. Liquidity Sweep depth (distance to boundary breaches)
        df['sweep_high_depth'] = (df['high'] - df[['prior_day_high', 'london_high', 'ib_high']].max(axis=1)).clip(lower=0)
        df['sweep_low_depth'] = (df[['prior_day_low', 'london_low', 'ib_low']].min(axis=1) - df['low']).clip(lower=0)
        
        # 10. Composite SMC Score matching score_setup
        atr = df['atr_14'] if 'atr_14' in df.columns else (df['close'] * 0.005)
        
        score = pd.Series(0, index=df.index)
        score += np.where(df['close'] > ema_200, 10, 0)
        score += np.where(df['close'] < ema_200, 10, 0)
        score += np.where(df['is_ny_core'] == 1.0, 20, 0)
        has_active_sweep = (df['sweep_high_depth'] > 0.05 * atr) | (df['sweep_low_depth'] > 0.05 * atr)
        score += np.where(has_active_sweep, 20, 0)
        score += (df['displacement_ratio'] * 20).astype(int)
        score += np.where((df['is_fvg_bull'] == 1.0) | (df['is_fvg_bear'] == 1.0), 20, 0)
        
        df['smc_composite_score'] = score
        
        # Clean up temporary NY time columns so they are not treated as ML features
        df = df.drop(columns=['ny_date', 'ny_hour', 'ny_minute'])
        
        return df

    def _get_ny_time(self, dt: datetime) -> datetime:
        if dt in self._ny_time_cache:
            return self._ny_time_cache[dt]
        if dt.tzinfo is None:
            dt = pytz.utc.localize(dt)
        res = dt.astimezone(self.ny_tz)
        self._ny_time_cache[dt] = res
        return res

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

        bounds = {
            "asia_high": None, "asia_low": None,
            "london_high": None, "london_low": None,
            "ny_high": None, "ny_low": None,
            "prior_day_high": None, "prior_day_low": None
        }
        
        # Helper to safely retrieve completed session data
        for session_date, c_list in asia_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date + timedelta(days=1), datetime.min.time().replace(hour=2)))
            if current_ny > end_dt:
                bounds["asia_high"] = max(c.high for c in c_list)
                bounds["asia_low"] = min(c.low for c in c_list)

        for session_date, c_list in london_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=11, minute=30)))
            if current_ny > end_dt:
                bounds["london_high"] = max(c.high for c in c_list)
                bounds["london_low"] = min(c.low for c in c_list)

        for session_date, c_list in ny_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=16, minute=0)))
            if current_ny > end_dt:
                bounds["ny_high"] = max(c.high for c in c_list)
                bounds["ny_low"] = min(c.low for c in c_list)

        for session_date, c_list in daily_sessions.items():
            end_dt = self.ny_tz.localize(datetime.combine(session_date, datetime.min.time().replace(hour=23, minute=59)))
            if current_ny > end_dt:
                bounds["prior_day_high"] = max(c.high for c in c_list)
                bounds["prior_day_low"] = min(c.low for c in c_list)

        return bounds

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
            return entry + self.tp_atr * atr
        else:
            valid_targets = [
                v for v in [bounds["asia_low"], bounds["london_low"], bounds["ny_low"], bounds["prior_day_low"]] 
                if v is not None and v < entry and (entry - v) >= min_tp_dist
            ]
            if valid_targets:
                return max(valid_targets)
            return entry - self.tp_atr * atr

    def is_valid_regime(self, regime: RegimeType) -> bool:
        """Always allow trading unless regime is explicitly unstable."""
        return regime != RegimeType.VOLATILE_UNSTABLE

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """
        Calculates indicators via FeatureEngine, makes PyTorch neural network prediction,
        and determines if a long or short setup has formed.
        """
        # Ensure we have enough candles to build the feature sequence
        min_required = self.sequence_length + 30  # Buffer for indicator lag
        if len(candles) < min_required:
            return False
            
        if not self.model_wrapper.is_trained:
            return False

        # If cache is available, perform ultra-fast segmented slice lookup
        if self._cached_df is not None:
            try:
                timestamps = [c.ts for c in candles]
                df = self._cached_df.loc[timestamps].reset_index()
                if len(df) >= min_required:
                    return self._process_df_setup(df)
            except Exception:
                pass

        # 1. Convert List[Candle] into a standardized pandas DataFrame
        df_data = []
        for c in candles:
            df_data.append({
                'timestamp': c.ts,
                'open': float(c.open),
                'high': float(c.high),
                'low': float(c.low),
                'close': float(c.close),
                'volume': float(c.volume)
            })
        df = pd.DataFrame(df_data)
        
        try:
            # 2. Calculate Indicators using FeatureEngine from us30-master
            trend_indicators = self.feature_engine.calculate_trend_indicators(df)
            momentum_indicators = self.feature_engine.calculate_momentum_indicators(df)
            volatility_volume_indicators = self.feature_engine.calculate_volatility_volume_indicators(df)
            pattern_signals = self.feature_engine.calculate_pattern_signals(df)
            
            # Merge indicators into main DataFrame
            for name, series in trend_indicators.items():
                df[name] = series
            for name, series in momentum_indicators.items():
                df[name] = series
            for name, series in volatility_volume_indicators.items():
                df[name] = series
            for name, series in pattern_signals.items():
                df[name] = series
                
            return self._process_df_setup(df)
        except Exception as e:
            return False

    def _process_df_setup(self, df: pd.DataFrame) -> bool:
        """Helper to process indicators DataFrame and run network inference."""
        try:
            # Prepare sequences for prediction
            recent_data = df.tail(self.sequence_length + 5)  # Buffer to allow sequence slicing
            X, _ = self.model_wrapper.prepare_data(recent_data, target_column='close', is_inference=True)
            
            if len(X) == 0:
                print(f"[Debug] prepare_data returned empty X! len(df)={len(df)}")
                return False
                
            # 3. Model Inference via PyTorch
            latest_sequence = X[-1:]
            predictions = self.model_wrapper.predict(latest_sequence)
            pred_series = predictions[0]  # shape: (prediction_horizon,)
            
            current_price = float(df['close'].iloc[-1])
            predicted_price = float(pred_series[-1])
            predicted_change_pct = (predicted_price - current_price) / current_price
            
            # Set thresholds and targets
            min_predicted_move_pct = self.min_move

            # Print predicted change diagnostics
            print(f"[Debug Setup] Current Close: {current_price:.2f} | Predicted Close: {predicted_price:.2f} | Change: {predicted_change_pct*100:.4f}% | Threshold: {min_predicted_move_pct*100:.4f}%")
            
            # Determine ATR for stop loss calculation
            atr = float(df['atr_14'].iloc[-1] if 'atr_14' in df.columns else (current_price * 0.005))
            
            if predicted_change_pct >= min_predicted_move_pct:
                # LONG setup
                self._target_direction = "long"
                self._target_entry = current_price
                self._target_stop = current_price - self.sl_atr * atr
                self._target_profit = current_price + self.tp_atr * atr
                self._target_confidence = min(0.95, 0.5 + predicted_change_pct * 50)
                return True
                
            elif predicted_change_pct <= -min_predicted_move_pct:
                # SHORT setup
                self._target_direction = "short"
                self._target_entry = current_price
                self._target_stop = current_price + self.sl_atr * atr
                self._target_profit = current_price - self.tp_atr * atr
                self._target_confidence = min(0.95, 0.5 + abs(predicted_change_pct) * 50)
                return True
                
            return False
        except Exception:
            return False

    def confirm_entry(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        """The model prediction acts as the structural entry confirmation."""
        return True

    def build_trade_idea(self, symbol: str, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> Optional[TradeIdea]:
        last = candles[-1]
        
        # Determine entry style dynamically based on model confidence score
        if self._target_confidence >= 0.60:
            self._target_entry_mode = "early"
        else:
            self._target_entry_mode = "late"
            
        # Entry price calculation
        entry = last.close
        if self._target_entry_mode == "late" and len(candles) >= 3:
            c_prev2 = candles[-3]
            if self._target_direction == "long":
                entry = c_prev2.high
            else:
                entry = c_prev2.low
                
        # Enforce dynamic stops and targets from bounds
        stop = self.define_stop(candles)
        target = self.define_target(candles)
        rr = abs(target - entry) / (abs(entry - stop) + 1e-9)
        
        return TradeIdea(
            symbol=symbol,
            asset_class=self.spec.asset_class,
            timeframe=last.timeframe,
            strategy_name=self.name,
            strategy_family=self.family,
            strategy_subtype=f"neural_{self.model_type.lower()}_fused",
            direction=self._target_direction,
            entry_price=entry,
            stop_loss=stop,
            take_profit=target,
            risk_reward_ratio=rr,
            confidence_score=self._target_confidence,
            regime_tag=RegimeType.CONFIRMED_TREND,
            lifecycle_phase=StrategyPhase.SETUP_DETECTED,
            invalidation_price=stop,
            holding_period_hint="intraday",
            timestamp=last.ts,
            metadata={
                "model_engine": "pytorch_lstm_gru",
                "rules_active": "smc_lstm_fusion",
                "entry_style": self._target_entry_mode
            }
        )

    def score_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> float:
        return self._target_confidence
