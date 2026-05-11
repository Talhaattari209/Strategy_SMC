# Repo Guide: FinRL (`Fin-RL/FinRL-master`)

## What this repo is useful for
- A mature reference for RL trading pipeline structure (train, test, trade stages).
- Good examples of environment-agent separation and baseline algorithm integration.
- Useful patterns for data preprocessing and benchmark-style evaluations.

## How it helps the `Master_prompt.md` objective
- Use it as a reference when building `src/rl/` (`env.py`, `state.py`, `actions.py`, `reward.py`, `rollout.py`).
- Borrow evaluation discipline for your `src/backtest/` metrics and experiment tracking.
- Reuse the time-based split mindset (train/validation/test) for your meta-labeling pipeline in `src/ml/`.

## Best extraction targets
- Environment lifecycle ideas from `finrl/meta/env_*`.
- Agent training orchestration ideas from `finrl/agents/*`.
- Pipeline structure ideas from `train.py`, `test.py`, `trade.py`.

## Adaptation rules for your architecture
- Keep your deterministic SMC engine as the source of truth (as required in `Master_prompt.md`).
- Do not let RL produce directional alpha directly; RL must only optimize execution.
- Wrap any borrowed logic behind your own typed contracts (`TradeCandidate`, `Trade`, `RLState`, `RLAction`).

## Risks and limits
- FinRL is a broad educational framework, not SMC-specific.
- Some environments and assumptions are equity-centric, not FX/MT5-first.
- Avoid direct copy-paste; use it as a design pattern source.
