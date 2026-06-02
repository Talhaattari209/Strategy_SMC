What you are looking for is essentially a **“delivery quality filter”** layer.

Most retail ICT/SMC systems fail because they:

* trade every sweep,
* treat every touch equally,
* ignore candle acceptance/rejection quality,
* ignore how liquidity is actually taken.

Professionals filter:

* HOW liquidity was taken,
* HOW price left the zone,
* HOW price returned,
* WHETHER the market accepted or rejected the level.

Below are the most useful professional-style execution filters specifically for XAUUSD.

---

# 1) Candle Close Acceptance Rule

This is one of the biggest filters.

## Bullish Example

If sell-side liquidity is swept:

DO NOT instantly buy.

Wait for:

* candle CLOSE back above liquidity level.

---

## Strong reclaim

High probability reclaim:

```text
CLOSE > sweep level
AND
lower wick > body
AND
close in upper 60% of candle
```

---

## Weak reclaim (avoid)

```text
close barely above level
OR
large upper wick
OR
tiny body
```

This usually means:

* absorption incomplete,
* manipulation unfinished.

---

# 2) Wick-to-Body Ratio Filter

Professionals heavily filter wick quality.

---

## Bullish rejection candle

Prefer:

```text
lower wick >= 1.5x body
AND
upper wick small
```

This shows:

* aggressive rejection,
* inability to auction lower.

---

## Avoid bullish entries if:

```text
upper wick large
AND
body weak
```

This often means:

* trapped buyers,
* incomplete distribution.

---

# 3) Displacement Efficiency Rule

Not every impulse is valid.

---

## Valid bullish displacement

```text
large body
small opposite wick
multiple closes near highs
```

---

## Invalid displacement

```text
huge wick both sides
overlap candles
slow grind
```

That is usually:

* internal liquidity,
* algorithmic noise,
* not real repricing.

---

# 4) Sweep Depth Rule

This is extremely important.

Professionals do NOT trust giant sweeps automatically.

---

## Ideal sweep

```text
sweep depth < 0.3 ATR
```

Clean stop run.

---

## Dangerous sweep

```text
sweep depth > 0.8 ATR
```

Often:

* true continuation,
* not manipulation.

Huge aggressive sweeps often indicate:

* actual directional intent,
  not reversal.

---

# 5) Immediate Rejection Rule

Gold reversals should reject FAST.

---

## Bullish reversal requirement

After SSL sweep:

```text
next 1–3 candles reclaim immediately
```

---

## Avoid if:

```text
price lingers below liquidity
```

That means:

* acceptance below lows,
* bearish continuation risk.

---

# 6) No Multiple Retests Rule

Professional traders avoid over-tested zones.

---

## Strong zone

Usually:

* reacts first touch,
* maybe second touch.

---

## Weak zone

If OB/FVG tested 3+ times:

* liquidity consumed,
* edge deteriorates.

---

# 7) Close Through Rule

Critical for breaker logic.

---

## Bullish invalidation of bearish OB

Need:

```text
full candle close ABOVE bearish OB
```

NOT just wick.

---

## Why?

Wick penetration alone often:

* grabs breakout traders,
* reverses immediately.

Professionals care about:

* acceptance,
  not touch.

---

# 8) Thin Liquidity Exit Rule

Manipulations occur heavily in thin liquidity.

Avoid entries:

* during dead NY afternoon,
* late Asia,
* pre-session dead zones.

Best gold moves occur:

* London open,
* NY open,
* overlap.

---

# 9) Compression Before Expansion Rule

Real expansions usually compress first.

---

## Bullish setup

Before expansion:

* candles tighten,
* volatility contracts,
* lows stop progressing lower.

Then:

* displacement explodes upward.

---

## Avoid:

Immediate random explosive candle with no compression.

Often:

* news spike,
* liquidity engineering,
* poor RR.

---

# 10) Candle Overlap Filter

Professionals avoid excessive overlap.

---

## Healthy bullish delivery

```text
minimal overlap
progressive closes upward
```

---

## Manipulative structure

