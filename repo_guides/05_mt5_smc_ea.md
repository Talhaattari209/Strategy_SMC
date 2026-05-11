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
