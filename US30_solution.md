Here is a structured implementation plan tailored to **US30 / Dow Jones** automation.

US30 is not just “another index”: the Dow Jones Industrial Average is a **price-weighted** basket of **30 U.S. blue-chip companies**, and the tradable futures market runs nearly **24/5** while the underlying cash market has a concentrated **9:30 a.m.–4:00 p.m. ET** core session with explicit open/close auction mechanics. That combination makes **session timing, liquidity transitions, and event filters** much more important than in slower, smoother instruments. ([S&P Global][1])

Also, your current setup is heading in the right direction: on your own report, the stronger configuration is the one with **much lower trade count, lower drawdown, and higher quality confirmation**. For US30, that is the right bias. Opening and closing periods are well-known high-activity windows, and academic work on index futures opening-range breakout specifically notes that volume and return fluctuations peak around the market open and close. ([ResearchGate][2])

## Phase 1 — Lock the research foundation

**Goal:** make sure the strategy is tested on the right market structure before optimizing anything else.

**Work to do**

* Separate the strategy into modules: data, regime detection, signal generation, risk, execution, reporting.
* Build a clean trade journal with the exact reason for every entry and exit.
* Add friction modeling: spread, slippage, and delayed fills.
* Split history into train / validation / forward-test windows.

**Exit criteria**

* Same code can run on multiple symbols without cross-contamination.
* Every trade has a tagged reason.
* Backtest results change materially when slippage/spread assumptions are increased.

---

## Phase 2 — Make the strategy US30-aware

**Goal:** stop treating US30 like a generic ICT chart.

**Work to do**

* Add a **session model**:

  * NY open
  * London open
  * pre-NY
  * late session
* Add an **opening range / initial balance** module.
* Add **volatility regime detection** using ATR percentile or ATR ratio.
* Add a **macro blackout window** around CPI, FOMC, and jobs data releases using official calendars. The Fed publishes eight scheduled FOMC meetings per year, and BLS maintains release schedules for CPI and Employment Situation reports. ([Federal Reserve][3])

**Exit criteria**

* Strategy can tell you whether it is in compression, normal, or expansion.
* Trades are suppressed or resized near major macro events.
* Sessions have separate performance stats.

---

## Phase 3 — Replace binary entries with a score model

**Goal:** stop overtrading weak signals.

**Work to do**
Score every setup instead of using only “yes/no” logic. Example score inputs:

* HTF bias
* liquidity sweep quality
* displacement strength
* FVG quality
* regime alignment
* session alignment
* macro risk
* volatility regime

Then only trade when score exceeds a threshold.

**Implementation rule**

* Early entry only in very strong regimes.
* Late entry is the default for US30.
* If late confirmation does not appear, skip.

**Exit criteria**

* Trade count drops.
* Win rate may stay similar or improve.
* Profit factor improves before you add any new ideas.

---

## Phase 4 — Fix exits and risk architecture

**Goal:** improve expectancy without increasing drawdown.

**Work to do**

* Use asymmetric exits:

  * partial at 1R
  * partial at 2R–2.5R
  * runner with structure or ATR trail
* Replace fixed time exits with conditional exits.
* Add a daily max-loss circuit breaker.
* Add a cooldown after losses or after a cluster of trades.
* Use risk-per-trade that shrinks in expansion regimes and after drawdown.

**Exit criteria**

* Average win becomes meaningfully larger than average loss.
* Losses stop clustering into the same -R band.
* Max drawdown stays under your target even during bad regimes.

---

## Phase 5 — Validate like a professional desk

**Goal:** prove robustness, not just profitability.

**Work to do**

* Run walk-forward tests.
* Run Monte Carlo reshuffling of trade order.
* Stress-test with higher slippage and wider spreads.
* Test the strategy separately on:

  * trend days
  * range days
  * high-volatility event days
  * low-volatility days
* Compare performance across calendar years and across quarters.

**Pass/fail rule**

* The strategy must remain profitable across multiple forward windows.
* A single good segment is not enough.
* If performance collapses under modest friction, reject the model.

---

## Phase 6 — Build the live paper-trading layer

**Goal:** convert research into execution.

**Work to do**

* Paper trade first.
* Log:

  * signal time
  * decision time
  * fill time
  * slippage
  * missed trades
  * rejected trades
* Compare intended entry vs actual fill.
* Measure live divergence from backtest.

**Exit criteria**

* Live paper results are close enough to research to justify small capital deployment.
* Execution latency and slippage are stable.

---

## What to prioritize first

For US30, the order should be:

1. **Macro blackout filter**
2. **Session model**
3. **Volatility regime filter**
4. **Late-confirmation entry**
5. **Asymmetric exits**
6. **Daily loss circuit breaker**
7. **Walk-forward + Monte Carlo**
8. **Paper-trading validation**

That sequence matches how the index actually behaves: concentrated liquidity windows, sharp macro shocks, and auction-driven intraday structure. ([New York Stock Exchange][4])

## A practical target for the next iteration

For your current codebase, I would use this acceptance bar:

* profit factor above 1.15 on forward windows
* max drawdown under 10%
* fewer but higher-quality trades
* stable results after adding realistic spread/slippage
* performance not dependent on one single month or one single regime

