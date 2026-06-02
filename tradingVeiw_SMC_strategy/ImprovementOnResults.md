Your current result already shows the key problem clearly: the strategy is not failing on direction, it is failing on payoff shape. A 57.14% win rate with PF 1.12 and average loss larger than average win means you have a marginal edge, but the exit structure is leaking it.

To get closer to stable returns above 10% with drawdown under 10%, I would change the strategy in this order:

1) Stop optimizing for extreme targets

Your current TP logic is too ambitious for M5 Gold. Replacing “session extreme” TP with “nearest logical liquidity level that still gives acceptable RR” is the right move.

A better target model is:

TP1 = nearest valid liquidity pool / structure level with at least 1.2R–1.5R
TP2 = 2R–3R or next higher-timeframe liquidity
Runner only if price actually expands after displacement

This will raise hit rate and reduce the number of trades that die before reaching unrealistic goals.

2) Change breakeven logic so it does not choke winners

Moving to breakeven at 1 ATR is often too early on Gold M5. It protects capital, but it can also convert many good trades into scratch exits.

A stronger rule is:

Move stop to BE only after close beyond 1R
Or after MSS/BOS + 1R displacement
Add a small buffer for spread/fees, not exact entry

That gives the trade room to breathe while still protecting capital.

3) Use profit-state exits, but make them R-based

Your idea of “exit chop early, allow winners to run” is correct. The implementation should be based on R-multiples, not raw candle count alone.

A robust version:

If trade is <= 0R after 4 candles → exit
If trade is > 0.75R → allow extension
If trade reaches 1R → move stop to BE+costs
If trade reaches 2R → partial close and trail remainder

This is much cleaner than using only time.

4) Reduce risk per trade before trying to increase return

If your goal is return stability, do not try to force 10% by increasing lot size. That usually increases drawdown faster than return.

Use something like:

0.25% to 0.50% risk per trade
Maximum 1% daily loss
Maximum 2% weekly loss
No more than 1 open XAUUSD idea at a time

This is the most direct way to keep DD below 10%.

5) Add regime filters

Your current strategy likely treats all market conditions too similarly. Gold behaves very differently in:

Asia range
London expansion
NY continuation
news-driven spike days
trend days vs mean-reversion days

You should only trade the setup when all of these align:

HTF bias is clear
Session sweep is real
Displacement is present
There is room to the next liquidity pool
Spread and volatility are normal
No major news window nearby

This alone usually improves stability more than any exit tweak.

6) Score setups instead of taking every valid one

A flat “valid/invalid” gate is often too crude. Add a setup quality score.

Example score components:

sweep quality
displacement strength
proximity to HTF liquidity
alignment with daily bias
room to target
session quality
news risk
ATR efficiency

Then trade only the top setups, not all setups. Fewer trades, better distribution.

7) Make stop loss structure-aware, not just ATR-buffered

ATR stops are fine, but on Gold they can still be too loose in chop and too tight in expansion.

Better stop logic:

Place SL beyond the swing that invalidates the sweep
Add a small ATR buffer
If structure is wide, skip the trade rather than widening risk too much

This reduces random stop-outs.

8) Use partials carefully

Partial exits reduce variance, but they also reduce expectancy if done too early.

A good model:

Close 30%–50% at 1R or TP1
Move rest to BE
Trail runner with 1.2x–1.5x ATR
Only keep the runner if expansion is confirmed

This is usually better than trying to hold full size to a far target.

9) Fix the time stop so it reflects volatility

A fixed “4 candles” rule is too rigid for Gold.

Use something like:

exit if trade has not achieved 0.5R–0.75R after a defined time window
extend time only if price is already in profit and structure remains intact
use session context: London trades can be given more room than Asia trades
10) Validate with more data before tuning aggressively

28 trades is far too small to optimize hard. A strategy can look “good” or “bad” by chance at that sample size.

Before deciding the final rule set, test on:

at least 150–300 trades
multiple months
out-of-sample periods
walk-forward windows
Monte Carlo reshuffles of trade order

That is what tells you whether the edge is real and stable.

What I would change in your current code

Your proposed code is directionally correct, but I would refine it this way:

Replace raw price-distance logic with R-multiple logic
Use nearest valid target, not max session extreme
Move to breakeven only after confirmed progress, not just touching 1 ATR
Trail only after price has already paid the trade
Use a state machine:
ENTRY
PROBATION
IN_PROFIT
BREAKEVEN_LOCKED
TRAILING
EXIT

