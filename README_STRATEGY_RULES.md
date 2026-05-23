# Quantitative SMC Trading Suite: Strategy Rules Reference Manual
Generated: 2026-05-18
Purpose: **Exhaustive Reference & Debugging Ledger for the Multi-Asset Strategy Lifecycle Engine**

---

# 1. End-to-End Pipeline & Flow Architecture

When a new price tick arrives, the system processes it sequentially on a single thread through the following layers:

```mermaid
graph TD
    Tick[1. Incoming Resampled Tick] --> FeatureEngine[2. Technical & Microstructure Feature Engine]
    FeatureEngine --> RegimeEngine[3. Multi-Timeframe Regime Detection]
    RegimeEngine --> StrategyRouter[4. Dynamic Strategy Router & Suppression Gate]
    StrategyRouter --> StrategyLifecycle[5. Setup Detection & Entry Confirmation Check]
    StrategyLifecycle --> PortfolioManager[6. Expectancy Ranking & Correlation Netting]
    PortfolioManager --> RiskEngine[7. Multi-Asset Position Sizing & Limits]
```

---

# 2. Layer 1: Strategy Router Suppression & Calibration

File: [registry.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/registry.py)

Before running any strategy check, the `StrategyRouter` evaluates the symbol's market structure to dynamically activate or suppress strategy families.

### 2.1 Dynamic Behavior-Aware Allocations (Lines 20–37)
The system retrieves quantitative behavior scores using `BehaviorEngine.get_behavior_profile(candles, symbol)` and dynamically scales allocations:
*   **Trend Family Allocation** = `scores["trend_quality"]`
*   **Breakout Family Allocation** = `scores["breakout_quality"]`
*   **Mean Reversion Family Allocation** = `scores["mean_reversion"]`
*   **Range Family Allocation** = `1.0 - scores["trend_quality"]`

**The Breakout Protection Clamp:**
If `scores["fake_breakout_prob"] > 0.6`, breakout strategy family allocations are cut in half:
$$\text{Allocation}_{\text{Breakout}} = \text{Allocation}_{\text{Breakout}} \tes 0.5$$im

**Absolute Silence Gate (Lines 85–86):**
If a strategy family allocation is below `0.2`, it is completely bypassed:
```python
if allocations.get(strategy.family, 1.0) < 0.2:
    continue
```

### 2.2 Regime Compatibility Filters (Lines 53–81)
Active regimes determine compatible strategies. Strong trend regimes include:
*   `RegimeType.EARLY_TREND`, `CONFIRMED_TREND`, `MID_TREND`, `TREND_UP`, `TREND_DOWN`, `BREAKOUT_ACTIVE`, `CONTINUATION_READY`

**Suppression Rules:**
1.  **Mean Reversion Suppression** (Line 64): If in a strong trend, and `regime_state.health_score > 0.6` and `trend_quality > 0.7`, all Mean Reversion strategies are completely suppressed.
2.  **Range Fade Suppression** (Line 68): If in a strong trend and `regime_state.health_score > 0.7`, Range Fade strategies are completely suppressed.
3.  **Breakout Suppression** (Line 65): If `regime_state.volatility > 0.05` and in a `VOLATILE_UNSTABLE` regime, or `fake_breakout_prob > 0.75`, all Breakout strategies are completely suppressed.

### 2.3 Behavioral Validation & Compatibility Matrix Boosts (Lines 153–185)
Every trade idea is checked against the **SMC Behavioral Compatibility Matrix**:
1.  **Suitability Score Check**: Suitability score is evaluated using the instrument's preferred archetype, the current regime, NYC session limits, current volatility, and trend strength:
    $$\text{Boost}_{\text{Base}} = 0.5 + \text{Matrix Score}$$
2.  **Preferred Strategy Premium**: If `strategy.name` is in `spec.preferred_strategies`, the boost is multiplied by `1.2`.
3.  **Behavioral Validation Penalty** (Lines 179–180): Checks if the setup is aligned with short-term orderflow/microstructure via `BehavioralValidator.validate_behavioral_alignment(idea, candles, regime_state)`:
    *   If **NOT** aligned (`is_aligned = False`): Slashes trade boost to `0.3` ($\text{Boost} = \text{Boost} \times 0.3$).
    *   If **Aligned**: Boost is scaled by the behavior score: $\text{Boost} = \text{Boost} \times (0.8 + 0.5 \times \text{Behavior Score})$.
