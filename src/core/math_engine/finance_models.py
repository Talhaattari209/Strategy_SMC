"""
Finance Models: Kelly Criterion, Merton Jump Diffusion, Expectancy, Fama-French.

Provides:
  - KellyCriterion      : optimal position-size fraction (max log-wealth growth)
  - MertonJumpDiffusion : price simulation with jump risk (weekend gaps, earnings)
  - ExpectancyCalculator: risk-neutral edge at SMC levels
  - TechnicalFamaFrench : factor attribution (Momentum, Vol, Volume, Session)

Integration:
  - RL `execution_env.py` reward → Kelly-based log-growth instead of raw PnL.
  - Risk engine `get_position_sizing()` → KellyCriterion replaces fixed 1% rule.
  - Backtester gap handler → MertonJumpDiffusion simulates realistic gap fills.
  - Research `factor_engine.py` → TechnicalFamaFrench provides return attribution.
"""
import numpy as np
from scipy.stats import norm
from typing import Optional


class KellyCriterion:
    """
    Optimal position sizing for CFD/stock accounts to maximise long-term
    log-wealth growth (Kelly's formula adapted for finite RR ratios).

    Formula:
        f* = (p * (b + 1) - 1) / b

    where p = win probability (from MetaModel), b = RR ratio.

    We always cap at `fraction_cap` and optionally use Half-Kelly for safety.
    """
    @staticmethod
    def calculate_fraction(
        win_prob: float,
        rr: float,
        fraction_cap: float = 0.20,
        use_half_kelly: bool = True,
    ) -> float:
        """
        Args:
            win_prob    : Estimated probability of trade success (MetaModel output).
            rr          : Reward-to-risk ratio of the trade.
            fraction_cap: Hard cap on fraction (default 20% of equity).
            use_half_kelly: If True, returns f*/2 to reduce volatility of outcomes.

        Returns:
            Kelly fraction in [0, fraction_cap].  Multiply by equity to get $ risk.
        """
        if rr <= 0 or win_prob <= 0 or win_prob >= 1:
            return 0.0

        k_fraction = (win_prob * (rr + 1) - 1) / rr

        if use_half_kelly:
            k_fraction *= 0.5

        return float(max(0.0, min(k_fraction, fraction_cap)))

    @staticmethod
    def to_lot_size(
        kelly_fraction: float,
        equity: float,
        stop_dist_pts: float,
        point_value: float,
        min_lot: float = 0.01,
        lot_step: float = 0.01,
    ) -> float:
        """
        Convert Kelly fraction → number of lots.

        Args:
            kelly_fraction  : Output of calculate_fraction().
            equity          : Current account equity in base currency.
            stop_dist_pts   : SL distance in price points.
            point_value     : $ value per 1-point move per 1 lot.
            min_lot / lot_step: Broker constraints.

        Returns:
            Rounded lot size satisfying broker constraints.
        """
        risk_amount = kelly_fraction * equity
        if stop_dist_pts <= 0 or point_value <= 0:
            return min_lot
        raw_lots = risk_amount / (stop_dist_pts * point_value)
        rounded = max(min_lot, round(raw_lots / lot_step) * lot_step)
        return float(rounded)


class MertonJumpDiffusion:
    """
    State-of-the-art CFD/spot price model that adds Poisson jump risk to GBM.
    Captures weekend gaps, flash crashes, and earnings surprises that
    plain Black-Scholes ignores.

    Parameters:
      mu       : Drift (annualised log-return expected value)
      sigma    : Diffusion volatility (from GARCH)
      lambda_j : Jump intensity (average jumps per year, e.g. 5.0 for FX)
      mu_j     : Mean log-jump size (e.g. -0.01 for slight negative bias)
      sigma_j  : Jump-size std dev
    """
    @staticmethod
    def simulate_path(
        S0: float,
        T: float,
        mu: float,
        sigma: float,
        lambda_j: float,
        mu_j: float,
        sigma_j: float,
        steps: int = 100,
    ) -> np.ndarray:
        """
        Simulates a single price path over T years with `steps` increments.

        Returns:
            np.ndarray of length (steps + 1) starting at S0.
        """
        dt = T / steps
        path = np.zeros(steps + 1)
        path[0] = S0

        for t in range(1, steps + 1):
            # Diffusion component
            z_d = np.random.normal(0.0, 1.0)
            # Jump component (Poisson arrivals)
            n_jumps = np.random.poisson(lambda_j * dt)
            jump_component = 0.0
            if n_jumps > 0:
                jump_component = float(np.sum(np.random.normal(mu_j, sigma_j, n_jumps)))

            path[t] = path[t - 1] * np.exp(
                (mu - 0.5 * sigma ** 2) * dt
                + sigma * np.sqrt(dt) * z_d
                + jump_component
            )
        return path


class ExpectancyCalculator:
    """
    Determines the 'Risk-Neutral Edge' at an SMC level.

    Edge = P(Win) * RR - P(Loss) * 1 - costs

    A positive expectancy (> 0) is the minimum bar for taking a trade.
    The MetaModel probability gate (> 0.62) implicitly satisfies this for RR >= 2.
    """
    @staticmethod
    def calculate(
        win_prob: float,
        rr: float,
        commission: float = 0.0001,
    ) -> float:
        """
        Args:
            win_prob   : Probability of hitting TP (MetaModel output).
            rr         : Reward-to-risk ratio.
            commission : Round-trip cost as a fraction of 1R (default = 1 pip on 1R).

        Returns:
            Expected return per unit of risk.  Must be > 0 to pass the edge gate.
        """
        return float((win_prob * rr) - (1.0 - win_prob) - commission)

    @staticmethod
    def min_win_rate_for_rr(rr: float, commission: float = 0.0001) -> float:
        """
        Returns the breakeven win rate for a given RR and commission.
        Useful for setting the MetaModel probability gate per scenario.
        """
        return float((1.0 + commission) / (1.0 + rr))


class TechnicalFamaFrench:
    """
    Factor model for SMC trade-return attribution.
    Factors: [Momentum, Volatility, Volume, Session]

    Use after backtesting to understand *why* certain SMC scenarios
    perform well or poorly (e.g. high session factor → only works in London).
    """
    FACTOR_NAMES = ["momentum", "volatility", "volume", "session"]

    def __init__(self):
        self.betas: Optional[np.ndarray] = None

    def estimate_factors(self, returns: np.ndarray, factors: np.ndarray) -> "TechnicalFamaFrench":
        """
        OLS regression of trade returns on factor matrix.

        Args:
            returns: 1-D array of per-trade returns (RR achieved).
            factors: 2-D array (n_trades × 4) of [Mom, Vol, Volm, Sess].

        Returns:
            self (for chaining).
        """
        from .linear_algebra import OLSRegression
        model = OLSRegression()
        model.fit(factors, returns)
        self.betas = model.beta[1:]  # Strip intercept
        return self

    def attribution_report(self) -> dict:
        """Returns a dict mapping factor names to their beta coefficients."""
        if self.betas is None:
            raise RuntimeError("Call estimate_factors() first.")
        return dict(zip(self.FACTOR_NAMES, self.betas.tolist()))
