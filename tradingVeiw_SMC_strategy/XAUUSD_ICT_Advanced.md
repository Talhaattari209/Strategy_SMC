// XAUUSD ICT INTRADAY STRATEGY - ADVANCED EDITION
// Multi-Timeframe Regime Confirmation + Smart Risk Management
// ═══════════════════════════════════════════════════════════════════════════════

//@version=5
strategy("XAUUSD ICT Advanced - Multi-TF", overlay=true,
         default_qty_type=strategy.percent_of_equity,
         default_qty_value=2,
         initial_capital=10000,
         pyramiding=0,
         commission_type=strategy.commission.percent,
         commission_value=0.05)

// ══════════════════════════════════════════════════════════════════════════════
// CORE INPUTS
// ══════════════════════════════════════════════════════════════════════════════

// Timeframe Configuration
tf_htf1 = input("D", "HTF1 (Daily)")
tf_htf2 = input("240", "HTF2 (4H)")
tf_htf3 = input("60", "HTF3 (1H)")

// Regime & Structure
allow_bullish = input(true, "Allow Bullish Regime")
allow_bearish = input(true, "Allow Bearish Regime")
allow_range = input(true, "Allow Range/Reaccum")
use_confluence = input(true, "Require 2+ HTF Alignment")

// Sweep Configuration
sweep_atr = input(0.20, "Sweep ATR Multiplier", 0.10, 0.40, 0.05)
min_sweep_move = input(8, "Min Move After Sweep (pts)", 1, 50, 1)
require_vwap_touch = input(false, "Require VWAP Touch After Sweep")

// Entry Configuration
use_fvg = input(true, "FVG Entry")
use_ob = input(true, "Order Block Entry")
use_breaker = input(true, "Breaker Entry")
use_sr_flip = input(true, "S/R Flip Entry")

fvg_mitigate_pct = input(0.50, "FVG Mitigation %", 0.30, 0.90, 0.10)
ob_bias = input.string("Midpoint", "OB Bias", ["Open", "Midpoint", "Close"])

// Exit & Position Management
risk_per_trade = input(2.0, "Risk % per Trade", 0.5, 10, 0.5)
use_partial_exit = input(true, "Use Partial Exits")
p1_size = input(0.40, "Partial 1 Size", 0.10, 0.70, 0.10)
p1_rr = input(1.0, "Partial 1 R:R", 0.5, 3, 0.5)
p2_size = input(0.30, "Partial 2 Size", 0.10, 0.70, 0.10)
p2_rr = input(2.0, "Partial 2 R:R", 0.5, 5, 0.5)
use_trailing = input(true, "Trailing Stop Runner")
trail_atr = input(0.8, "Trailing ATR×", 0.2, 2.0, 0.1)

// Risk Management
max_loss_session = input(2, "Max Losses/Session", 1, 5, 1)
time_stop = input(3, "Time Stop (bars)", 2, 6, 1)
max_open_trades = input(1, "Max Concurrent Trades", 1, 3, 1)

// Session Rules
sess_london = input(true, "London Open (12:00-14:30 PKT)")
sess_overlap = input(true, "NY/London Overlap (18:30-20:30 PKT)")
sess_ny = input(true, "NY Open (18:30+ PKT)")
sess_skip_lbma = input(true, "Skip LBMA ±10min")

// Visuals
show_fvg_boxes = input(true, "Show FVG Boxes")
show_ob_boxes = input(true, "Show OB Boxes")
show_htf_lines = input(true, "Show HTF Reference Lines")
show_regime_bg = input(true, "Regime Background Color")
show_info_panel = input(true, "Show Info Panel")

// ══════════════════════════════════════════════════════════════════════════════
// MULTI-TIMEFRAME DATA
// ══════════════════════════════════════════════════════════════════════════════

// HTF1 (Daily)
htf1_h = request.security(syminfo.tickerid, tf_htf1, high)
htf1_l = request.security(syminfo.tickerid, tf_htf1, low)
htf1_o = request.security(syminfo.tickerid, tf_htf1, open)
htf1_c = request.security(syminfo.tickerid, tf_htf1, close)

// HTF2 (4H)
htf2_h = request.security(syminfo.tickerid, tf_htf2, high)
htf2_l = request.security(syminfo.tickerid, tf_htf2, low)
htf2_o = request.security(syminfo.tickerid, tf_htf2, open)
htf2_c = request.security(syminfo.tickerid, tf_htf2, close)

