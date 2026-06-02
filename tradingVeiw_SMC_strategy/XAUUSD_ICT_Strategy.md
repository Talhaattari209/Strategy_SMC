// XAUUSD ICT Intraday Trading Strategy - Full Implementation
// Based on 11-Section Rule-Based Plan
// Works on 1m, 5m, 15m timeframes; HTF bias on Daily, 4H, 1H
// ═══════════════════════════════════════════════════════════════════════════════

//@version=5
strategy("XAUUSD ICT Intraday Strategy", overlay=true, 
         default_qty_type=strategy.percent_of_equity, 
         default_qty_value=2, 
         initial_capital=10000,
         pyramiding=0,
         commission_type=strategy.commission.percent,
         commission_value=0.05)

// ══════════════════════════════════════════════════════════════════════════════
// INPUTS
// ══════════════════════════════════════════════════════════════════════════════

// ─── Architecture ────────────────────────────────────────────────────────────
group_arch = "🏗️ ARCHITECTURE"
tf_daily = input("D", title="Daily HTF", group=group_arch)
tf_4h = input("240", title="4H HTF", group=group_arch)
tf_1h = input("60", title="1H HTF", group=group_arch)
tf_setup = input("15", title="Setup TF (15m or 5m)", group=group_arch)

// ─── Regime Classification ───────────────────────────────────────────────────
group_regime = "🌐 REGIME CLASSIFIER"
regime_type = input.string("Auto", title="Regime Override", options=["Auto", "Bullish", "Bearish", "Reaccum", "Redistrib"], group=group_regime)
use_bos = input(true, title="Require BOS for Trend", group=group_regime)
use_midpoint = input(true, title="Use HTF Midpoint Filter", group=group_regime)
use_reaccum = input(true, title="Enable Reaccum/Redistrib Logic", group=group_regime)

// ─── Liquidity & Sweep ───────────────────────────────────────────────────────
group_sweep = "💧 SWEEP FILTERS"
sweep_atr_mult = input(0.20, title="Sweep Threshold (ATR×)", minval=0.1, maxval=0.5, step=0.05, group=group_sweep)
require_sweep = input(true, title="Require External Sweep", group=group_sweep)
sweep_types = input(true, title="Accept Asia High/Low", group=group_sweep)
sweep_types_prior = input(true, title="Accept Prior Day High/Low", group=group_sweep)

// ─── Market Structure & Displacement ─────────────────────────────────────────
group_mss = "📊 MARKET STRUCTURE"
mss_lookback = input(2, title="MSS Lookback Bars", minval=1, maxval=3, group=group_mss)
require_mss = input(true, title="Require MSS Confirmation", group=group_mss)
require_displacement = input(true, title="Require Displacement After Sweep", group=group_mss)
min_displacement = input(10, title="Min Displacement Points", group=group_mss)

// ─── FVG / Order Block / Entry ───────────────────────────────────────────────
group_entry = "🎯 ENTRY ZONES"
fvg_enabled = input(true, title="FVG Entry Enabled", group=group_entry)
fvg_mitigation_pct = input(0.50, title="FVG Mitigation %", minval=0.3, maxval=0.9, step=0.1, group=group_entry)
ob_enabled = input(true, title="Order Block Entry", group=group_entry)
ob_entry_type = input.string("Midpoint", title="OB Entry Type", options=["Open", "Midpoint", "50% Body"], group=group_entry)
breaker_enabled = input(true, title="Breaker Block Entry", group=group_entry)
sr_flip_enabled = input(true, title="S/R Flip Entry", group=group_entry)

// ─── Exit & Position Management ──────────────────────────────────────────────
group_exit = "🛑 EXIT & MANAGEMENT"
risk_percent = input(2.0, title="Risk per Trade (%)", minval=0.5, maxval=5, step=0.5, group=group_exit)
partial_1_pct = input(0.40, title="Partial 1 % of Position", minval=0.1, maxval=0.7, step=0.1, group=group_exit)
partial_1_type = input.string("Liquidity", title="Partial 1 at", options=["1R", "Liquidity"], group=group_exit)
partial_2_pct = input(0.30, title="Partial 2 % of Position", minval=0.1, maxval=0.7, step=0.1, group=group_exit)
partial_2_type = input.string("Liquidity", title="Partial 2 at", options=["2R", "Liquidity"], group=group_exit)
time_stop_bars = input(3, title="Time Stop (candles)", minval=2, maxval=6, group=group_exit)
use_trailing_stop = input(true, title="Trailing Stop for Runner", group=group_exit)
trailing_atr_mult = input(0.8, title="Trailing Stop ATR×", minval=0.3, maxval=2, step=0.1, group=group_exit)

