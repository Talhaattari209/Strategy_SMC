"""
Markov / Bayesian Regime Models.

Provides:
  - HiddenMarkovModel  : 4-state HMM with Viterbi decoding
      States → 0: Trending Up, 1: Trending Down, 2: Ranging, 3: High-Vol/Toxic
  - BayesianUpdater    : iterative Dirichlet posterior for regime probabilities
  - DiscreteMarkovChain: one-step regime-transition predictor

Integration with the SMC platform:
  - `RegimeEngine` calls `HMM.decode(returns)` to cross-validate the
    heuristic RegimeType from technical indicators.
  - `BayesianUpdater.update()` is called after each confirmed BOS/CHoCH
    to shift the regime prior toward the new structural state.
  - If `P(state_change) > 0.70`, the backtest loop pauses signal
    generation for 3 bars to avoid trading into a structural flip.
"""
import numpy as np
from typing import List


class HiddenMarkovModel:
    """
    4-state HMM for market regime detection via Viterbi algorithm.

    States:
      0 = Trending Up    (BOS + impulsive bullish structure)
      1 = Trending Down  (BOS + impulsive bearish structure)
      2 = Ranging        (EQH/EQL detected, no confirmed BOS)
      3 = High-Vol/Toxic (vol spike, avoid all signals)
    """
    def __init__(self, n_states: int = 4):
        self.n_states = n_states
        # Uniform initialisation — will be calibrated per asset during training
        self.transition_matrix = np.full((n_states, n_states), 1.0 / n_states)
        self.emission_params: List[dict] = [
            {"mean": 0.0, "std": 1.0} for _ in range(n_states)
        ]
        self.pi = np.full(n_states, 1.0 / n_states)

    def fit_emissions(self, state_returns: dict):
        """
        Calibrate Gaussian emission parameters from labelled return data.

        Args:
            state_returns: {state_int: np.ndarray_of_returns}
        """
        for state, returns in state_returns.items():
            arr = np.asarray(returns)
            self.emission_params[state] = {
                "mean": float(np.mean(arr)),
                "std": max(float(np.std(arr)), 1e-8),
            }

    def fit_transitions(self, state_sequence: np.ndarray):
        """
        Estimate transition matrix from a labelled state sequence using MLE.
        """
        counts = np.zeros((self.n_states, self.n_states))
        for t in range(len(state_sequence) - 1):
            counts[state_sequence[t], state_sequence[t + 1]] += 1
        row_sums = counts.sum(axis=1, keepdims=True)
        self.transition_matrix = np.where(row_sums > 0, counts / row_sums, 1.0 / self.n_states)

    def decode(self, observations: np.ndarray) -> np.ndarray:
        """
        Viterbi algorithm — returns the most likely hidden state sequence.

        Args:
            observations: 1-D array of log-returns.

        Returns:
            Integer array of length len(observations) with state indices.
        """
        T = len(observations)
        viterbi = np.zeros((T, self.n_states))
        backpointer = np.zeros((T, self.n_states), dtype=int)

        # Initialisation
        for s in range(self.n_states):
            viterbi[0, s] = self.pi[s] * self._emission_prob(observations[0], s)

        # Recursion
        for t in range(1, T):
            for s in range(self.n_states):
                probs = viterbi[t - 1, :] * self.transition_matrix[:, s] * self._emission_prob(observations[t], s)
                viterbi[t, s] = np.max(probs)
                backpointer[t, s] = int(np.argmax(probs))

        # Back-tracking
        path = np.zeros(T, dtype=int)
        path[-1] = int(np.argmax(viterbi[-1, :]))
        for t in range(T - 2, -1, -1):
            path[t] = backpointer[t + 1, path[t + 1]]

        return path

    def current_state_prob(self, observations: np.ndarray) -> np.ndarray:
        """
        Returns the probability distribution over states for the last observation.
        Useful for the `P(regime_change) > 0.70` gate in the backtest loop.
        """
        path = self.decode(observations)
        last_state = path[-1]
        return self.transition_matrix[last_state]

    def _emission_prob(self, x: float, state: int) -> float:
        p = self.emission_params[state]
        std = p["std"]
        mean = p["mean"]
        return (1.0 / (np.sqrt(2 * np.pi) * std)) * np.exp(-0.5 * ((x - mean) / std) ** 2)


class BayesianUpdater:
    """
    Iterative Dirichlet posterior update for regime probabilities.

    Called after each confirmed structural event (BOS, CHoCH) to
    progressively shift the regime prior without discarding history.
    """
    def __init__(self, prior: np.ndarray = None, n_states: int = 4):
        if prior is not None:
            self.prior = np.asarray(prior, dtype=float)
        else:
            self.prior = np.ones(n_states) / n_states
        self.alpha = np.ones(len(self.prior))  # Dirichlet concentration

    def update(self, observed_state: int) -> np.ndarray:
        """
        Update posterior given one new state observation.

        Returns:
            Updated posterior probability distribution over states.
        """
        self.alpha[observed_state] += 1
        self.prior = self.alpha / np.sum(self.alpha)
        return self.prior.copy()

    def p_regime_change(self, current_state: int) -> float:
        """
        Probability that the next state differs from current_state.
        Used for the signal-pause gate: if > 0.70, wait 3 bars.
        """
        return float(1.0 - self.prior[current_state])


class DiscreteMarkovChain:
    """
    One-step regime-transition predictor.
    Uses the fitted transition matrix from HiddenMarkovModel.
    """
    @staticmethod
    def predict_next(current_state: int, transition_matrix: np.ndarray) -> int:
        """Returns the most likely next state given the current one."""
        return int(np.argmax(transition_matrix[current_state, :]))

    @staticmethod
    def expected_duration(current_state: int, transition_matrix: np.ndarray) -> float:
        """
        Expected number of bars until a state transition.
        = 1 / (1 - P(stay in current state))
        """
        p_stay = transition_matrix[current_state, current_state]
        return 1.0 / max(1.0 - p_stay, 1e-8)