// HTF3 (1H)
htf3_h = request.security(syminfo.tickerid, tf_htf3, high)
htf3_l = request.security(syminfo.tickerid, tf_htf3, low)
htf3_c = request.security(syminfo.tickerid, tf_htf3, close)

// Current TF
atr = ta.atr(14)
vwap_val = ta.vwap(close)

// ══════════════════════════════════════════════════════════════════════════════
// REGIME CLASSIFICATION
// ══════════════════════════════════════════════════════════════════════════════

// Higher Timeframe Structure
htf1_higher_high = htf1_h > htf1_h[1]
htf1_higher_low = htf1_l > htf1_l[1]
htf1_lower_high = htf1_h < htf1_h[1]
htf1_lower_low = htf1_l < htf1_l[1]

htf2_higher_high = htf2_h > htf2_h[1]
htf2_higher_low = htf2_l > htf2_l[1]
htf2_lower_high = htf2_h < htf2_h[1]
htf2_lower_low = htf2_l < htf2_l[1]

htf3_higher_high = htf3_h > htf3_h[1]
htf3_higher_low = htf3_l > htf3_l[1]
htf3_lower_high = htf3_h < htf3_h[1]
htf3_lower_low = htf3_l < htf3_l[1]

// Regime Scoring
is_bullish = (htf1_higher_high and htf1_higher_low) or (htf2_higher_high and htf2_higher_low)
is_bearish = (htf1_lower_high and htf1_lower_low) or (htf2_lower_high and htf2_lower_low)
is_range = not is_bullish and not is_bearish

// Confluence Check
bull_confluence = (htf1_higher_high + htf2_higher_high + htf3_higher_high) >= 2
bear_confluence = (htf1_lower_high + htf2_lower_high + htf3_lower_high) >= 2

regime_ok_bull = allow_bullish and is_bullish and (not use_confluence or bull_confluence)
regime_ok_bear = allow_bearish and is_bearish and (not use_confluence or bear_confluence)
regime_ok_range = allow_range and is_range

// HTF Midpoint as Support/Resistance
htf1_mid = (htf1_h + htf1_l) / 2.0
above_mid = close > htf1_mid
below_mid = close < htf1_mid

// ══════════════════════════════════════════════════════════════════════════════
// LIQUIDITY & SWEEPS
// ══════════════════════════════════════════════════════════════════════════════

var float session_high = na
var float session_low = na
var float asia_high = na
var float asia_low = na
var float prior_day_h = na
var float prior_day_l = na

// Track daily levels
if ta.change(dayofweek)
    prior_day_h := high[1]
    prior_day_l := low[1]

// Track Asia session (00:00-12:00 PKT)
if hour >= 0 and hour < 12
    asia_high := na(asia_high) ? high : math.max(asia_high, high)
    asia_low := na(asia_low) ? low : math.min(asia_low, low)

// Track session
if hour >= 0 and hour < 24
    session_high := na(session_high) ? high : math.max(session_high, high)
    session_low := na(session_low) ? low : math.min(session_low, low)

// Sweep Detection
sweep_threshold = atr * sweep_atr
bullish_sweep = false
bullish_sweep_level = na

bearish_sweep = false
bearish_sweep_level = na

if not na(asia_low) and low <= asia_low
    bullish_sweep := true
    bullish_sweep_level := asia_low
if not na(prior_day_l) and low <= prior_day_l
    bullish_sweep := true
    bullish_sweep_level := prior_day_l

if not na(asia_high) and high >= asia_high
    bearish_sweep := true
    bearish_sweep_level := asia_high
if not na(prior_day_h) and high >= prior_day_h
    bearish_sweep := true
    bearish_sweep_level := prior_day_h

// Reclaim After Sweep
bullish_reclaim = bullish_sweep and close > bullish_sweep_level + sweep_threshold
bearish_rejection = bearish_sweep and close < bearish_sweep_level - sweep_threshold

// Move After Sweep
move_after_bull_sweep = bullish_sweep_level > 0 ? (high - bullish_sweep_level) / close * 10000 : 0
move_after_bear_sweep = bearish_sweep_level > 0 ? (bearish_sweep_level - low) / close * 10000 : 0

// ══════════════════════════════════════════════════════════════════════════════
// FAIR VALUE GAPS (FVG)
// ══════════════════════════════════════════════════════════════════════════════