4.  **Final Confidence Assembly** (Line 128):
    $$\text{Confidence}_{\text{Final}} = \text{Confidence}_{\text{Base}} \times \text{Boost} \times (0.8 + 0.4 \times \text{Allocation}_{\text{Family}})$$

---

# 3. Layer 2: Portfolio Manager Optimization Filters

File: [manager.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/portfolio/manager.py)

Once trade ideas are generated, the `PortfolioManager` passes them through a secondary machine-learning/heuristic filter to verify expectancy.

### 3.1 ML Meta-Labeling Layer (Lines 29–37)
Extracts dynamic features (`volatility`, `trend_strength`, `regime_health`, and `overextension`) and executes a probability forecast using the meta-labeling model `MetaModel.predict()`:
$$\text{confidence\_score} = \text{Meta\_Probability}$$

### 3.2 Signal Suppression & Conflict Resolvers (Lines 39–90)
1.  **Breakout vs Mean Reversion Conflict**: If both a breakout and a mean reversion idea occur on the same symbol:
    *   If `regime_state.overextension > 2.0`, keep **only** Mean Reversion.
    *   If `regime_state.overextension <= 2.0`, keep **only** Breakout.
2.  **Trend Protection Rule**: If the market is trending, suppress any MR or Range Fade strategy ideas that trade against the trend direction:
    ```python
    if is_mr_or_range and trend_dir != 0 and trade_dir != trend_dir:
        continue
    ```
3.  **Trend Exhaustion Rule** (Line 77): Suppress Trend-following strategies if in a `LATE_TREND` or `EXHAUSTION_RISK` regime unless `confidence_score >= 0.9`.
4.  **Low Conviction Range Breakout Rule** (Line 82): Suppress Breakouts in a `RANGE` regime if the `health_score < 0.6`.
5.  **Unstable Market Suppressor** (Line 87): Suppress all strategy trades in a `VOLATILE_UNSTABLE` regime unless `confidence_score >= 0.8`.

### 3.3 Expectancy Sieve (Lines 93–97, 108)
Calculates net mathematical trade expectancy:
$$\text{Expectancy} = (\text{Confidence} \times \text{Risk-to-Reward Ratio}) - (1 - \text{Confidence})$$

**Absolute Expectancy Gate:**
Any trade idea with a net expectancy below `0.1` is strictly rejected:
```python
if get_expectancy(idea) < 0.1:
    continue
```

### 3.4 Directional Net Correlation Cap (Lines 110–114)
Calculates current portfolio net directional delta (Longs - Shorts):
*   If $| \text{Existing Delta} + \text{New Trade Direction} | > 5$ (maximum 5 concurrent directional units), the trade is rejected to protect against portfolio concentration.

---

# 4. Layer 3: Quantitative Strategy Spec Sheets

Every strategy operates with explicit setup indicators, entry triggers, stop-loss calculations, and take-profit targets.

---

## 4.1 Donchian Breakout
*   **File**: [donchian.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/donchian.py)
*   **Family**: `StrategyFamily.BREAKOUT`
*   **Valid Regimes**: Trending or active breakout regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: `lookback_window` (Default: 20 bars).
*   **Rule**: Distance to Donchian Channel boundary must be less than 0.3 standard ATRs:
    *   `dist_up` = $\text{abs}(\text{price} - \text{donchian\_upper})$
    *   `dist_low` = $\text{abs}(\text{price} - \text{donchian\_lower})$
    *   **Trigger**: `dist_up < 0.3` OR `dist_low < 0.3`

### Entry Confirmation (confirm_entry)
*   **Trigger**: Close price breaks the Donchian extreme from the *previous* bar:
    *   **Long**: $\text{Close} > \text{Donchian\_Upper}[-2]$
    *   **Short**: $\text{Close} < \text{Donchian\_Lower}[-2]$
*   **Filters**:
    1.  *Volume Expansion*: Relative Volume $> 1.2$ (`rel_vol > 1.2`).
    2.  *Momentum Candle Body*: Candle body is $> 50\%$ of the candle range (`body_pct > 0.5`).

### Risk Management Levels
*   **Stop Loss**: $\text{Entry} - (2.0 \times \text{ATR})$ for Longs; $\text{Entry} + (2.0 \times \text{ATR})$ for Shorts. (Gold spec overrides to $3.0 \times \text{ATR}$).
*   **Take Profit**: $\text{Entry} + (3.0 \times \text{ATR})$ for Longs; $\text{Entry} - (3.0 \times \text{ATR})$ for Shorts.

---

