# Research & Analytics Module (`src/research`)

The `research` module provides the tools required for strategy optimization, performance attribution, and quantitative tracking. It is designed to turn backtest data into actionable insights for the **Ruggedized Quant v2.0** roadmap.

## 🏗️ Structure

The module is divided into two sub-domains:
1.  **Optimization**: Bayesian parameter tuning using Optuna.
2.  **Tracking**: Metrics calculation and factor-based trade attribution.

---

## 📂 File Breakdown

### 1. `optimization/bayesian_engine.py` — Parameter Tuning
*The `BayesianOptimizationEngine` finds the optimal configurations for the SMC engine.*

*   **TPE Search**: Uses the Tree-structured Parzen Estimator (TPE) via **Optuna** to maximize strategy performance.
*   **Calmar Ratio Focus**: The default objective is maximizing the Calmar Ratio (PnL / Max Drawdown), prioritizing robustness over raw profit.
*   **Cross-Validation**: Implements a "Purged K-Fold" style split during optimization to avoid overfitting to specific market regimes.
*   **SMC Search Space**: Includes pre-defined tuning ranges for FVG gap thresholds, Order Block body percentages, and displacement confirmation levels.

### 2. `tracking/factor_engine.py` — Performance Attribution
*The `FactorEngine` class breaks down strategy performance into granular dimensions.*

*   **Scenario Attribution**: Identifies which SMC setups (e.g., Liquidity Sweeps vs. Range Mean Reversion) are the most profitable.
*   **Session Analytics**: Analyzes performance by trading session (London, NY, Asian, Overlaps).
*   **Efficiency Metrics**: Calculates Win%, Average RR, and Information Coefficient (IC) per dimension.

### 3. `tracking/metrics.py` — Quantitative Core
*A collection of standardized mathematical functions for performance evaluation.*

*   **`calculate_sharpe`**: Annualized Sharpe ratio based on the trade return series.
*   **`calculate_max_drawdown`**: Determines the peak-to-trough decline of the equity curve.
*   **`PerformanceTracker`**: A helper class that aggregates trade results and computes a comprehensive metrics summary.

---

## 🔗 Integration with Larger Project

*   **Backtester**: The `BayesianOptimizationEngine` wraps the `BacktestEngine` to run thousands of simulations during a tuning session.
*   **Math Engine**: Uses stable mathematical logic to ensure metric consistency across the platform.
*   **RL Module**: Attribution data from `FactorEngine` helps identify which scenarios should be prioritized for RL-based execution training.
