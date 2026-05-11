# Regime Detection Module (`src/regime`)

The `regime` module is the "environmental sensor" of the platform. It classifies the current market state into one of several predefined regimes to ensure the system only uses trading strategies appropriate for the current volatility and trend context.

## 🏗️ Multi-Layer Classification Architecture

The `RegimeEngine` uses a three-layer approach to ensure high-confidence state detection:

1.  **Layer 1 — Technical Heuristics**: (Fast/Deterministic) Uses SMA, ATR, Bollinger Bands, and RSI to perform initial classification (Trending, Ranging, Volatile).
2.  **Layer 2 — Quantitative Cross-Validation**: Uses **Kalman Filters** (velocity/acceleration) and the **Hurst Exponent** (persistence) to verify if a trend is real or just noise.
3.  **Layer 3 — Probabilistic Validation**: Uses a **Hidden Markov Model (HMM)** with Viterbi decoding to identify the most likely sequence of hidden market states based on log-returns.

---

## 📂 File Breakdown

### 1. `engine.py` — The Regime Engine
*The core class that integrates technical, quantitative, and probabilistic logic.*

*   **`classify(candles)`**: The main entry point. Returns the `RegimeType` and a `signal_allowed` boolean.
*   **`RegimeType` Output**: Classifies market into:
    *   `TRENDING_BULL / TRENDING_BEAR`
    *   `RANGING / MEAN_REVERSION`
    *   `BREAKOUT / PULLBACK`
    *   `VOLATILE_UNSTABLE`
*   **The Signal-Pause Gate**: Implements a safety mechanism using the `BayesianUpdater`. If the probability of a regime change exceeds **70%**, it pauses all new signal generation for **3 bars** to prevent trading into a structural flip.
*   **Kalman-Hurst Cross-check**: Overrides technical indicators if quantitative features conflict (e.g., overriding "Trending" to "Mean Reversion" if Hurst < 0.45).

---

## 🔗 Integration with Larger Project

*   **Data Contracts**: Returns the standardized `RegimeType` enum defined in `src.data.contracts`.
*   **Math Engine**: Heavily utilizes `HiddenMarkovModel` and `BayesianUpdater` from `src.core.math_engine`.
*   **Scenario Engine**: Acts as a master filter. For example, the `ScenarioEngine` may only look for Liquidity Sweeps when the `RegimeEngine` confirms a `TRENDING` or `PULLBACK` state.
*   **Indicators**: Utilizes the `TrendModule` for efficient Kalman Filter calculations.
