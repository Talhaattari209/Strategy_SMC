# SMC Platform Upgrade Plan (v2.0 — Full Detail)
## `src/` improved with `coding-strategy-main` infrastructure
> **Goal**: Maximize strategy return. SMC stays the sole signal source. ML/RL filters and optimizes.

---

## Gap Analysis

### `src/` — What to PRESERVE

| Module | Description | Status |
|--------|-------------|--------|
| `scenarios/engine.py` | Liquidity Sweep, BOS/CHoCH, Level Respect, Break & Retest, Range MR | ✅ Keep — Alpha Source |
| `zones/engine.py` | FVG/OB state machine (FRESH→TAPPED→MITIGATED→BROKEN), time decay | ✅ Keep & Harden |
| `market_model/engine.py` | Swing detection, structural bias, liquidity pools, session H/L | ✅ Keep & Complete |
| `data/contracts.py` | `Zone`, `TradeCandidate`, `StructurePoint`, `LiquidityPool`, `Trade` | ✅ Keep & Extend |
| `labels/labeler.py` | Triple-barrier labeling (TP/SL/Time) with MAE/MFE tracking | ✅ Keep as-is |
| `rl/execution_env.py` | `gymnasium`-compatible execution environment (5 actions) | ✅ Keep & Upgrade |
| `rl/agent.py` | PPO agent via Stable Baselines 3 | ✅ Keep & Upgrade |
| `rl/bo_optimizer.py` | Bayesian Optimization for SMC static params | ✅ Keep as-is |
| `rl/orchestrator.py` | BO→ML→RL pipeline with 3-way data split | ✅ Keep & Wire |
| `ml/pipeline.py` | RandomForest walk-forward meta-labeling (TimeSeriesSplit) | ⚠️ Upgrade ML internals |
| `risk/manager.py` | Max trades, cooldown, max exposure | ⚠️ Major Upgrade needed |
| `features/extractor.py` | 7 features (zone, session, volatility, sweep) — many placeholders | ⚠️ Major Upgrade needed |
| `backtest/engine.py` | MTF loop wired to SMC, basic fill logic | ⚠️ Upgrade to Event-Driven |

### `coding-strategy-main/` — What to IMPORT

| Module | Contribution |
|--------|-------------|
| `core/math_engine/stochastic_processes.py` | `MonteCarloEngine`, `GeometricBrownianMotion`, `OrnsteinUhlenbeck` |
| `core/math_engine/time_series.py` | `GARCH11` volatility forecast, `FourierCycleDetector` |
| `core/math_engine/markov_bayesian.py` | `HiddenMarkovModel` (4-state Viterbi), `BayesianUpdater`, `DiscreteMarkovChain` |
| `core/math_engine/finance_models.py` | `KellyCriterion`, `MertonJumpDiffusion`, `ExpectancyCalculator` |
| `core/math_engine/linear_algebra.py` | `PCAReducer`, `OLSRegression` for feature compression |
| `core/contracts/spec.py` | `InstrumentSpec`, `ContractManager`, `SessionType` |
| `indicators/trend_filter.py` | `KalmanTrendFilter` (position/velocity/acceleration), `HurstPersistence` |
| `regime/engine.py` | `RegimeEngine` → `RegimeType` classification |
| `features/technical_engine.py` | SMA, EMA, ATR, RSI, Bollinger, Donchian, VWAP, Z-Score factory |
| `risk/asset_aware_risk.py` | `MultiAssetRiskEngine` + `CrashProtectionModule` with cooldowns |
| `execution/engine/base.py` | Session-aware slippage, SDE-based fill model |
| `ml/meta_labeling/model.py` | `MetaModel` with GARCH + Monte Carlo scoring |
| `ml/pattern_recognition/model.py` | `PatternRecognizer` (CNN-LSTM proxy) |
| `research/optimization/bayesian_engine.py` | `BayesianOptimizationEngine` (Optuna/TPE) |
| `core/analytics/factor_engine.py` | IC tracking, alpha decay, PnL attribution |
| `backtest/engine/simulator.py` | Full event-driven simulator with gap/swap/attribution |