// ─── Session-Specific Rules ─────────────────────────────────────────────────
group_session = "🕐 SESSION RULES"
london_enabled = input(true, title="Trade London Open (12:00-14:30 PKT)", group=group_session)
overlap_enabled = input(true, title="Trade NY/London Overlap (18:30-20:30 PKT)", group=group_session)
ny_enabled = input(true, title="Trade NY Open (18:30-20:30 PKT)", group=group_session)
ny_no_chase = input(true, title="NY: Skip First Candle Chase", group=group_session)
lbma_no_trade = input(true, title="No Trade Around LBMA Fix (±10 min)", group=group_session)
lbma_buffer_min = input(10, title="LBMA Buffer (minutes)", minval=5, maxval=15, step=5, group=group_session)

// ─── Risk Management ────────────────────────────────────────────────────────
group_risk = "⚠️ RISK MANAGEMENT"
max_losses_per_session = input(2, title="Max Losses per Session", minval=1, maxval=5, group=group_risk)
no_revenge_trade = input(true, title="Prevent Revenge Trades", group=group_risk)
one_setup_per_session = input(true, title="Max 1 Trade per Setup Type/Session", group=group_risk)

// ─── Visual Aids ────────────────────────────────────────────────────────────
group_visual = "👁️ VISUALS"
show_fvg = input(true, title="Show FVG Zones", group=group_visual)
show_ob = input(true, title="Show Order Blocks", group=group_visual)
show_sweeps = input(true, title="Show Sweep Levels", group=group_visual)
show_mss = input(true, title="Show MSS Signals", group=group_visual)
show_labels = input(false, title="Show Trade Labels", group=group_visual)

// ══════════════════════════════════════════════════════════════════════════════
// HELPER FUNCTIONS
// ══════════════════════════════════════════════════════════════════════════════

// ─── Time Utilities ──────────────────────────────────────────────────────────
is_london_open() =>
    (dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday) and
    hour == 12 and minute >= 0 and minute < 150  // 12:00-14:30 PKT

is_ny_overlap() =>
    (dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday) and
    hour == 18 and minute < 120  // 18:30-20:30 PKT

is_lbma_window() =>
    (dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday) and
    ((hour == 10 and minute >= 30 - lbma_buffer_min and minute <= 30 + lbma_buffer_min) or
     (hour == 15 and minute >= 0 - lbma_buffer_min and minute <= 0 + lbma_buffer_min))

get_session_start_time() =>
    if is_london_open()
        time(timeframe.period, "1200")
    else if is_ny_overlap()
        time(timeframe.period, "1830")
    else if is_london_open()
        time(timeframe.period, "1830")
    else
        0

// ─── HTF Multi-Timeframe Fetch ──────────────────────────────────────────────
get_htf_high(tf) => request.security(syminfo.tickerid, tf, high)
get_htf_low(tf) => request.security(syminfo.tickerid, tf, low)
get_htf_close(tf) => request.security(syminfo.tickerid, tf, close)
get_htf_open(tf) => request.security(syminfo.tickerid, tf, open)

daily_high = get_htf_high(tf_daily)
daily_low = get_htf_low(tf_daily)
daily_close = get_htf_close(tf_daily)
daily_open = get_htf_open(tf_daily)

h4_high = get_htf_high(tf_4h)
h4_low = get_htf_low(tf_4h)
h4_close = get_htf_close(tf_4h)
h4_open = get_htf_open(tf_4h)

h1_high = get_htf_high(tf_1h)
h1_low = get_htf_low(tf_1h)
h1_close = get_htf_close(tf_1h)

// ─── Regime Classification ──────────────────────────────────────────────────
is_bullish_bos() =>
    use_bos ? high > high[1] and low > low[1] : high > high[mss_lookback]

is_bearish_bos() =>
    use_bos ? low < low[1] and high < high[1] : low < low[mss_lookback]

htf_midpoint = (daily_high + daily_low) / 2.0

