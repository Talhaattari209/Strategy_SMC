You are working inside an existing repository called TraderSuit.

Your task is to implement a complete, production-grade multi-strategy trading system for different trading styles using ONLY technical strategies. Do not use OFI, order book imbalance, depth imbalance, or any microstructure-based signal logic. Keep the system deterministic, modular, testable, and suitable for research, backtesting, and later live execution.

Primary trading styles to support:
1. Breakout
2. Pullback
3. Mean Reversion
4. Range Trading
5. Gap Trading

The system must support trading:
- CFDs on Gold
- CFDs on Indices
- Stocks

Core design principles:
- Strategy logic must be technical and rule-based first.
- ML may be used only for filtering, scoring, or meta-labeling, never as the primary signal generator.
- Keep each strategy isolated as its own module.
- Add a regime engine so the correct style is activated in the correct market condition.
- Add risk controls that can disable strategies during unfavorable conditions.
- Backtesting must be realistic and asset-aware.
- Preserve the current repository philosophy and structure where possible.
- No OFI, no order-flow features, no depth imbalance, no footprint logic.

What to implement:

1. Strategy Framework
Create a proper strategy abstraction with a shared interface.

Each strategy module must expose:
- detect_setup()
- confirm_entry()
- define_stop()
- define_target()
- score_setup()
- is_valid_regime()
- build_trade_idea()

All strategy outputs must be normalized into a common TradeIdea / Signal object.

Add a strategy registry and strategy router so the system can activate multiple strategies depending on regime and asset class.

2. Regime Engine
Build a regime classifier that decides whether the market is:
- trending
- breaking out
- pulling back within trend
- ranging
- mean reverting
- gap-driven
- volatile / unstable

The regime engine should use only technical inputs such as:
- moving average slope
- ATR / volatility expansion
- Bollinger Band width
- Donchian range compression
- RSI level and divergence
- ADX
- Hurst exponent if feasible
- distance from VWAP / moving average
- candle structure
- overnight gap size
- session context

The regime engine must control which strategy families are allowed to trade.

3. Strategy Modules to Implement
Implement the following strategy families with clean, testable logic.

A. Breakout Strategies
Implement at least:
- Opening Range Breakout
- Donchian Channel Breakout
- Volatility Compression Breakout
- Breakout + Retest
- FVG-style price imbalance breakout logic only if expressed as a pure technical price-action concept, not order-flow

Rules should use:
- opening range
- session open
- rolling highs/lows
- ATR expansion
- volume if available
- candle close confirmation
- retest confirmation
- trend filter

B. Pullback Strategies
Implement at least:
- VWAP Pullback
- EMA Pullback
- Trend Continuation Pullback
- Liquidity Sweep Pullback interpreted purely as price-action, not OFI
- Fib retracement pullback if useful

Rules should use:
- trend filter
- retracement depth
- moving average support/resistance
- VWAP
- candle rejection
- market structure continuation
- retracement-to-continuation logic

C. Mean Reversion Strategies
Implement at least:
- VWAP Reversion
- Z-Score Reversion
- Bollinger Band Reversion
- RSI Extreme Reversion
- Statistical Reversion between price and moving average

Rules should use:
- distance from equilibrium
- stretched price condition
- low trend persistence
- overextension
- volatility filter
- exit at mean or partial mean

D. Range Trading Strategies
Implement at least:
- Support/Resistance Fade
- Range Edge Fade
- Bollinger Range Fade
- Auction Rotation style mean reversion using only price/volume if available
- Hurst-based range filter if feasible

Rules should use:
- low ADX
- repeated rejection of boundaries
- bounded price structure
- stable volatility
- no strong trend condition

E. Gap Trading Strategies
Implement at least:
- Gap and Go
- Gap Fill
- Gap Fade
- Earnings Gap Strategy for stocks
- Session Open Gap Momentum

Rules should use:
- gap percentage
- premarket or overnight move
- first candle confirmation
- trend alignment
- volume confirmation if available
- gap context: earnings, news, session open, continuation, exhaustion

4. Asset-Aware Configuration
Add support for distinct behavior by asset type.

For Gold CFDs:
- session sensitivity
- volatility expansion around macro hours
- wider stop logic
- overnight financing / swap if already supported in the project
- respect news volatility if a calendar exists

For Index CFDs:
- session open behavior
- strong gap and trend continuation behavior
- volatility expansion
- stop placement based on ATR and session structure

For Stocks:
- earnings gaps
- corporate actions
- splits/dividends if available
- overnight gap logic
- shorter swing and intraday behavior differences
- sector or benchmark context if feasible