That will make the strategy much easier to debug and optimize.

The realistic target

For Gold M5, a stable profile usually comes from:

moderate win rate
average win slightly larger than average loss
controlled downside
fewer but higher-quality trades

A practical target is not “very high win rate.” It is:

PF > 1.3
max DD < 10%
average win ≥ 1.3x average loss
positive expectancy after fees/slippage
consistent month-to-month equity behavior

That is what usually produces durable returns.
----------------------------------------
Your report says the system is not far from being tradable, but the PnL shape is the problem: 57.14% win rate, PF 1.12, average win $136.89, average loss -$163.57, and 75% of trades are time-stopped. That means the edge exists, but the exit logic is capping winners while still allowing full-sized losers.

To push toward >10% return with <10% drawdown, the biggest improvement is not a new entry pattern. It is better trade lifecycle control + risk scaling + stricter setup selection.

1) Make winners breathe, kill losers fast

Your current 4-candle stop is too blunt. Keep the fast exit for trades that are still dead, but let profitable trades stay alive long enough to reach the real swing payoff.

A better structure is:

If trade is at or below breakeven after N candles → exit.
If trade is > 1R or > 1 ATR in profit → move stop to BE + costs.
If trade is still trending → hold with trailing logic, not a hard time cutoff.
Scale out partials at 1R or the nearest logical structure level, then run the rest.

That improves the win/loss asymmetry, which is what your current report is missing.

2) Stop targeting the absolute extreme

Your own report already identified the issue: the TP is too ambitious. For swing trading, target the nearest valid price-action objective, not the farthest one.

For Gold, better targets are usually:

prior day high/low,
weekly high/low,
Asian/London/NY midpoint,
obvious imbalance fill,
swing high/low,
round number / psychological level.

Use the nearest target that still gives acceptable RR, then leave a runner for extension. This is much more realistic than aiming at the absolute session extreme every time.

3) Add volatility targeting to keep drawdown under control

If your goal includes <10% drawdown, then sizing must adapt to market volatility. Research on volatility targeting shows it can reduce left-tail risk and extreme outcomes, even though the Sharpe benefit is weaker in commodities than in equities.

For XAUUSD, that means:

risk less in high-ATR days,
risk more only when volatility is contained and structure is clean,
cap daily loss and weekly loss,
reduce size after consecutive losses.

This is one of the strongest ways to keep drawdown stable while trying to grow return.

4) Trade only the best market states

Your current system likely treats too many setups as equal. That is usually the hidden reason a strategy stalls around PF 1.0–1.2.

For Gold swing trading, split the market into a few states:

compression,
expansion,
trend continuation,
exhaustion / reversal,
chop.

Then only trade when the state and the setup match. Trend-following research shows robust systems benefit from slower signals, cross-timeframe diversification, and risk-budgeting rather than hyper-reactive entries.

Practical filters that help:

daily close near extreme, not middle of range,
strong candle efficiency,
rejection wick in the correct direction,
breakout close, not just breakout touch,
higher-timeframe bias aligned,
avoid entries when price is stuck in the middle of the daily range.
5) Use a tighter quality gate, not more trades

With only 28 trades, every low-quality setup hurts hard. A small edge improves more from removing bad trades than from adding marginal ones.

Good filters for a price-action-only Gold system:

close location value near the top for longs, bottom for shorts,
expansion after compression,
clean displacement candle,
low overlap with prior candles,
rejection from a meaningful level,
no major opposing structure just ahead.

This usually reduces trade count, but improves expectancy and drawdown control.

6) Add a better validation layer

A 28-trade sample is too small to trust parameter perfection. For robustness, use a more defensive validation process than standard walk-forward alone. Recent research found combinatorial purged cross-validation outperformed walk-forward for reducing overfitting risk and showed walk-forward had weaker stationarity and more temporal variability.

So before deploying:

test multiple parameter ranges,
run out-of-sample splits,
do parameter stability checks,
test by month/session,
test across different Gold volatility regimes.
7) Control drawdown directly, not indirectly

There is academic support for designing trading/risk systems that directly control maximum drawdown while still aiming for growth.

That means adding rules like:

stop trading for the day after X loss,
cut size after drawdown threshold,
lower risk in volatile weeks,
pause after a sequence of failed A-setups,
keep a hard equity circuit breaker.

That is often the difference between “profitable in backtest” and “stable in live trading.”