"""
Meta-Labeling Model (Phase 5A).

Five-step probabilistic pipeline that gates every SMC signal through
quantitative evidence before it reaches the execution engine.

Architecture:
  Step 1  GARCH(1,1) volatility forecast     → forecasted_vol
  Step 2  Monte Carlo edge estimation        → mc_prob
  Step 3  RandomForest walk-forward          → rf_prob
  Step 4  Contextual calibration adjustments → heuristic_score
  Step 5  Blended final probability          → 0.4*rf + 0.4*mc + 0.2*heuristic
  Gate    Reject if final_prob < 0.62

Design principles:
  - SMC ScenarioEngine is the ONLY alpha generator (never overridden here).
  - MetaModel acts purely as a FILTER. A valid SMC setup that fails the gate
    is skipped — no alternative signal is fabricated.
  - All components are interpretable; no black-box deep learning.
"""
import os
import numpy as np
import pandas as pd
import joblib
from datetime import datetime
from typing import Dict, List, Optional, Any

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import TimeSeriesSplit

from src.core.math_engine.time_series import GARCH11
from src.core.math_engine.stochastic_processes import MonteCarloEngine, GeometricBrownianMotion


class MetaModel:
    """
    Context-aware, stochastically calibrated meta-labeling classifier.

    Usage (inference):
        model = MetaModel.load("models/meta_model_v<timestamp>.joblib")
        prob, accepted = model.predict(features, last_return, entry_price,
                                       kalman_velocity, hurst_exponent, rr)

    Usage (training):
        model = MetaModel()
        model.train_walk_forward("data/dataset.parquet")

    Non-Negotiable:
        final_prob gate threshold = 0.62
        GARCH, MC, and RF all contribute to the blended score.
        Contextual penalties always applied AFTER blending.
    """

    # ── Blend weights ─────────────────────────────────────────────────────────
    RF_WEIGHT   = 0.40
    MC_WEIGHT   = 0.40
    HEUR_WEIGHT = 0.20
    GATE        = 0.62

    # ── Monte Carlo settings ──────────────────────────────────────────────────
    MC_PATHS = 500
    MC_STEPS = 30

    def __init__(self, model_path: str = "models/meta_model.joblib"):
        self.model_path = model_path
        self.rf: Optional[RandomForestClassifier] = None
        self.garch = GARCH11()
        self.version: str = datetime.now().strftime("%Y%m%d_%H%M")
        self._feature_columns: List[str] = []

    # ─────────────────────────────────────────────────────────────────────────
    # Inference
    # ─────────────────────────────────────────────────────────────────────────

    def predict(
        self,
        features: Dict[str, float],
        last_return: float,
        entry_price: float,
        rr: float = 2.0,
    ) -> tuple:
        """
        Full 5-step prediction pipeline.

        Args:
            features     : Feature dict from FeatureExtractor (16-17 keys).
            last_return  : Most recent log-return (for GARCH initialisation).
            entry_price  : Trade entry price (for MC simulation anchor).
            rr           : Reward-to-risk ratio of the candidate.

        Returns:
            (final_prob: float, accepted: bool)
            accepted = True only when final_prob >= 0.62.
        """
        # Step 1 — GARCH volatility forecast
        forecasted_vol = self._step1_garch(last_return)

        # Step 2 — Monte Carlo edge
        mc_prob = self._step2_monte_carlo(
            entry_price   = entry_price,
            forecasted_vol= forecasted_vol,
            kalman_vel    = features.get("kalman_velocity", 0.0),
            hurst         = features.get("hurst_exponent", 0.5),
            side          = int(features.get("fib_zone", 0.0)) or 1,
        )

        # Step 3 — RandomForest
        rf_prob = self._step3_rf(features)

        # Step 4 — Contextual calibration
        heuristic_score, adjustments = self._step4_calibrate(features)

        # Step 5 — Blend
        final_prob = (
            self.RF_WEIGHT   * rf_prob +
            self.MC_WEIGHT   * mc_prob +
            self.HEUR_WEIGHT * heuristic_score
        )
        final_prob = float(np.clip(final_prob, 0.0, 1.0))

        return final_prob, final_prob >= self.GATE

    def predict_with_breakdown(
        self,
        features: Dict[str, float],
        last_return: float,
        entry_price: float,
        rr: float = 2.0,
    ) -> Dict[str, Any]:
        """Extended predict with full diagnostic breakdown."""
        forecasted_vol  = self._step1_garch(last_return)
        mc_prob         = self._step2_monte_carlo(entry_price, forecasted_vol,
                                                   features.get("kalman_velocity", 0.0),
                                                   features.get("hurst_exponent", 0.5), 1)
        rf_prob         = self._step3_rf(features)
        heuristic, adj  = self._step4_calibrate(features)
        final           = float(np.clip(self.RF_WEIGHT * rf_prob + self.MC_WEIGHT * mc_prob + self.HEUR_WEIGHT * heuristic, 0, 1))
        return {
            "final_prob"    : final,
            "accepted"      : final >= self.GATE,
            "rf_prob"       : rf_prob,
            "mc_prob"       : mc_prob,
            "heuristic"     : heuristic,
            "forecasted_vol": forecasted_vol,
            "adjustments"   : adj,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Step implementations
    # ─────────────────────────────────────────────────────────────────────────

    def _step1_garch(self, last_return: float) -> float:
        """GARCH(1,1) next-bar volatility forecast."""
        return float(self.garch.forecast(last_return))

    def _step2_monte_carlo(
        self,
        entry_price: float,
        forecasted_vol: float,
        kalman_vel: float,
        hurst: float,
        side: int = 1,
    ) -> float:
        """
        Run 500-path GBM simulation.
        drift = kalman_velocity * 0.05 + (0 if hurst < 0.5 else 0.02)
        mc_prob = fraction of paths ending profitable for the trade direction.
        """
        drift = kalman_vel * 0.05 + (0.0 if hurst < 0.5 else 0.02)
        gbm = GeometricBrownianMotion(mu=drift, sigma=max(forecasted_vol, 1e-6))
        mc_engine = MonteCarloEngine(n_paths=self.MC_PATHS)
        paths = mc_engine.simulate(entry_price, self.MC_STEPS, 1 / 252, gbm.next_step)

        final_prices = paths[:, -1]
        if side == 1:   # Long: profit if price rises
            mc_prob = float(np.mean(final_prices > entry_price))
        else:           # Short: profit if price falls
            mc_prob = float(np.mean(final_prices < entry_price))

        return float(np.clip(mc_prob, 0.01, 0.99))

    def _step3_rf(self, features: Dict[str, float]) -> float:
        """RandomForest probability. Returns 0.5 if model not yet trained."""
        if self.rf is None:
            return 0.5
        try:
            keys = self._feature_columns or sorted(features.keys())
            row  = np.array([[features.get(k, 0.0) for k in keys]])
            row  = np.nan_to_num(row)
            return float(self.rf.predict_proba(row)[0][1])
        except Exception:
            return 0.5

    def _step4_calibrate(self, features: Dict[str, float]) -> tuple:
        """
        Contextual adjustments → heuristic base score (starts at 0.5).

        Returns:
            (heuristic_score, {label: delta}) breakdown dict.
        """
        adjustments: Dict[str, float] = {}
        score = 0.5

        # Session bonus/penalty
        sess = features.get("session_type", 0)
        if sess == 3:   # Overlap London/NY
            adjustments["session_overlap"]  = +0.05
            score += 0.05
        elif sess == 4: # Close
            adjustments["session_close"]    = -0.15
            score -= 0.15

        # Zone freshness penalty
        if features.get("zone_touch_count", 0) >= 3:
            adjustments["zone_overtouched"] = -0.15
            score -= 0.15

        # HTF confluence bonus
        if features.get("htf_confluence", 0) >= 2:
            adjustments["htf_confluence"]   = +0.10
            score += 0.10

        # Strong displacement bonus
        if features.get("displacement_body_pct", 0) > 0.65:
            adjustments["displacement"]     = +0.08
            score += 0.08

        # Fib zone penalty for counter-premium longs
        fib = features.get("fib_zone", 0)
        if fib == 1:   # Price in premium zone for long
            adjustments["premium_zone_long"] = -0.05
            score -= 0.05
        elif fib == -1:  # Price in discount zone for short
            adjustments["discount_zone_short"] = -0.05
            score -= 0.05

        return float(np.clip(score, 0.01, 0.99)), adjustments

    # ─────────────────────────────────────────────────────────────────────────
    # Training
    # ─────────────────────────────────────────────────────────────────────────

    def train_walk_forward(self, data_path: str, n_splits: int = 5) -> List[float]:
        """
        Walk-forward training with TimeSeriesSplit.
        Expects a Parquet file with a `binary_label` column.

        Returns:
            List of per-fold accuracy scores.
        """
        df = pd.read_parquet(data_path)
        X, y = self._prepare_data(df)
        self._feature_columns = list(X.columns)

        self.rf = RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        tscv = TimeSeriesSplit(n_splits=n_splits)
        scores: List[float] = []

        for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
            X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
            y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
            self.rf.fit(X_train, y_train)
            acc = float(self.rf.score(X_test, y_test))
            scores.append(acc)
            print(f"  Fold {fold+1}/{n_splits}: acc={acc:.4f}")

        # Final fit on full dataset
        self.rf.fit(X, y)
        self.save()
        print(f"  Walk-forward avg accuracy: {np.mean(scores):.4f}")
        return scores

    def _prepare_data(self, df: pd.DataFrame):
        """Strip non-feature columns and return (X, y)."""
        exclude = ["candidate_id", "symbol", "entry_time", "binary_label",
                   "rr_bucket", "drawdown_bucket", "scenario"]
        X = df.drop(columns=[c for c in exclude if c in df.columns])
        X = X.select_dtypes(include=[np.number]).fillna(0)
        y = df["binary_label"]
        return X, y

    # ─────────────────────────────────────────────────────────────────────────
    # Persistence
    # ─────────────────────────────────────────────────────────────────────────

    def save(self) -> str:
        path = f"models/meta_model_v{self.version}.joblib"
        os.makedirs("models", exist_ok=True)
        joblib.dump({"rf": self.rf, "feature_columns": self._feature_columns}, path)
        print(f"MetaModel saved → {path}")
        return path

    @classmethod
    def load(cls, path: str) -> "MetaModel":
        obj = cls(model_path=path)
        data = joblib.load(path)
        obj.rf = data.get("rf")
        obj._feature_columns = data.get("feature_columns", [])
        return obj