Create per-asset configuration profiles.

5. Technical Feature Engine
Implement a clean technical feature layer that produces reusable features for all strategies.

Use only technical and price-based inputs such as:
- returns
- log returns
- moving averages
- EMA slope
- MA crossover state
- ATR
- RSI
- MACD
- Bollinger Bands
- Donchian Channels
- VWAP
- rolling highs/lows
- candle body / wick ratios
- gap size
- range width
- breakout distance
- pullback depth
- trend strength
- volatility compression / expansion
- session labels

Make the feature layer strategy-agnostic and reusable.

6. Trade Idea Object
Create a standard object used by all strategies.

It should include:
- symbol
- asset_class
- strategy_name
- direction
- entry_type
- entry_price
- stop_loss
- take_profit
- risk_reward_ratio
- confidence_score
- regime_tag
- holding_period_hint
- invalidation_rule
- metadata

This object must flow through the rest of the system.

7. Risk Engine
Upgrade the risk engine so it can handle multiple styles and assets.

It must support:
- max risk per trade
- max risk per strategy
- max risk per asset class
- max daily loss
- max drawdown
- correlation-aware exposure control
- regime-based de-risking
- volatility-scaled position sizing
- cooldown after losses
- block trading in hostile regimes

Risk must be calculated before execution.

8. Execution Layer
Keep execution realistic and strategy-aware.

Execution logic should support:
- market vs limit decisions
- stop orders
- breakout entry logic
- pullback limit entries
- range fade entries
- gap opening orders
- slippage modeling
- spread modeling
- commission modeling
- partial fill logic if already supported
- session-dependent execution cost

The execution engine must not be strategy-specific; it should consume standardized TradeIdea objects.

9. Backtesting
Upgrade the backtester to simulate each strategy type correctly.

It must include:
- session-aware candles
- opening range logic
- overnight gaps
- stock-specific behavior
- trend days
- range days
- breakout days
- mean reversion days
- realistic transaction costs
- slippage
- commissions
- overnight financing if applicable
- adjusted/unadjusted stock handling if data supports it

Include walk-forward testing support if possible.

10. Strategy Attribution
Build reporting that shows performance by:
- strategy family
- strategy sub-type
- asset class
- session
- regime
- direction
- holding period
- win rate
- profit factor
- Sharpe
- max drawdown
- expectancy
- average R multiple

The goal is to understand which style works in which market regime.

11. Tests
Add tests for each strategy family.

Minimum test coverage:
- Breakout on trend day
- Breakout false breakout rejection
- Pullback continuation in trend
- Mean reversion in range
- Range fade near support/resistance
- Gap and Go at session open
- Gap Fill when momentum fails
- Stock earnings gap logic
- Gold CFD trend breakout
- Index CFD opening range breakout

Tests must verify:
- signal generation
- stop and target logic
- regime filtering
- risk gating
- backtest behavior
- strategy router selection

12. Code Organization
Keep the repository modular.

Suggested structure:

src/
  features/
  regime/
  strategies/
    breakout/
    pullback/
    mean_reversion/
    range/
    gap/
  risk/
  execution/
  backtest/
  portfolio/
  research/
  config/
  core/

Each strategy folder should contain:
- strategy implementation
- helper functions
- configuration
- tests

13. Important Restrictions
Do NOT implement:
- OFI strategies
- order book strategies
- depth imbalance logic
- microstructure signal dependency
- black-box signal generation without clear rules

You may optionally use volume only as a normal technical filter, not as order-flow data.

14. Implementation Order
Follow this order:

Step 1: Inspect repository and identify existing modules to reuse.
Step 2: Add the common TradeIdea / Signal contract.
Step 3: Build technical feature engine.
Step 4: Build regime engine.
Step 5: Add strategy framework and registry.
Step 6: Implement breakout strategies.
Step 7: Implement pullback strategies.
Step 8: Implement mean reversion strategies.
Step 9: Implement range strategies.
Step 10: Implement gap strategies.
Step 11: Wire strategies to risk and execution.
Step 12: Improve backtester.
Step 13: Add tests.
Step 14: Add strategy attribution and reporting.
Step 15: Fix failures until the project is stable.

15. Deliverables
At the end, provide:
- all code changes
- tests added
- a summary of files modified
- a summary of each strategy implemented
- a list of remaining limitations
- example configurations for Gold CFD, Index CFD, and Stocks

Final requirement:
The system must be production-oriented, but remain transparent, rule-based, and easy to research. Build it so that I can extend it later with ML meta-labeling, but do not make ML the core signal source now.