---

## Phase 1: Math Engine & Contract Foundation (Days 1–2)

**Goal**: Establish all foundational tools. Nothing else works without this.

**Actions:**
1. Create `src/core/math_engine/` directory.
2. Copy these 5 files from `coding-strategy-main/src/core/math_engine/`:
   - `stochastic_processes.py` — Monte Carlo + GBM
   - `time_series.py` — GARCH11 + Fourier
   - `markov_bayesian.py` — HMM 4-state
   - `finance_models.py` — Kelly + Merton + Expectancy
   - `linear_algebra.py` — PCA + OLS
3. Create `src/config/instruments.py` — port `InstrumentSpec` and `ContractManager`.
4. Add example specs:
   - Gold CFD: `point_value=1.0`, `swap_long=-3.5`, `spread_base=0.3`, `allow_overnight=True`
   - Index CFD (SPX): `point_value=1.0`, `swap_long=-1.2`, `spread_base=0.5`
   - Stock (AAPL): `allow_short=False`, `dividend_yield=0.005`, `allow_overnight=True`
5. Extend `src/data/contracts.py`:
   - Add `RegimeType` enum (TRENDING_BULL, TRENDING_BEAR, BREAKOUT, PULLBACK, RANGING, MEAN_REVERSION, VOLATILE_UNSTABLE)
   - Add `StrategyFamily` enum (to link SMC scenarios to risk buckets)
   - Add `Position` dataclass (size, entry_price, stop_loss, take_profit, entry_ts)
   - Add `FillResult` dataclass (fill_price, slippage, commission)

**Files Added:** `src/core/math_engine/*.py`, `src/config/instruments.py`  
**Files Modified:** `src/data/contracts.py`

---

## Phase 2: SMC Signal Hardening (Days 3–4)

**Goal**: Stop generating low-quality SMC candidates. Every improvement here directly removes losing trades.

### 2A. Zone Engine (`src/zones/engine.py`)

**Problems:** No Order Block detection. Zones treated as equal regardless of strength. No quality score.

**Changes:**
1. **Add Order Block Detection** in `_detect_new_zones()`:
   - Bullish OB = last bearish candle before a bullish BOS (body > 60% of range).
   - Bearish OB = last bullish candle before a bearish BOS.
2. **Freshness Decay**: Replace binary freshness with `zone.freshness -= 0.15 * zone.touch_count` on every touch.
3. **Zone Quality Score**: Add `zone.quality_score = zone.strength * zone.freshness * (1.0 if zone.zone_type == OB else 0.85)`.
4. **FVG Strength**: Score FVGs by `gap_size / atr_14`. Large gaps relative to ATR are higher quality.

### 2B. Scenario Engine (`src/scenarios/engine.py`)

**Problems:** Candidates created with no displacement check. No HTF alignment requirement. All scenarios fire in all regimes.

**Changes:**
1. **Liquidity Sweep Reversal**: Add `_confirm_displacement()` — the candle immediately after the sweep must have body > 55% of its total range. Reject candidates that fail.
2. **Level Respect Continuation**: Require `market_model._current_bias() == zone.direction`. Only trade continuations that align with structural bias.
3. **Break & Retest**: Add "retest quality" — the retest candle must close BACK ABOVE (for bullish) or BELOW (for bearish) the BOS level. No wick-only touches.
4. **Add HTF Confluence Scenario**: Fire when a LTF zone overlaps with an HTF zone within 0.1% of price. Weight: `confidence += 0.2`.
5. **Add regime filter to `evaluate()`**: Accept `RegimeType` parameter. Map scenarios to allowed regimes:
   - `liquidity_sweep_reversal` → TRENDING_BULL or TRENDING_BEAR only
   - `range_mean_reversion` → RANGING or MEAN_REVERSION only
   - `break_and_retest` → BREAKOUT only
   - `level_respect_continuation` → PULLBACK, TRENDING_* 

### 2C. Market Model (`src/market_model/engine.py`)

