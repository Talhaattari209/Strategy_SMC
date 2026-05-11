"""
Stochastic Processes for price path simulation.

Provides:
  - MonteCarloEngine : vectorised multi-path simulator
  - GeometricBrownianMotion (GBM) : standard log-normal price model
  - OrnsteinUhlenbeck (OU) : mean-reverting spread/vol process

These feed the MetaModel's Monte Carlo edge estimator and the RL reward
function's Kelly sizing step.
"""
import numpy as np
from typing import Callable


class MonteCarloEngine:
    """
    Simulates price paths for probability estimation.
    Uses broadcasting to keep the inner loop in NumPy rather than Python.
    """
    def __init__(self, n_paths: int = 1000):
        self.n_paths = n_paths

    def simulate(
        self,
        start_price: float,
        steps: int,
        dt: float,
        process_func: Callable[[np.ndarray, float], np.ndarray],
    ) -> np.ndarray:
        """
        Returns array of shape (n_paths, steps).

        Args:
            start_price: Initial price S_0.
            steps: Number of time steps to simulate.
            dt: Time delta per step (e.g. 1/252 for daily).
            process_func: Callable(prices_t, dt) -> prices_{t+1}.
        """
        paths = np.zeros((self.n_paths, steps))
        paths[:, 0] = start_price

        for t in range(1, steps):
            paths[:, t] = process_func(paths[:, t - 1], dt)

        return paths


class GeometricBrownianMotion:
    """
    Standard log-normal price model: dS = mu*S*dt + sigma*S*dW.

    Used to simulate the expected outcome distribution of an SMC trade
    candidate given a trend drift and GARCH-estimated volatility.
    """
    def __init__(self, mu: float, sigma: float):
        self.mu = mu
        self.sigma = sigma

    def next_step(self, s: np.ndarray, dt: float) -> np.ndarray:
        dw = np.random.normal(0, np.sqrt(dt), size=s.shape)
        return s * np.exp((self.mu - 0.5 * self.sigma ** 2) * dt + self.sigma * dw)


class OrnsteinUhlenbeck:
    """
    Mean-reverting process: dX = theta*(mu - X)*dt + sigma*dW.

    Useful for modelling spread behaviour in range/mean-reversion SMC setups
    and for the RL agent's volatility state features.
    """
    def __init__(self, theta: float, mu: float, sigma: float):
        self.theta = theta
        self.mu = mu
        self.sigma = sigma

    def next_step(self, x: np.ndarray, dt: float) -> np.ndarray:
        dw = np.random.normal(0, np.sqrt(dt), size=x.shape)
        return x + self.theta * (self.mu - x) * dt + self.sigma * dw