## 4.2 Opening Range Breakout (ORB)
*   **File**: [orb.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/orb.py)
*   **Family**: `StrategyFamily.BREAKOUT`
*   **Valid Regimes**: Breakout or trending regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: Evaluates the first 15 minutes of the daily session (`range_minutes = 15`).
*   **Rule**: Determines the high and low boundaries of the opening 15-minute range:
    *   `orb_high` = $\max(\text{High}_{\text{first 15 candles}})$
    *   `orb_low` = $\min(\text{Low}_{\text{first 15 candles}})$
*   **Trigger**: Setup activates once the opening range is defined and price closes within 10% of the boundary boundaries relative to total range size:
    *   $\text{abs}(\text{Close} - \text{orb\_high}) < (\text{orb\_high} - \text{orb\_low}) \times 0.1$ OR
    *   $\text{abs}(\text{Close} - \text{orb\_low}) < (\text{orb\_high} - \text{orb\_low}) \times 0.1$

### Entry Confirmation (confirm_entry)
*   **Trigger**: Close price breaks out of the opening boundaries:
    *   **Long**: $\text{Close} > \text{orb\_high}$
    *   **Short**: $\text{Close} < \text{orb\_low}$
*   **Filters**:
    1.  *Volume Surge*: Relative Volume $> 1.3$ (`rel_vol > 1.3`).

### Risk Management Levels
*   **Stop Loss**: $\text{Entry} - (1.5 \times \text{ATR})$ for Longs; $\text{Entry} + (1.5 \times \text{ATR})$ for Shorts.
*   **Take Profit**: $\text{Entry} + (3.0 \times \text{ATR})$ for Longs; $\text{Entry} - (3.0 \times \text{ATR})$ for Shorts.

---

## 4.3 Volatility Compression Breakout
*   **File**: [volatility_compression.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/volatility_compression.py)
*   **Family**: `StrategyFamily.BREAKOUT`
*   **Valid Regimes**: Breakout or trending regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: 30 candles.
*   **Rule**: Checks Bollinger Band width compression (Squeeze):
    *   **Trigger**: `bb_squeeze > 0.5` OR Bollinger Band width is below the threshold (`bb_width < 0.05`).

### Entry Confirmation (confirm_entry)
*   **Trigger**: Close price pierces the Bollinger Band during high expansion:
    *   **Long**: $\text{Close} > \text{bb\_upper}$
    *   **Short**: $\text{Close} < \text{bb\_lower}$
*   **Filters**:
    1.  *Band Expansion*: Bollinger bandwidth expansion must be positive (`bb_expansion > 0`).
    2.  *Volume Surge*: Relative Volume $> 1.2$ (`rel_vol > 1.2`).

### Risk Management Levels
*   **Stop Loss**: $\text{Entry} - (2.0 \times \text{ATR})$ for Longs; $\text{Entry} + (2.0 \times \text{ATR})$ for Shorts.
*   **Take Profit**: $\text{Entry} + (3.0 \times \text{ATR})$ for Longs; $\text{Entry} - (3.0 \times \text{ATR})$ for Shorts.

---

## 4.4 VWAP Pullback
*   **File**: [vwap_pullback.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/pullback/vwap_pullback.py)
*   **Family**: `StrategyFamily.PULLBACK`
*   **Valid Regimes**: Active, trending regimes (`CONFIRMED_TREND`, `CONTINUATION_READY`, `MID_TREND`, `PULLBACK_IN_TREND`, `TREND_UP`, `TREND_DOWN`).

### Setup Detection (detect_setup)
*   **Minimum Data**: 50 candles.
*   **Rules**:
    1.  *HTF Alignment*: If HTF is bullish, trade direction must be long. If HTF is bearish, trade direction must be short.
    2.  *Trend Identification*: Long if price is above `sma_50`; Short if price is below `sma_50`.
    3.  *Pullback Distance*: Price must pull back to within 0.15% of the current VWAP value:
        $$\text{dist\_vwap} = \frac{\text{abs}(\text{Close} - \text{VWAP})}{\text{VWAP}} < 0.0015$$

### Entry Confirmation (confirm_entry)
*   **Trigger**: Rejection wick candle confirms support/resistance at the VWAP level:
    *   **Long Rejection**: Lower wick occupies $> 40\%$ of the candle range (`lower_wick_pct > 0.4`).
    *   **Short Rejection**: Upper wick occupies $> 40\%$ of the candle range (`upper_wick_pct > 0.4`).