**Problems:** `_update_regime()`, `_detect_inducement()`, `_update_fib_zones()` are empty stubs.

**Changes:**
1. **Complete `_update_regime()`**: Wire to `RegimeEngine` (Phase 3). Store result as `self.current_regime`.
2. **Complete `_detect_inducement()`**: Detect the first SH/SL formed AFTER the most recent BOS. This is internal liquidity the market will likely sweep next.
3. **Complete `_update_fib_zones()`**: Expose `self.premium_zone`, `self.discount_zone`, `self.equilibrium` as floats. Reject long candidates that are in the premium zone (>50% fib) and short candidates in discount zone.

**Files Modified:** `src/zones/engine.py`, `src/scenarios/engine.py`, `src/market_model/engine.py`

---

## Phase 3: Regime Intelligence (Day 5)

**Goal**: Tell the system which "mode" the market is in, so only regime-appropriate SMC scenarios fire.

**Actions:**
1. Create `src/regime/engine.py` — port `RegimeEngine` from `coding-strategy-main`.
2. Create `src/indicators/trend_filter.py` — port `KalmanTrendFilter` and `HurstPersistence`.
3. **Wire into BacktestEngine**: Call `regime_engine.classify(candles)` at each bar. Pass `RegimeType` into `scenario_engine.evaluate()`.
4. **Add HMM Layer** using `core/math_engine/markov_bayesian.py`:
   - Fit HMM on rolling 100-bar returns.
   - Use `BayesianUpdater` to track regime transition probabilities.
   - If `P(regime_change) > 0.7`, pause signal generation for 3 bars.

**Output per bar**: `{"direction": 1/-1, "strength": float, "acceleration": float, "regime": RegimeType, "hurst": float}`

**Files Added:** `src/regime/engine.py`, `src/indicators/trend_filter.py`  
**Files Modified:** `src/backtest/engine.py` (wire-in)

---

## Phase 4: Feature Engineering Upgrade (Day 6)

**Goal**: Give the ML model real, meaningful features — not placeholders.

**Actions:**
1. Create `src/features/technical_engine.py` — port `TechnicalFeatureEngine` from `coding-strategy-main`.
2. **Rewrite `src/features/extractor.py`**. Replace all placeholders. Add:

| Feature | Formula | Source |
|---------|---------|--------|
| `zone_quality_score` | `zone.freshness * zone.strength` | ZoneEngine |
| `zone_touch_count` | `zone.touch_count` | ZoneEngine |
| `htf_confluence` | Count of HTF zones within 0.1% of entry | MarketModel |
| `displacement_body_pct` | `candle_body / candle_range` on sweep candle | ScenarioEngine |
| `sweep_depth_pct` | `(sweep_high - last_sh) / last_sh` | ScenarioEngine |
| `dist_to_inducement` | Price distance to next internal liquidity | MarketModel |
| `fib_zone` | Is entry in Premium(1), Discount(-1), or Equilibrium(0)? | MarketModel |
| `kalman_velocity` | From `KalmanTrendFilter.state[1]` | TrendModule |
| `kalman_acceleration` | From `KalmanTrendFilter.state[2]` | TrendModule |
| `hurst_exponent` | From `HurstPersistence.calculate()` | TrendModule |
| `garch_vol_forecast` | Predicted next-bar volatility | GARCH11 |
| `session_type` | 0=Asia, 1=London, 2=NY, 3=Overlap, 4=Close | ContractManager |
| `atr_14` | 14-bar ATR | TechnicalFeatureEngine |
| `rsi_14` | 14-bar RSI | TechnicalFeatureEngine |
| `bb_width` | (upper-lower)/mid of Bollinger Bands | TechnicalFeatureEngine |
| `scenario_type_enc` | Encoded: 0=sweep, 1=bos_retest, 2=level, 3=htf_confluence | ScenarioEngine |

3. **Add PCA compression**: Use `PCAReducer` to compress the 17-feature vector into top 10 principal components for the ML model.

**Files Modified:** `src/features/extractor.py`  
**Files Added:** `src/features/technical_engine.py`

