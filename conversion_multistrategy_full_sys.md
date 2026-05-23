You are working inside the TraderSuit codebase (Deterministic SMC Engine).

Your task is to UPGRADE and INTEGRATE the current SMC-based system (`src/`) with a regime-aware lifecycle architecture inspired by a reference Quant Regime Lab system.

The goal is NOT to rewrite the system, but to EVOLVE it into a hybrid architecture:

    SMC (structural liquidity intelligence) + Regime Lifecycle Engine (trend/range/breakout/mr state machine)

============================================================
HIGH-LEVEL OBJECTIVE
============================================================

Transform the system from:

    "SMC signal generator"

into:

    "Multi-regime, multi-strategy lifecycle trading system with SMC as structural truth layer"

SMC remains the CORE truth engine (BOS, CHoCH, Liquidity, OB, FVG)
BUT decision-making becomes regime-aware and lifecycle-driven.

============================================================
NON-NEGOTIABLE DESIGN RULES
============================================================

1. Do NOT remove existing SMC logic
- market_model, zones, structure detection must remain intact
- liquidity logic is canonical truth layer

2. DO NOT flatten SMC into indicators
- SMC remains deterministic structural engine

3. Regime engine is a SUPERLAYER
- it sits ABOVE SMC
- it does NOT replace SMC signals
- it filters and routes SMC-derived opportunities

4. Strategy execution becomes lifecycle-driven
- breakout / mean reversion / range / trend must be full lifecycle systems

5. No order-flow dependency
- no OFI, no L2 order book dependency for core logic

============================================================
TARGET ARCHITECTURE (NEW)
============================================================

You must refactor system into this hierarchy:

Market Data
→ SMC Structure Engine (existing core)
→ Feature Engine (existing + extended)
→ Regime Health Engine (NEW)
→ Strategy Router (NEW)
→ Strategy Lifecycle Engines (NEW)
→ Risk Engine (upgrade)
→ Execution Engine (existing MT5)
→ Monitoring + Attribution (upgrade)

============================================================
PHASE 1 — ADD REGIME HEALTH LAYER (NEW CORE MODULE)
============================================================

Create:

    src/regime/health_engine.py

This is the MOST IMPORTANT addition.

It must implement a multi-dimensional regime model:

### Regime states (must implement all):
- RANGE_STABLE
- RANGE_COMPRESSING
- BREAKOUT_PREPARATION
- BREAKOUT_ACTIVE
- TREND_INITIATION
- TREND_EXPANSION
- TREND_MATURE
- TREND_EXHAUSTION
- MEAN_REVERSION_CONDITIONS
- HIGH_VOLATILITY_UNSTABLE

### Inputs:
Use ONLY existing + safe technical features:
- ATR expansion/contraction
- Bollinger Band width
- Hurst exponent
- ADX / trend strength
- MA slope + curvature
- VWAP distance
- candle efficiency
- swing structure from SMC
- BOS/CHoCH frequency
- range width compression
- time-in-regime
- volatility clustering

### Outputs:
Return:

RegimeState {
    regime_type
    confidence
    transition_probability
    momentum_phase
    exhaustion_score
    breakout_probability
    mean_reversion_probability
    range_stability_score
}

### Critical requirement:
- Must detect regime transitions EARLY (not delayed confirmation)
- Must compute acceleration (2nd derivative of trend strength)
- Must prevent lagging regime classification

============================================================
PHASE 2 — CREATE STRATEGY ROUTER (NEW)
============================================================

Create:

    src/strategies/router.py

This module decides WHICH strategy family is active.

Inputs:
- RegimeState
- SMC structure signals
- volatility state
- session state

Output:
- active_strategy_family
- blocked_strategy_families
- confidence ranking

Mapping logic:

IF RANGE_STABLE:
    allow → Range strategies
    block → Breakout entries (except compression setups)

IF RANGE_COMPRESSING:
    allow → Breakout preparation strategies
    block → mean reversion fades

IF BREAKOUT_ACTIVE:
    allow → Breakout + Trend continuation
    block → range fades

IF TREND_MATURE / EXHAUSTION:
    allow → Mean reversion + profit taking logic
    block → new breakout entries

IF MEAN_REVERSION_CONDITIONS:
    allow → MR strategies only
    block → breakout continuation entries

============================================================
PHASE 3 — UPGRADE STRATEGY ARCHITECTURE (CRITICAL)
============================================================

