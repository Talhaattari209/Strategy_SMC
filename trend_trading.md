You are working inside the TraderSuit codebase.

Your task is to implement a complete, production-grade quantitative trading system focused on TREND TRADING, while also supporting other trading styles such as:
- Breakout
- Pullback / Continuation
- Mean Reversion / Range
- Gap Trading

The core priority is the TREND system. Build it so the platform can detect, enter, manage, and exit trends across their full lifecycle:
- pre-trend / compression
- early trend ignition
- mid-trend continuation
- pullback continuation
- late-trend exhaustion
- reversal / regime shift
- failed trend / trend-to-range transition

The system must be deterministic-first, modular, testable, and suitable for backtesting and later live deployment.

============================================================
NON-NEGOTIABLE CONSTRAINTS
============================================================

1. Technical-only signal generation
- Use technical price/volume/session/structure features only.
- Do NOT use OFI, order-flow imbalance, depth imbalance, LOB reconstruction, or microstructure alpha as the main signal source.
- Microstructure features may exist only as optional validation, not as required alpha.

2. Deterministic trend engine
- Trend entries and exits must be rule-based and explainable.
- ML may only filter, score, or meta-label trade ideas.
- RL may only optimize execution or active trade management.
- Neither ML nor RL may generate primary directional signals.

3. No lookahead bias
- All features, labels, regime detection, and backtests must be causal.

4. Strategy isolation
- Trend logic must be its own strategy family with clear modules.
- Other styles must remain separable and independently testable.

5. Production discipline
- Strong typing, validated data contracts, structured JSON logs, reproducible backtests, and clear attribution are required.

============================================================
TARGET ARCHITECTURE
============================================================

Build the system around this flow:

Market Data
→ Technical Feature Engine
→ Regime Engine
→ Strategy Router
→ Trend Strategy Engine
→ Risk Engine
→ Execution Engine
→ Backtest / Attribution / Monitoring

The trend engine must be able to detect and handle the entire trend lifecycle, not just “buy on crossover”.

============================================================
PHASE 1 — CORE DATA CONTRACTS AND TECHNICAL FEATURE LAYER
============================================================

1) Strengthen contracts
Inspect and harden all relevant typed models for:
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

Each object should have:
- symbol
- asset class
- timeframe
- timestamps
- regime metadata
- strategy metadata
- confidence / score fields
- validation rules

2) Build the technical feature engine
Create a reusable, causal feature layer that powers trend trading and other styles.

Required features:
- returns and log returns
- ATR
- realized volatility
- EMA / SMA
- MA slope and curvature
- MA cross states
- VWAP
- VWAP distance
- RSI
- MACD
- ADX
- Bollinger width and squeeze/expansion
- Donchian channels
- breakout distance
- pullback depth
- candle body/wick ratios
- higher highs / higher lows / lower highs / lower lows
- swing structure
- trend persistence metrics
- session labels
- gap size
- trend acceleration
- trend exhaustion indicators
- Hurst exponent
- volatility regime flags

Requirements:
- Fully causal.
- No future-bar leakage.
- Same feature contract for trend, breakout, pullback, mean reversion, range, and gap strategies.
- Add tests for correctness and causality.

============================================================
PHASE 2 — REGIME ENGINE FOR TREND DETECTION
============================================================

3) Build a true regime engine
Create a regime classifier that identifies:
- TREND_UP
- TREND_DOWN
- EARLY_TREND
- MID_TREND
- LATE_TREND
- PULLBACK_IN_TREND
- RANGE
- BREAKOUT_PREP
- MEAN_REVERTING
- VOLATILE / UNSTABLE
- REVERSAL_RISK

The regime engine must not rely on lagging confirmation alone. It should infer transition probability using:
- trend slope
- trend acceleration
- ATR expansion
- Bollinger compression / expansion
- Hurst exponent
- distance from moving averages / VWAP
- structure shifts (BOS / CHoCH if available)
- repeated boundary tests
- candle strength and follow-through
- session behavior
- gap context

4) Trend lifecycle classification
Trend trading must be stateful, not binary.

The engine must classify trend stages:
- stage 0: pre-trend compression / consolidation
- stage 1: early ignition
- stage 2: confirmed trend start
- stage 3: healthy continuation
- stage 4: pullback continuation
- stage 5: extended / late trend
- stage 6: exhaustion / distribution
- stage 7: reversal / failure

Each stage must influence:
- entry permission
- stop placement
- target logic
- trailing logic
- sizing
- whether breakout or pullback logic is preferred

============================================================
PHASE 3 — TREND STRATEGY ENGINE
============================================================

5) Build a dedicated trend strategy family
Create `src/strategies/trend/` and implement a trend system with multiple sub-strategies.

The trend system must not be one single generic signal.
It must cover the entire trend lifecycle.

Required trend sub-strategies:

A. Trend Start / Early Trend Entry
- Enter on breakout from compression
- Enter on confirmed structural shift
- Enter after initial range break with follow-through
- Enter on acceptance above/below key level
- Enter on first pullback after breakout if strength is confirmed

