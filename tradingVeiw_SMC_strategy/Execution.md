** this file contains execution edges
Below is a **backtest-ready XAUUSD session playbook** built around **HTF bias + LTF execution + execution edges**. I am using the current May 2026 clock regime, where London is on **BST** and New York is on **EDT**; that puts the main windows at roughly **London open 12:00 PKT**, **London/NY overlap 18:30–20:30 PKT**, and **NY open 18:30 PKT**. London’s main orderbook session runs **08:00–16:30 local time**, NYSE regular hours are **09:30–16:00 ET**, and LBMA gold is benchmarked at **10:30 and 15:00 London time**. Intraday volatility and price discovery tend to cluster around these openings/closes and overlapping centers, which is why the plan is session-driven. ([Wikipedia][1])

## 1) Core architecture

Use three layers only:

**HTF bias:** Daily, 4H, 1H
**Setup layer:** 15m and 5m
**Execution layer:** 1m or 5m

The rule is simple: **HTF defines direction; LTF defines location; execution defines entry quality.** No entry unless all three agree.

---

## 2) Regime classifier for gold

### A. Uptrend

Gold is bullish only if:

* Daily has bullish BOS and the last major swing low is protected.
* 4H prints higher highs/higher lows.
* Price is above the midpoint of the current HTF dealing range.
* 1H pullbacks are shallow and get bought quickly.

### B. Downtrend

Gold is bearish only if:

* Daily has bearish BOS and the last major swing high is protected.
* 4H prints lower highs/lower lows.
* Price is below the midpoint of the current HTF dealing range.
* 1H rallies are weak and get sold quickly.

### C. Range / reaccumulation / redistribution

Classify as range only if:

* no fresh Daily BOS for several sessions,
* 4H overlaps heavily,
* price keeps returning to the same equilibrium area.

Then split the range:

* **Bullish reaccumulation** if the range forms after an up-leg, sits in the upper half of the prior impulse, and sell-side sweeps keep getting reclaimed.
* **Bearish redistribution** if the range forms after a down-leg, sits in the lower half of the prior impulse, and buy-side sweeps keep failing.

That “range may be reaccumulation” idea is the key filter. Do not treat every range as neutral.

---

## 3) Shared execution model for all three sessions

Only trade after this sequence:

1. **Liquidity sweep** of a clear external level
   Examples: prior day high/low, Asia high/low, London high/low, equal highs/lows.

2. **Displacement** away from the sweep
   You need a strong directional move that leaves an imbalance.

3. **Market structure shift (MSS)** on 1m or 5m
   Bullish = close above last internal swing high after sell-side sweep.
   Bearish = close below last internal swing low after buy-side sweep.

4. **Entry on mitigation**
   Use one of:

   * FVG
   * Order block
   * Breaker block
   * S/R flip

5. **Invalidation**
   Stop goes beyond the sweep extreme, not inside the imbalance.

6. **Management**
   Partial at the next liquidity pool; runner only if structure stays intact.

---

## 4) Definitions you should code for backtest

### Bullish FVG

Three-candle imbalance where candle 1 high is below candle 3 low.

### Bearish FVG

Three-candle imbalance where candle 1 low is above candle 3 high.

### Bullish order block

Last down candle before bullish displacement that broke structure.

### Bearish order block

Last up candle before bearish displacement that broke structure.

### Breaker block

A failed OB that flips after invalidation, then retests from the other side.

### S/R flip

Prior support becomes resistance, or prior resistance becomes support.

Use the midpoint of the zone for a standard entry; use the front edge only for aggressive entries.

---

# 5) London Open plan for XAUUSD

**Window:** 12:00–14:30 PKT, which corresponds to the London open through the LBMA AM gold price window at 10:30 London time. London continuous trading starts at 08:00 local time, and the LBMA gold price is benchmarked at 10:30 and 15:00 London time, so the first two to three hours are the highest-quality London opening window for gold execution. ([Wikipedia][1])

## London Open context rule

Only trade London open if one of these is true:

* Daily/4H is trending and London is likely to continue the HTF leg.
* Daily/4H is in range, but the range is actually reaccumulation/redistribution.
* Asia session built a tight range that is likely to be swept.

## London Open long setup

Conditions:

* HTF bullish or bullish reaccumulation.
* Asia low or prior day low is taken.
* Price quickly reclaims the sweep level.
* 1m or 5m bullish MSS prints.
* A bullish FVG or bullish OB is formed.

