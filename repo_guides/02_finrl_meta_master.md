# Repo Guide: FinRL-Meta (`Fin-RL/FinRL-Meta-master`)

## What this repo is useful for
- Strong reference for market environment design and benchmark construction.
- DataOps-oriented approach for ingestion, cleaning, feature preparation, and simulation.
- Multiple market environment templates you can adapt for execution-focused RL.

## How it helps the `Master_prompt.md` objective
- Directly supports building robust, causal datasets for `src/data/` and `src/features/`.
- Helps design realistic training environments for `src/rl/env.py`.
- Provides ideas for preventing leakage with strict train/test/trade segmentation.

## Best extraction targets
- Environment templates under `meta/env_*`.
- Data processing patterns under `meta/data_processors`.
- Pipeline concepts around training-testing-trading flow.

## Adaptation rules for your architecture
- Reframe environments around your deterministic candidate stream (from scenarios + scoring).
- Incorporate execution frictions (spread, slippage, partial fills, session transitions).
- Preserve your multi-timeframe SMC state machine semantics and feed them into RL state.

## Risks and limits
- Repo is generic RL market infra, not tailored to OB/FVG/BOS lifecycle semantics.
- Some benchmarks may not match MT5 tick/bar realities.
- Requires careful harmonization with your strict no-lookahead requirement.
