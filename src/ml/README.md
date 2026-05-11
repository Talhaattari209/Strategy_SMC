# Machine Learning Module (`src/ml`)

The `ml` module provides the probabilistic gating and pattern recognition layers for the **Ruggedized Quant v2.0** platform. It ensures that only trades with a high statistical "edge" reach the execution stage.

## 🏗️ Architecture

The module is structured into three primary components:

1.  **Meta-Labeling Pipeline**: A multi-step classifier that acts as a gatekeeper for SMC signals.
2.  **Pattern Recognition**: A heuristic-based system that identifies specific price-action patterns around signal areas.
3.  **Training Infrastructure**: Automated walk-forward validation and model persistence.

---

## 📂 File Breakdown

### 1. `meta_labeling/model.py` — The Gatekeeper
*The `MetaModel` class implements a 5-step probabilistic pipeline.*

*   **Step 1: GARCH Forecast**: Predicts next-bar volatility.
*   **Step 2: Monte Carlo Edge**: Runs 500-path simulations using GBM to estimate trade success probability.
*   **Step 3: RandomForest Prediction**: A walk-forward trained classifier providing a data-driven probability.
*   **Step 4: Contextual Calibration**: Applies heuristic bonuses/penalties based on session overlaps, zone freshness, and HTF confluence.
*   **Step 5: Blended Probability**: Computes a weighted average: `0.4*RF + 0.4*MC + 0.2*Heuristic`.
*   **The Gate**: Signals are rejected if the final probability is **< 0.62**.

### 2. `pattern_recognition/model.py` — Spatial Scorer
*The `PatternRecognizer` class analyzes the 30-bar price window around a signal.*

*   **Pattern Labeling**: Identifies states like `MATURE_CONSOLIDATION_BREAKOUT_PENDING` or `STRONG_SMC_BULLISH_REVERSAL`.
*   **Probability Boosts**: Provides additive boosts to the `MetaModel` score if a specific pattern matches the SMC scenario type (e.g., +0.10 for a reversal pattern on a liquidity sweep).
*   **Features**: Calculates variance (CV), level touch counts, and V-shape reversal scores.

### 3. `pipeline.py` — Model Orchestrator
*The `MLPipeline` class manages the lifecycle of the meta-models.*

*   **Walk-Forward Training**: Uses `TimeSeriesSplit` to ensure models are validated on out-of-sample data, simulating real-world performance.
*   **Model Persistence**: Handles saving and loading models as `.joblib` files with timestamped versioning.
*   **Inference**: Provides high-level methods to predict success probabilities for new trade candidates.

---

## 🔗 Integration with Larger Project

*   **Core Engine**: The `MetaModel` pulls `GARCH11` and `MonteCarloEngine` from `src.core.math_engine`.
*   **Scenario Engine**: All SMC trade candidates generated in `src.scenarios` are passed to `MetaModel.predict()` before execution.
*   **Data Contracts**: Consumes the `TradeCandidate` dataclass for feature consistency.
*   **RL Module**: The probabilities generated here serve as key features for the `ExecutionEnv` observation vector in `src.rl`.
