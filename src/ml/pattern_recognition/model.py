"""
Pattern Recognizer (Phase 5B).

Port from coding-strategy-main/src/ml/pattern_recognition/model.py,
adapted to work with the SMC platform's TradeCandidate dataclass
(no `entry_zone` attribute — uses `entry_price` from TradeCandidate).

Pattern labels and probability boosts:
  MATURE_CONSOLIDATION_BREAKOUT_PENDING  → +0.08 if SMC scenario = range_mean_reversion
  STRONG_SMC_BULLISH_REVERSAL           → +0.10 if SMC scenario = liquidity_sweep_reversal
  STRONG_SMC_BEARISH_REVERSAL           → +0.10 if SMC scenario = liquidity_sweep_reversal (short)
  VOLATILE_SHAKE_OUT                    → no boost (neutral)
  MARKET_STRUCTURE_SHIFT                → no boost (neutral)

Usage:
    pr = PatternRecognizer()
    result = pr.calculate_score(candidate, price_window, levels)
    # Then in MetaModel blending:
    final_prob += pr.get_probability_boost(result["label"], candidate.scenario_type)
"""
import numpy as np
from typing import List, Dict, Any

from src.data.contracts import TradeCandidate


class PatternRecognizer:
    """
    Spatial + temporal pattern scorer for SMC signals.
    Uses variance, momentum, and reversal heuristics to label the
    30-bar price window around each signal.

    Labels → Probability boosts applied AFTER MetaModel blending:
      MATURE_CONSOLIDATION_BREAKOUT_PENDING + range_mean_reversion → +0.08
      STRONG_SMC_BULLISH_REVERSAL + liquidity_sweep_reversal (long) → +0.10
      STRONG_SMC_BEARISH_REVERSAL + liquidity_sweep_reversal (short)→ +0.10
    """

    # ── Scenario × Label boost table ─────────────────────────────────────────
    BOOST_TABLE: Dict[tuple, float] = {
        ("range_mean_reversion",      "MATURE_CONSOLIDATION_BREAKOUT_PENDING"): +0.08,
        ("liquidity_sweep_reversal",  "STRONG_SMC_BULLISH_REVERSAL"):           +0.10,
        ("liquidity_sweep_reversal",  "STRONG_SMC_BEARISH_REVERSAL"):           +0.10,
    }

    def __init__(self):
        self.is_ready = True

    def calculate_score(
        self,
        candidate: TradeCandidate,
        price_window: List[float],
        levels: Dict[str, float] = None,
    ) -> Dict[str, Any]:
        """
        Score the 30-bar price window around the signal.

        Args:
            candidate    : TradeCandidate from ScenarioEngine.
            price_window : List of close prices (up to 30 bars).
            levels       : Optional dict of price levels {"entry", "sl", "tp"}.

        Returns:
            dict with keys: probability, label, features.
        """
        if levels is None:
            levels = {}

        if len(price_window) < 15:
            return {"probability": 0.5, "label": "INSUFFICIENT_DATA", "features": {}}

        prices = np.array(price_window, dtype=float)
        norm_prices = (prices - np.min(prices)) / (np.max(prices) - np.min(prices) + 1e-9)

        # ── 1. Ranging / Consolidation Detection ─────────────────────────────
        recent = prices[-10:]
        std_recent = float(np.std(recent))
        avg_price  = float(np.mean(recent))
        cv = std_recent / avg_price if avg_price > 0 else 0.0
        is_ranging = cv < 0.001

        # ── 2. Level Touch Count ──────────────────────────────────────────────
        entry_level = candidate.entry_price
        touches = int(np.sum(np.abs(recent - entry_level) / entry_level < 0.0005))

        # ── 3. V-Shape / Reversal Scoring ────────────────────────────────────
        reversal_score = 0.0
        if len(norm_prices) >= 8:
            if norm_prices[-1] > norm_prices[-3] and norm_prices[-5] < norm_prices[-8]:
                reversal_score = 0.8

        # ── 4. Momentum ───────────────────────────────────────────────────────
        if len(price_window) >= 10 and price_window[-10] != 0:
            momentum = (price_window[-1] - price_window[-10]) / price_window[-10]
        else:
            momentum = 0.0

        # ── 5. Base Probability ───────────────────────────────────────────────
        base_prob = 0.5

        if is_ranging:
            # In consolidation: price often continues with momentum
            if candidate.side == 1:   # Long
                base_prob += 0.10 + 0.05 * touches
                if momentum > 0:
                    base_prob += 0.10
            else:                     # Short
                base_prob -= 0.10 + 0.05 * touches
                if momentum < 0:
                    base_prob -= 0.10
        else:
            # Reversal context
            if candidate.side == 1:
                base_prob += reversal_score * 0.20 + momentum * 5.0
            else:
                base_prob -= reversal_score * 0.20 + momentum * 5.0

        prob = float(np.clip(base_prob, 0.01, 0.99))
        label = self._derive_label(prob, reversal_score, is_ranging, touches)

        return {
            "probability": prob,
            "label": label,
            "features": {
                "reversal_score":  float(reversal_score),
                "is_ranging":      bool(is_ranging),
                "level_touches":   touches,
                "volatility_cv":   float(cv),
                "momentum":        float(momentum),
            },
        }

    def get_probability_boost(self, label: str, scenario_type: str) -> float:
        """
        Return the additive probability boost for a (scenario, pattern) pair.
        Returns 0.0 if no entry in BOOST_TABLE.
        """
        return self.BOOST_TABLE.get((scenario_type, label), 0.0)

    def _derive_label(
        self,
        prob: float,
        reversal_score: float,
        is_ranging: bool,
        touches: int,
    ) -> str:
        if is_ranging:
            if touches > 3:
                return "MATURE_CONSOLIDATION_BREAKOUT_PENDING"
            return "LEVEL_ACCUMULATION"
        if prob > 0.80:
            return "STRONG_SMC_BULLISH_REVERSAL"
        if prob < 0.20:
            return "STRONG_SMC_BEARISH_REVERSAL"
        if reversal_score > 0.70:
            return "VOLATILE_SHAKE_OUT"
        return "MARKET_STRUCTURE_SHIFT"
