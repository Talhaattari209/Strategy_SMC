# Execution-aware Labeling

Labeling is the foundation of the meta-labeling pipeline. We use a strictly causal approach.

## Triple-Barrier Method

Every trade candidate is labeled based on future price action across three barriers:
1.  **Profit Target (Upper/Lower)**: A horizontal barrier at the TP level.
2.  **Stop Loss (Lower/Upper)**: A horizontal barrier at the SL level.
3.  **Time Limit (Vertical)**: A time-based barrier (e.g., 100 bars).

## Label Types

- **Binary Label**: 1 if TP hit first, 0 otherwise.
- **RR Bucket**: The actual risk-reward realized (e.g., -1.0, 0.5, 2.5).
- **Drawdown Bucket**: The maximum adverse excursion (MAE) experienced before the trade closed.
- **Execution Quality**: A comparison between the rule-engine's theoretical entry and the RL-agent's optimized entry.

## Causal Integrity

- Labels are only generated *after* a backtest pass or a live trade completes.
- Features for a candidate at time `T` never contain information from `T+1`.
- The dataset builder ensures that overlapping trades do not lead to information leakage in the feature set.