---

## Phase 5: Meta-Model (ML) Upgrade (Days 7–8)

**Goal**: Replace the basic RandomForest with a context-aware, stochastically calibrated meta-model.

**Actions:**

### 5A. Rewrite `src/ml/pipeline.py` → `src/ml/meta_labeling/model.py`

New `MetaModel.predict(features)` pipeline:

**Step 1 — Volatility Forecast (GARCH)**:
```
forecasted_vol = GARCH11.forecast(last_return)
```

**Step 2 — Monte Carlo Edge Estimation**:
- Set `drift = kalman_velocity * 0.05 + (0 if hurst < 0.5 else 0.02)`
- Run `MonteCarloEngine(n_paths=500).simulate(entry_price, steps=30, GBM(drift, forecasted_vol))`
- Compute `mc_prob = mean(paths[:, -1] > entry_price)` for longs (inverted for shorts)

**Step 3 — RandomForest (Walk-Forward)**:
- Keep existing `TimeSeriesSplit` training but with the new 17-feature vector.
- Output `rf_prob = model.predict_proba(features)[0][1]`

**Step 4 — Contextual Calibration**:
- `session_bonus = +0.05` if London/NY overlap, `-0.15` if Close session
- `zone_penalty = -0.15` if `zone_touch_count >= 3`
- `confluence_bonus = +0.10` if `htf_confluence >= 2`
- `displacement_bonus = +0.08` if `displacement_body_pct > 0.65`

**Step 5 — Blend**:
```
final_prob = 0.4 * rf_prob + 0.4 * mc_prob + 0.2 * heuristic_score
```

**Gate**: Reject candidate if `final_prob < 0.62`.

### 5B. Pattern Recognizer

Port `PatternRecognizer` from `coding-strategy-main/src/ml/pattern_recognition/model.py`. Wire it as a secondary filter:
- Score the 30-bar price window around the signal.
- If `pattern_label == "MATURE_CONSOLIDATION_BREAKOUT_PENDING"` and SMC scenario is `range_mean_reversion`, boost probability by 0.08.
- If `pattern_label == "STRONG_SMC_BULLISH_REVERSAL"` and SMC scenario is `liquidity_sweep_reversal`, boost by 0.10.

### 5C. Labeler Upgrade (`src/labels/labeler.py`)

Add to existing triple-barrier logic:
- Track `mfe` (Maximum Favorable Excursion) and `mae` (Maximum Adverse Excursion) in bars, not just price.
- Add `execution_quality` score: `(entry_price - zone_lower_bound) / zone_width` for longs (how precise the fill was).

**Files Modified:** `src/ml/pipeline.py` → refactor to `src/ml/meta_labeling/model.py`  
**Files Added:** `src/ml/pattern_recognition/model.py`

---

## Phase 6: RL Execution Environment Upgrade (Days 9–10)

**Goal**: Make the existing RL agent smarter by giving it access to the Math Engine state.

### 6A. Upgrade `src/rl/execution_env.py`

**Current observation (10 features)**: `[price_rel, zone_dist, trade_age, pnl, volatility, stop_dist, target_dist, is_entered, is_partialed, drawdown]`

**New observation (15 features)** — add 5 Math Engine features:
- `kalman_velocity` — momentum direction signal
- `kalman_acceleration` — is momentum accelerating or decelerating?
- `garch_vol_forecast` — predicted next-bar volatility
- `hurst_exponent` — is regime persistent or mean-reverting?
- `mc_edge` — live Monte Carlo edge for current position (re-computed every 5 steps)

**Upgrade Action Space** to 6 actions:
- 0: Hold
- 1: Enter
- 2: Partial Exit (25%)
- 3: Move SL to Break-Even
- 4: Scale In (add 50% more)
- 5: Full Close

**Upgrade Reward Function** — replace raw PnL reward with **Kelly-based logarithmic growth**:
```python
win_prob = meta_model.predict(current_features)
kelly_f = KellyCriterion.calculate_fraction(win_prob, rr=current_rr)
log_growth = np.log(1 + kelly_f * pnl_normalized)
reward = log_growth - time_penalty
```