bullish_fvg = false
bullish_fvg_high = na
bullish_fvg_low = na

bearish_fvg = false
bearish_fvg_high = na
bearish_fvg_low = na

if use_fvg
    // Bullish FVG: C1 high < C3 low (3-candle imbalance)
    if low[2] < high and high[2] < low
        bullish_fvg := true
        bullish_fvg_high := high
        bullish_fvg_low := high[2]
    
    // Bearish FVG: C1 low > C3 high
    if high[2] > low and low[2] > high
        bearish_fvg := true
        bearish_fvg_high := low[2]
        bearish_fvg_low := low

// ══════════════════════════════════════════════════════════════════════════════
// ORDER BLOCKS
// ══════════════════════════════════════════════════════════════════════════════

bullish_ob = false
bullish_ob_high = na
bullish_ob_low = na

bearish_ob = false
bearish_ob_high = na
bearish_ob_low = na

if use_ob
    // Bullish OB: Last down candle before bullish break
    if close > open and close[1] < open[1] and close[1] < close
        bullish_ob := true
        bullish_ob_high := high[1]
        bullish_ob_low := low[1]
    
    // Bearish OB: Last up candle before bearish break
    if close < open and close[1] > open[1] and close[1] > close
        bearish_ob := true
        bearish_ob_high := high[1]
        bearish_ob_low := low[1]

// ══════════════════════════════════════════════════════════════════════════════
// MARKET STRUCTURE SHIFT (MSS)
// ══════════════════════════════════════════════════════════════════════════════

bullish_mss = close > high[2] and volume > ta.sma(volume, 20)
bearish_mss = close < low[2] and volume > ta.sma(volume, 20)

// ══════════════════════════════════════════════════════════════════════════════
// ENTRY LOGIC
// ══════════════════════════════════════════════════════════════════════════════

// Long Entry Conditions
long_entry = false
long_entry_price = na
long_stop = na
long_tp1 = na
long_tp2 = na
long_reason = ""

if regime_ok_bull
    // Check sweep & reclaim
    sweep_ok = bullish_sweep and bullish_reclaim and move_after_bull_sweep >= min_sweep_move
    
    // Check MSS
    mss_ok = bullish_mss
    
    // Check entry zone
    if sweep_ok and mss_ok and bullish_fvg
        long_entry := true
        long_entry_price := bullish_fvg_low + (bullish_fvg_high - bullish_fvg_low) * fvg_mitigate_pct
        long_stop := bullish_sweep_level - (sweep_threshold * 0.3)
        long_tp1 := not na(asia_high) ? asia_high : session_high
        long_tp2 := not na(prior_day_h) ? prior_day_h : session_high
        long_reason := "BUY-FVG"
    
    else if sweep_ok and mss_ok and bullish_ob
        ob_entry = bullish_ob_low
        if ob_bias == "Midpoint"
            ob_entry := (bullish_ob_high + bullish_ob_low) / 2.0
        else if ob_bias == "Close"
            ob_entry := bullish_ob_low + (bullish_ob_high - bullish_ob_low) * 0.5
        
        long_entry := true
        long_entry_price := ob_entry
        long_stop := bullish_sweep_level - (sweep_threshold * 0.3)
        long_tp1 := not na(asia_high) ? asia_high : session_high
        long_tp2 := not na(prior_day_h) ? prior_day_h : session_high
        long_reason := "BUY-OB"

// Short Entry Conditions
short_entry = false
short_entry_price = na
short_stop = na
short_tp1 = na
short_tp2 = na
short_reason = ""

if regime_ok_bear
    // Check sweep & rejection
    sweep_ok = bearish_sweep and bearish_rejection and move_after_bear_sweep >= min_sweep_move
    
    // Check MSS
    mss_ok = bearish_mss
    
    // Check entry zone
    if sweep_ok and mss_ok and bearish_fvg
        short_entry := true
        short_entry_price := bearish_fvg_high - (bearish_fvg_high - bearish_fvg_low) * fvg_mitigate_pct
        short_stop := bearish_sweep_level + (sweep_threshold * 0.3)
        short_tp1 := not na(asia_low) ? asia_low : session_low
        short_tp2 := not na(prior_day_l) ? prior_day_l : session_low
        short_reason := "SELL-FVG"
    
    else if sweep_ok and mss_ok and bearish_ob
        ob_entry = bearish_ob_high
        if ob_bias == "Midpoint"
            ob_entry := (bearish_ob_high + bearish_ob_low) / 2.0
        else if ob_bias == "Close"
            ob_entry := bearish_ob_high - (bearish_ob_high - bearish_ob_low) * 0.5
        
        short_entry := true
        short_entry_price := ob_entry
        short_stop := bearish_sweep_level + (sweep_threshold * 0.3)
        short_tp1 := not na(asia_low) ? asia_low : session_low
        short_tp2 := not na(prior_day_l) ? prior_day_l : session_low
        short_reason := "SELL-OB"

