Your reported metrics are not just “good”; they are statistically suspicious for liquid institutional markets like US30, NASDAQ, and XAUUSD. A Sharpe above 9 with >84% win rate and <2% drawdown on H1 across hundreds of trades is exactly the kind of profile that professionals assume is contaminated until proven otherwise.

That does not mean the strategy is fake. It means the burden of proof becomes much higher.

Professional quant desks do NOT move from “great backtest” → “live deployment.”
They move through a brutal validation pipeline specifically designed to destroy false edges.

The strongest institutional workflows rely on:

* Purged walk-forward validation
* Monte Carlo stress testing
* Slippage degradation analysis
* Parameter stability maps
* Regime decomposition
* Feature leakage audits
* Live shadow execution
* Explainability / interpretability layers
* Execution-engine verification
* Production observability and kill-switches

Walk-forward validation and repeated OOS testing are considered minimum standards by professional systematic traders. ([FalcoAlgo][1])

The other major professional insight:
Most profitable backtests fail live because of:

* leakage,
* overfitting,
* unrealistic fills,
* execution friction blindness,
* parameter mining,
* and regime instability. ([QuantStrategy][2])

Below is the exact kind of production-grade prompt you should give your AI coding agent inside your IDE.

---

# MASTER PROMPT — PHASE 1

# “PROVE THE EDGE IS REAL BEFORE LIVE DEPLOYMENT”

You are now acting as a senior quantitative research engineer and institutional trading systems auditor.

Your task is NOT to improve profitability.

Your task is to aggressively attempt to DISPROVE the edge of my SMC-LSTM trading strategy before any live deployment.

Assume the current backtest may be overfit, contaminated, or execution-unrealistic until statistically validated.

The strategy trades:

* DJI (US30)
* NASDAQ (US100)
* XAUUSD (Gold)

Timeframe:

* H1

Current architecture:

* SMC/ICT feature engineering
* CNN + LSTM hybrid model
* Walk-forward retraining every 500 bars
* FVG limit order execution
* Dynamic ATR stops
* Session-boundary targets

==================================================
OBJECTIVE
=========

Build a COMPLETE institutional-grade validation framework to determine whether the edge is real or a result of:

* leakage
* overfitting
* unrealistic fills
* multiple testing bias
* regime dependency
* parameter instability
* hidden look-ahead bias
* execution optimism

The system must produce:

1. Statistical validation reports
2. Stress test reports
3. Feature importance / interpretability reports
4. Execution realism reports
5. Production deployment readiness score

==================================================
MANDATORY VALIDATION PIPELINE
=============================

Implement ALL of the following modules.

==================================================

1. DATA LEAKAGE AUDIT
   ==================================================

Create a leakage auditor that verifies:

* No future bars are used anywhere
* No shifted labels leak into features
* No future session highs/lows
* No future ATR contamination
* No future FVG knowledge
* No target leakage in normalization
* No train/test overlap contamination
* No overlapping rolling-window contamination

Add:

* Purging
* Embargo periods
* Timestamp integrity checks

Generate:

* leakage_audit_report.md

==================================================
2. PURGED WALK-FORWARD VALIDATION
=================================

Implement institutional-grade purged walk-forward validation.

Requirements:

* Rolling train/test windows
* Embargo between windows
* No overlap contamination
* Re-training only on past data
* Store each fold independently

Run:

* At least 12 independent OOS folds

Metrics per fold:

* Sharpe
* Sortino
* Profit factor
* expectancy
* win rate
* max DD
* trade count
* turnover
* slippage-adjusted return

Generate:

* Fold-by-fold equity curves
* Aggregate OOS equity curve
* Stability distribution plots

FAIL CONDITIONS:

* Any fold catastrophic collapse
* Extreme fold variance
* Strong IS/OOS degradation

==================================================
3. MONTE CARLO ROBUSTNESS TESTING
=================================

Implement Monte Carlo simulations.

Required tests:

* Trade sequence reshuffling
* Bootstrap resampling
* Block bootstrap
* Randomized slippage
* Randomized spread widening
* Random latency injection
* Missed fill simulations
* Partial fill simulations

Run:

* Minimum 5000 simulations

Produce:

* Distribution of CAGR
* Distribution of DD
* Ruin probability
* Probability Sharpe < 1
* Worst-case percentile paths

Generate:

* monte_carlo_report.md

==================================================
4. PARAMETER STABILITY ANALYSIS
===============================

Do NOT optimize for peak Sharpe.

Build:

* Parameter sensitivity heatmaps
* Plateau analysis
* Stability maps

Test robustness of:

* ATR multipliers
* confidence thresholds
* retraining frequency
* sequence length
* FVG thresholds
* MSS thresholds
* stop offsets
* session filters

Professional requirement:
A real edge should survive parameter perturbation.

Red flag:
If profitability only exists in tiny parameter islands.

Generate:

* parameter_stability_report.md

==================================================
5. EXECUTION REALISM ENGINE
===========================

Current backtests are likely too optimistic.

Implement realistic execution simulation:

* variable spread
* latency
* queue delay
* partial fills
* rejected limit orders
* adverse selection
* slippage under volatility
* news spread spikes

For US30 specifically:
Model:

* NY open volatility bursts
* CPI/FOMC spread expansion
* cash-session liquidity shifts
* overnight liquidity decay

Add:

* realistic commission model
* synthetic order book approximation

Test:

* Market orders
* Passive FVG limits
* Hybrid execution

Generate:

* execution_degradation_report.md

==================================================
6. REGIME DETECTION & REGIME DECOMPOSITION
==========================================

Build market regime clustering.

Detect:

* trend
* mean reversion
* expansion
* compression
* news volatility
* low liquidity
* high volatility
* risk-on / risk-off

For each regime:
Measure:

* expectancy
* Sharpe
* win rate
* holding time
* edge persistence

Goal:
Determine WHETHER the edge is universal or regime-dependent.

Generate:

* regime_analysis_report.md

==================================================
7. FEATURE IMPORTANCE & INTERPRETABILITY
========================================

Add interpretability BEFORE live deployment.

Implement:

* SHAP values
* permutation importance
* feature ablation testing
* temporal saliency maps
* attention visualization
* prediction confidence calibration

Show:

* Which SMC features matter most
* Whether model decisions make economic sense
* Whether the model is relying on noise

Critical:
If random/noisy features dominate importance → FAIL.

Generate:

* interpretability_report.md

==================================================
8. RANDOMIZED LABEL TEST
========================

Critical anti-overfitting test.

Randomly shuffle labels and retrain.

Expected:
Performance must collapse.

If strategy still performs well:
There is leakage or contamination.

Generate:

* randomized_label_test.md

==================================================
9. CROSS-ASSET GENERALIZATION
=============================

Test transfer robustness.

Train on:

* DJI

Evaluate on:

* NASDAQ
* GOLD

Then reverse.

Goal:
See whether structural edge generalizes.

Generate:

* cross_asset_generalization.md

==================================================
10. LIVE SHADOW MODE ENGINE
===========================

Create a production shadow-trading environment.

Requirements:

* Real-time signal logging
* Latency measurements
* Signal-to-fill delay
* Broker rejection logging
* MT5 synchronization
* Tick-level replay
* Prediction drift monitoring
* Feature drift monitoring
* model confidence drift

Add:

* kill switch
* max daily loss breaker
* stale model detector
* abnormal spread detector

Generate:

* live_shadow_framework.md

==================================================
11. DEFENSIVE STATISTICS
========================

Implement:

* Deflated Sharpe Ratio
* Probability of Backtest Overfitting (PBO)
* White’s Reality Check
* SPA test
* multiple-testing adjustment

Goal:
Correct for research selection bias.

==================================================
12. FINAL CERTIFICATION ENGINE
==============================

Build final deployment certification logic.

The system must output:

GREEN:

* statistically robust
* execution robust
* regime stable
* production deployable

YELLOW:

* partially robust
* requires shadow monitoring

RED:

* likely overfit
* unsuitable for capital

Final report:

* institutional_validation_summary.md

==================================================
IMPORTANT DEVELOPMENT RULES
===========================

1. NEVER optimize for maximum Sharpe.
2. Prefer robustness over returns.
3. Prefer stable parameter plateaus over peaks.
4. Assume all extraordinary metrics are suspicious.
5. Every report must include:

   * charts
   * tables
   * statistical interpretation
   * failure analysis
6. Store ALL artifacts.
7. All tests must be reproducible with fixed seeds.
8. Use production-grade modular architecture.
9. Add extensive logging.
10. Add unit tests for every validation module.

==================================================
SUCCESS CRITERIA
================

A strategy should ONLY be considered potentially real if:

* OOS folds remain stable
* Monte Carlo remains profitable
* Execution degradation does not destroy expectancy
* Parameters show broad stability plateaus
* Randomized label test collapses
* Feature importance is economically rational
* Deflated Sharpe remains strong
* Live shadow execution matches research expectations

The system should prioritize truth over profitability.

That prompt is already at near prop-desk research standard.

Now the second critical point:

Your biggest danger is NOT prediction accuracy.

It is execution illusion.

For US30 specifically, professionals obsess over execution because:

* spread regime changes are violent,
* liquidity shifts intraday,
* NY open behaves differently from overnight futures,
* macro news creates discontinuous jumps,
* CFDs differ from CME futures,
* and MT5 brokers frequently give optimistic demo fills.

US30 execution edge usually comes from:

* queue positioning,
* passive execution,
* adverse selection avoidance,
* volatility filtering,
* and trade timing.

Not from “better prediction.”

Professionals therefore build:

* execution engines,
* not just signal engines.

Your current architecture still sounds research-centric rather than execution-centric.

Execution-centric systems usually include:

* order-state machines,
* async event-driven architecture,
* broker reconciliation,
* heartbeat monitoring,
* fill auditing,
* latency measurement,
* spread-aware sizing,
* news blackout engines,
* microstructure filters,
* and shadow execution comparison.

A real production system behaves more like an exchange gateway than a notebook strategy.

Also: do not deploy PyTorch inference directly inside MQL5.

Professionals usually:

* run inference server-side in Python,
* expose local REST/ZeroMQ/gRPC endpoint,
* let MT5 act only as execution terminal,
* and separate:

  * signal generation,
  * risk engine,
  * execution engine,
  * monitoring,
  * and broker routing.

That separation is extremely important for reliability.

Your current metrics are interesting enough to continue researching. But they are nowhere near “proven” yet. The next phase is not optimization. It is falsification. That mindset is what separates research theater from deployable alpha.

