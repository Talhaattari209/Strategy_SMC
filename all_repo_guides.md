# Combined Repo Guides for `Master_prompt.md` Objective

This file consolidates all 7 repository guide files from `repo_guides/`.

---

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

---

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

---

# Repo Guide: QuantEdge (`QuantEdge-Quantitative-Trading-Platform-master`)

## What this repo is useful for
- End-to-end platform composition: UI, API, services, strategies, and tests.
- Practical backtesting and risk metric presentation patterns.
- Clear modular service boundaries that map well to production architecture goals.

## How it helps the `Master_prompt.md` objective
- Useful as a blueprint for exposing your engine through scripts and service layers.
- Helps design reporting/output modules for `src/backtest/report.py` and `metrics.py`.
- Offers practical structuring ideas for integrating data, strategy logic, and execution gateways.

## Best extraction targets
- Service layering in `services/` and route orchestration in `api/routes/`.
- Strategy abstraction concepts in `strategies/base.py`.
- Backtest output conventions and risk metric computations.

## Adaptation rules for your architecture
- Keep strategy core deterministic and rule-driven, with ML as filter and RL as executor only.
- Translate strategy abstractions into your scenario/candidate lifecycle model.
- Use only causal features and preserve audit logs for every decision branch.

## Risks and limits
- Focuses on indicator/sentiment workflows more than SMC structure semantics.
- Includes app/UI concerns that may distract from core engine implementation.
- Good for platform patterns, less suitable for direct strategy logic transfer.

---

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

---

# Repo Guide: MT5 SMC EA (`SMC/MT5-SMC-trading-bot-main`)

## What this repo is useful for
- Direct SMC concepts in an MT5 EA context: Order Blocks, FVG, BOS, regime/session filters.
- Practical parameterization patterns for risk, filters, and execution constraints.
- Real-world MT5 deployment and tester workflow references.

## How it helps the `Master_prompt.md` objective
- Strong semantic alignment with your required SMC strategy engine.
- Useful for zone/scenario signals that feed `src/zones/`, `src/scenarios/`, and `src/scoring/`.
- Supports transfer of session filters and volatility gating into configurable YAML-driven logic.

## Best extraction targets
- SMC signal criteria and filter interactions from EA script logic.
- Parameter design ideas for `config/strategy.yaml`, `risk.yaml`, `sessions.yaml`.
- Risk controls (spread gates, one-trade-per-bar, equity protection) as policy references.

## Adaptation rules for your architecture
- Convert EA procedural logic into explicit Python state machines and typed events.
- Preserve determinism and full auditability of zone state transitions.
- Keep candidate generation and rejection reason chains explicit and testable.

## Risks and limits
- EA implementation style may be monolithic compared to your target modular architecture.
- Performance claims should not be treated as evidence; require independent backtest validation.
- Needs strict no-lookahead checks and reproducibility hardening.

---

# Repo Guide: EA31337 (`Strategies & ML/EA31337-master`)

## What this repo is useful for
- Mature EA framework patterns for MT4/MT5 strategy composition and risk filtering.
- Extensive operational mindset around backtesting, optimization, and parameter management.
- Good reference for robust filter systems and configurable trade controls.

## How it helps the `Master_prompt.md` objective
- Can inform your `src/risk/` module design (exposure, cooldowns, invalidation, filters).
- Useful blueprint for configuration-driven behaviors and strategy modularity.
- Helps define practical test and optimization workflows for your backtesting layer.

## Best extraction targets
- Filter and risk gating patterns from framework docs and strategy components.
- Parameter discipline and release-specific configuration practices.
- Multi-timeframe handling ideas for integrating signals independent of current chart state.

## Adaptation rules for your architecture
- Convert framework patterns into clean Python modules with typed interfaces.
- Map EA filters to your deterministic scenario arbitration and candidate rejection rules.
- Keep every score/filter decision explainable and traceable in logs.

## Risks and limits
- MQL-centric architecture requires nontrivial translation into Python ecosystem.
- Broad strategy library can introduce complexity not needed for your focused SMC engine.
- Licensing is GPLv3; avoid copying code directly if your project constraints differ.

---

# Repo Guide: Neural Network MT5 Bot (`Rules of strategies/Neural-Network-MT5-Trading-Bot-main`)

## What this repo is useful for
- Example of integrating MT5 data retrieval, technical indicators, and ML model update loop.
- Practical automation flow from data collection to signal generation and execution.
- Lightweight reference for combining rule logic and neural model feedback.

## How it helps the `Master_prompt.md` objective
- Supports implementation ideas for your meta-labeling and model update cycle in `src/ml/`.
- Offers practical examples of how model outputs can influence decision filtering and sizing.
- Useful for integration patterns between broker data feeds and strategy modules.

## Best extraction targets
- Data-to-signal pipeline structure in `main.py`, `preprocess.py`, `model.py`.
- MT5 connectivity and execution loop orchestration.
- Indicator + pattern + model blending workflow.

## Adaptation rules for your architecture
- Keep deterministic scenario/rule score as the primary decision engine.
- Use neural predictions strictly as meta-labeling filters and probability calibration inputs.
- Route outcomes into trade-level dataset schema with causal timestamps and reason metadata.

## Risks and limits
- Repo appears simplified and less production-hardened than your target architecture.
- Potentially weak experiment controls; add leakage checks and strict temporal validation.
- Do not let model retraining directly override rule-state machines.