// ══════════════════════════════════════════════════════════════════════════════
// SESSION FILTERS
// ══════════════════════════════════════════════════════════════════════════════

is_london = hour == 12 and minute >= 0 and minute < 150 and dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday
is_overlap = hour == 18 and dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday
is_ny = (hour >= 18 or (hour >= 0 and hour < 3)) and dayofweek != dayofweek.sunday and dayofweek != dayofweek.saturday

is_lbma_window = (hour == 10 and minute >= 20 and minute <= 40) or (hour == 15 and minute >= 0 and minute <= 10)

session_ok = (sess_london and is_london) or (sess_overlap and is_overlap) or (sess_ny and is_ny)
lbma_ok = not sess_skip_lbma or not is_lbma_window

// ══════════════════════════════════════════════════════════════════════════════
// TRADE EXECUTION
// ══════════════════════════════════════════════════════════════════════════════

// Entry Execution
if long_entry and session_ok and lbma_ok and strategy.opentrades < max_open_trades
    stop_dist = long_entry_price - long_stop
    qty = (strategy.equity * (risk_per_trade / 100)) / stop_dist
    strategy.entry("LONG", strategy.long, qty=qty, limit=long_entry_price, comment=long_reason)

if short_entry and session_ok and lbma_ok and strategy.opentrades < max_open_trades
    stop_dist = short_stop - short_entry_price
    qty = (strategy.equity * (risk_per_trade / 100)) / stop_dist
    strategy.entry("SHORT", strategy.short, qty=qty, limit=short_entry_price, comment=short_reason)

// ══════════════════════════════════════════════════════════════════════════════
// EXIT LOGIC - PARTIALS & RUNNERS
// ══════════════════════════════════════════════════════════════════════════════

var float entry_price_long = na
var float entry_price_short = na
var int bars_in_trade = 0

if strategy.position_size > 0
    if na(entry_price_long)
        entry_price_long := strategy.opentrades.entry_price(0)
    bars_in_trade := bar_index - strategy.opentrades.entry_bar_index(0)
    
    // Calculate R amount
    r_long = entry_price_long - long_stop
    
    // Partial 1
    if use_partial_exit
        tp1_level = entry_price_long + (r_long * p1_rr)
        if close >= tp1_level
            strategy.exit("LONG_P1", "LONG", qty=strategy.position_size * p1_size, comment="P1")
    
    // Partial 2
    tp2_level = entry_price_long + (r_long * p2_rr)
    if close >= tp2_level
        strategy.exit("LONG_P2", "LONG", qty=strategy.position_size * p2_size, comment="P2")
    
    // Time Stop
    if bars_in_trade >= time_stop
        strategy.close("LONG", comment="Time Stop")
    
    // Stop Loss
    strategy.exit("LONG_SL", "LONG", stop=long_stop)

if strategy.position_size < 0
    if na(entry_price_short)
        entry_price_short := strategy.opentrades.entry_price(0)
    bars_in_trade := bar_index - strategy.opentrades.entry_bar_index(0)
    
    r_short = short_stop - entry_price_short
    
    if use_partial_exit
        tp1_level = entry_price_short - (r_short * p1_rr)
        if close <= tp1_level
            strategy.exit("SHORT_P1", "SHORT", qty=strategy.position_size * p1_size, comment="P1")
    
    tp2_level = entry_price_short - (r_short * p2_rr)
    if close <= tp2_level
        strategy.exit("SHORT_P2", "SHORT", qty=strategy.position_size * p2_size, comment="P2")
    
    if bars_in_trade >= time_stop
        strategy.close("SHORT", comment="Time Stop")
    
    strategy.exit("SHORT_SL", "SHORT", stop=short_stop)