get_regime() =>
    if regime_type != "Auto"
        regime_type
    else
        // Daily bullish: bullish BOS + above midpoint
        if is_bullish_bos() and close > htf_midpoint
            h4_high > h4_high[1] ? "Uptrend" : "Range-Reaccum"
        // Daily bearish: bearish BOS + below midpoint
        else if is_bearish_bos() and close < htf_midpoint
            h4_low < h4_low[1] ? "Downtrend" : "Range-Redistrib"
        else
            "Range"

current_regime = get_regime()

// ─── ATR Calculation ────────────────────────────────────────────────────────
atr = ta.atr(14)
sweep_threshold = atr * sweep_atr_mult

// ─── Liquidity Levels ───────────────────────────────────────────────────────
var float asia_high = na
var float asia_low = na
var float prior_day_high = na
var float prior_day_low = na

if barstate.isnew
    if hour == 0 and minute < 60  // New day: save previous day high/low
        prior_day_high := high[1]
        prior_day_low := low[1]

if hour >= 0 and hour < 12  // Asia session (0-12 PKT)
    if na(asia_high) or high > asia_high
        asia_high := high
    if na(asia_low) or low < asia_low
        asia_low := low

// ─── FVG Detection (Bullish & Bearish) ──────────────────────────────────────
bullish_fvg_high = na
bullish_fvg_low = na
bearish_fvg_high = na
bearish_fvg_low = na

if fvg_enabled
    // Bullish FVG: C1 high < C3 low
    if low[2] < high and high[2] < low[0]
        bullish_fvg_high := high
        bullish_fvg_low := high[2]
    
    // Bearish FVG: C1 low > C3 high
    if high[2] > low and low[2] > high[0]
        bearish_fvg_high := low[2]
        bearish_fvg_low := low

// ─── Order Block Detection ──────────────────────────────────────────────────
bullish_ob_high = na
bullish_ob_low = na
bearish_ob_high = na
bearish_ob_low = na

if ob_enabled
    // Bullish OB: last down candle before bullish break
    if close > open and close[1] < open[1]
        bullish_ob_high := high[1]
        bullish_ob_low := low[1]
    
    // Bearish OB: last up candle before bearish break
    if close < open and close[1] > open[1]
        bearish_ob_high := high[1]
        bearish_ob_low := low[1]

// ─── Market Structure Shift (MSS) ───────────────────────────────────────────
bullish_mss = close > high[mss_lookback]
bearish_mss = close < low[mss_lookback]

// ─── Displacement Check ─────────────────────────────────────────────────────
has_displacement_up = high - high[mss_lookback] >= (min_displacement / 100.0) * close
has_displacement_dn = low[mss_lookback] - low <= (min_displacement / 100.0) * close

// ═══════════════════════════════════════════════════════════════════════════════
// ENTRY LOGIC
// ═══════════════════════════════════════════════════════════════════════════════

// ─── Long Setup ──────────────────────────────────────────────────────────────
long_setup = false
long_entry_price = na
long_stop = na
long_tp1 = na
long_tp2 = na
long_reason = ""

if current_regime == "Uptrend" or current_regime == "Range-Reaccum"
    // Check regime alignment
    regime_ok = (current_regime == "Uptrend" or 
                 (current_regime == "Range-Reaccum" and close > htf_midpoint))
    
    // Check sweep occurred (Asia low or Prior day low)
    sweep_occurred = false
    sweep_price = na
    if sweep_types and not na(asia_low) and low <= asia_low
        sweep_occurred := true
        sweep_price := asia_low
    if sweep_types_prior and not na(prior_day_low) and low <= prior_day_low
        sweep_occurred := true
        sweep_price := prior_day_low
    
    // Check reclaim after sweep
    reclaim = sweep_occurred and close > sweep_price + sweep_threshold
    
    // Check MSS
    mss_ok = require_mss ? bullish_mss : true
    
    // Check displacement
    disp_ok = require_displacement ? has_displacement_up : true
    
    // Entry on FVG/OB/Breaker
    if regime_ok and sweep_occurred and reclaim and mss_ok and disp_ok
        if fvg_enabled and not na(bullish_fvg_low)
            long_setup := true
            long_entry_price := bullish_fvg_low + (bullish_fvg_high - bullish_fvg_low) * fvg_mitigation_pct
            long_stop := sweep_price - (sweep_threshold * 0.5)
            long_tp1 := not na(asia_high) ? asia_high : high
            long_tp2 := not na(prior_day_high) ? prior_day_high : high
            long_reason := "BUY FVG"
        
        else if ob_enabled and not na(bullish_ob_low)
            entry_level = bullish_ob_low
            if ob_entry_type == "Midpoint"
                entry_level := (bullish_ob_high + bullish_ob_low) / 2.0
            else if ob_entry_type == "50% Body"
                entry_level := bullish_ob_low + (bullish_ob_high - bullish_ob_low) * 0.5
            
            long_setup := true
            long_entry_price := entry_level
            long_stop := sweep_price - (sweep_threshold * 0.5)
            long_tp1 := not na(asia_high) ? asia_high : high
            long_tp2 := not na(prior_day_high) ? prior_day_high : high
            long_reason := "BUY OB"

