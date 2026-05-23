You are working inside the TraderSuit codebase.

Your task is to implement the full lifecycle trading system for three strategy families:
1. Breakout
2. Mean Reversion
3. Range Trading

The system must be able to handle all major market scenarios across the full lifecycle of each style:
- pre-condition / setup formation
- entry trigger
- confirmation / invalidation
- active trade management
- scaling / partial exits
- late-stage management
- exit
- failure / false setup
- regime transition / strategy shutdown

This is a production-oriented, deterministic-first trading system. It must be modular, causal, testable, and suitable for backtesting and later live deployment.

============================================================
NON-NEGOTIABLE CONSTRAINTS
============================================================

1. Technical-only signals
- Use only technical, price, volatility, session, and structure-based features.
- Do NOT use OFI, order-flow imbalance, depth imbalance, or order book alpha as primary signal sources.
- Microstructure data may exist only as optional validation, not required alpha.

2. Deterministic-first
- Strategy logic must be rule-based and explainable.
- ML may only filter, rank, calibrate, or meta-label trade ideas.
- RL may only optimize execution or active trade management.
- Neither ML nor RL may generate primary directional entries.

3. No lookahead
- All features, labels, backtests, and regime decisions must be causal.

4. Full lifecycle implementation
- Each strategy family must be able to handle the entire lifecycle of its market behavior.
- The system must not only generate entry signals; it must know when NOT to trade, when to continue, when to reduce, and when to exit.

5. Modular architecture
- Keep strategy families isolated and independently testable.
- Build a shared interface and a strategy router.
- The router must activate the correct strategy family based on regime and market state.

============================================================
TARGET ARCHITECTURE
============================================================

Implement the system around this flow:

Market Data
→ Technical Feature Engine
→ Regime Engine
→ Strategy Router
→ Strategy Family Engine
→ Risk Engine
→ Execution Engine
→ Backtest / Attribution / Monitoring

The system must be able to answer:
- What market regime are we in?
- Which strategy family is allowed?
- Is the setup valid, early, late, or invalid?
- Is the trade in entry, active, exhaustion, or failure phase?
- Should we enter, add, reduce, hold, or exit?

============================================================
PHASE 1 — CORE DATA CONTRACTS AND FEATURE ENGINE
============================================================

1) Strengthen typed models
Inspect and harden the relevant contracts and types for:
- Candle
- Tick
- TradeCandidate
- TradeIdea
- RegimeState
- StrategySignal
- RiskDecision
- ExecutionReport
- TradeLogEvent
- InstrumentSpec

Each object must include:
- symbol
- asset class
- timeframe
- timestamp
- strategy family
- strategy subtype
- regime metadata
- confidence / score fields
- lifecycle phase
- invalidation logic
- tags for scenario classification

2) Build a unified technical feature engine
Create a reusable causal feature layer used by breakout, mean reversion, and range trading.

Required feature groups:
- returns and log returns
- ATR
- realized volatility
- Bollinger width / squeeze / expansion
- Donchian channels
- EMA / SMA
- moving average slope and curvature
- VWAP distance
- RSI
- MACD
- ADX
- candle body / wick ratios
- candle efficiency
- trend strength
- breakout distance
- pullback depth
- range width
- gap size
- session labels
- Hurst exponent
- volatility regime flags
- swing structure
- price extension metrics
- overextension / exhaustion metrics
- acceptance near highs/lows
- rejection strength
- time-in-range
- time-in-trend

Requirements:
- Fully causal.
- No future-bar leakage.
- Same feature contract across all strategies.
- Tests must verify feature timing and correctness.

============================================================
PHASE 2 — REGIME ENGINE AND MARKET STATE CLASSIFIER
============================================================

3) Build a regime engine
Create a regime classifier that can identify:
- BREAKOUT_PREP
- BREAKOUT_ACTIVE
- TRENDING
- RANGE
- MEAN_REVERTING
- VOLATILE / UNSTABLE
- REVERSAL_RISK
- POST_BREAKOUT_CONTINUATION
- FALSE_BREAKOUT_RISK
- EXTENDED / EXHAUSTED

The regime engine must use technical inputs such as:
- ATR expansion and contraction
- Bollinger compression
- Hurst exponent
- trend slope
- trend acceleration
- repeated boundary tests
- price acceptance near range edges
- candle size and follow-through
- moving average distance
- VWAP distance
- time spent inside a range
- time since breakout
- gap context
- session context
- structural shifts such as BOS / CHoCH if available

