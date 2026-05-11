"""
Time-Series Models: GARCH, ARIMA, and Fourier cycle detection.

Provides:
  - GARCH11          : intra-session volatility forecasting (σ²_t = ω + α·r²_{t-1} + β·σ²_{t-1})
  - FourierCycleDetector : dominant session-cycle frequency extraction via FFT
  - ARIMA            : simplified rolling price-change forecast

GARCH11 is the primary consumer — it feeds forecasted volatility into:
  1. MetaModel's Monte Carlo edge estimator (GBM drift)
  2. RL ExecutionEnv observation vector (garch_vol_forecast feature)
  3. Risk engine's adaptive SL/TP sizing
"""
import numpy as np
from typing import List


class GARCH11:
    """
    GARCH(1,1) model for intra-session volatility forecasting.

    σ²_t = ω + α * r²_{t-1} + β * σ²_{t-1}

    Typical CFD parameters (pre-calibrated defaults):
      omega=1e-6, alpha=0.1, beta=0.85

    Call `.forecast(last_return)` once per new bar to get the next-bar
    volatility estimate.  Feed this value directly to GBM.sigma.
    """
    def __init__(self, omega: float = 1e-6, alpha: float = 0.1, beta: float = 0.85):
        self.omega = omega
        self.alpha = alpha
        self.beta = beta
        self._last_vol: float = 0.001  # sensible starting value (~0.1% daily vol)

    def forecast(self, last_return: float) -> float:
        """
        Update and return next-bar volatility estimate.

        Args:
            last_return: Most recent log-return (e.g. np.log(close_t / close_{t-1})).

        Returns:
            Predicted volatility σ_t (same units as last_return).
        """
        next_vol_sq = (
            self.omega
            + self.alpha * (last_return ** 2)
            + self.beta * (self._last_vol ** 2)
        )
        self._last_vol = float(np.sqrt(max(next_vol_sq, 1e-12)))
        return self._last_vol

    @property
    def last_vol(self) -> float:
        """Returns the most recently forecasted volatility without updating."""
        return self._last_vol


class FourierCycleDetector:
    """
    Extracts dominant session-cycle frequencies from return series via FFT.

    Use this to detect recurring cycle lengths (e.g. London open at 8h,
    NY open at 14h) in the price data to improve regime classification.
    """
    @staticmethod
    def detect_cycles(data: np.ndarray, top_k: int = 3) -> List[float]:
        """
        Returns the top-k dominant frequencies (as cycles-per-bar).

        Args:
            data: 1-D array of returns or prices.
            top_k: How many dominant frequencies to return.

        Returns:
            List of frequencies in cycles-per-bar (convert to period via 1/f).
        """
        fft_values = np.fft.fft(data)
        frequencies = np.fft.fftfreq(len(data))

        # Power spectrum on positive frequencies only
        pos_mask = frequencies > 0
        power = np.abs(fft_values) ** 2
        indices = np.argsort(power[pos_mask])[::-1]
        top_freqs = frequencies[pos_mask][indices[:top_k]]

        return top_freqs.tolist()


class ARIMA:
    """
    Simplified ARIMA(p, 0, q) rolling forecast for price-change prediction.

    Not used in the critical path — available for experimental
    signal overlays on the SMC scenario engine.
    """
    def __init__(self, ar_coeffs: np.ndarray, ma_coeffs: np.ndarray):
        self.ar = np.asarray(ar_coeffs, dtype=float)
        self.ma = np.asarray(ma_coeffs, dtype=float)

    def predict(self, history: np.ndarray, errors: np.ndarray) -> float:
        ar_val = float(np.sum(history[-len(self.ar):][::-1] * self.ar))
        ma_val = float(np.sum(errors[-len(self.ma):][::-1] * self.ma))
        return ar_val + ma_val
