from typing import Dict, Optional, List, Any
import numpy as np
from datetime import datetime
from src.core.types.strategy import TradeIdea, StrategyPhase
from src.core.types.trading import Candle, RegimeState

class TradeLifecycleManager:
    """
    Generalized State-Machine Trade Lifecycle Manager.
    Implements R-multiple based exits, breakeven migrations, 
    probation time stops, and partial close logic.
    Suitable for all strategies in the portfolio.
    """
    
    def __init__(self, stale_candles_limit: int = 4, max_candles_limit: int = 16):
        self.stale_candles_limit = stale_candles_limit
        self.max_candles_limit = max_candles_limit
        
        # Track partial exits in-memory for each active trade (by idea ID)
        self.partial_exits_triggered: Dict[str, bool] = {}

    def _calculate_atr(self, candles: List[Candle], period: int = 14) -> float:
        if len(candles) < period + 1:
            return 1.0 # fallback default
        highs = np.array([c.high for c in candles[-period:]])
        lows = np.array([c.low for c in candles[-period:]])
        closes = np.array([c.close for c in candles[-period-1:-1]])
        
        tr = np.maximum(highs - lows, np.maximum(abs(highs - closes), abs(lows - closes)))
        return float(np.mean(tr))

    def on_trade_update(self, 
                        candles: List[Candle], 
                        idea: TradeIdea, 
                        regime_state: RegimeState) -> Optional[Dict[str, Any]]:
        """
        Manages trade exits, stop updates, and partial closes.
        Returns a dictionary of requested updates or None.
        """
        if len(candles) < 2:
            return None
            
        last = candles[-1]
        updates = {}
        trade_id = getattr(idea, "id", f"{idea.symbol}_{idea.timestamp.isoformat()}")
        
        # 1. Parse candle counts since trade entry
        candles_since_entry = 0
        for c in reversed(candles):
            if c.ts == idea.timestamp:
                break
            candles_since_entry += 1
            
        atr = self._calculate_atr(candles)
        
        # 2. Risk Metrics (R-multiple calculation)
        is_long = idea.direction == "long"
        entry = idea.entry_price
        stop = idea.stop_loss
        target = idea.take_profit
        
        sl_dist = abs(entry - stop) + 1e-9
        tp_dist = abs(target - entry) + 1e-9
        
        # Unrealized PnL in dollars/points
        unrealized_points = (last.close - entry) if is_long else (entry - last.close)
        unrealized_r = unrealized_points / sl_dist
        
        # High reached during trade lifecycle for trailing stop adjustments
        high_points = (max(c.high for c in candles[-candles_since_entry-1:]) - entry) if is_long else (entry - min(c.low for c in candles[-candles_since_entry-1:])) if candles_since_entry > 0 else unrealized_points
        high_r = high_points / sl_dist

        # 3. State Machine & Exit Decision Logic
        
        # A. Probation Period (Fast cut on stagnant/losing trades)
        if candles_since_entry >= self.stale_candles_limit:
            # If the trade is flat or losing (<= 0R), cut immediately
            if unrealized_r <= 0.0:
                updates['exit'] = True
                updates['exit_reason'] = "stale_probation_exit"
                updates['lifecycle_phase'] = StrategyPhase.EXIT
                return updates
                
            # If in moderate profit (> 0.75R) at candle 4, allow time extension up to self.max_candles_limit
            # If not in profit enough (e.g. between 0R and 0.75R), exit to preserve capital
            elif unrealized_r < 0.75:
                updates['exit'] = True
                updates['exit_reason'] = "underperforming_chop_exit"
                updates['lifecycle_phase'] = StrategyPhase.EXIT
                return updates

        # B. Maximum Hold Invalidation
        if candles_since_entry >= self.max_candles_limit:
            updates['exit'] = True
            updates['exit_reason'] = "max_time_exhaustion"
            updates['lifecycle_phase'] = StrategyPhase.EXIT
            return updates

        # C. Breakeven Stop Migration (Rule 2 / 17: Move to BE after confirmed 1.0R progress)
        is_be_locked = idea.metadata.get("breakeven_locked", False) if idea.metadata else False
        if high_r >= 1.0 and not is_be_locked:
            # Lock entry price + dynamic commission/fee buffer
            fee_buffer = 0.15 # spread + commission offset
            new_stop = entry + fee_buffer if is_long else entry - fee_buffer
            updates['stop_loss'] = new_stop
            updates['metadata'] = {**(idea.metadata or {}), "breakeven_locked": True}
            updates['lifecycle_phase'] = StrategyPhase.TRAILING
            
        # D. TP1 Partial Close (Rule 1 / 18: Close 50% at TP1/2.0R, trail runner)
        tp1_hit = high_r >= 2.0
        already_scaled = self.partial_exits_triggered.get(trade_id, False)
        
        if tp1_hit and not already_scaled:
            self.partial_exits_triggered[trade_id] = True
            updates['partial_close'] = True
            updates['partial_ratio'] = 0.5
            # Shift take profit to TP2 (stretch target)
            tp2_target = entry + 4.0 * sl_dist if is_long else entry - 4.0 * sl_dist
            updates['take_profit'] = tp2_target
            # Force breakeven lock if not already done
            fee_buffer = 0.15
            updates['stop_loss'] = entry + fee_buffer if is_long else entry - fee_buffer
            updates['metadata'] = {**(idea.metadata or {}), "breakeven_locked": True, "partial_scaled": True}
            updates['lifecycle_phase'] = StrategyPhase.TRAILING
            return updates

        # E. Trail remaining runner via ATR Trail
        if high_r >= 1.5:
            # Active trailing ATR stop
            current_sl = updates.get('stop_loss', stop)
            new_sl = last.close - 1.5 * atr if is_long else last.close + 1.5 * atr
            
            if is_long:
                if new_sl > current_sl:
                    updates['stop_loss'] = new_sl
                    updates['lifecycle_phase'] = StrategyPhase.TRAILING
            else:
                if new_sl < current_sl:
                    updates['stop_loss'] = new_sl
                    updates['lifecycle_phase'] = StrategyPhase.TRAILING

        return updates if updates else None
