# Executive briefing: what this trading system does

**Audience:** leadership and traders without a software background  
**Purpose:** explain the repository the same way you would explain a discretionary playbook—context, setups, filters, risk, and execution—then map each piece to what the code actually automates.

---

## In one sentence

This repository is an **automated MetaTrader 5 (MT5) trading program** that applies **Smart Money Concepts (SMC)**—premium/discount, liquidity, order blocks, session timing—and optionally **machine learning** to decide *whether* to take a setup, while **risk rules** decide *how much* to risk and when to stop for the day.

---

## How to read this document

- **“The strategy”** = the repeatable rules the bot follows on each new 15-minute candle.  
- **“The infrastructure”** = reliability pieces (retries, spread checks, file bridge for ML) so the rules still work in a live terminal.  
- **Nothing here guarantees future returns.** It describes **what the system is built to do**, not a promise of profit.

---

## Step 1 — When the bot “thinks”

The core logic runs **once per new candle on the main chart timeframe** (default: **15 minutes**), not on every tick. That matches how many discretionary traders mark structure: **new bar, new decision**.

---

## Step 2 — “Big picture” vs “execution” timeframes

| Role | Default timeframe | Trading analogy |
|------|-------------------|-----------------|
| **Trend / value area** | **H4** | Where is price relative to the last major swing? Are we expensive (**premium**) or cheap (**discount**)? |
| **Setups & orders** | **M15** | Where do we actually define entry, stop, and target for this session? |

The bot uses the **H4 range** (high/low of the reference candle) to split the map into **above 50%** (premium, bias often Bearish for sells) and **below 50%** (discount, bias often Bullish for buys). That is the same “Fib / equilibrium” idea many SMC traders use—**higher timeframe context, lower timeframe execution**.

---

## Step 3 — Optional machine learning: a probability filter

If enabled, the EA reads a small file (`signal.csv`) produced by a **Python** script that runs an **LSTM** model trained on merged **H4 + M15** history.

**In trader terms:** before taking *any* setup that day’s bar, the system asks for a **second opinion**: “Does my statistical model think the next directional move is likely enough?” If the score is **below a threshold** (default **0.55**), the bot **skips trading** for that bar.

**Important:** In the shipped inputs, **ML is off by default** (`UseMLSignal = false`). Turning it on requires running the Python prediction pipeline so `signal.csv` stays updated.

---

## Step 4 — Structure helpers (how price is read)

These are **not** strategies by themselves; they **support** the setups:

- **Fractals (custom indicator):** marks swing highs/lows used for **liquidity** and stop placement.  
- **Order blocks (optional):** highlights areas where a large impulse candle suggests institutional interest; the EA can **require alignment** with these zones when enabled.  
- **Kill zones (session filter):** restricts entries to **high-liquidity windows** (London / New York-style hours in server/GMT terms), similar to only trading when volume and participation are typically there.

---

## Step 5 — The four setups (priority order)

On each eligible bar, the bot checks setups in **fixed priority**: **SFT → FT → NFT → CT**. The **first valid setup wins** —like ranking your A+, A, B, and counter-trend plays and taking the best available.

### 1) SFT — Strong Follow-Through

**Idea:** Strong momentum continuation—often after liquidity has been taken and price **follows through** with conviction.

**Plain English:** “Price showed **real strength** (large candles vs average), with the kind of **liquidity sweep + reversal** signature we want for continuation.”

**Typical use:** Trending conditions when institutions appear to be **committing**, not just probing.

---

### 2) FT — Follow-Through

**Idea:** Cleaner **continuation**: recent candles **close beyond** the prior range, with **Fib zone alignment** (buy from discount / sell from premium) and session rules.

**Plain English:** “Break and hold with trend context—not the strongest impulse case (that’s SFT), but still a **solid continuation**.”

---

### 3) NFT — No Follow-Through

**Idea:** **Failure** at the edge—long wick rejection, then confirmation in the other direction (classic **false breakout / sweep** narrative).

**Plain English:** “Price tried to break out and **got rejected**; we trade the **reversal** after confirmation.”

**Typical use:** Ranges and traps—when **follow-through never came**.

---

### 4) CT — Counter-Trend

**Idea:** Fade extremes **from premium/discount** using recent swing structure—**mean reversion** when price is stretched vs the H4 map.

**Plain English:** “Trend is stretched; we take a **counter move** from an extreme zone with a defined swing invalidation.”

---

## Step 6 — Risk management (how size and stop-trading are decided)

This is separate from *finding* a setup; it governs **survival and consistency**:

1. **Position sizing:** Risk per trade is a **percentage of balance** (default **1%**) and lot size is computed from **distance to stop loss** and contract specs—same logic as “risk $X with Y pips stop → Z lots.”  
2. **Daily drawdown cap:** If realized loss for the day exceeds the limit (default **5%**), the bot **stops opening new trades** until the next day (after internal reset logic).  
3. **Optional trade management:** Partial take-profit and trailing stop exist as **inputs** (defaults may be off—check live settings before assuming they are active).

---

## Step 7 — Trade validation before sending the order

Even with a valid setup, the bot can **refuse** the order when conditions are poor:

- **Spread filter:** Avoid entries when the broker’s spread is wider than allowed (default **30 points**—symbol-dependent).  
- **Market hours:** Optional check so you do not fire into closed or illiquid periods.  
- **Risk/reward checks:** Ensures the planned reward vs stop meets configured minimums before placing the trade.

---

## Step 8 — Execution robustness (why traders never see “silent failure”)

Live trading hits **requotes, timeouts, busy trade context**. The EA **retries** failed operations up to **three times** with a short delay—similar to a desk **re-sending** an order instead of giving up on the first API hiccup.

---

## Step 9 — What the Python side is for (research vs live)

| Piece | Role |
|-------|------|
| **Data export** (`DataExporter.mq5`) | Pulls OHLC from MT5 into CSV for offline work. |
| **Preprocessing** | Merges timeframes, builds features (e.g. log returns, volume, spread). |
| **Training** (`train.py`) | Trains the LSTM and saves model + scaler artifacts. |
| **Live prediction** (`live_prediction.py`) | Writes **`signal.csv`** for the EA when ML filtering is enabled. |

**Bridge:** MT5 and Python communicate through the **`MQL5/Files`** folder—simple, broker-friendly, and easy to audit.

---

## End-to-end “one bar” summary (CEO cheat sheet)

1. **New M15 bar** → bot wakes up.  
2. **New trading day?** → reset daily P&amp;L tracking.  
3. **Daily loss limit hit?** → stand down.  
4. **ML on?** → read model score; if too low, **no trade**.  
5. **Draw H4 map** → premium vs discount.  
6. **Optional order blocks** → extra confluence.  
7. **Run setup ladder** → SFT, else FT, else NFT, else CT.  
8. **Validate** spread, session, R:R.  
9. **Size** the position from **% risk** and stop distance.  
10. **Send order** with retries; **manage** open trades per inputs.

---

## What you should tell the CEO in conversation

- We are not selling “magic AI”—we are combining **structured SMC-style setups**, **session and spread discipline**, and **strict risk caps**, with an **optional ML gate** to reduce low-conviction periods.  
- The system is **transparent**: rules live in `MyTradingBot.mq5` logic and inputs; ML is an **add-on filter**, not a black box that places random trades.  
- **Governance:** ML off by default; thresholds and risk are **inputs** that compliance and leadership can align with mandate before going live.

---

*This briefing reflects the architecture described in the project README and the main EA inputs in `MyTradingBot.mq5`. Tune numbers (risk %, thresholds, sessions) to firm policy and broker conditions before production use.*