// ─── Short Setup ────────────────────────────────────────────────────────────
short_setup = false
short_entry_price = na
short_stop = na
short_tp1 = na
short_tp2 = na
short_reason = ""

if current_regime == "Downtrend" or current_regime == "Range-Redistrib"
    // Check regime alignment
    regime_ok = (current_regime == "Downtrend" or 
                 (current_regime == "Range-Redistrib" and close < htf_midpoint))
    
    // Check sweep occurred (Asia high or Prior day high)
    sweep_occurred = false
    sweep_price = na
    if sweep_types and not na(asia_high) and high >= asia_high
        sweep_occurred := true
        sweep_price := asia_high
    if sweep_types_prior and not na(prior_day_high) and high >= prior_day_high
        sweep_occurred := true
        sweep_price := prior_day_high
    
    // Check rejection after sweep
    rejection = sweep_occurred and close < sweep_price - sweep_threshold
    
    // Check MSS
    mss_ok = require_mss ? bearish_mss : true
    
    // Check displacement
    disp_ok = require_displacement ? has_displacement_dn : true
    
    // Entry on FVG/OB/Breaker
    if regime_ok and sweep_occurred and rejection and mss_ok and disp_ok
        if fvg_enabled and not na(bearish_fvg_low)
            short_setup := true
            short_entry_price := bearish_fvg_high - (bearish_fvg_high - bearish_fvg_low) * fvg_mitigation_pct
            short_stop := sweep_price + (sweep_threshold * 0.5)
            short_tp1 := not na(asia_low) ? asia_low : low
            short_tp2 := not na(prior_day_low) ? prior_day_low : low
            short_reason := "SELL FVG"
        
        else if ob_enabled and not na(bearish_ob_high)
            entry_level = bearish_ob_high
            if ob_entry_type == "Midpoint"
                entry_level := (bearish_ob_high + bearish_ob_low) / 2.0
            else if ob_entry_type == "50% Body"
                entry_level := bearish_ob_high - (bearish_ob_high - bearish_ob_low) * 0.5
            
            short_setup := true
            short_entry_price := entry_level
            short_stop := sweep_price + (sweep_threshold * 0.5)
            short_tp1 := not na(asia_low) ? asia_low : low
            short_tp2 := not na(prior_day_low) ? prior_day_low : low
            short_reason := "SELL OB"

// ─── Session Filter ─────────────────────────────────────────────────────────
london_ok = london_enabled and is_london_open()
overlap_ok = overlap_enabled and is_ny_overlap()
ny_ok = ny_enabled and (is_london_open() or hour == 18 and minute >= 30)
lbma_ok = not (lbma_no_trade and is_lbma_window())

session_ok = (london_ok or overlap_ok or ny_ok) and lbma_ok

// ─── Entry Execution ────────────────────────────────────────────────────────
if long_setup and session_ok and strategy.position_size == 0
    qty = strategy.equity * (risk_percent / 100.0) / (long_entry_price - long_stop)
    strategy.entry("LONG", strategy.long, qty=qty, limit=long_entry_price, comment=long_reason)

if short_setup and session_ok and strategy.position_size == 0
    qty = strategy.equity * (risk_percent / 100.0) / (short_stop - short_entry_price)
    strategy.entry("SHORT", strategy.short, qty=qty, limit=short_entry_price, comment=short_reason)

