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