### 6B. Keep `src/rl/agent.py` (PPO via Stable Baselines 3)

No changes to the training interface. The agent benefits automatically from the improved observation space.

### 6C. Upgrade `src/rl/orchestrator.py` & `bo_optimizer.py`

**Actions:**
1. **Port `BayesianOptimizationEngine`** from `coding-strategy-main/src/research/optimization/`.
2. **Upgrade `bo_optimizer.py`**: Replace the manual random/grid suggestion logic with the `Optuna`-based TPE engine.
3. **Connect to Orchestrator**: The orchestrator now uses `BayesianOptimizationEngine.optimize()` to find the best static SMC parameters before handing off to the ML/RL layers.

**Files Modified:** `src/rl/execution_env.py`, `src/rl/bo_optimizer.py`, `src/rl/orchestrator.py`

---

## Phase 7: Multi-Asset Risk Engine (Day 11)

**Goal**: Replace the thin `RiskManager` with asset-class-aware, crash-resistant logic.

**Actions:**
1. Create `src/risk/asset_aware_risk.py` — port `MultiAssetRiskEngine` + `CrashProtectionModule`.
2. **Keep `src/risk/manager.py`** as a thin wrapper that delegates to the new engine.
3. **Add SMC-specific risk rules** to `MultiAssetRiskEngine.validate_trade()`:
   - Reject if `zone.touch_count >= 3` (exhausted zone)
   - Reject if `zone.freshness < 0.35` (too weak)
   - Reject if `fib_zone == "premium"` for longs or `"discount"` for shorts (bad entry context)
   - Reject if `session == CLOSE` and `allow_overnight == False`
4. **Add per-scenario exposure limits:**
   - `liquidity_sweep_reversal`: max 3 concurrent, max 30% equity exposure
   - `range_mean_reversion`: max 2 concurrent, max 20% equity exposure
5. **Kelly Sizing**: Replace fixed 1% risk with `KellyCriterion.calculate_fraction(meta_prob, rr_target)`.

**Files Modified:** `src/risk/manager.py`  
**Files Added:** `src/risk/asset_aware_risk.py`

---

## Phase 8: Execution Engine Upgrade (Day 12)

**Goal**: Simulate realistic fills for CFD and Stock instruments.

**Actions:**
1. Create `src/execution/engine.py` — port `ExecutionEngine` from `coding-strategy-main`.
2. **Session-aware spread multipliers** (wired via `InstrumentSpec`):
   - Asia: `1.5×`  |  London: `1.0×`  |  NY: `1.0×`  |  Overlap: `0.8×`  |  Close: `5.0×`
3. **SDE-based slippage** using `MicrostructureSDE` from `stochastic_calculus.py`.
4. **Order Type Decision** for SMC entries:
   - FVG Mitigation → `limit` order at zone midpoint
   - Liquidity Sweep → `market` order (fast entry required)
   - BOS Retest → `limit` order at BOS level

**Files Added:** `src/execution/engine.py`

---

## Phase 9: Event-Driven Backtester Replacement (Days 13–14)

**Goal**: Replace the simple loop with a full production-grade simulator.

**Actions:**
1. **Rewrite `src/backtest/engine.py`** using `EventDrivenBacktester` from `coding-strategy-main` as the template.
2. **Preserve SMC wiring** — the primary signal pipeline is:
   ```
   Candle → MarketModel → ZoneEngine → ScenarioEngine
        → RegimeEngine → FeatureExtractor → MetaModel + PatternRecognizer
        → CrashProtectionModule → MultiAssetRiskEngine → ExecutionEngine
   ```
3. **Add realistic simulations:**
   - **Overnight Gaps**: If `time_diff > 24h`, apply gap slippage to open positions.
   - **Swaps**: Apply `InstrumentSpec.swap_long/short` at 22:00 UTC daily.
   - **Dividends**: Apply `spec.dividend_yield / 365` for open stock positions.
