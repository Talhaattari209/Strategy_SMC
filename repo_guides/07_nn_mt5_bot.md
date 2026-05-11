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