4) Early transition detection
The system must detect transitions early, before lagging confirmation.
Examples:
- range → breakout prep
- breakout prep → breakout active
- breakout → trend continuation
- trend → late extension
- range → mean reversion
- trend → exhaustion
- unstable → no-trade

This transition logic is critical for reducing lag and avoiding late entries.

============================================================
PHASE 3 — STRATEGY FAMILY FRAMEWORK
============================================================

5) Build a strategy abstraction
Create a shared interface for all strategy families.

Each strategy must implement:
- detect_setup()
- confirm_entry()
- define_stop()
- define_target()
- manage_trade()
- invalidate_setup()
- score_setup()
- is_valid_regime()
- build_trade_idea()

All strategies must output a standardized TradeIdea object.

6) Add strategy registry and router
Create a strategy registry and router that selects which family is allowed based on:
- regime
- asset class
- session
- volatility state
- trend stage
- portfolio risk
- event / gap context

The router must:
- activate only valid strategy families
- suppress conflicting families
- rank trade ideas
- pass only valid ideas to risk

============================================================
PHASE 4 — BREAKOUT FULL LIFECYCLE
============================================================

7) Breakout strategy family
Implement a complete breakout lifecycle in `src/strategies/breakout/`.

Required breakout sub-strategies:
- Opening Range Breakout
- Donchian Breakout
- Volatility Compression Breakout
- Breakout + Retest
- Acceptance Breakout
- Session Open Breakout

Breakout lifecycle stages:
A. Pre-breakout compression
- volatility contraction
- range tightening
- repeated resistance/support tests
- reduced candle expansion
- low directional commitment

B. Breakout ignition
- close beyond key level
- expansion in range or ATR
- strong directional candle
- breakout distance confirmation
- acceptable spread / volatility conditions

C. Breakout confirmation
- follow-through candle
- no immediate re-entry into range
- acceptance above/below the level
- retest holds or shallow retest only

D. Active breakout / trend continuation
- trend remains intact
- pullbacks are shallow
- continuation adds may be allowed
- trailing logic begins
- no exhaustion signs yet

E. Late breakout / exhaustion
- extension becomes too large
- acceleration weakens
- rejections increase
- failure probability rises
- new entries should be reduced or blocked

F. False breakout / failure
- quick re-entry into the range
- failed retest
- no continuation
- strong rejection after level break
- exit or reverse logic depending on regime

Breakout system requirements:
- Must distinguish real breakout vs fake breakout.
- Must support both continuation and failure handling.
- Must support entries at:
  - early ignition
  - retest
  - post-confirmation continuation
- Must reject late entries when risk/reward is poor.

============================================================
PHASE 5 — MEAN REVERSION FULL LIFECYCLE
============================================================

8) Mean reversion strategy family
Implement a complete mean-reversion lifecycle in `src/strategies/mean_reversion/`.

Required mean reversion sub-strategies:
- VWAP Reversion
- Z-Score Reversion
- Bollinger Reversion
- RSI Extreme Reversion
- Price-to-mean reversion around moving averages

Mean reversion lifecycle stages:
A. Setup formation
- price deviates from equilibrium
- overextension grows
- trend strength weakens
- regime shifts toward ranging or low persistence
- stretch becomes statistically significant

B. Entry trigger
- extreme deviation from mean
- reversal candle or rejection
- mean-reverting regime confirmation
- volatility not too explosive
- no strong trend persistence

C. Active reversion
- price moves back toward equilibrium
- partial profits may be taken at intermediate mean
- stop may trail behind reversion progress
- setup remains valid while reversion momentum persists

D. Failure / adverse continuation
- overextension keeps expanding
- trend regime takes over
- reversal fails
- stop loss must trigger cleanly
- no averaging down unless explicitly allowed by system policy

E. Return to equilibrium / exit
- mean target hit
- partial or full exit near VWAP / moving average / statistical mean
- no new entry once equilibrium has been restored unless a new extreme forms

Mean reversion system requirements:
- Must only trade in suitable regimes.
- Must not fight strong trends unless explicitly allowed by a higher-level rule.
- Must be blocked or heavily penalized in breakout / trend regimes.
- Must have clear invalidation rules.

============================================================
PHASE 6 — RANGE TRADING FULL LIFECYCLE
============================================================