4. **PnL Attribution by SMC Scenario**: Track `scenario_pnl["liquidity_sweep_reversal"]`, `scenario_pnl["bos_retest"]`, etc.
5. **Detailed PnL Decomposition**: `gross_pnl`, `net_pnl`, `commissions`, `slippage_total`, `financing_costs`.

**Files Modified:** `src/backtest/engine.py`

---

## Phase 10: Factor Attribution & Research Tracking (Day 15)

**Goal**: Know *which* SMC setup is working in *which* regime on *which* asset.

**Actions:**
1. Create `src/research/tracking/` directory.
2. Port `factor_engine.py` → `src/research/tracking/factor_engine.py`.
3. Port `metrics.py` → `src/research/tracking/metrics.py` (Sharpe, MaxDD, Win Rate).
4. **Track by dimension** after each backtest run:
   - Per SMC scenario type
   - Per zone type (FVG vs OB)
   - Per session (London/NY/Asia)
   - Per RegimeType at signal time
   - Per HTF zone timeframe
5. **Print attribution table** at end of backtest:
   ```
   Scenario            | Trades | Win% | Avg RR | Sharpe | IC
   liquidity_sweep_rev | 42     | 58%  | 2.3    | 1.42   | 0.14
   bos_retest          | 28     | 62%  | 2.1    | 1.18   | 0.11
   range_mr            | 19     | 47%  | 1.8    | 0.61   | 0.03 ← Cut this
   ```

**Files Added:** `src/research/tracking/factor_engine.py`, `src/research/tracking/metrics.py`

---

## Phase 11: Bayesian Parameter Tuning & Search Spaces (Day 16)

**Goal**: Use the new optimization engine to find the "sweet spot" for SMC detection parameters.

**Actions:**
1. **Implement `TuningObjectiveFactory`**: Define search spaces specifically for SMC:
   - `fvg_gap_threshold`: `float [0.5, 2.5]` (multiple of ATR)
   - `ob_body_pct`: `float [0.5, 0.8]` (confirmation strength)
   - `displacement_confirm_threshold`: `float [0.4, 0.75]`
   - `zone_freshness_decay_rate`: `float [0.05, 0.3]`
2. **Objective Function**: Build a backtest-wrapped objective that returns the **Calmar Ratio** (PnL / MaxDD) to ensure robustness.
3. **Cross-Validation**: Implement "Purged K-Fold" within the optimization loop to prevent overfitting parameters to specific market regimes.

**Files Added:** `src/research/optimization/bayesian_engine.py`

---

## Phase 12: Tests (Days 17–18)

| Test | What it validates |
|------|-------------------|
| `test_displacement_confirm` | False sweeps (wick-only, no impulsive follow) are rejected |
| `test_zone_freshness_decay` | Zone quality drops with each touch |
| `test_htf_confluence` | Trade blocked without HTF zone alignment |
| `test_regime_gating` | Range-MR scenario blocked in TRENDING regime |
| `test_mc_edge_gating` | Candidate with MC prob < 0.62 is rejected |
| `test_kelly_sizing` | Position size scales with MetaModel probability |
| `test_crash_defense` | Vol spike triggers cooldown and blocks trades |
| `test_session_spread` | Asia spread > London spread |
| `test_overnight_financing` | Swap cost applied at 22:00 UTC |
| `test_rl_observation_space` | 15-feature observation builds correctly |
| `test_gold_backtest` | End-to-end for XAUUSD |
| `test_spx_backtest` | End-to-end for SPX |

---

## Final Architecture

