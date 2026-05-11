"""
Regime Engine: Multi-layer market state classifier.

Architecture (three complementary layers):
  Layer 1 — Technical heuristics  : SMA/ATR/BB/RSI-based fast classification
  Layer 2 — Kalman + Hurst        : quantitative momentum and persistence check
  Layer 3 — HMM (4-state Viterbi) : probabilistic state-sequence validation

The final `classify()` output is a `RegimeType` used as the gating signal
for the ScenarioEngine: only regime-appropriate SMC setups are allowed to fire.

Signal pause gate:
  If `BayesianUpdater.p_regime_change(current_state) > 0.70`, signal
  generation is paused for the next 3 bars to avoid trading a structural flip.
"""
import numpy as np
import pandas as pd
from typing import List, Optional, Tuple
from collections import deque

from src.data.contracts import Candle, RegimeType
from src.indicators.trend_filter import TrendModule
from src.core.math_engine.markov_bayesian import HiddenMarkovModel, BayesianUpdater


class RegimeEngine:
    """
    Classifies market state using three complementary layers:
      1. Technical indicators (fast, deterministic)
      2. Kalman Filter + Hurst (quantitative momentum / persistence)
      3. Hidden Markov Model  (probabilistic regime validation)

    Integration:
      - BacktestEngine calls `classify(candles)` once per primary-TF bar.
      - Result is passed as `regime_type` to `ScenarioEngine.evaluate()`.
      - HMM state transition probability feeds the signal-pause gate.

    Args:
        window         : Minimum candle history required (default 50).
        hmm_lookback   : Rolling window fed to HMM decoder (default 100).
        hmm_n_states   : Number of HMM hidden states (default 4).
        pause_threshold: Regime-change probability that triggers signal pause.
    """
    def __init__(
        self,
        window: int = 50,
        hmm_lookback: int = 100,
        hmm_n_states: int = 4,
        pause_threshold: float = 0.70,
    ):
        self.window          = window
        self.hmm_lookback    = hmm_lookback
        self.pause_threshold = pause_threshold

        self._trend_module   = TrendModule()
        self._hmm            = HiddenMarkovModel(n_states=hmm_n_states)
        self._updater        = BayesianUpdater(n_states=hmm_n_states)

        # Rolling return buffer for HMM
        self._return_buffer: deque = deque(maxlen=hmm_lookback)
        self._last_close: Optional[float] = None

        # Signal-pause counter
        self._pause_bars_remaining: int = 0

        # Track current HMM state for BayesianUpdater
        self._current_hmm_state: int = 0

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def classify(self, candles: List[Candle]) -> Tuple[RegimeType, bool]:
        """
        Classify the current market regime from a list of candles.

        Args:
            candles: Full history up to and including the current bar.

        Returns:
            Tuple of (RegimeType, signal_allowed).
            signal_allowed = False when the regime-change gate is active.
        """
        if len(candles) < self.window:
            return RegimeType.VOLATILE_UNSTABLE, False

        # ── Layer 1: Technical heuristics ────────────────────────────────────
        tech_regime = self._classify_technical(candles)

        # ── Layer 2: Kalman + Hurst cross-validation ─────────────────────────
        closes      = [c.close for c in candles]
        symbol      = candles[-1].symbol
        trend_state = self._trend_module.get_trend_state(symbol, candles[-1].close, closes)

        tech_regime = self._kalman_hurst_crosscheck(tech_regime, trend_state)

        # ── Layer 3: HMM — regime transition probability ─────────────────────
        signal_allowed = self._update_hmm(candles[-1].close)

        # Decrement pause counter
        if self._pause_bars_remaining > 0:
            self._pause_bars_remaining -= 1
            signal_allowed = False

        return tech_regime, signal_allowed

    def get_trend_features(self, symbol: str, candles: List[Candle]) -> dict:
        """
        Return Kalman and Hurst features for the feature extractor.
        Call once per bar AFTER classify().
        """
        closes = [c.close for c in candles]
        return self._trend_module.get_trend_state(symbol, candles[-1].close, closes)

    # ─────────────────────────────────────────────────────────────────────────
    # Layer 1: Technical heuristics
    # ─────────────────────────────────────────────────────────────────────────

    def _classify_technical(self, candles: List[Candle]) -> RegimeType:
        closes = np.array([c.close for c in candles])
        highs  = np.array([c.high  for c in candles])
        lows   = np.array([c.low   for c in candles])

        sma_20 = self._sma(closes, 20)
        sma_50 = self._sma(closes, 50)
        atr    = self._atr(highs, lows, closes, 14)
        rsi    = self._rsi(closes, 14)
        bb     = self._bollinger(closes, 20, 2.0)

        curr = closes[-1]
        prev = closes[-2]

        is_trending_bull = curr > sma_20[-1] > sma_50[-1]
        is_trending_bear = curr < sma_20[-1] < sma_50[-1]

        # Volatility shock → VOLATILE_UNSTABLE (highest priority)
        if len(atr) >= 20 and atr[-1] > np.nanmean(atr[-20:]) * 3:
            return RegimeType.VOLATILE_UNSTABLE

        # Breakout: volatility expansion + price at extreme
        if len(atr) >= 10:
            vol_expansion = atr[-1] > np.nanmean(atr[-10:]) * 1.5
            at_high = curr >= np.max(closes[-self.window:-1])
            at_low  = curr <= np.min(closes[-self.window:-1])
            if vol_expansion and (at_high or at_low):
                return RegimeType.BREAKOUT

        # Pullback in trend
        if is_trending_bull and prev > curr and curr <= sma_20[-1] * 1.01:
            return RegimeType.PULLBACK
        if is_trending_bear and prev < curr and curr >= sma_20[-1] * 0.99:
            return RegimeType.PULLBACK

        # Compressed range (Bollinger squeeze)
        bb_width = (bb["upper"][-1] - bb["lower"][-1]) / max(sma_20[-1], 1e-8)
        if bb_width < 0.02:
            return RegimeType.RANGING

        # Weak ADX proxy: RSI divergence from 50
        adx_proxy = abs(rsi[-1] - 50) if not np.isnan(rsi[-1]) else 25
        if adx_proxy < 10:
            return RegimeType.MEAN_REVERSION

        if is_trending_bull:
            return RegimeType.TRENDING_BULL
        if is_trending_bear:
            return RegimeType.TRENDING_BEAR

        return RegimeType.MEAN_REVERSION   # Default fallback

    # ─────────────────────────────────────────────────────────────────────────
    # Layer 2: Kalman + Hurst cross-validation
    # ─────────────────────────────────────────────────────────────────────────

    def _kalman_hurst_crosscheck(
        self,
        tech_regime: RegimeType,
        trend_state: dict,
    ) -> RegimeType:
        """
        Override tech_regime when Kalman/Hurst signal conflicts strongly.

        Rules:
          - If Hurst < 0.45 and tech says TRENDING → override to MEAN_REVERSION
            (price is not actually persistent, even if SMA says otherwise)
          - If Hurst > 0.60 and tech says RANGING → override to PULLBACK
            (volatility is compressed but the series is directional)
          - If acceleration is decelerating sharply (< -strength * 0.5) and
            tech says TRENDING → override to PULLBACK
        """
        hurst        = trend_state["hurst"]
        acceleration = trend_state["acceleration"]
        strength     = trend_state["strength"]

        if tech_regime in (RegimeType.TRENDING_BULL, RegimeType.TRENDING_BEAR):
            if hurst < 0.45:
                return RegimeType.MEAN_REVERSION
            if strength > 1e-4 and acceleration < -strength * 0.5:
                return RegimeType.PULLBACK

        if tech_regime == RegimeType.RANGING and hurst > 0.60:
            return RegimeType.PULLBACK

        return tech_regime

    # ─────────────────────────────────────────────────────────────────────────
    # Layer 3: HMM regime-change gate
    # ─────────────────────────────────────────────────────────────────────────

    def _update_hmm(self, close: float) -> bool:
        """
        Feed new return into HMM buffer, decode current state,
        and check if a regime change is imminent.

        Returns:
            True  → signals allowed.
            False → regime-change pause triggered (3 bars).
        """
        if self._last_close is not None and self._last_close > 0:
            log_return = np.log(close / self._last_close)
            self._return_buffer.append(log_return)

        self._last_close = close

        if len(self._return_buffer) < 20:
            return True   # Not enough history for HMM, allow signals

        obs = np.array(self._return_buffer)
        path = self._hmm.decode(obs)
        new_state = int(path[-1])

        # Update Bayesian posterior
        posterior = self._updater.update(new_state)
        p_change  = self._updater.p_regime_change(new_state)

        if p_change > self.pause_threshold and new_state != self._current_hmm_state:
            self._pause_bars_remaining = 3
            self._current_hmm_state = new_state
            return False

        self._current_hmm_state = new_state
        return True

    # ─────────────────────────────────────────────────────────────────────────
    # Indicator helpers (self-contained to avoid circular imports)
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _sma(prices: np.ndarray, w: int) -> np.ndarray:
        return pd.Series(prices).rolling(window=w, min_periods=1).mean().values

    @staticmethod
    def _rsi(prices: np.ndarray, w: int = 14) -> np.ndarray:
        delta = pd.Series(prices).diff()
        gain  = delta.where(delta > 0, 0.0).rolling(w, min_periods=1).mean()
        loss  = (-delta.where(delta < 0, 0.0)).rolling(w, min_periods=1).mean()
        rs    = gain / loss.replace(0, np.nan)
        return (100 - (100 / (1 + rs))).values

    @staticmethod
    def _atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, w: int = 14) -> np.ndarray:
        tr1 = highs - lows
        tr2 = np.abs(highs - np.roll(closes, 1))
        tr3 = np.abs(lows  - np.roll(closes, 1))
        tr  = np.maximum(tr1, np.maximum(tr2, tr3))
        tr[0] = tr1[0]  # Avoid roll artefact at index 0
        return pd.Series(tr).rolling(window=w, min_periods=1).mean().values

    @staticmethod
    def _bollinger(prices: np.ndarray, w: int = 20, num_std: float = 2.0) -> dict:
        s   = pd.Series(prices)
        sma = s.rolling(window=w, min_periods=1).mean()
        std = s.rolling(window=w, min_periods=1).std().fillna(0)
        return {
            "upper": (sma + num_std * std).values,
            "lower": (sma - num_std * std).values,
            "mid":   sma.values,
        }