9) Range trading strategy family
Implement a complete range-trading lifecycle in `src/strategies/range/`.

Required range sub-strategies:
- Range Fade
- Support/Resistance Fade
- Bollinger Range Fade
- Range Edge Rotation
- Hurst-Based Range Filter
- Auction Balance Fade

Range lifecycle stages:
A. Range detection
- bounded highs/lows
- repeated edge rejection
- low trend slope
- low ADX
- stable volatility
- persistent oscillation

B. Edge entry
- price approaches range high/low
- rejection candle appears
- edge is respected
- no breakout pressure
- volatility remains contained

C. Mid-range management
- reversion toward the center or opposite edge
- optional partial profit at mid-range
- position management based on bounce strength
- avoid overholding if breakout risk rises

D. Range compression / breakout risk
- edge tests become more frequent
- rejection weakens
- range width contracts
- breakout prep begins
- no new fade trades if breakout risk rises too much

E. Range breakdown / transition
- range fails
- breakout occurs
- regime shifts
- fade systems must deactivate
- risk must reduce or exit

Range system requirements:
- Must detect healthy ranges versus fragile ranges.
- Must distinguish true range environments from early breakout prep.
- Must block range trades when compression suggests a breakout is near.
- Must support fading both range highs and range lows.
- Must understand when the range center is the best exit area.

============================================================
PHASE 7 — MULTI-SCENARIO COVERAGE
============================================================

10) Explicit scenario handling
The system must handle all of the following scenarios for each relevant family:

Breakout scenarios:
- compression breakout
- session open breakout
- retest breakout
- false breakout
- late breakout
- breakout continuation
- breakout exhaustion
- breakout failure and re-entry into range

Mean reversion scenarios:
- stretched away from mean
- extreme volatility spike
- rejection from extension
- partial mean reversion
- full mean reversion
- mean reversion failure during trend
- trend takeover
- stale / no-trade mean reversion zone

Range scenarios:
- stable range
- expanding range
- weakening boundary defense
- repeated boundary touch
- mid-range rotation
- range false break
- range-to-breakout transition
- range breakdown

Each scenario must have:
- detection logic
- confirmation logic
- invalidation logic
- entry / no-entry rule
- exit rule
- risk adjustment rule

============================================================
PHASE 8 — TRADE LIFECYCLE MANAGEMENT
============================================================

11) Full trade lifecycle state machine
Every trade idea and active position should move through explicit lifecycle states.

Suggested states:
- setup_detected
- setup_validated
- entry_armed
- entry_triggered
- position_open
- continuation
- partial_exit
- trailing
- late_stage
- exit_triggered
- invalidated
- closed

The lifecycle must support:
- setup invalidation before entry
- active management after entry
- partial exits
- break-even transitions
- trailing stop logic
- regime-dependent tightening
- forced exit on regime shift
- no-trade / cooldown states

12) Trade management by style
Breakout management:
- allow early profit capture if momentum weakens
- trail stop after confirmation
- reduce size if late-stage exhaustion appears

Mean reversion management:
- target the mean / VWAP / equilibrium
- take partials on the path back to mean
- exit quickly if move fails or trend resumes

Range management:
- fade edges
- exit near opposite edge or mid-range depending on logic
- stop if range structure breaks
- do not overstay once range begins to fail

============================================================
PHASE 9 — RISK, PORTFOLIO, EXECUTION
============================================================

13) Upgrade the risk engine
Make risk regime-aware and strategy-aware.

Required controls:
- max risk per trade
- max risk per strategy family
- max risk per asset class
- max daily loss
- max drawdown
- volatility-scaled sizing
- correlation-aware exposure control
- regime-based de-risking
- late-entry penalty
- cooldown after consecutive losses
- kill-switch during unstable regimes

14) Portfolio orchestration
Add a portfolio layer that:
- resolves conflicting signals
- prevents breakout and mean reversion from fighting each other
- nets correlated positions
- prioritizes strongest ideas
- suppresses low-quality setups when regime is unclear

15) Execution layer
Keep execution deterministic and separate from signal generation.

Execution must support:
- market / limit / stop orders
- breakout entries
- fade entries
- pullback entries
- stop placement logic
- trailing stop updates
- partial exits
- spread-aware order rejection
- slippage modeling
- session-aware execution costs

RL may only assist with active trade management or execution tuning.