// Reset on trade close
if strategy.position_size == 0
    entry_price_long := na
    entry_price_short := na
    bars_in_trade := 0

// ══════════════════════════════════════════════════════════════════════════════
// VISUAL DISPLAYS
// ══════════════════════════════════════════════════════════════════════════════

// FVG Boxes
if show_fvg_boxes
    if bullish_fvg
        box.new(bar_index - 3, bullish_fvg_low, bar_index, bullish_fvg_high,
                border_color=color.new(color.green, 50), bgcolor=color.new(color.green, 80),
                text="BULL FVG", text_size=size.tiny, xloc=xloc.bar_index)
    
    if bearish_fvg
        box.new(bar_index - 3, bearish_fvg_low, bar_index, bearish_fvg_high,
                border_color=color.new(color.red, 50), bgcolor=color.new(color.red, 80),
                text="BEAR FVG", text_size=size.tiny, xloc=xloc.bar_index)

// OB Boxes
if show_ob_boxes
    if bullish_ob
        box.new(bar_index - 2, bullish_ob_low, bar_index, bullish_ob_high,
                border_color=color.new(color.blue, 50), bgcolor=color.new(color.blue, 85),
                text="BULL OB", text_size=size.tiny, xloc=xloc.bar_index)
    
    if bearish_ob
        box.new(bar_index - 2, bearish_ob_low, bar_index, bearish_ob_high,
                border_color=color.new(color.orange, 50), bgcolor=color.new(color.orange, 85),
                text="BEAR OB", text_size=size.tiny, xloc=xloc.bar_index)

// HTF Reference Lines
if show_htf_lines
    plot(htf1_mid, title="Daily Midpoint", color=color.new(color.purple, 70), linewidth=1, style=plot.style_dashed)
    plot(asia_high, title="Asia High", color=color.new(color.teal, 70), linewidth=1)
    plot(asia_low, title="Asia Low", color=color.new(color.teal, 70), linewidth=1)

// Regime Background
if show_regime_bg
    bg_color = is_bullish ? color.new(color.green, 92) : is_bearish ? color.new(color.red, 92) : color.new(color.blue, 92)
    bgcolor(bg_color)

// Info Panel
if show_info_panel and barstate.islast
    var table info = na
    if na(info)
        info := table.new(position.top_right, 2, 10, border_width=1, bgcolor=color.new(color.black, 50))
        table.cell(info, 0, 0, "REGIME", bgcolor=color.new(color.gray, 60), text_size=size.small)
        table.cell(info, 0, 1, is_bullish ? "🟢 BULL" : is_bearish ? "🔴 BEAR" : "🔵 RANGE", text_size=size.small, text_color=is_bullish ? color.green : is_bearish ? color.red : color.blue)
        
        table.cell(info, 0, 2, "CONFLUENCE", bgcolor=color.new(color.gray, 60), text_size=size.small)
        table.cell(info, 0, 3, str.format("{0}", (int)(htf1_higher_high + htf2_higher_high + htf3_higher_high)), text_size=size.small)
        
        table.cell(info, 0, 4, "SWEEP", bgcolor=color.new(color.gray, 60), text_size=size.small)
        table.cell(info, 0, 5, bullish_sweep ? "UP" : bearish_sweep ? "DN" : "NONE", text_size=size.small)
        
        table.cell(info, 0, 6, "FVG", bgcolor=color.new(color.gray, 60), text_size=size.small)
        table.cell(info, 0, 7, bullish_fvg ? "BULL" : bearish_fvg ? "BEAR" : "NONE", text_size=size.small)
        
        table.cell(info, 0, 8, "SESSION", bgcolor=color.new(color.gray, 60), text_size=size.small)
        table.cell(info, 0, 9, is_london ? "LON" : is_overlap ? "OVL" : is_ny ? "NY" : "SKIP", text_size=size.small)

// ══════════════════════════════════════════════════════════════════════════════
// ALERTS
// ══════════════════════════════════════════════════════════════════════════════

if long_entry and session_ok and lbma_ok
    alert("🟢 XAUUSD LONG: " + long_reason + " @ " + str.format("{0:.2f}", long_entry_price), alert.freq_once_per_bar_close)

if short_entry and session_ok and lbma_ok
    alert("🔴 XAUUSD SHORT: " + short_reason + " @ " + str.format("{0:.2f}", short_entry_price), alert.freq_once_per_bar_close)
