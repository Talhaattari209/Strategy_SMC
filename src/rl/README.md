# Reinforcement Learning & Optimization Module (`src/rl`)

This module implements the **Phase 6: Multi-Stage Optimization Pipeline** of the Ruggedized Quant v2.0 platform. It transitions the system from static rule-based trading to dynamic, self-optimizing execution using Bayesian Optimization (BO), Machine Learning (ML) surrogates, and Reinforcement Learning (RL) agents.

## 🏗️ The 3-Stage Pipeline (BO → ML → RL)

The module orchestrates a sophisticated workflow to ensure strategy robustness and execution efficiency:

1.  **Bayesian Optimization (BO)**: Searches the high-dimensional parameter space of a strategy to find candidates with the best historical Sharpe ratios.
2.  **ML Scorer**: Filters the BO candidates using a Random Forest surrogate model to identify "robust" configurations that aren't just overfitted to a specific noise window.
3.  **Reinforcement Learning (RL)**: Trains a PPO (Proximal Policy Optimization) agent to manage trade execution (entry/exit timing, partials, scaling) for the best-performing strategy configurations.

---

## 📂 File Breakdown

### 1. `orchestrator.py` — Pipeline Coordinator
*The central hub that executes the 3-way split (Train/Test/Live) and coordinates the optimization stages.*

*   **`OptimizationOrchestrator`**:
    *   `run_full_optimization(df, strategy_class)`: The main entry point. It splits data into Train (50%), Test (20%), and Live (30%) segments. It then runs BO, trains the ML Scorer, trains the RL agent, validates on Test data, and finally runs a "Simulated Live" session on the hold-out 30% segment.
    *   Generates a `live_trading_*.md` log to document simulation results.

### 2. `bo_optimizer.py` — Static Parameter Search
*Handles the heavy lifting of finding the best static strategy parameters (e.g., ATR multipliers, period lengths).*

*   **`BayesianOptimizer`**:
    *   `run(n_trials)`: Uses **Optuna** (TPE sampler) to maximize a strategy's Sharpe ratio.
    *   If Optuna is unavailable, it automatically falls back to a seeded random search.
    *   Stores every trial result for the ML Scorer to learn from.

### 3. `ml_scorer.py` — Robustness Filtering
*Uses machine learning to identify strategy configurations that are likely to generalize to new data.*

*   **`MLScorer`**:
    *   `train_surrogate(historical_runs)`: Trains a **Random Forest Regressor** on the BO trials to learn the relationship between parameters and performance.
    *   `score_results(results)`: Ranks strategy candidates by their "robustness score" (predicted Sharpe), filtering out lucky outliers.

### 4. `execution_env.py` — Trade Management Environment
*A Gymnasium-compatible environment that represents a single trade's lifecycle.*

*   **`ExecutionEnv`**:
    *   **Action Space**: 6 Discrete actions (Hold, Enter, Partial Exit 25%, Move SL to Break-even, Scale In 50%, Full Close).
    *   **Observation Space**: A 15-feature vector including price relative to entry, trade age, PnL, volatility, and Math Engine features (Kalman velocity, GARCH vol, Hurst exponent, and MC Edge).
    *   **Reward Function**: Implements Phase 6 **Kelly-based logarithmic growth**, rewarding the agent for maximizing capital growth rather than just raw PnL.

### 5. `rl_agent.py` — Policy Optimizer
*The RL Agent that learns how to trade.*

*   **`RLOptimizer`**:
    *   `train(total_timesteps)`: Uses **Stable Baselines 3 (PPO)** to learn an execution policy within the `ExecutionEnv`.
    *   `predict(observation)`: Given a market state, returns the optimal `RLAction`.

### 6. `models.py` — Data Schemas
*Defines the structure for configurations and optimization results using Pydantic.*

*   `ParameterSpace`: Defines bounds (low/high) and types (int/float/categorical) for search.
*   `StrategyConfig`: Holds names, symbols, and parameters.
*   `OptimizationResult`: Records metrics (Sharpe, PnL) and the generated robustness score.
*   `RLAction`: Standardized output for the RL agent's decisions.

---

## 🔗 Integration with Larger Project

*   **Data Layer**: Consumes `Candle` and `TradeCandidate` contracts from `src.data.contracts`.
*   **Math Engine**: The `ExecutionEnv` pulls advanced features (GARCH, Kalman) from `src.core.math_engine` to provide the RL agent with "deep" market context.
*   **Backtester**: The `orchestrator` calls the main backtesting loop (via `run_optimizer.py`) thousands of times during the BO phase to evaluate candidates.
*   **Execution**: The final trained `RLOptimizer` is intended to sit between the MetaModel and the Broker, fine-tuning the exact moment of entry and exit for every trade.
