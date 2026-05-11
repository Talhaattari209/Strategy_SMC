You are working inside an existing trading research / execution repository.

Your job is to refactor and extend the codebase into a deterministic SMC / liquidity / structure strategy engine with:
- rule-based trade generation
- scenario arbitration
- trade-level dataset creation
- execution-aware labeling
- meta-labeling ML filter
- RL execution optimization
- realistic backtesting
- full auditability

The rule engine is the source of truth.
ML must not discover trades from scratch.
RL must not discover directional alpha from scratch.
Both ML and RL are downstream helpers.

==================================================
REFERENCE REPOS TO BORROW ARCHITECTURE FROM
==================================================

Use these repositories only as design-pattern references, not as code to copy directly:

1. FinRL / FinRL-Meta
   - Borrow: train / test / trade stage separation, environment-agent separation, time-based splits, data processing discipline, evaluation discipline.
   - Use for: src/rl/*, src/backtest/*, src/ml/* pipeline structure.

2. QuantEdge platform
   - Borrow: modular service boundaries, reporting, API/script separation, strategy abstraction, backtest output organization.
   - Use for: platform structure, reporting, module boundaries, executable scripts.

3. RL Forex LSTM repo
   - Borrow: compact RL environment mechanics, action sequencing, position-state handling, sparse reward timing.
   - Use for: RL state / action / reward design in src/rl/*.

4. MT5 SMC EA
   - Borrow: direct SMC semantics, session filters, volatility filters, parameterization, execution gating, practical MT5 workflow ideas.
   - Use for: src/zones/*, src/scenarios/*, src/scoring/*, config schema.

5. EA31337
   - Borrow: strategy modularity, risk gates, filter systems, configuration discipline, optimization mindset.
   - Use for: src/risk/*, config-driven filters, exposure controls, cooldown logic.

6. Neural-Network MT5 Bot
   - Borrow: data retrieval -> preprocessing -> model update -> signal flow, broker integration loop, practical rule + model blending.
   - Use for: src/ml/* integration and trade outcome pipeline.

Important: preserve your own typed contracts and deterministic state machines.
Do not embed foreign repo assumptions directly into business logic.
Do not copy code verbatim unless it is clearly license-compatible and adapted.

==================================================
PRIMARY OBJECTIVE
==================================================

Implement a production-grade repository that supports:

1. Multi-timeframe market model
2. Zone lifecycle management
3. Scenario engine
4. Trade candidate generation
5. Trade-level dataset generation
6. Execution-aware labeling
7. Transparent scoring engine
8. Meta-labeling ML pipeline
9. RL environment for execution optimization
10. Backtesting and validation
11. Extensive edge-case coverage
12. Clear docs and repo structure

==================================================
STRATEGY SEMANTICS
==================================================

Timeframes:
- HTF: Weekly, Daily
- MTF: H1, M15
- LTF: M5, M1

Core objects:
- Order blocks
- Fair value gaps
- Support / resistance
- Weekly high / low
- Daily high / low
- Session high / low
- Equal highs / lows
- Previous highs / lows
- Internal liquidity
- Fibonacci zones

Zone lifecycle:
- fresh -> tapped -> mitigated -> broken -> invalid

Context engine:
- trend
- volatility regime
- session regime

Setups:
- liquidity sweep + reversal
- level respect continuation
- break and retest
- range mean reversion

Scenario engine:
- respected level
- failed level
- liquidity sweep
- add to winner
- partial profit
- trailing stop

Probability model:
- deterministic score first
- ML meta-model second

RL:
- optimize entry timing, SL, TP, scaling, partials, trailing
- do NOT learn directional alpha from scratch

==================================================
NON-NEGOTIABLE PRINCIPLES
==================================================

1. Deterministic first
   - Strategy rules generate trade candidates.
   - ML only filters / ranks / sizes them.
   - RL only optimizes execution after a trade exists.

2. No lookahead
   - All features must be causal.
   - No future bars/ticks used in features.
   - Labels may use future data, but only after feature time.

3. Full trade lifecycle
   - Entry
   - Partial exit
   - Stop move
   - Scale-in
   - Time stop
   - Session close exit
   - Invalidation
   - Re-entry rules
   - Cooldowns
   - News blackout handling

4. Explicit state machines
   - Zone state
   - Market regime
   - Scenario state
   - Trade state
   - Label state
   - RL episode state

5. Production realism
   - Slippage
   - Fees
   - Spread
   - Gaps
   - Partial fills
   - Duplicate signals
   - Overlapping zones
   - Nested zones
   - Session transitions
   - Missing bars
   - Symbol exposure limits

==================================================
TARGET REPO STRUCTURE
==================================================

Refactor toward this structure:

src/
  config/
  data/
  market_model/
  zones/
  scenarios/
  features/
  labels/
  scoring/
  ml/
  rl/
  execution/
  backtest/
  risk/
  utils/

tests/
docs/
scripts/

Keep modules small, typed, testable, and deterministic.

==================================================
IMPLEMENTATION ORDER
==================================================

Implement in this order:

1. Core configs and typed schemas
2. Market model
3. Zone engine
4. Scenario engine
5. Trade candidate objects
6. Feature extraction
7. Dataset builder
8. Execution-aware labels
9. Rule-based scoring engine
10. Meta-labeling ML pipeline
11. RL environment
12. Backtesting integration
13. Tests
14. Documentation

Do not skip ahead.
Do not leave stubs for core logic.

==================================================
CORE DATA CONTRACTS
==================================================

Create typed dataclasses / pydantic models for:

- Candle
- Session
- MarketRegime
- StructurePoint
- LiquidityPool
- Zone
- ZoneStateTransition
- Scenario
- TradeCandidate
- Trade
- FeatureVector
- LabelRecord
- ScoreBreakdown
- PredictionRecord
- RLState
- RLAction
- RLRewardStep

Each object must have stable IDs, timestamps, and audit metadata.

Zone must include:
- id
- symbol
- timeframe
- zone_type
- origin_type
- direction
- upper_bound
- lower_bound
- midpoint
- created_at
- created_index
- state
- touch_count
- last_touch_at
- last_touch_index
- freshness
- strength
- test_quality
- invalidation_reason
- source_structure
- associated_liquidity
- associated_session
- history of state transitions

TradeCandidate must include:
- candidate_id
- symbol
- side
- scenario_type
- entry_time
- entry_price
- stop_loss
- take_profit
- rr_target
- zone_id
- structure_context
- session_context
- volatility_context
- score_breakdown
- model_probability
- decision_reason

Trade must include:
- trade_id
- candidate_id
- entry_time
- exit_time
- entry_price
- exit_price
- stop_loss
- take_profit
- realized_rr
- mfe
- mae
- label
- exit_reason
- fees
- spread
- slippage
- partials
- trailing_events
- notes

==================================================
MARKET MODEL REQUIREMENTS
==================================================

Implement:

1. Structure detection
   - Higher high / higher low
   - Lower high / lower low
   - BOS
   - CHoCH
   - range detection
   - displacement candle detection
   - impulse vs corrective move classification

2. Liquidity detection
   - equal highs / equal lows
   - previous highs / lows
   - session highs / lows
   - internal range liquidity

3. Regime detection
   - bullish trend
   - bearish trend
   - range / accumulation
   - expansion
   - compression
   - high volatility / news

4. Session logic
   - Asia
   - London
   - New York
   - configurable timezone
   - session overlap handling

All logic must work bar-by-bar and remain causal.

==================================================
ZONE ENGINE REQUIREMENTS
==================================================

Implement:
- zone detection
- zone ranking
- overlap handling
- nested zone handling
- multi-timeframe precedence
- zone invalidation
- zone supersession
- state transitions

State rules:
fresh:
- newly detected
- not yet touched

tapped:
- first touch
- wick/body touch configurable

mitigated:
- price reacted and moved away

broken:
- decisive displacement through zone

invalid:
- no longer tradable

Edge cases:
- multiple touches before mitigation
- wick tap without body close
- overlapping zones from different timeframes
- zone broken then retested
- HTF zone superseding lower timeframe zone
- zones that remain valid across sessions
- zones invalidated by time decay

Every zone transition must be logged with timestamp, candle index, reason, and before/after state.

==================================================
SCENARIO ENGINE REQUIREMENTS
==================================================

Implement a scenario engine that emits exactly one primary scenario per candidate, plus optional secondary flags.

Primary scenarios:
1. liquidity_sweep_reversal
2. level_respect_continuation
3. break_and_retest
4. range_mean_reversion

Secondary scenario flags:
- add_to_winner
- partial_profit
- trailing_stop
- time_invalidation
- news_blackout
- cooldown_block
- retest_failure
- structure_shift
- failed_setup
- conflicting_signal

Scenario evaluation must consider:
- market regime
- zone state
- liquidity context
- session context
- displacement strength
- retest quality
- confirmation candle
- LTF structure shift
- RR potential
- distance to nearest liquidity
- stale setup rules
- invalidation rules

Output:
- scenario name
- confidence / score
- triggering evidence
- rejected alternatives
- entry conditions
- invalidation conditions

==================================================
TRADE CANDIDATE GENERATION
==================================================

Generate candidates only when a scenario is valid.

Candidate generation must:
- avoid duplicates
- respect cooldowns
- respect exposure limits
- reject stale zones
- reject news windows
- reject low RR setups
- reject conflicting signals
- reject weak confirmations
- reject already-tapped invalid setups unless rules explicitly allow them

Candidate generation output must include the full reason chain:
- why candidate was created
- why it passed filters
- why it was not rejected
- which zones / liquidity pools were used
- which timeframe provided confirmation

==================================================
FEATURE ENGINEERING REQUIREMENTS
==================================================

Build scenario-aware features, not generic candle features.

Feature groups:

1. Market structure features
2. Zone features
3. Liquidity features
4. Session features
5. Volatility features
6. Trade context features
7. Label-supporting features

All features must be causal and stored in a versioned feature registry.

==================================================
DATASET GENERATOR REQUIREMENTS
==================================================

Create a trade-level dataset builder.

The dataset must support:
- one row per trade candidate
- one row per executed trade
- one row per scenario instance

At minimum store:
- ids
- timestamps
- symbol
- side
- scenario
- zone metadata
- market state metadata
- feature vector
- decision score
- ML probability
- execution outcome
- label outputs
- reason metadata

Must support:
- wins
- losses
- breakeven
- partial wins
- partial losses
- time-stop exits
- session-close exits
- invalidation exits
- manual skip / filtered candidates
- duplicate candidate suppression
- overlapping candidate arbitration

Persist to parquet / csv / jsonl as configurable.

==================================================
EXECUTION-AWARE LABELING
==================================================

Implement labeling that goes beyond win/loss.

Required outputs:
- binary label
- RR bucket
- triple-barrier outcome
- drawdown bucket
- time decay label
- execution quality label
- filtered vs traded label
- meta-label target

Rules:
- Use causal barrier logic.
- Resolve same-bar TP/SL collisions deterministically.
- Record whether TP or SL was touched first under the chosen priority model.
- Support partial exit labeling.
- Support gap handling.
- Support missing candle handling.
- Support candidate invalidation before entry.

If a trade is skipped, label it as skipped_candidate with reason, not as a failed trade.

==================================================
RULE-BASED SCORING ENGINE
==================================================

Build a transparent score engine.

Inputs:
- HTF alignment
- fresh zone
- liquidity sweep
- session timing
- RR
- confluence count
- zone age
- retest quality
- displacement strength
- volatility regime
- prior failed tests
- distance to next liquidity
- zone rank

Output:
- raw score
- normalized score
- probability bucket
- decision:
  - take
  - reduce_size
  - wait
  - skip
  - only_watch

Must provide explainability:
- every score component
- every weight
- every threshold
- every rejection reason

Use config-driven weights only.

==================================================
META-LABELING / ML PIPELINE
==================================================

Create a meta-labeling pipeline.

Requirements:
- ML predicts whether a rule-generated candidate is worth taking
- ML does not generate raw trade direction
- ML only filters / sizes / ranks

Implement:
- dataset split by time
- train / validation / test
- purged walk-forward or embargoed CV if possible
- calibration
- feature importance
- prediction logging
- model versioning

Baseline models:
- logistic regression
- random forest
- XGBoost or LightGBM if installed

Optional sequence models only if the data supports it:
- LSTM
- temporal CNN
- transformer

Outputs:
- success probability
- loss probability
- RR-threshold probability
- drawdown risk
- recommended size multiplier

Store predictions back into the trade dataset.

==================================================
RL ENVIRONMENT REQUIREMENTS
==================================================

Implement an RL environment focused on execution optimization only.

State should include:
- current price context
- zone distance
- trade age
- unrealized PnL
- realized PnL
- current stop distance
- current target distance
- session state
- volatility regime
- structure state
- trailing status
- partial status
- remaining RR
- drawdown since entry
- nearby liquidity summary

Actions should include:
- hold
- enter
- add
- reduce
- close
- take_partial
- move_stop
- tighten_stop
- widen_stop if risk policy allows
- exit_time_based

Reward must reflect:
- realized profit
- drawdown penalty
- time penalty
- slippage penalty
- overtrading penalty
- risk violations
- execution efficiency
- good trailing behavior
- good partial behavior

Training rules:
- do not train RL before deterministic core is stable
- start offline
- compare against baseline trade management
- keep RL separate from signal generation

==================================================
BACKTESTING REQUIREMENTS
==================================================

Implement backtesting with:
- bar-based mode
- tick-based mode if supported
- multi-timeframe synchronization
- realistic fills
- spread
- slippage
- fees
- partial fills
- order queue logic
- trade cooldowns
- session logic
- news blackout logic
- portfolio exposure limits

Backtest outputs:
- equity curve
- drawdown curve
- PnL
- expectancy
- win rate
- profit factor
- average R
- MAE / MFE
- average trade duration
- scenario-wise stats
- zone-wise stats
- session-wise stats
- regime-wise stats
- ML filter stats
- RL execution stats

==================================================
CONFIGURATION
==================================================

All important parameters must be configurable via YAML or dataclasses:
- session times
- timezones
- zone thresholds
- sweep thresholds
- displacement thresholds
- scoring weights
- RR thresholds
- label barriers
- cooldown durations
- volatility thresholds
- risk limits
- ML thresholds
- RL reward weights

Support:
- symbol-specific configs
- timeframe-specific configs
- strategy-specific configs
- regime-specific overrides

==================================================
TEST REQUIREMENTS
==================================================

Write tests for at least these edge cases:

1. liquidity sweep with no reversal
2. multiple touches before mitigation
3. zone broken and later retested
4. overlapping HTF and LTF zones
5. session change invalidates stale setup
6. news candle triggers blackout
7. partial TP then stop-out
8. same candle hits TP and SL
9. missing bars/gaps in data
10. duplicate candidate suppression
11. ML rejects a valid rule-based trade
12. strong setup with poor execution quality
13. weak setup with great execution but should still be rejected
14. zone superseded by newer HTF zone
15. insufficient RR candidate
16. cooldown-blocked setup
17. retest failure after break
18. scale-in only after new structure confirmation
19. trailing stop only after structure confirmation
20. leakage test for ML features
21. label consistency test
22. zone state history immutability test
23. scenario arbitration test
24. regime transition test
25. session overlap test

==================================================
DOCUMENTATION REQUIREMENTS
==================================================

Add / refresh docs:

docs/architecture.md
docs/zone_state_machine.md
docs/scenario_engine.md
docs/labeling.md
docs/ml_pipeline.md
docs/rl_environment.md
docs/backtesting.md
docs/config_reference.md

Docs must explain:
- how the system works
- where each module lives
- how the state machines work
- how features are built
- how labels are computed
- how ML is trained
- how RL interacts with the trade lifecycle
- how to extend the system safely

README must include:
- project overview
- setup instructions
- config instructions
- run instructions
- testing instructions
- pipeline overview
- limitations and assumptions

==================================================
IMPLEMENTATION CONSTRAINTS
==================================================

- Prefer explicit classes, dataclasses, and typed interfaces.
- Keep modules small and composable.
- Avoid monolithic scripts.
- Avoid hidden global state.
- Avoid hardcoded thresholds in logic.
- Add logging and audit trails for all decisions.
- Keep strategy logic deterministic and reproducible.
- Seed randomness where applicable.
- Store intermediate artifacts for debugging and analysis.

==================================================
ACCEPTANCE CRITERIA
==================================================

The repo is acceptable only if it can:
- detect zones and their lifecycle
- classify scenarios deterministically
- generate trade-level datasets without leakage
- label trades with execution-aware outcomes
- score setups via a transparent rule engine
- train a meta-label model on scenario-aware features
- expose a probability score used only as filter / sizing input
- simulate trade execution realistically
- provide an RL environment focused on execution optimization
- pass edge-case tests for overlapping zones, retests, sweeps, gaps, and session transitions

==================================================
WORK STYLE
==================================================

Before coding:
- inspect the existing repo
- preserve useful infrastructure
- identify current modules that can be reused
- map old code into the new architecture

While coding:
- implement incrementally
- replace placeholders with working code
- keep each change small enough to test
- add or update tests alongside logic
- do not leave core modules as stubs

When uncertain:
prioritize
1. causality
2. determinism
3. explainability
4. modularity
5. testability
6. extensibility