### Risk Management Levels
*   **Stop Loss**: $\text{Entry} - (2.0 \times \text{ATR})$ for Longs; $\text{Entry} + (2.0 \times \text{ATR})$ for Shorts.
*   **Take Profit**: $\text{Entry} + (4.0 \times \text{ATR})$ for Longs; $\text{Entry} - (4.0 \times \text{ATR})$ for Shorts.

---

## 4.5 EMA Pullback
*   **File**: [ema_pullback.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/pullback/ema_pullback.py)
*   **Family**: `StrategyFamily.PULLBACK`
*   **Valid Regimes**: Trending regimes (`MID_TREND`, `PULLBACK_IN_TREND`, `TREND_UP`, `TREND_DOWN`).

### Setup Detection (detect_setup)
*   **Minimum Data**: `ema_window` + 10 (Default: 30 candles).
*   **Rules**:
    1.  *HTF Alignment*: Direction must align with HTF bias (bullish/bearish).
    2.  *Trend Identification*: Long if SMA20 slope $> 0$ and close price is above `ema_20`; Short if SMA20 slope $< 0$ and close price is below `ema_20`.
    3.  *Pullback Distance*: Price must pull back to within 0.2% of the `ema_20` value:
        $$\text{dist\_ema} = \frac{\text{abs}(\text{Close} - \text{EMA\_20})}{\text{EMA\_20}} < 0.002$$

### Entry Confirmation (confirm_entry)
*   **Trigger**: Candle closes in the direction of the dominant trend:
    *   **Long**: Candle is bullish ($\text{Close} > \text{Open}$).
    *   **Short**: Candle is bearish ($\text{Close} < \text{Open}$).

### Risk Management Levels
*   **Stop Loss**: $\text{Entry} - (1.5 \times \text{ATR})$ for Longs; $\text{Entry} + (1.5 \times \text{ATR})$ for Shorts.
*   **Take Profit**: $\text{Entry} + (3.0 \times \text{ATR})$ for Longs; $\text{Entry} - (3.0 \times \text{ATR})$ for Shorts.
*   **Gate**: Minimum RR must be $> 1.1$.

---

## 4.6 Bollinger Mean Reversion
*   **File**: [bollinger_mr.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/mean_reversion/bollinger_mr.py)
*   **Family**: `StrategyFamily.MEAN_REVERSION`
*   **Valid Regimes**: Ranging or mean-reverting regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: `lookback_window` (Default: 20 bars).
*   **Base Stretch Setup**: Stretch must be confirmed by `super().detect_setup()`:
    *   `abs(zscore) > 2.5` OR RSI is in extreme zones ($RSI < 25$ or $RSI > 75$) OR volume expansion spike (`rel_vol > 2.0`).
*   **Bollinger Overextension Check**:
    *   **Short Setup**: $RSI > 70$ AND candle high is at or above Bollinger upper band ($\text{High} \ge \text{bb\_upper}$).
    *   **Long Setup**: $RSI < 30$ AND candle low is at or below Bollinger lower band ($\text{Low} \le \text{bb\_lower}$).

### Entry Confirmation (confirm_entry)
*   **Trigger**: Sharp wick rejection at the extremes:
    *   **Short**: Upper wick occupies $> 40\%$ of the candle range (`upper_wick_pct > 0.4`).
    *   **Long**: Lower wick occupies $> 40\%$ of the candle range (`lower_wick_pct > 0.4`).
*   **Invalidation Check**: Reject setup if momentum surges against us:
    *   `adx[-1] > adx[-2] + 2.5` (Trend acceleration against mean reversion).

### Risk Management Levels
*   **Stop Loss**: $\text{Close} + (1.5 \times \text{ATR})$ for Shorts; $\text{Low} - (1.5 \times \text{ATR})$ for Longs.
*   **Take Profit**: Targets the Bollinger Band mean value (`bb_mid` / SMA20).

---

## 4.7 Z-Score Mean Reversion
*   **File**: [zscore_mr.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/mean_reversion/zscore_mr.py)
*   **Family**: `StrategyFamily.MEAN_REVERSION`
*   **Valid Regimes**: Ranging or mean-reverting regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: `lookback_window` (Default: 20 bars).
*   **Base Stretch Setup**: Requires base stretch criteria to pass (Z-score, RSI, or Volume expansion).
*   **Z-Score Stretch Check**:
    *   **Trigger**: Absolute value of current Z-Score is $> 2.2$ standard deviations:
        $$\text{abs}(\text{Z-Score}) > 2.2$$