B. Mid-Trend Continuation
- Enter after clean pullback in active trend
- Enter on continuation after shallow retracement
- Enter after failed countertrend attempt
- Enter when trend remains intact and momentum resumes

C. Pullback Continuation
- Enter during retracement inside trend
- Use VWAP, EMA, fib retracement, and structure
- Prefer deeper but controlled pullbacks in strong trend
- Handle “pullback to value” and “pullback to breakout level”

D. Late Trend / Exhaustion Management
- Detect weakening trend strength
- Reduce size on extension
- Avoid new entries when trend is overextended
- Trigger tighter stops or partial exits
- Detect when trend transitions into range or reversal

E. Trend Failure / Exit Logic
- Exit on failed continuation
- Exit on trend break
- Exit on volatility shock against trend
- Exit on regime shift to range or mean reversion
- Exit on structure failure / invalidation

6) Trend entry logic by phase
The trend system must explicitly support:

Start of trend:
- compression breakout
- structure break
- acceptance above/below level
- follow-through candle
- volatility expansion confirmation

Middle of trend:
- momentum continuation
- healthy retracement
- pullback-to-mean with resumption
- higher-low / lower-high continuation

End of trend:
- trend exhaustion
- extension beyond normal range
- weakening impulse
- failed new high / new low
- distribution / absorption logic using price-only evidence

7) Trend continuation logic
Trend continuation should be conditioned on:
- trend regime probability
- acceleration not yet decaying
- pullback not too deep
- price holding key dynamic support/resistance
- no hostile volatility regime
- no major regime transition risk

8) Trend invalidation logic
Trend invalidation must occur when:
- trend structure fails
- slope collapses
- volatility shocks invert the move
- Hurst shifts toward mean reversion
- price re-enters range
- repeated rejection of continuation occurs
- late trend extension becomes unstable

============================================================
PHASE 4 — OTHER STRATEGY FAMILIES AS CONTEXT
============================================================

9) Breakout strategy family
Create or refine breakout strategies so they cooperate with trend logic:
- Opening Range Breakout
- Donchian Breakout
- Volatility Compression Breakout
- Breakout + Retest

Breakouts must be linked to trend onset and trend continuation logic.

10) Pullback strategy family
Create or refine pullback strategies:
- EMA Pullback
- VWAP Pullback
- Fib Pullback
- SMC-style pullback using structure only

Pullback logic should be the primary entry method inside active trends.

11) Mean reversion / range strategy family
Create or refine:
- VWAP Reversion
- Z-Score Reversion
- Bollinger Reversion
- Range Fade
- Support/Resistance Fade

These strategies must be disabled or down-weighted during strong trend regimes.

12) Gap strategy family
Create or refine:
- Gap and Go
- Gap Fill
- Gap Fade

Gap strategies should be used mainly for session transitions and stock-specific behavior.

============================================================
PHASE 5 — MULTI-TIMEFRAME TREND SYSTEM
============================================================

13) Add timeframe hierarchy
The trend engine must work across multiple timeframes:
- HTF for directional bias and regime
- MTF for setup validation
- LTF for precise entries and exits

The system must answer:
- What is the primary higher-timeframe trend?
- Is the lower timeframe aligned or countertrend?
- Is the current move a pullback or a reversal?
- Is the lower timeframe entry taking place in a trend continuation zone?

14) Multi-timeframe confluence
Implement rules for:
- HTF trend + LTF pullback continuation
- HTF trend + LTF breakout continuation
- HTF range + LTF mean reversion
- HTF trend exhaustion + LTF caution / no trade

The system must not blindly trade lower-timeframe signals against higher-timeframe context.

============================================================
PHASE 6 — TREND MONITORING AND CONTINUOUS RE-EVALUATION
============================================================

15) Continuous trend monitoring
Trend trading must not be “enter and forget”.

The system must continuously monitor:
- trend strength
- trend slope
- acceleration
- volatility expansion / contraction
- retracement depth
- structure continuation
- time in trend
- distance from equilibrium / value
- overextension
- exhaustion signs

Create a trend state updater that runs on every new bar/tick.

16) Trend health score
Build a trend health score that updates live and influences:
- whether new entries are allowed
- whether old positions should be reduced
- whether stops should trail tighter
- whether new pullback entries are still valid
- whether the system should stop trading trend continuation

Trend health should consider:
- slope persistence
- recent pullback behavior
- candle quality
- volatility stability
- Hurst
- regime maturity
- distance to key levels
- recent invalidations

17) Late-trend protection
The engine must avoid chasing late trends.

Block or down-rank new entries if:
- trend is overextended
- acceleration is fading
- volatility has spiked excessively
- price is far from dynamic mean
- reversal risk is rising
- trend maturity is too old

============================================================
PHASE 7 — RISK, PORTFOLIO, EXECUTION
============================================================

18) Upgrade the risk engine
Make risk regime-aware and trend-aware.