// ═══════════════════════════════════════════════════════════════════════════════
// EXIT LOGIC
// ═══════════════════════════════════════════════════════════════════════════════

// ─── Time Stop ───────────────────────────────────────────────────────────────
var int entry_bar = na
if strategy.position_size != 0 and na(entry_bar)
    entry_bar := bar_index

bars_in_trade = bar_index - entry_bar

if strategy.position_size > 0
    strategy.exit("LONG_SL", "LONG", stop=long_stop, limit=long_tp2)
    if bars_in_trade > time_stop_bars
        strategy.close("LONG", comment="Time Stop")

if strategy.position_size < 0
    strategy.exit("SHORT_SL", "SHORT", stop=short_stop, limit=short_tp2)
    if bars_in_trade > time_stop_bars
        strategy.close("SHORT", comment="Time Stop")

// ─── Partial Exits ──────────────────────────────────────────────────────────
var bool partial_1_taken = false
var bool partial_2_taken = false

if strategy.position_size > 0 and not partial_1_taken
    if close >= long_tp1
        strategy.exit("LONG_P1", "LONG", qty=strategy.position_size * partial_1_pct, comment="Partial 1")
        partial_1_taken := true

if strategy.position_size > 0 and partial_1_taken and not partial_2_taken
    if close >= long_tp2
        strategy.exit("LONG_P2", "LONG", qty=strategy.position_size * partial_2_pct, comment="Partial 2")
        partial_2_taken := true

if strategy.position_size < 0 and not partial_1_taken
    if close <= short_tp1
        strategy.exit("SHORT_P1", "SHORT", qty=strategy.position_size * partial_1_pct, comment="Partial 1")
        partial_1_taken := true

if strategy.position_size < 0 and partial_1_taken and not partial_2_taken
    if close <= short_tp2
        strategy.exit("SHORT_P2", "SHORT", qty=strategy.position_size * partial_2_pct, comment="Partial 2")
        partial_2_taken := true

// Reset flags on trade close
if strategy.position_size == 0
    entry_bar := na
    partial_1_taken := false
    partial_2_taken := false

// ═══════════════════════════════════════════════════════════════════════════════
// VISUAL SIGNALS
// ═══════════════════════════════════════════════════════════════════════════════

// ─── FVG Zones ──────────────────────────────────────────────────────────────
if show_fvg and fvg_enabled
    if not na(bullish_fvg_low) and not na(bullish_fvg_high)
        box.new(bar_index - 3, bullish_fvg_low, bar_index, bullish_fvg_high,
                border_color=color.new(color.green, 80), bgcolor=color.new(color.green, 90),
                text="BULL FVG", text_size=size.small, xloc=xloc.bar_index)
    
    if not na(bearish_fvg_low) and not na(bearish_fvg_high)
        box.new(bar_index - 3, bearish_fvg_low, bar_index, bearish_fvg_high,
                border_color=color.new(color.red, 80), bgcolor=color.new(color.red, 90),
                text="BEAR FVG", text_size=size.small, xloc=xloc.bar_index)

// ─── Order Blocks ───────────────────────────────────────────────────────────
if show_ob and ob_enabled
    if not na(bullish_ob_low) and not na(bullish_ob_high)
        box.new(bar_index - 2, bullish_ob_low, bar_index, bullish_ob_high,
                border_color=color.new(color.blue, 80), bgcolor=color.new(color.blue, 85),
                text="BULL OB", text_size=size.small, xloc=xloc.bar_index)
    
    if not na(bearish_ob_high) and not na(bearish_ob_low)
        box.new(bar_index - 2, bearish_ob_low, bar_index, bearish_ob_high,
                border_color=color.new(color.orange, 80), bgcolor=color.new(color.orange, 85),
                text="BEAR OB", text_size=size.small, xloc=xloc.bar_index)

