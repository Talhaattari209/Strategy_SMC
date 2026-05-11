# Repo Guide: RL Forex LSTM (`RL-repos/RL-Forex-trader-LSTM-master`)

## What this repo is useful for
- A compact Forex-focused RL environment with action constraints and sparse reward logic.
- Shows practical action sequencing (`buy/hold/sell`) and position-state handling.
- Good reference for shaping RL observations from windowed OHLCV features.

## How it helps the `Master_prompt.md` objective
- Useful for implementing execution-action semantics in `src/rl/actions.py`.
- Helps with episode design for trade lifecycle transitions in `src/rl/env.py`.
- Useful reference for reward timing and delayed reward mechanics.

## Best extraction targets
- Environment mechanics in `TraderEnv.py`.
- Training loop orchestration in `deep_dqn_rl_trader.py`.
- Action validation and position management behavior.

## Adaptation rules for your architecture
- Extend action space to your required set (`enter`, `add`, `reduce`, `partial`, `move_stop`, etc.).
- Replace simplistic reward with your production-aware reward terms (drawdown, slippage, time penalties).
- Feed deterministic scenario/zone context into state so RL optimizes execution, not direction discovery.

## Risks and limits
- Small experimental repo; can overfit and lacks full production controls.
- Uses older stack conventions and simplified market assumptions.
- Must be upgraded for robust risk limits, multi-timeframe synchronization, and realistic fills.
