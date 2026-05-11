You are working inside an existing repo called TraderSuit, a professional-grade quant trading platform.

Primary goal:
Upgrade the project so it is suitable for trading CFDs on Gold and indices, plus stocks, with realistic contract handling, regime-aware momentum filtering, and crash-resistant risk controls. Preserve the existing architecture philosophy: deterministic signal generation first, ML only as a filter/meta-labeler, microstructure-aware execution, and event-driven backtesting.

Important design constraints:
- Do not turn the project into a monolith.
- Keep modules isolated and testable.
- Preserve the deterministic SMC signal layer as the source of truth for trade candidates.
- ML must only filter or score trade candidates, never create signals directly.
- Add realism for CFDs, especially session behavior, financing/swap, spreads, gaps, and broker-specific execution behavior.
- Stock support must include corporate actions and equity-specific trading constraints.
- All changes should fit the current repository structure unless there is a strong reason to introduce a new module.
- Favor clear interfaces, typed data models, and test coverage over cleverness.

Project context:
The current codebase already contains:
- core event system
- data ingestion
- market microstructure features
- zones and scenarios for SMC
- feature fusion
- ML meta-labeling
- RL execution environment
- risk module
- execution engine
- backtest engine
- research tracking
- config management

I want you to improve this project for:
1) CFDs: Gold and indices
2) Stocks
3) Momentum/trend filtering with lower lag
4) Momentum crash protection
5) Better backtest realism and live-trading readiness

What to implement:

A. Multi-asset contract/spec layer
Create a proper instrument specification layer that models:
- asset class: CFD, stock
- symbol
- exchange or broker venue
- tick size
- point value
- contract size
- min lot / lot step
- trading hours / session calendar
- currency
- margin/leverage rules
- commission model
- spread model
- swap/financing/overnight holding cost
- shorting constraints for stocks
- corporate action handling for stocks
- weekend gap handling
- holidays / market closures

Add typed models and utilities so the rest of the system can ask:
- what is the per-point PnL for this instrument?
- what is the spread/slippage regime right now?
- can this instrument be held overnight?
- what session is currently active?

B. Session-aware market regime features
Add session labels and regime features for:
- Asia / London / New York / overlap sessions
- market open / close / lunch / illiquid periods where relevant
- pre-news and post-news windows
- high-volatility / low-volatility states

These features must feed into:
- scenario generation
- feature fusion
- meta-model filtering
- risk engine
- execution choice

C. CFD-specific trading realism
Add logic for Gold and indices CFDs that includes:
- variable spread by session
- swap/financing cost
- holding-cost drag
- stop-loss slippage around news
- weekend gap risk
- fast-market partial fill or delayed fill behavior
- broker reject/requote simulation if the architecture supports it

D. Stock-specific realism
Add logic for stocks that includes:
- split adjustment
- dividends
- earnings dates
- stock halt events if available
- short borrow constraints or shortability flags
- market beta and sector context if feasible
- correct handling of adjusted vs unadjusted prices in research

E. Momentum / trend filtering module
Add a trend-state layer to reduce indicator lag and improve momentum timing. Use one or more of:
- Kalman filter or state-space trend estimate
- L1 trend filtering
- multi-horizon momentum fusion
- volatility-adjusted momentum
- trend acceleration / second derivative filter
- Hurst or persistence regime filter if practical

This module should output:
- trend direction
- trend strength
- trend acceleration
- confidence score
- regime classification such as trend / chop / reversal-risk / volatility-shock

The output must be usable by the scenario engine and risk engine.

F. Momentum crash protection module
Create a dedicated crash-defense component that reduces exposure or blocks trades when:
- realized volatility spikes
- correlation jumps across assets
- trend acceleration deteriorates
- regime shifts from trend to mean reversion
- event risk is imminent
- price is extended and unstable

This module should support:
- exposure throttling
- volatility targeting
- dynamic position scaling
- hard kill-switch rules
- optional cooldown after severe reversal

G. Asset-aware risk engine
Upgrade the risk engine so it is aware of:
- asset class
- session
- volatility regime
- event risk
- correlation concentration
- overnight risk
- gap risk
- drawdown state

Add rules for:
- max exposure per asset
- max exposure per asset class
- max correlated exposure
- max loss per session
- max daily drawdown
- max leverage
- volatility-scaled position sizing
- crash-mode de-risking

H. Backtester improvements
Enhance the event-driven backtester to simulate:
- spread changes by session
- swaps/financing
- stock corporate actions
- gaps across close/open
- partial fills
- slippage by volatility regime
- commission by asset type
- realistic PnL conversion into account currency

Make sure the backtest can distinguish:
- gross PnL
- net PnL
- financing drag
- execution costs
- slippage
- drawdown

I. Data pipeline improvements
Improve data ingestion and normalization so the system can handle:
- CFD data
- stocks with adjusted and unadjusted series
- session filtering
- event/calendar enrichment
- per-asset cleaning and alignment

J. Meta-model improvements
Upgrade the meta-labeling layer so it can:
- score candidate trades with asset context
- incorporate trend regime and crash risk
- use per-asset or instrument-embedded models
- calibrate predicted success probability
- remain a filter, not a signal generator

Implementation guidance:
1. First inspect the repository structure and identify the most appropriate files to modify.
2. Add new modules only where necessary.
3. Build typed models first, then wire them into the pipeline.
4. Keep the signal chain deterministic and transparent.
5. Add tests with realistic examples for:
   - Gold CFD
   - Index CFD
   - Stock
   - overnight hold
   - gap risk
   - volatility shock
   - trend reversal
6. Add config entries for asset-specific parameters.
7. Keep interfaces backward-compatible where possible.

Expected deliverables:
- Updated codebase with the new modules integrated
- Tests for the new behavior
- Clear comments or docstrings where needed
- Example configurations for:
  - Gold CFD
  - Index CFD
  - Stock
- A short implementation summary listing:
  - files changed
  - modules added
  - tests added
  - remaining gaps

Priority order:
1. Contract/spec layer
2. CFD + stock realism
3. Trend filtering module
4. Crash protection module
5. Asset-aware risk engine
6. Backtest realism
7. Meta-model enhancement
8. Documentation and tests

Do not stop after planning. Implement the changes, run tests, fix failures, and leave the repo in a working state.