All strategies must now implement:

Lifecycle state machine:

- setup_detection
- setup_validation
- entry_arming
- entry_trigger
- active_management
- continuation
- exhaustion_detection
- invalidation
- exit

Each strategy MUST become a lifecycle engine, not just signal generator.

============================================================
PHASE 4 — ENHANCE EXISTING SMC INTEGRATION
============================================================

Modify:

- market_model/
- zones/
- labels/
- scoring/

Add integration hooks:

SMC OUTPUT MUST NOW INCLUDE:

SMCContext {
    structure_bias
    liquidity_state
    inducement_detected
    bos_strength
    choch_probability
    sweep_probability
    structural_phase
}

This SMCContext feeds:
→ regime engine
→ strategy router
→ risk engine

SMC remains the SOURCE OF TRUTH for structure.

============================================================
PHASE 5 — INTRODUCE LIFECYCLE STRATEGY MODULES
============================================================

Refactor strategies into lifecycle-aware engines:

Create new structure:

src/strategies/lifecycle/

- breakout_engine.py
- mean_reversion_engine.py
- range_engine.py
- trend_engine.py

Each engine must implement:

class LifecycleStrategy:
    - detect_setup()
    - confirm_entry()
    - manage_position()
    - detect_exhaustion()
    - detect_failure()
    - exit_logic()
    - regime_constraints()

Each engine must explicitly handle:

BREAKOUT:
- compression → ignition → confirmation → continuation → exhaustion → failure

MEAN REVERSION:
- extension → extreme → reversal → mean return → equilibrium → failure in trend

RANGE:
- boundary detection → fade entry → mid-range → opposite boundary → breakdown

============================================================
PHASE 6 — ADD REGIME-SMC FUSION LOGIC
============================================================

SMC signals alone are NOT tradable anymore.

A trade is valid ONLY IF:

SMC + Regime agree

Examples:
- BOS alone is NOT enough
- BOS + BREAKOUT_ACTIVE = valid breakout trade
- CHoCH + TREND_EXHAUSTION = valid reversal trade
- Liquidity sweep + MEAN_REVERSION = valid MR trade

Implement:

    src/core/fusion/smc_regime_fusion.py

This module decides:

TRADE_VALIDITY_SCORE

============================================================
PHASE 7 — RISK ENGINE UPGRADE (REGIME-AWARE)
============================================================

Modify:

src/risk/engine.py

Add:

- regime-based position sizing
- late-entry penalty
- exhaustion risk multiplier
- breakout risk scaling
- range stability filter
- volatility shock reduction mode

Risk must depend on:
- regime confidence
- exhaustion score
- breakout probability
- SMC strength

============================================================
PHASE 8 — BACKTESTING UPGRADE (CRITICAL)
============================================================

Enhance simulator to:

- simulate regime transitions
- simulate false breakouts
- simulate range compression → breakout
- simulate trend exhaustion phases
- simulate MR failures in trend regime

Add outputs:
- performance by regime
- performance by lifecycle phase
- SMC vs regime alignment performance

============================================================
PHASE 9 — LOGGING & OBSERVABILITY
============================================================

Upgrade structured logs:

Every event must include:

- smc_context
- regime_state
- strategy_state
- lifecycle_phase
- trade_decision_reason
- rejection_reason if any
- risk_decision
- execution_result

============================================================
PHASE 10 — INTEGRATION RULES
============================================================

Do NOT:
- delete SMC logic
- replace deterministic structure detection
- introduce ML as primary decision layer

DO:
- add regime layer ABOVE SMC
- route SMC signals through regime filters
- convert strategies into lifecycle engines
- unify decision system

============================================================
FINAL ACCEPTANCE CRITERIA
============================================================

System is complete ONLY if:

- SMC remains deterministic truth layer
- regime engine exists and works
- strategy router controls all trade activation
- breakout, MR, range are lifecycle-based
- all trades go through SMC + regime fusion
- system can explain WHY a trade is valid or invalid
- backtest shows regime-specific performance
- no strategy operates outside its allowed regime

============================================================
OUTPUT REQUIRED FROM YOU
============================================================

At the end, provide:

1. New modules created
2. Modified modules
3. Integration points with SMC
4. Regime logic summary
5. Strategy lifecycle summary
6. Risk upgrades summary
7. Backtest improvements
8. Remaining limitations

Build this as a deterministic-first, SMC-core, regime-supervised institutional trading system.