============================================================
PHASE 10 — BACKTESTING, MONITORING, ATTRIBUTION
============================================================

16) Upgrade backtesting
The backtester must simulate:
- trend days
- range days
- breakout days
- mean reversion days
- false breakout days
- regime transitions
- session behavior
- gaps
- spread / commission / slippage
- realistic entry and exit timing

The backtest must show:
- gross PnL
- net PnL
- drawdown
- cost drag
- slippage drag
- strategy attribution
- regime attribution
- lifecycle attribution

17) Attribution by lifecycle stage
Report performance by:
- setup formation
- early entry
- confirmation entry
- continuation
- late entry
- failure
- invalidation
- exit

This must be available for breakout, mean reversion, and range strategies.

18) Strategy decay monitoring
Implement monitoring for:
- rolling edge decay
- feature drift
- signal latency drift
- regime mismatch
- hit-rate decline by scenario
- false breakout rate
- mean reversion failure rate
- range breakdown frequency

19) Structured JSON logs
Every important event must emit structured JSON logs:
- market state
- regime state
- setup detected
- scenario classification
- setup score
- entry decision
- rejection reason
- risk decision
- execution result
- trade lifecycle state
- exit reason
- outcome

============================================================
PHASE 11 — ML AND RESEARCH LAYER
============================================================

20) Keep ML as a filter
Refine the meta-labeling layer so it:
- scores candidate trade ideas
- uses strategy family and regime context
- calibrates probability
- filters weak setups
- remains secondary to deterministic logic

21) Research-only advanced models
If you use HMM, Bayesian logic, Kalman extensions, Hurst, OU, EVT, or any advanced models, they should support:
- regime estimation
- persistence estimation
- risk scaling
- scenario analysis
- research attribution

Do not make complex stochastic switching a dependency of production trading logic unless it is fully validated.

============================================================
PHASE 12 — TESTING AND VALIDATION
============================================================

22) Add deterministic tests
Write tests for:
- breakout setup detection
- breakout false breakout rejection
- breakout continuation
- breakout exhaustion
- mean reversion setup detection
- mean reversion failure in trend
- mean reversion success back to mean
- stable range detection
- range fade success
- range breakdown
- range-to-breakout transition
- regime transitions
- risk gating
- execution logic
- backtest attribution
- JSON logging structure

Minimum scenario tests:
- compression → breakout → continuation
- breakout → false breakout → re-entry into range
- stretched price → mean reversion → equilibrium exit
- trend regime → mean reversion blocked
- stable range → edge fade → center/edge exit
- range compression → breakout prep → breakout activation
- failed range → breakout transition
- trend-like move suppresses range fades

23) Causal integrity tests
Ensure all relevant tests verify:
- no lookahead bias
- no future data leakage
- consistent behavior between research and live abstractions

============================================================
IMPLEMENTATION ORDER
============================================================

Follow this exact order:
1. Inspect the repository and map existing modules.
2. Harden contracts and types.
3. Build the technical feature engine.
4. Build the regime engine and transition detection.
5. Build the shared strategy interface and router.
6. Implement breakout full lifecycle.
7. Implement mean reversion full lifecycle.
8. Implement range trading full lifecycle.
9. Integrate risk and portfolio controls.
10. Improve execution logic.
11. Improve backtesting realism.
12. Add structured JSON logging.
13. Add strategy decay monitoring and attribution.
14. Refine ML as filter only.
15. Add tests.
16. Fix failures and clean interfaces.
17. Update documentation.

============================================================
ACCEPTANCE CRITERIA
============================================================

The implementation is complete only if:
- breakout, mean reversion, and range trading are full lifecycle systems
- all major market scenarios are handled
- each style has setup, entry, management, failure, and exit logic
- regime transitions are detected early
- style conflicts are controlled
- ML remains a filter only
- RL remains execution only
- backtests are realistic and scenario-aware
- structured logs are produced
- tests pass

============================================================
DELIVERABLES
============================================================

At the end, provide:
- files changed
- modules added
- strategy families implemented
- lifecycle states implemented
- regime logic implemented
- risk changes
- execution changes
- backtest changes
- monitoring changes
- tests added
- remaining limitations
- recommended next steps

Build this as an institutional-grade, deterministic-first, multi-style trading system capable of handling all major breakout, mean reversion, and range scenarios across their full lifecycle.