```
src/
├── config/
│   └── instruments.py        ← NEW: InstrumentSpec for Gold, SPX, Stocks
├── core/
│   └── math_engine/          ← NEW: GBM, GARCH, HMM, Kelly, PCA, Merton
├── data/
│   └── contracts.py          ← EXTENDED: RegimeType, Position, FillResult
├── market_model/
│   └── engine.py             ← COMPLETED: regime, inducement, fib zones
├── zones/
│   └── engine.py             ← HARDENED: OB detection, freshness decay, quality
├── scenarios/
│   └── engine.py             ← HARDENED: displacement confirm, regime gating, HTF confluence
├── indicators/
│   └── trend_filter.py       ← NEW: Kalman + Hurst
├── regime/
│   └── engine.py             ← NEW: RegimeEngine + HMM
├── features/
│   ├── extractor.py          ← UPGRADED: 17 real features (no placeholders)
│   └── technical_engine.py   ← NEW: Indicator factory
├── labels/
│   └── labeler.py            ← UPGRADED: MAE/MFE/execution_quality
├── ml/
│   ├── meta_labeling/
│   │   └── model.py          ← NEW: GARCH+MC+RF blend model
│   └── pattern_recognition/
│       └── model.py          ← NEW: CNN-LSTM proxy
├── rl/
│   ├── execution_env.py      ← UPGRADED: 15-feature obs, Kelly reward
│   ├── agent.py              ← UNCHANGED (PPO via SB3)
│   ├── bo_optimizer.py       ← UNCHANGED
│   ├── orchestrator.py       ← WIRED to new MetaModel
│   └── models.py             ← UNCHANGED
├── risk/
│   ├── manager.py            ← THIN WRAPPER → delegates
│   └── asset_aware_risk.py   ← NEW: Multi-asset + Crash Protection
├── execution/
│   └── engine.py             ← NEW: Session-aware, SDE fills
├── backtest/
│   └── engine.py             ← REPLACED: Event-driven, gap/swap/attribution
└── research/
    └── tracking/
        ├── factor_engine.py  ← NEW: IC decay + attribution
        └── metrics.py        ← NEW: Sharpe, MaxDD, Win Rate
```

---

## Expected Return Impact

| Improvement | Mechanism | Expected Impact |
|-------------|-----------|-----------------|
| Displacement Confirmation | Filters false sweeps | -20% false signals |
| Zone Freshness Gating | Stops trading exhausted zones | +15% Win Rate |
| HTF Confluence Requirement | Institutional alignment | +10-20% Avg RR |
| Regime Gating (HMM) | Stops wrong-regime scenarios | -30% losing trades |
| Monte Carlo Gating (MC > 62%) | Math-verified edge | +8-12% Win Rate |
| GARCH Vol-Scaled SL/TP | Adaptive to volatility | -15% Max Drawdown |
| Kalman Feature in RL | Faster momentum detection | +5-10% entry quality |
| Kelly Sizing | Optimal compounding | Compounded growth ↑ |
| Session-Aware Execution | Reduced slippage costs | -30% execution drag |
| Crash Cooldowns | Capital preservation | Drawdown cap |

---

## Implementation Order

| Day | Phase | Priority |
|-----|-------|----------|
| 1–2 | Phase 1: Math Engine + Contracts | 🔴 Critical — Enables everything |
| 3–4 | Phase 2: SMC Hardening | 🔴 Highest ROI |
| 5 | Phase 3: Regime Intelligence | 🔴 Highest ROI |
| 6 | Phase 4: Feature Engineering | 🟠 High |
| 7–8 | Phase 5: Meta-Model (ML) | 🟠 High |
| 9–10 | Phase 6: RL Upgrade | 🟡 Medium-High |
| 11 | Phase 7: Risk Engine | 🟠 High |
| 12 | Phase 8: Execution Engine | 🟡 Medium |
| 13–14 | Phase 9: Backtester | 🟠 High |
| 15 | Phase 10: Attribution | 🟡 Medium |
| 16 | Phase 11: Bayesian Tuning | 🟠 High |
| 17–18 | Phase 12: Tests | 🔴 Required |

---

## Non-Negotiable Rules

1. **SMC is the ONLY signal source** — `ScenarioEngine` stays the sole generator of candidates.
2. **ML/RL are filters** — They score, gate, and optimize. They never generate alpha.
3. **No OFI/microstructure signals** — No order book, no footprint, no depth imbalance.
4. **Zone detection stays deterministic** — Rule-based FVG and OB logic only.
5. **The BO→ML→RL pipeline is preserved** — Only its internal components are upgraded.
