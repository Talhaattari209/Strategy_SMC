# 🛡️ Ruggedized SMC Strategy Engine (v2.0)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MT5 Integration](https://img.shields.io/badge/Broker-MetaTrader_5-green.svg)](https://www.metatrader5.com/)
[![Framework](https://img.shields.io/badge/Architecture-Ruggedized_Quant-orange.svg)](#)

A high-fidelity, deterministic trading research and execution platform built on **Smart Money Concepts (SMC)**, liquidity analysis, and multi-timeframe market structure. This engine utilizes **Machine Learning** for meta-labeling (filtering) and **Reinforcement Learning** for execution optimization.

---

## 📖 Table of Contents
- [Core Philosophy](#-core-philosophy)
- [Under the Hood: Technical Architecture](#-under-the-hood-technical-architecture)
- [Technology Stack](#-technology-stack)
- [Folder-by-Folder Breakdown](#-folder-by-folder-breakdown)
- [Getting Started](#-getting-started)
- [Governance & Safety](#-governance--safety)

---

## 🎯 Core Philosophy

The engine follows a **"Deterministic First"** approach. Unlike "black-box" AI systems, our architecture ensures that every trade is rooted in a verifiable market structure event.
1.  **Deterministic Detection**: Pure rule-based logic identifies structural shifts (BOS/CHoCH) and zones (OB/FVG).
2.  **Statistical Validation**: Advanced filters (Kalman, Hurst) quantify momentum and persistence.
3.  **Meta-Labeling (AI Filter)**: A Machine Learning layer predicts the success probability of the deterministic setup, filtering out "low-edge" candidates.
4.  **RL Execution**: A Reinforcement Learning agent manages the active trade to maximize PnL through dynamic SL/TP adjustments.

---

## ⚙️ Under the Hood: Technical Architecture

### 1. Structural Intelligence (Market Model)
The system maps market structure using a fractal-based approach.
*   **Pivot Detection**: Uses customizable window periods to identify HH, HL, LH, and LL.
*   **Event Classification**: Detects **Break of Structure (BOS)** for trend continuation and **Change of Character (CHoCH)** for potential reversals.
*   **Displacement Analysis**: Validates structure breaks by calculating the "Displacement Ratio" (body size vs. wick size) to filter out fakeouts.

### 2. Zone Lifecycle & Liquidity Tracking
Zones are treated as **state machines**, not just price levels.
*   **State Transitions**: `Fresh` -> `Tapped` (touched but not filled) -> `Mitigated` (fully consumed) -> `Broken` (price closed through).
*   **Liquidity Intelligence**: Specifically tracks **Equal Highs/Lows (EQH/EQL)**, **Internal Range Liquidity (IRL)**, and **External Range Liquidity (ERL)**.
*   **MTF Precedence**: Higher timeframe zones (H4/D1) automatically create "Gravity Wells" that influence LTF execution logic.

### 3. Quantitative Persistence (The Math Layer)
Located in `src/indicators/`, this layer provides the "Alpha" before the ML even sees the trade:
*   **Kalman Trend Filter**: A 3-state Kalman filter tracking `[Position, Velocity, Acceleration]`. This allows the engine to detect when a trend is "exhausting" (decelerating) before it actually turns.
*   **Hurst Exponent**: Calculates the R/S ratio to distinguish between **Trending (H > 0.55)** and **Mean-Reverting (H < 0.45)** regimes.

### 4. Meta-Labeling & Pattern Recognition
Instead of predicting price, we predict the **validity of our own setups**.
*   **Random Forest Meta-Model**: Trained on historical SMC setup outcomes. Features include session timing, ADR expansion, displacement, and Kalman velocity.
*   **Pattern Recognizer**: A spatial heuristic engine that scores the 30-bar window around a signal for specific archetypes (e.g., `MATURE_CONSOLIDATION_BREAKOUT`, `VOLATILE_SHAKE_OUT`).

### 5. RL Execution Optimization
Active trades are handed over to a **PPO (Proximal Policy Optimization)** agent.
*   **Observation Space**: Includes PnL, Kalman state, distance to HTF zones, and time-until-session-close.
*   **Action Space**: `Hold`, `Move SL to BE`, `Trail SL`, `Close 50%`, `Close All`.

---

## 🛠️ Technology Stack

| Category | Technology | Usage |
| :--- | :--- | :--- |
| **Language** | Python 3.10+ | Core logic and research pipeline. |
| **Data Engine** | DuckDB / Pandas | High-speed feature storage and candle management. |
| **Broker Bridge** | MetaTrader 5 API | Real-time execution and multi-symbol data streaming. |
| **Machine Learning** | Scikit-learn / Joblib | Meta-labeling (Random Forest) and model serialization. |
| **Deep Learning** | Stable Baselines 3 | RL Agents (PPO) for execution management. |
| **Visualization** | Plotly / Streamlit | Strategy research and PnL attribution. |

---

## 📁 Folder-by-Folder Breakdown

### `src/` - The Core Engine

*   📂 **`market_model/` (Structural Mapping)**: Implements the `StructureEngine`. It identifies fractal pivots (HH, HL, LH, LL) and monitors for structural breaks. It distinguishes between **BOS** (trend continuation) and **CHoCH** (trend reversal) while calculating **Displacement** to filter out low-momentum fakeouts.
*   📂 **`zones/` (Lifecycle Management)**: Contains the `ZoneEngine`, which detects **Order Blocks (OB)** and **Fair Value Gaps (FVG)**. It tracks zones as state machines (`Fresh` -> `Tapped` -> `Mitigated` -> `Broken`), ensuring the engine only reacts to valid, unmitigated liquidity areas.
*   📂 **`scenarios/` (Setup Arbitration)**: The decision layer. It matches market structure events with zone states to identify specific **SMC Scenarios** (e.g., `liquidity_sweep_reversal`, `break_and_retest`). If confluences align, it generates a `TradeCandidate` object.
*   📂 **`indicators/` (Quantitative Analysis)**: A math-heavy module providing statistical filters. It uses a **Kalman Filter** to track price velocity/acceleration and the **Hurst Exponent** to classify the market regime (Trending vs. Mean-Reverting), ensuring the strategy adapts to changing dynamics.
*   📂 **`ml/` (Meta-Labeling & Filtering)**: Houses the `MetaModel` (Random Forest) and `PatternRecognizer`. This layer predicts the probability of success for each `TradeCandidate` based on 50+ scenario-aware features, effectively acting as an automated "Trade Auditor."
*   📂 **`rl/` (Execution Optimization)**: Implements Gymnasium-based environments where a **PPO Agent** learns to manage active trades. It optimizes entry timing and dynamically adjusts Stop-Loss and Take-Profit levels based on real-time volatility.
*   📂 **`backtest/` (Event-Driven Simulation)**: A high-fidelity, multi-timeframe synchronizer. It models realistic execution environment variables including spread, commission, slippage, and latency, ensuring backtest results are transferable to live markets.
*   📂 **`features/` (Feature Engineering)**: Responsible for extracting "Causal Features" for the ML models. It transforms raw price and structure data into meaningful inputs like "Session Momentum" and "Distance to HTF Liquidity."
*   📂 **`risk/` (Safety & Governance)**: The final gatekeeper. It enforces portfolio-level risk limits, maximum drawdown protection, and symbol-level "Cooldowns" to prevent emotional overtrading or excessive exposure.
*   📂 **`execution/` (MT5 Bridge)**: The production interface. It manages the connection to **MetaTrader 5**, handles order routing, monitors terminal heartbeats, and reconciles the engine's local state with the broker's actual positions.
*   📂 **`regime/` (Contextual Intelligence)**: Dynamically identifies the broader market context (e.g., "Trending Bullish," "Ranging," "High Volatility"). It uses Bayesian updates to signal when the strategy should switch between trend-following and mean-reversion logic.
*   📂 **`scoring/` (Confluence Logic)**: Aggregates multiple "Evidence Points" (e.g., sweep size, zone strength, session alignment) into a single deterministic score. This score is used to rank setups before they are passed to the ML meta-model.
*   📂 **`labels/` (Target Generation)**: Implements the **Triple Barrier Method** and other labeling techniques to create ground-truth targets for ML training. It determines if a trade was a "win," "loss," or "scratch" based on realistic exit logic.
*   📂 **`data/`**: Manages data ingestion and normalization from multiple sources (MT5, Yahoo Finance, DuckDB).
*   📂 **`utils/`**: Shared utilities for logging, time-conversion, and configuration management.

---

## 🚀 Getting Started

1.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```
2.  **Configure Environment**:
    Edit `src/config/default_config.yaml` to set your risk parameters and API keys.
3.  **Run Pipeline**:
    ```bash
    python scripts/run_full_pipeline.py
    ```

---

## 🛡️ Governance & Safety

*   **No Lookahead**: Feature extraction is strictly causal, validated via the `validate_phaseX.py` suites.
*   **Brier Score Monitoring**: We track the "calibration" of our ML meta-model. If the model becomes overconfident, the system triggers a "Model Retrain" event.
*   **MT5 Heartbeat**: The system monitors connection health. If the MT5 bridge drops, all active trades are moved to a "Protection State" (Hard SLs pushed to server).

---
*Built with the Ruggedized Quant Framework.*
