# Math Engine (`src/core/math_engine`)

The `math_engine` is the quantitative foundation of the **Ruggedized Quant v2.0** trading platform. It provides the rigorous mathematical frameworks required for stochastic price simulation, market regime detection, optimal position sizing, and high-frequency microstructure modelling.

## 🏗️ Architectural Overview

The module is designed to bridge the gap between raw market data and actionable trading intelligence. It decomposes market complexity into several mathematical domains:

1.  **Regime Detection**: Using Hidden Markov Models and Bayesian logic to classify market states (Trending, Ranging, Toxic). (Taken from coding-strategy-main/src/core/math_engine/markov_bayesian.py)
2.  **Price Path Simulation**: Monte Carlo engines simulating GBM and Jump-Diffusion paths for edge estimation. (Taken from coding-strategy-main/src/core/math_engine/stochastic_processes.py)
3.  **Risk & Sizing**: Implementing the Kelly Criterion and Expectancy calculations for professional-grade capital management. (Taken from coding-strategy-main/src/core/math_engine/finance_models.py)
4.  **Time-Series Analysis**: Forecasting volatility via GARCH and detecting cycles via Fourier transforms. (Taken from coding-strategy-main/src/core/math_engine/time_series.py)
5.  **Linear Algebra Utilities**: Dimensionality reduction (PCA) and regression models (OLS) for feature engineering. (Taken from coding-strategy-main/src/core/math_engine/linear_algebra.py)

---

## 📂 Module Breakdown

### 1. `markov_bayesian.py` — Regime & State Logic
*Focus: Detecting the underlying "mood" of the market to filter out low-probability signals.*

*   **`HiddenMarkovModel`**: A 4-state HMM (Trending Up, Trending Down, Ranging, Toxic).
    *   `decode(observations)`: Uses the Viterbi algorithm to identify the most likely sequence of market regimes.
    *   `fit_emissions()` / `fit_transitions()`: Calibrates the model based on historical returns and labelled structural sequences.
*   **`BayesianUpdater`**: Implements a Dirichlet posterior update.
    *   `update(observed_state)`: Shifts the regime probability prior as new structural events (BOS/CHoCH) occur, ensuring the system adapts to structural flips without losing historical context.
*   **`DiscreteMarkovChain`**:
    *   `expected_duration()`: Predicts how many bars a regime is likely to last, helping the backtester avoid "trading into a wall."

### 2. `stochastic_processes.py` — Path Simulation
*Focus: Projecting future price distributions to estimate trade "Edge".*

*   **`MonteCarloEngine`**: A vectorised simulator that runs thousands of price paths in parallel using NumPy broadcasting.
*   **`GeometricBrownianMotion` (GBM)**: The standard model for log-normal price movement.
    *   `next_step()`: Feeds forecasted volatility (from GARCH) to simulate potential trade outcomes.
*   **`OrnsteinUhlenbeck` (OU)**: A mean-reverting process.
    *   Used for modelling spreads, mean-reverting SMC setups, and the RL agent's volatility state features.

### 3. `finance_models.py` — Risk, Sizing & Attribution
*Focus: Turning mathematical probabilities into lot sizes and performance insights.*

*   **`KellyCriterion`**:
    *   `calculate_fraction()`: Determines the optimal % of equity to risk based on MetaModel win probabilities and RR ratios. Supports "Half-Kelly" for safety.
    *   `to_lot_size()`: Converts the risk fraction into executable lot sizes, respecting broker constraints (min lots, steps).
*   **`MertonJumpDiffusion`**:
    *   `simulate_path()`: An advanced price model that adds "Poisson Jumps" to GBM. This is critical for simulating weekend gaps and "flash crashes" during backtesting.
*   **`ExpectancyCalculator`**:
    *   `calculate()`: Computes the "Risk-Neutral Edge" (Win% * RR - Loss%). Used as a hard gate for trade execution.
*   **`TechnicalFamaFrench`**:
    *   `estimate_factors()`: Uses OLS to attribute trade returns to factors like Momentum, Volatility, and Volume. Helps identify which "market conditions" the strategy truly exploits.

### 4. `time_series.py` — Volatility & Cycles
*Focus: Extracting predictive features from price history.*

*   **`GARCH11`**:
    *   `forecast(last_return)`: Provides next-bar volatility estimates. This is the primary input for the MetaModel's edge estimator and the RL agent's reward function.
*   **`FourierCycleDetector`**:
    *   `detect_cycles()`: Uses FFT (Fast Fourier Transform) to find dominant session frequencies (e.g., London/NY open cycles).
*   **`ARIMA`**: Simplified rolling price-change predictor for experimental signal overlays.

### 5. `linear_algebra.py` — Dimensionality & Stability
*Focus: Numerical foundations for feature extraction.*

*   **`PCAReducer`**:
    *   `fit_transform(X)`: Reduces the 17-feature SMC vector into a compressed 10-component vector, significantly improving the training efficiency of the MetaModel's Random Forest.
*   **`OLSRegression`**: High-performance OLS implementation using Moore-Penrose pseudo-inverse for maximum stability.
*   **`MatrixOps`**:
    *   `safe_inverse()`: A Cholesky-based inverse that falls back to pseudo-inverse if a matrix is near-singular.
    *   `orthogonalize()`: QR-based Gram-Schmidt for ensuring independent feature sets.

### 6. `stochastic_calculus.py` — Microstructure
*Focus: Deep-tier modelling of liquidity and execution.*

*   **`MicrostructureSDE`**: Models bid-ask spread decay and liquidity replenishment using OU processes.
*   **`GirsanovTransform`**: Used for measure changes in risk-neutral pricing and entry-optimisation.
*   **`MilsteinScheme`**: A higher-order SDE discretisation method for complex microstructure models where simple Euler-Maruyama is insufficient.

---

## 🔗 System Integration Flow

1.  **Feature Extraction**: `PCAReducer` compresses raw market data.
2.  **Regime Filter**: `HiddenMarkovModel` and `BayesianUpdater` determine if the current environment is "Tradeable."
3.  **Volatility Forecasting**: `GARCH11` provides the current risk landscape.
4.  **Edge Estimation**: `MonteCarloEngine` uses `GBM` or `MertonJumpDiffusion` (with GARCH vol) to simulate 1000 paths from an SMC entry level.
5.  **Execution & Sizing**: If `ExpectancyCalculator` passes, `KellyCriterion` determines the exact lot size for the `MetaModel` to execute.
6.  **Post-Trade Analysis**: `TechnicalFamaFrench` decomposes the trade result into factor exposures for continuous strategy improvement.