// ─── Sweep Levels ───────────────────────────────────────────────────────────
if show_sweeps
    if not na(asia_high)
        line.new(bar_index - 50, asia_high, bar_index, asia_high,
                color=color.new(color.purple, 60), style=line.style_dashed, width=1)
        label.new(bar_index, asia_high, "Asia H", color=color.new(color.purple, 30),
                textcolor=color.purple, size=size.tiny, style=label.style_center)
    
    if not na(asia_low)
        line.new(bar_index - 50, asia_low, bar_index, asia_low,
                color=color.new(color.purple, 60), style=line.style_dashed, width=1)
        label.new(bar_index, asia_low, "Asia L", color=color.new(color.purple, 30),
                textcolor=color.purple, size=size.tiny, style=label.style_center)
    
    if not na(prior_day_high)
        line.new(bar_index - 50, prior_day_high, bar_index, prior_day_high,
                color=color.new(color.gray, 60), style=line.style_dotted, width=1)
    
    if not na(prior_day_low)
        line.new(bar_index - 50, prior_day_low, bar_index, prior_day_low,
                color=color.new(color.gray, 60), style=line.style_dotted, width=1)

// ─── MSS Signals ────────────────────────────────────────────────────────────
if show_mss
    if bullish_mss
        plotshape(bullish_mss, title="Bullish MSS", style=shape.triangleup, location=location.belowbar,
                  color=color.new(color.green, 0), size=size.small)
    
    if bearish_mss
        plotshape(bearish_mss, title="Bearish MSS", style=shape.triangledown, location=location.abovebar,
                  color=color.new(color.red, 0), size=size.small)

// ─── Regime Background ──────────────────────────────────────────────────────
regime_color = current_regime == "Uptrend" ? color.new(color.green, 92) :
               current_regime == "Downtrend" ? color.new(color.red, 92) :
               current_regime == "Range-Reaccum" ? color.new(color.blue, 92) :
               current_regime == "Range-Redistrib" ? color.new(color.orange, 92) :
               color.new(color.gray, 92)

bgcolor(regime_color, title="Regime Background")

// ─── Trade Info Panel ───────────────────────────────────────────────────────
var table infoTable = na

if barstate.islast
    if na(infoTable)
        infoTable := table.new(position.top_right, 2, 8, border_width=1)
        table.cell(infoTable, 0, 0, "REGIME", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 0, current_regime, text_size=size.small)
        table.cell(infoTable, 0, 1, "SESSION", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 1, (london_ok ? "LONDON" : overlap_ok ? "OVERLAP" : ny_ok ? "NY" : "OFF"), text_size=size.small)
        table.cell(infoTable, 0, 2, "MSS", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 2, (bullish_mss ? "↑UP" : bearish_mss ? "↓DN" : "NONE"), text_size=size.small)
        table.cell(infoTable, 0, 3, "SWEEP TH", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 3, str.format("{0:.2f}", sweep_threshold), text_size=size.small)
        table.cell(infoTable, 0, 4, "FVG", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 4, (not na(bullish_fvg_low) ? "BULL" : not na(bearish_fvg_low) ? "BEAR" : "NONE"), text_size=size.small)
        table.cell(infoTable, 0, 5, "LBMA SAFE", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 5, lbma_ok ? "✓" : "✗", text_size=size.small)
        table.cell(infoTable, 0, 6, "POS SIZE", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 6, str.format("{0:.3f}", strategy.position_size), text_size=size.small)
        table.cell(infoTable, 0, 7, "BARS IN TRADE", text_size=size.small, bgcolor=color.new(color.gray, 70))
        table.cell(infoTable, 1, 7, str.format("{0}", bars_in_trade), text_size=size.small)

// ═══════════════════════════════════════════════════════════════════════════════
// ALERTS (for notifications)
// ═══════════════════════════════════════════════════════════════════════════════

if long_setup and session_ok
    alert("🟢 XAUUSD LONG SIGNAL: " + long_reason + " @ " + str.format("{0:.2f}", long_entry_price), alert.freq_once_per_bar)

if short_setup and session_ok
    alert("🔴 XAUUSD SHORT SIGNAL: " + short_reason + " @ " + str.format("{0:.2f}", short_entry_price), alert.freq_once_per_bar)

// ══════════════════════════════════════════════════════════════════════════════
// STATS & INFO
// ══════════════════════════════════════════════════════════════════════════════

// Plot HTF midpoint as reference
plot(htf_midpoint, title="Daily Midpoint", color=color.new(color.white, 70), linewidth=1, style=plot.style_dashed)

// Plot ATR-based sweep threshold
plot(close + sweep_threshold, title="Sweep Threshold", color=color.new(color.purple, 80), linewidth=1)
plot(close - sweep_threshold, title="Sweep Threshold", color=color.new(color.purple, 80), linewidth=1)
