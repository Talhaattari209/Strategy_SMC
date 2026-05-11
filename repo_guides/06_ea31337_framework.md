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