### Entry Confirmation (confirm_entry)
*   **Trigger**: Wick rejection at the overextended price levels:
    *   **Short**: Upper wick occupies $> 40\%$ of the candle range (`upper_wick_pct > 0.4`).
    *   **Long**: Lower wick occupies $> 40\%$ of the candle range (`lower_wick_pct > 0.4`).

### Risk Management Levels
*   **Stop Loss**: $\text{Close} + (1.5 \times \text{ATR})$ for Shorts; $\text{Low} - (1.5 \times \text{ATR})$ for Longs.
*   **Take Profit**: Targets the Bollinger Band mean value (`bb_mid` / SMA20).

---

## 4.8 Gap And Go
*   **File**: [gap_and_go.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/gap/gap_and_go.py)
*   **Family**: `StrategyFamily.GAP`
*   **Valid Regimes**: Gappy, volatile, or early trending markets.

### Setup Detection (detect_setup)
*   **Minimum Data**: 2 candles.
*   **Rule**: Evaluates opening gap percentage between session open and previous close:
    *   $$\text{gap} = \frac{\text{Open} - \text{Prev\_Close}}{\text{Prev\_Close}}$$
    *   **Trigger**: Absolute gap percentage must be $\ge 0.5\%$ (`abs(gap) >= 0.005`).
*   **Filters**:
    1.  *HTF Alignment*: Direction of the gap must align with HTF bias (bullish/bearish).

### Entry Confirmation (confirm_entry)
*   **Trigger**: First bar of the session confirms sustained opening momentum:
    *   **Gap Up (Long)**: $\text{Close} > \text{Open}$ AND Close is in the upper 30% of the bar:
        $$\text{Close} > \text{High} - (\text{High} - \text{Low}) \times 0.3$$
    *   **Gap Down (Short)**: $\text{Close} < \text{Open}$ AND Close is in the lower 30% of the bar:
        $$\text{Close} < \text{Low} + (\text{High} - \text{Low}) \times 0.3$$

### Risk Management Levels
*   **Stop Loss**: Set at the extreme low of the first bar for Longs (`last.low`); set at the extreme high of the first bar for Shorts (`last.high`).
*   **Take Profit**: Configures an explicit $2.5 \times \text{Risk}$ multiple:
    $$\text{Take Profit} = \text{Entry} \pm (2.5 \times \text{abs}(\text{Entry} - \text{Stop}))$$

---

## 4.9 Gap Fill
*   **File**: [gap_fill.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/gap/gap_fill.py)
*   **Family**: `StrategyFamily.GAP`
*   **Valid Regimes**: Volatile or ranging regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: 2 candles.
*   **Rules**:
    1.  *No-Trend Filter*: Bypasses setup if HTF exhibits a strong trend (`htf_confluence > 0.8`).
    2.  *Gap Stretch*: Absolute gap percentage must be $\ge 0.3\%$ (`abs(gap) >= 0.003`).
    3.  *Exhaustion Rejection*: Fades the gap once price shifts back inside:
        *   **Gap Up (Short Setup)**: $\text{Close} < \text{Open}$ AND Close is in the lower 50% of the bar:
            $$\text{Close} < \text{High} - (\text{High} - \text{Low}) \times 0.5$$
        *   **Gap Down (Long Setup)**: $\text{Close} > \text{Open}$ AND Close is in the upper 50% of the bar:
            $$\text{Close} > \text{Low} + (\text{High} - \text{Low}) \times 0.5$$

### Entry Confirmation (confirm_entry)
*   **Trigger**: Close price crosses back through the opening price:
    *   **Long**: $\text{Close} > \text{Open}$
    *   **Short**: $\text{Close} < \text{Open}$

### Risk Management Levels
*   **Stop Loss**: Set at the extreme high of the bar for Shorts (`last.high`); set at the extreme low of the bar for Longs (`last.low`).
*   **Take Profit**: Targets the exact previous close price (`prev.close` / full gap fill).
*   **Gate**: Minimum RR must be $\ge 1.0$.

---

## 4.10 Range Fade
*   **File**: [range_fade.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/range/range_fade.py)
*   **Family**: `StrategyFamily.RANGE`
*   **Valid Regimes**: Ranging, mean reverting, or low-volatility regimes.