```text
heavy overlap
back-and-forth candles
```

That usually means:

* accumulation/distribution incomplete.

---

# 11) Range Edge Entry Rule

Professionals avoid middle-of-range entries.

---

## Longs only:

* near discount,
* after SSL sweep.

## Shorts only:

* near premium,
* after BSL sweep.

Middle = no edge.

---

# 12) One-Sided Auction Rule

Strong trends auction cleanly.

---

## Bullish auction

```text
small pullbacks
strong closes
little downside follow-through
```

---

## Weak bullish trend

```text
deep pullbacks
slow recovery
```

Likely distribution.

---

# 13) Failed Follow-Through Rule

This removes MANY fakeouts.

---

## Bullish continuation should:

```text
break high
AND continue quickly
```

---

## Avoid if:

```text
breakout stalls immediately
```

Likely:

* liquidity grab only.

---

# 14) Consecutive Close Rule

Professionals care about acceptance.

---

## Strong bullish continuation

Need:

```text
2+ closes above level
```

---

## Weak continuation

Single spike only.

---

# 15) FVG Quality Filter

Not all FVGs equal.

---

## High-quality bullish FVG

```text
formed during displacement
minimal overlap
strong imbalance
```

---

## Low-quality FVG

```text
tiny gap
formed inside chop
```

Ignore these.

---

# 16) Session Sweep Logic

Gold LOVES session manipulation.

---

## High-probability reversal

```text
London sweeps Asia low/high
AND rejects quickly
```

or

```text
NY sweeps London high/low
AND reverses immediately
```

---

# 17) Momentum Failure Rule

Professionals exit fast when momentum dies.

---

## Bullish continuation should:

```text
maintain candle body strength
```

---

## Exit if:

```text
multiple weak closes
large opposing wicks
```

---

# 18) Delta/Volume Proxy Rule

Even without footprint:

Use candle behavior proxy.

---

## Bullish absorption signs

```text
large lower wick
but candle closes strong
```

Meaning:

* sellers absorbed.

---

# 19) Retest Quality Rule

The retest matters more than initial breakout.

---

## Strong bullish retest

```text
slow pullback
small candles
decreasing volatility
```

---

## Weak bullish retest

```text
aggressive bearish retrace
```

Likely deeper reversal coming.

---

# 20) Failed Sweep Rule

This is one of the best filters.

---

## Bullish reversal

After SSL sweep:

Need:

```text
immediate reclaim
MSS
displacement
```

---

## Avoid if:

```text
price keeps making lows after sweep
```

That means:

* real selling,
  not manipulation.

---

# 21) Gap Acceptance Rule

Professionals distinguish:

* rejection,
* acceptance.

---

## Bullish continuation

If price gaps through level:

Need:

```text
hold above level
```

NOT immediate re-entry below.

---

# 22) Multi-Candle Confirmation Rule

Single candles can manipulate.

Professionals trust:

* sequences,
  not single candles.

---

## Strong bullish sequence

```text
higher closes
minimal overlap
small pullbacks
```

---

# 23) Velocity Rule

True repricing moves FAST.

---

## Bullish reversal should:

```text
move away quickly from sweep
```

---

## Avoid slow reversals

Slow reversals usually:

* fail later.

---

# 24) Liquidity Void Rule

Strong moves leave inefficient areas.

---

## Bullish continuation

After displacement:

* price should not fully refill void immediately.

---

## Warning sign

Immediate full retracement into void.

Usually:

* failed impulse.

---

# 25) Session Context Rule

Same setup behaves differently by session.

---

## London:

Best for:

* sweeps,
* reversals,
* manipulation.

## NY:

Best for:

* continuation,
* repricing.

## Asia:

Best for:

* range building,
* liquidity creation.

---

# MOST IMPORTANT PROFESSIONAL FILTER

The best traders do NOT trade:

* patterns.

They trade:

* acceptance,
* rejection,
* delivery quality,
* liquidity behavior,
* session context.

The biggest edge often becomes:

```text
HOW price trades through a level
```

not merely:

```text
THAT price touched a level
```