Required controls:
- max risk per trade
- max risk per strategy
- max risk per asset class
- max daily loss
- max drawdown
- volatility-scaled sizing
- correlation-aware exposure control
- trend-health-based sizing
- late-trend size reduction
- cooldown after failed trends
- kill-switch for unstable markets

19) Portfolio coordination
Add a portfolio layer that:
- prioritizes highest-conviction trend setups
- suppresses conflicting mean reversion signals during strong trend regimes
- avoids overexposure to correlated trend positions
- controls aggregate directional risk

20) Execution behavior
RL must remain execution-only.

The execution layer should support:
- early breakout entries
- pullback limit entries
- continuation adds
- partial profit taking
- trailing stop logic
- break-even logic
- adaptive stop movement
- slippage modeling
- spread modeling
- session-aware execution cost

============================================================
PHASE 8 — BACKTESTING AND ATTRIBUTION
============================================================

21) Upgrade backtesting
The backtester must simulate:
- trend start
- mid trend continuation
- pullback continuation
- late trend exhaustion
- failed trend
- trend-to-range shift
- breakout false starts
- regime changes

Backtest output must include:
- gross PnL
- net PnL
- drawdown
- slippage cost
- spread cost
- hold-time statistics
- trend stage performance
- regime-specific performance
- session-specific performance

22) Attribution by trend phase
Report performance separately for:
- early trend entries
- mid trend continuation
- pullback continuation
- late trend entries
- trend exhaustion exits
- failed trend entries

The goal is to understand which trend phase produces edge and which phase destroys edge.

23) Strategy decay monitoring
Add monitoring for:
- trend strategy alpha decay
- regime drift
- feature importance drift
- signal latency drift
- worsening hit rate by trend stage
- trend false-break rate

Use structured logs and rolling metrics.

============================================================
PHASE 9 — ML AND RESEARCH LAYER
============================================================

24) Keep ML strictly as a filter
Refine the meta-labeling layer so it:
- scores trend candidates
- ranks trend entries
- filters weak setups
- calibrates probability
- uses regime and trend-stage context

ML must NOT:
- invent trend signals
- replace deterministic logic
- override regime gating

25) Advanced research modules
If you use HMM, Bayesian logic, Kalman enhancements, Hurst, OU, or other models, they should support:
- regime analysis
- trend persistence estimation
- risk scaling
- research attribution

Do not overcomplicate production logic with unnecessary stochastic switching.

============================================================
PHASE 10 — STRUCTURED LOGGING, TESTS, DOCUMENTATION
============================================================

26) Structured JSON logging
Every trend decision must emit structured logs:
- regime state
- trend stage
- trend health score
- feature snapshot
- setup reason
- entry/exit reason
- risk decision
- execution result
- outcome

27) Tests
Add deterministic tests for:
- trend start detection
- mid trend continuation
- pullback continuation
- late trend rejection
- trend exhaustion detection
- failed trend / reversal
- multi-timeframe alignment
- regime change handling
- risk gating
- backtest attribution

Minimum scenarios:
- compression → breakout → trend start
- active trend → pullback → continuation
- strong trend → late extension → block new entry
- trend failure → exit
- HTF trend with LTF pullback entry
- range condition with trend strategy disabled

28) Documentation
Update docs so they clearly explain:
- how the trend system works
- how the trend lifecycle is modeled
- how trend entries differ by phase
- how continuous monitoring works
- how it integrates with breakout, pullback, mean reversion, range, and gap styles

============================================================
IMPLEMENTATION ORDER
============================================================

Follow this order exactly:
1. Inspect the repository and map existing modules.
2. Harden data contracts and typed models.
3. Build the technical feature engine.
4. Build the regime engine and trend stage classifier.
5. Build the strategy interface and registry.
6. Implement the trend strategy family.
7. Integrate breakout and pullback as trend-adjacent strategies.
8. Integrate range and mean reversion suppression logic.
9. Upgrade risk and portfolio engines.
10. Upgrade execution behavior.
11. Upgrade backtesting and attribution.
12. Add structured JSON logging.
13. Add tests.
14. Fix issues and clean interfaces.
15. Update documentation.

============================================================
ACCEPTANCE CRITERIA
============================================================

The work is complete only if:
- trend trading is implemented as a full lifecycle system
- entries work at start, middle, and continuation phases of trend
- late-trend chasing is blocked or reduced
- the system continuously monitors trend health
- regime transitions are detected early
- other styles are coordinated around trend conditions
- ML remains a filter only
- RL remains execution only
- backtests are realistic and phase-aware
- logs are structured and auditable
- tests pass

============================================================
DELIVERABLES
============================================================

At the end, provide:
- list of files changed
- new modules created
- trend logic implemented
- regime logic implemented
- risk changes
- execution changes
- backtest changes
- logging changes
- tests added
- remaining limitations
- recommended next steps

Build this as a rigorous, explainable, causal, institutional-grade trend trading system that can later coexist with breakout, pullback, mean reversion, range, and gap strategies.