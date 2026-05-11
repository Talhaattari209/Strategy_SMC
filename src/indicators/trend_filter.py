"""
Trend & Persistence Indicators.

Provides:
  - KalmanTrendFilter  : state-space model tracking [Position, Velocity, Acceleration]
                         for low-lag, noise-resistant trend estimation
  - HurstPersistence   : R/S analysis exponent distinguishing trending (H>0.5)
                         from mean-reverting (H<0.5) price dynamics
  - TrendModule        : per-symbol manager combining both indicators

Integration with the SMC platform:
  - RegimeEngine uses `TrendModule.get_trend_state()` to cross-validate its
    heuristic regime classification with a quantitative persistence measure.
  - FeatureExtractor (Phase 4) reads `kalman_velocity`, `kalman_acceleration`,
    and `hurst_exponent` as input features for the MetaModel.
  - RL ExecutionEnv (Phase 6) adds Kalman state to the observation vector so
    the PPO agent can act on decelerating / accelerating momentum.
  - If `P(regime_change) > 0.70` from BayesianUpdater, the backtest loop
    pauses signal generation for 3 bars.
"""
import numpy as np
from typing import Dict, List, Optional


class KalmanTrendFilter:
    """
    Discrete Kalman Filter for price trend tracking.

    State vector: [position, velocity, acceleration]
    Observation: close price (position only).

    The Kalman filter provides a continuously updated, noise-reduced estimate
    of where price is (position), how fast it is moving (velocity), and whether
    momentum is increasing or decreasing (acceleration).

    Tuning:
      process_noise (Q): Higher → filter adapts faster but is noisier.
      measurement_noise (R): Higher → filter trusts measurements less, smoother.
    """
    def __init__(self, process_noise: float = 1e-5, measurement_noise: float = 1e-3):
        self.q = process_noise
        self.r = measurement_noise

        # State vector [position, velocity, acceleration], initialised to zero
        self.state = np.zeros(3)
        self.P = np.eye(3) * 1.0         # Initial covariance
        self._initialised = False

        # State transition matrix (constant-acceleration kinematics, dt=1 bar)
        self.F = np.array([
            [1, 1, 0.5],
            [0, 1, 1  ],
            [0, 0, 1  ],
        ], dtype=float)

        # Measurement matrix: we only observe position
        self.H = np.array([[1.0, 0.0, 0.0]])

    def update(self, price: float) -> Dict[str, float]:
        """
        Process one new price observation.

        Args:
            price: The latest close price.

        Returns:
            dict with keys: position, velocity, acceleration, confidence.
            velocity > 0 → bullish momentum; velocity < 0 → bearish.
        """
        # Warm-start: initialise state with first observation
        if not self._initialised:
            self.state[0] = price
            self._initialised = True

        # ── Prediction step ────────────────────────────────────────────────
        x_pred = self.F @ self.state
        P_pred = self.F @ self.P @ self.F.T + np.eye(3) * self.q

        # ── Update step ────────────────────────────────────────────────────
        y = price - (self.H @ x_pred).item()        # Innovation (residual)
        S = (self.H @ P_pred @ self.H.T).item() + self.r
        K = (P_pred @ self.H.T) / S                 # Kalman gain

        self.state = x_pred + K.flatten() * y
        self.P = (np.eye(3) - np.outer(K.flatten(), self.H.flatten())) @ P_pred

        return {
            "position":     float(self.state[0]),
            "velocity":     float(self.state[1]),
            "acceleration": float(self.state[2]),
            "confidence":   float(1.0 / (1.0 + np.trace(self.P))),
        }

    def reset(self):
        """Reset filter state (use between different instruments or regimes)."""
        self.state = np.zeros(3)
        self.P = np.eye(3) * 1.0
        self._initialised = False


class HurstPersistence:
    """
    Hurst Exponent via Rescaled Range (R/S) analysis.

    Interpretation:
      H > 0.55 → Persistent / Trending price series
      H ~ 0.50 → Random walk (no predictable structure)
      H < 0.45 → Anti-persistent / Mean-reverting

    In SMC context:
      High H (>0.55) → favour trend-following scenarios (sweep reversal, BOS retest)
      Low H (<0.45)  → favour mean-reversion scenarios (range MR, OB fade)
    """
    @staticmethod
    def calculate(prices: List[float], lags: Optional[List[int]] = None) -> float:
        """
        Compute Hurst exponent from a price series.

        Args:
            prices: List of close prices (at least 40 values recommended).
            lags:   List of lag periods for R/S calculation.

        Returns:
            Hurst exponent in (0, 1]. Returns 0.5 if insufficient data.
        """
        if lags is None:
            lags = [2, 4, 8, 16, 32]

        if len(prices) < max(lags) + 1:
            return 0.5   # Not enough data — assume random walk

        arr = np.asarray(prices, dtype=float)
        tau = []
        for lag in lags:
            diffs = arr[lag:] - arr[:-lag]
            std = np.std(diffs)
            tau.append(std if std > 1e-12 else 1e-12)

        # OLS regression of log(tau) on log(lag)
        log_lags = np.log(lags)
        log_tau  = np.log(tau)
        reg = np.polyfit(log_lags, log_tau, 1)
        return float(np.clip(reg[0], 0.01, 0.99))


class TrendModule:
    """
    Per-symbol trend state manager.

    Maintains one KalmanTrendFilter per symbol so different instruments
    can be tracked independently without state contamination.

    Usage:
        tm = TrendModule()
        state = tm.get_trend_state("XAUUSD", latest_close, close_history)
        print(state["direction"], state["regime"], state["hurst"])
    """
    def __init__(self):
        self._filters: Dict[str, KalmanTrendFilter] = {}

    def get_trend_state(
        self,
        symbol: str,
        price: float,
        history: List[float],
    ) -> Dict[str, object]:
        """
        Update and return the complete trend state for a symbol.

        Args:
            symbol:  Instrument symbol (e.g. "XAUUSD").
            price:   Current close price.
            history: Recent close price list (last N bars, including current).

        Returns:
            dict with keys:
              direction    : 1 (bullish) or -1 (bearish)
              strength     : absolute Kalman velocity
              acceleration : Kalman acceleration (positive → momentum growing)
              kalman_pos   : Kalman filtered price estimate
              hurst        : Hurst exponent
              regime       : "TRENDING" | "MEAN_REVERSION" | "CHOP" | "EQUILIBRIUM"
              is_stable    : bool — momentum is steady, not diverging
              confidence   : Kalman posterior confidence score
        """
        # Initialise filter on first call for this symbol
        if symbol not in self._filters:
            self._filters[symbol] = KalmanTrendFilter()

        kf_data = self._filters[symbol].update(price)
        hurst    = HurstPersistence.calculate(history)

        velocity     = kf_data["velocity"]
        acceleration = kf_data["acceleration"]
        strength     = abs(velocity)

        # Regime classification
        if hurst > 0.55:
            regime = "TRENDING" if strength > 1e-4 else "EQUILIBRIUM"
        elif hurst < 0.45:
            regime = "MEAN_REVERSION"
        else:
            regime = "CHOP"

        return {
            "direction":    1 if velocity > 0 else -1,
            "strength":     float(strength),
            "acceleration": float(acceleration),
            "kalman_pos":   float(kf_data["position"]),
            "hurst":        float(hurst),
            "regime":       regime,
            "is_stable":    bool(hurst > 0.5 and abs(acceleration) < strength * 0.1),
            "confidence":   float(kf_data["confidence"]),
        }

    def reset(self, symbol: str):
        """Reset the Kalman filter for a specific symbol."""
        if symbol in self._filters:
            self._filters[symbol].reset()