### Setup Detection (detect_setup)
*   **Minimum Data**: 100 candles (requires deep analysis).
*   **Rules**:
    1.  *Range Integrity Filters* (Plan stage rejects if any of these conditions are met):
        *   Not in range context: `not analysis["is_rangy"]`
        *   Health score is too low: `analysis["health"] < params.min_regime_confidence - 0.2`
        *   Range is too noisy: `analysis["atr_rel"] > 0.7`
        *   Range is too narrow: `analysis["bb_width_norm"] < 0.0015`
        *   Breakout risk is too high: `analysis["breakout_risk"] > 0.7`
    2.  *Hurst Exponent Filter*: Hurst exponent must be below `0.45` (Anti-persistent, ranging bias):
        $$\text{Hurst} < 0.45$$
    3.  *Oscillating RSI*: RSI must be centered between extremes ($30 < RSI < 70$).
    4.  *Fading Boundaries*: Price closes within the range boundaries:
        *   **Fade Upper Edge (Short)**: Distance to upper band is within the buffer zone:
            $$\text{bb\_upper} - \text{Close} < (\text{bb\_upper} - \text{bb\_mid}) \times \text{params.edge\_buffer\_pct}$$
        *   **Fade Lower Edge (Long)**: Distance to lower band is within the buffer zone:
            $$\text{Close} - \text{bb\_lower} < (\text{bb\_upper} - \text{bb\_mid}) \times \text{params.edge\_buffer\_pct}$$

### Entry Confirmation (confirm_entry)
*   **Filters**:
    1.  *Breakout Protection*: Avoid fading if Bollinger Bands are expanding rapidly (`bb_expansion > 0.01`).
    2.  *Momentum Adversity*: Avoid fading if RSI is highly overextended in the breakout direction ($RSI > 78$ for Shorts, or $RSI < 22$ for Longs).
    3.  *Setup Quality Score*: Absolute quality score must be at or above floor (`quality_score >= 0.25`).
*   **Trigger**:
    *   *Pin-bar Wick Rejection*: `wick_pct > 0.45` (early stage) or `> 0.35` (late stage).
    *   *Candle Close confirmation*: Reverted close ($\text{Close} < \text{Open}$ for Shorts; $\text{Close} > \text{Open}$ for Longs).

### Risk Management Levels
*   **Stop Loss**: Scales with volatility and breakout risk:
    $$\text{Stop Distance} = \text{ATR} \times \text{params.stop\_multiplier} \times (1.0 + \text{breakout\_risk})$$
*   **Take Profit**: Targets are split: Target 1 at `bb_mid` (50% position scale out); Target 2 at the opposite Bollinger Band (`bb_lower` for Shorts, `bb_upper` for Longs).
*   **Gate**: Expectancy must be $\ge 0.7$.

---

# 5. Debugging & Parameter Loosening Cheat Sheet

If you are seeing `0` trades in your backtests and want to widen the entry filters to trigger more trades, modify these exact files, line numbers, and values:

| File Name | Line # | Variable / Code Block | Default Value | Recommended Relaxed Value | Impact |
|---|---|---|---|---|---|
| [manager.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/portfolio/manager.py) | **108** | `if get_expectancy(idea) < 0.1:` | `0.1` | `-0.1` or `-0.2` | Allows trades with lower or negative expectancy to execute. |
| [manager.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/portfolio/manager.py) | **78** | `if idea.confidence_score < 0.9:` | `0.9` | `0.4` | Allows late-stage trend-following trades. |
| [manager.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/portfolio/manager.py) | **87** | `if idea.confidence_score < 0.8:` | `0.8` | `0.4` | Allows trades during high volatility instability. |
| [registry.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/registry.py) | **85** | `if allocations.get(strategy.family, 1.0) < 0.2:` | `0.2` | `0.0` | Prevents the router from deactivating strategy families. |
| [registry.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/registry.py) | **180** | `boost *= 0.3` (mismatch penalty) | `0.3` | `0.8` | Minimizes the penalty for behavioral alignment mismatch. |
| [donchian.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/donchian.py) | **41** | `vol_expansion = features["rel_vol"][-1] > 1.2` | `1.2` | `0.9` | Lowers volume hurdle for breakout verification. |
| [donchian.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/donchian.py) | **42** | `strong_body = features["body_pct"][-1] > 0.5` | `0.5` | `0.2` | Permits breakout entries on weaker momentum bars. |
| [zscore_mr.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/mean_reversion/zscore_mr.py) | **12** | `threshold: float = 2.2` | `2.2` | `1.5` | Increases sensitivity for statistical mean reversion setups. |
| [engine.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/mean_reversion/engine.py) | **76** | `rejection_level = 0.4` | `0.4` | `0.2` | Lowers wick rejection requirement for mean reversion entries. |