Entry:

* Buy the first mitigation into the FVG/OB/breaker.
* Prefer a limit entry, not a market chase.
* If the first retrace is shallow and price never comes back, skip.

Stop:

* Below the sweep low.
* Add a small buffer, but do not widen casually.

Targets:

* First target: Asia high or the nearest internal liquidity.
* Second target: prior day high or next external liquidity.
* Runner only if 5m structure stays bullish.

Management:

* Take a small partial early.
* Move stop to reduce risk only after the first clean continuation, not after the first random tick.
* Time stop: if price has not expanded within 3 candles of the execution timeframe, exit.

## London Open short setup

Mirror the long setup:

* HTF bearish or bearish redistribution.
* Asia high or prior day high swept.
* Immediate failure and bearish MSS.
* Enter on bearish FVG/OB/breaker mitigation.

## London Open no-trade filters

Skip if:

* price is chopping directly through the midpoint,
* there is no external sweep,
* the displacement candle is weak,
* the move happens directly into the LBMA 10:30 fix and spreads/wicks are distorted.

### London Open edge to backtest

Test whether the best expectancy comes from:

* sweep of Asia high/low first,
* sweep of prior day high/low first,
* or combined sweep of both.

Also test whether the better entry is:

* 50% FVG mitigation,
* 50% OB mitigation,
* breaker retest,
* or S/R flip.

---

# 6) London/NY overlap plan for XAUUSD

**Window:** 18:30–20:30 PKT, which is the overlap of London’s session and NY regular hours. NYSE regular trading is 09:30–16:00 ET, and the overlap is the first two hours of the U.S. cash session while London is still open. This is the highest-liquidity window and often the cleanest trend continuation window in FX/commodity-like instruments. ([Wikipedia][2])

## Overlap context rule

Only trade the overlap if London has already created a clear narrative:

* London trend day,
* London false breakout reversal,
* or London range with repeated sweeps.

If London is messy, the overlap often becomes a trap.

## Overlap long setup

Conditions:

* London is already bullish, or bearish move has failed and reversed.
* Price is above session VWAP or regaining it.
* NY open does not immediately reject the London direction.
* A shallow pullback forms into an FVG or OB.
* 1m MSS confirms continuation.

Entry:

* Buy the first clean retrace into:

  * bullish FVG,
  * bullish OB,
  * or breaker after a failed short.
* Do not enter in the middle of the overlap range.

Stop:

* Below the last overlap swing low or below the retrace sweep low.

Targets:

* Next external liquidity,
* session high/low,
* then trailing runner if structure continues.

Management:

* This is the best runner window of the day.
* Hold runners longer than London open.
* Use 5m structure for trailing, not 1m noise.
* Partial at the first obvious liquidity pool; keep the rest if price is accepting above/below VWAP.

## Overlap short setup

Mirror the long setup:

* London bearish narrative or failed bullish continuation.
* Price remains below VWAP or loses it again after reclaim.
* Retest into bearish FVG/OB/breaker.
* Short only after MSS.

## Overlap no-trade filters

Skip if:

* NY open is a straight spike with no retrace,
* price is stuck around midpoint with no acceptance,
* there is no displacement after the open,
* or the move is already extended far from VWAP and structurally late.

### Overlap edge to backtest

Compare:

* continuation after London trend day,
* reversal after London sweep,
* and midrange no-trade.

For gold, the overlap usually pays best when it is a **second-leg continuation**, not a first impulsive chase.

---

# 7) NY Open plan for XAUUSD

**Window:** 18:30–20:30 PKT for the first two hours of NY regular trading, with the first 15–30 minutes treated as the opening impulse and the next 30–90 minutes treated as confirmation or failure. NYSE opens at 09:30 ET, and the opening half-hour is a different microstructure regime from the rest of the day because premarket liquidity ends and the cash session begins. ([Wikipedia][2])

## NY Open context rule

The NY open should be traded only if:

* London already established directional bias, or
* London range is clean and ripe for expansion, or
* a major sweep has just occurred and NY is the confirmation leg.

## NY Open long setup

Conditions:

* London has been bullish or has completed a bearish sweep and reversal.
* NY opens above a key intraday level and accepts above it.
* First impulsive move pulls back into bullish OB/FVG.
* 1m or 5m bullish MSS confirms.

Entry:

* Do not buy the first candle blindly.
* Wait for the opening drive to complete.
* Buy the first retrace into the best mitigation zone.

Stop:

* Below the opening sweep low, or below the first post-open pullback low.

Targets:

* Opposite side of the opening range,
* prior day high,
* or next external liquidity.

Management:

* If the first 15 minutes are very tight, treat as a potential trend day.
* If price re-enters the opening range quickly, treat as failed auction and cut fast.

## NY Open short setup

Mirror the long setup:

* first opening drive fails,
* price re-enters the range,
* bearish MSS prints,
* short the retrace into bearish FVG/OB/breaker.

## NY Open no-trade filters

Skip if:

* the opening move is too large and too extended to re-enter safely,
* there is no retrace structure,
* the tape is too thin,
* or the session is already fully spent by London.

### NY Open edge to backtest

Test whether the best NY open trades come from:

* trend continuation after London direction,
* failed opening drive reversal,
* or opening-range breakout plus retest.

---

# 8) How to handle ranges that are actually reaccumulation

This is the part most systems miss.

## Bullish reaccumulation rules

Treat a range as bullish reaccumulation if:

* prior HTF leg was up,
* the range sits in the upper half of that prior impulse,
* sell-side sweeps keep getting reclaimed,
* bearish displacement is weak,
* bullish displacement is strong.

Execution:

* Buy the lower half of the range after a sweep and reclaim.
* Breakout longs are allowed only after the range high is taken and accepted.
* Do not short the middle of the range unless it is a clean scalp into upper liquidity.

## Bearish redistribution rules

Treat a range as bearish redistribution if:

* prior HTF leg was down,
* the range sits in the lower half of that prior impulse,
* buy-side sweeps keep failing,
* bullish displacement is weak,
* bearish displacement is strong.

Execution:

* Sell the upper half of the range after a sweep and rejection.
* Breakout shorts are allowed only after the range low is taken and accepted.
* Do not buy the middle of the range.

---

# 9) Risk and management rules

These are session-agnostic.

* Risk a fixed fraction per trade.
* Max 2 losses per session.
* No revenge trade after a stop.
* One trade per setup type per session unless the first trade was a clear failed auction and the second trade is the opposite breaker.
* Time stop is mandatory.
* Scale out into liquidity, not into random candles.
* Use the runner only if structure and VWAP still agree.

A practical split is:

* 40% off at first liquidity,
* 30% off at second liquidity,
* 30% runner.

---

# 10) Backtest fields you should log

For every trade, save:

* Date
* Session label: London open / Overlap / NY open
* Regime: uptrend / downtrend / range / reaccumulation / redistribution
* HTF bias
* Sweep type: Asia high/low, prior day high/low, session high/low
* MSS yes/no
* Setup type: FVG / OB / breaker / S/R flip
* Entry type: limit / stop / market
* Stop distance
* Time to first favorable move
* Time in trade
* Partial 1 result
* Partial 2 result
* Runner result
* Final R multiple
* MAE/MFE
* Session PnL
* Trade quality tag

That gives you enough structure to compare the plan cleanly across sessions.

---

# 11) Parameter grid to backtest

Start with these ranges:

* **Sweep threshold:** 0.15 to 0.35 ATR of the execution timeframe
* **MSS lookback:** 1, 2, or 3 swing bars
* **FVG mitigation:** 50% and 70%
* **OB entry:** open, midpoint, or 50% body
* **Time stop:** 2, 3, or 4 candles
* **Partial 1:** 1R or first external liquidity
* **Runner trail:** 1m structure vs 5m structure
* **No-trade window around LBMA fix:** ±5 min and ±10 min around 10:30 and 15:00 London time
* **NY open no-chase window:** first 1 candle vs first 3 candles after open

The LBMA fix windows matter because gold is benchmarked at 10:30 and 15:00 London time, which can create execution distortions around those timestamps. ([Wikipedia][3])

If you want this in a stricter format, I can turn it next into a **rule-by-rule backtest spec** with exact boolean conditions for:

* bullish regime,
* bearish regime,
* bullish reaccumulation,
* bearish redistribution,
* London open long/short,
* overlap long/short,
* NY open long/short.

[1]: https://en.wikipedia.org/wiki/London_Stock_Exchange?utm_source=chatgpt.com "London Stock Exchange"
[2]: https://en.wikipedia.org/wiki/New_York_Stock_Exchange?utm_source=chatgpt.com "New York Stock Exchange"
[3]: https://en.wikipedia.org/wiki/Gold_fixing?utm_source=chatgpt.com "Gold fixing"
