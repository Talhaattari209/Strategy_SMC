import uuid
from datetime import datetime
from typing import List, Optional, Dict
from src.data.contracts import Zone, ZoneType, ZoneState, ZoneStateTransition, Candle, Timeframe

class ZoneEngine:
    def __init__(self, htf_priority: List[Timeframe] = None):
        self.active_zones: Dict[str, Zone] = {}
        self.archived_zones: Dict[str, Zone] = {}
        self.candles: List[Candle] = []
        self.htf_priority = htf_priority or [Timeframe.D1, Timeframe.H4, Timeframe.H1]

    def process_candle(self, candle: Candle):
        """Update zone states based on new price action and detect new zones."""
        self.candles.append(candle)
        self._update_zones(candle)
        self._detect_new_zones(self.candles)

    def get_best_zones(self, price: float, side: int) -> List[Zone]:
        """Get the highest priority zones near the current price."""
        relevant = [z for z in self.active_zones.values() if z.direction == side]
        # Sort by timeframe priority (HTF first)
        relevant.sort(key=lambda z: self.htf_priority.index(z.timeframe) if z.timeframe in self.htf_priority else 99)
        return relevant

    def _update_zones(self, candle: Candle):
        """Update the state of existing zones with invalidation and mitigation logic."""
        current_index = len(self.candles)
        
        for zone_id, zone in list(self.active_zones.items()):
            # 1. Time Decay Invalidation
            if current_index - zone.created_index > 500: # Configurable threshold
                self._transition_zone(zone, ZoneState.INVALID, f"Zone expired after 500 bars")
                continue

            # 2. Touch and Mitigation Detection
            if candle.low <= zone.upper_bound and candle.high >= zone.lower_bound:
                if zone.state == ZoneState.FRESH:
                    self._transition_zone(zone, ZoneState.TAPPED, f"Price touched zone at {candle.timestamp}")
                
                zone.touch_count += 1
                zone.last_touch_at = candle.timestamp
                zone.last_touch_index = current_index
                
                # Phase 2: Freshness Decay
                zone.freshness = max(0.0, zone.freshness - 0.15)
                # Phase 2: Quality Score Update
                zone.quality_score = zone.strength * zone.freshness * (1.0 if zone.zone_type == ZoneType.ORDER_BLOCK else 0.85)

                # Mitigation: Price reacted and moved away (simplified check)
                # If price penetrates more than 50% of the zone, mark as mitigated
                penetration = (zone.upper_bound - candle.low) / (zone.upper_bound - zone.lower_bound) if zone.direction == 1 else (candle.high - zone.lower_bound) / (zone.upper_bound - zone.lower_bound)
                if penetration > 0.5:
                    self._transition_zone(zone, ZoneState.MITIGATED, f"Zone mitigated by >50% penetration")

            # 3. Break detection (Price close beyond zone)
            if zone.direction == 1: # Demand
                if candle.close < zone.lower_bound:
                    self._transition_zone(zone, ZoneState.BROKEN, f"Demand zone broken by close at {candle.close}")
            else: # Supply
                if candle.close > zone.upper_bound:
                    self._transition_zone(zone, ZoneState.BROKEN, f"Supply zone broken by close at {candle.close}")

    def _detect_new_zones(self, candles: List[Candle]):
        """Detect new Order Blocks or FVGs."""
        if len(candles) < 15:
            return
        
        c1, c2, c3 = candles[-3], candles[-2], candles[-1]
        
        # Calculate approximate ATR(14) for FVG scoring
        tr_list = []
        for i in range(1, 15):
            h, l, pc = candles[-i].high, candles[-i].low, candles[-i-1].close
            tr_list.append(max(h - l, abs(h - pc), abs(l - pc)))
        atr_14 = sum(tr_list) / 14.0 if tr_list else 0.0001
        
        # --- FVG Detection ---
        # Bullish FVG (Gap between C1 high and C3 low)
        if c1.high < c3.low:
            gap_size = c3.low - c1.high
            strength = gap_size / atr_14 if atr_14 > 0 else 1.0
            self.create_zone(
                symbol=c2.symbol,
                timeframe=c2.timeframe,
                zone_type=ZoneType.FVG,
                origin_type="imbalance",
                direction=1,
                upper_bound=c3.low,
                lower_bound=c1.high,
                midpoint=(c3.low + c1.high) / 2,
                created_at=c2.timestamp,
                created_index=len(candles) - 2,
                strength=strength,
                quality_score=strength * 1.0 * 0.85
            )

        # Bearish FVG (Gap between C1 low and C3 high)
        if c1.low > c3.high:
            gap_size = c1.low - c3.high
            strength = gap_size / atr_14 if atr_14 > 0 else 1.0
            self.create_zone(
                symbol=c2.symbol,
                timeframe=c2.timeframe,
                zone_type=ZoneType.FVG,
                origin_type="imbalance",
                direction=-1,
                upper_bound=c1.low,
                lower_bound=c3.high,
                midpoint=(c1.low + c3.high) / 2,
                created_at=c2.timestamp,
                created_index=len(candles) - 2,
                strength=strength,
                quality_score=strength * 1.0 * 0.85
            )
            
        # --- Order Block Detection ---
        # Look back for a local BOS over the last 5-10 candles
        # Bullish OB = last bearish candle before a bullish impulsive BOS
        # We approximate BOS as c3 closing above the highest high of c5 to c10
        if len(candles) >= 10:
            local_high = max(c.high for c in candles[-10:-3])
            local_low = min(c.low for c in candles[-10:-3])
            
            # Bullish OB Check
            if c3.close > local_high:
                # Find last bearish candle before c3
                for i in range(2, 6):
                    c_ob = candles[-i]
                    if c_ob.close < c_ob.open: # Bearish
                        ob_range = c_ob.high - c_ob.low
                        body = c_ob.open - c_ob.close
                        # Validate OB body > 60% of range (strong rejection)
                        if ob_range > 0 and (body / ob_range) > 0.6:
                            self.create_zone(
                                symbol=c_ob.symbol,
                                timeframe=c_ob.timeframe,
                                zone_type=ZoneType.ORDER_BLOCK,
                                origin_type="order_block",
                                direction=1,
                                upper_bound=c_ob.high,
                                lower_bound=c_ob.low,
                                midpoint=(c_ob.high + c_ob.low) / 2,
                                created_at=c_ob.timestamp,
                                created_index=len(candles) - i,
                                strength=1.5,
                                quality_score=1.5 * 1.0 * 1.0
                            )
                            break
                            
            # Bearish OB Check
            if c3.close < local_low:
                # Find last bullish candle before c3
                for i in range(2, 6):
                    c_ob = candles[-i]
                    if c_ob.close > c_ob.open: # Bullish
                        ob_range = c_ob.high - c_ob.low
                        body = c_ob.close - c_ob.open
                        # Validate OB body > 60% of range
                        if ob_range > 0 and (body / ob_range) > 0.6:
                            self.create_zone(
                                symbol=c_ob.symbol,
                                timeframe=c_ob.timeframe,
                                zone_type=ZoneType.ORDER_BLOCK,
                                origin_type="order_block",
                                direction=-1,
                                upper_bound=c_ob.high,
                                lower_bound=c_ob.low,
                                midpoint=(c_ob.high + c_ob.low) / 2,
                                created_at=c_ob.timestamp,
                                created_index=len(candles) - i,
                                strength=1.5,
                                quality_score=1.5 * 1.0 * 1.0
                            )
                            break


    def _transition_zone(self, zone: Zone, new_state: ZoneState, reason: str):
        transition = ZoneStateTransition(
            timestamp=datetime.now(),
            from_state=zone.state,
            to_state=new_state,
            reason=reason
        )
        zone.history.append(transition)
        zone.state = new_state
        
        if new_state in [ZoneState.BROKEN, ZoneState.INVALID]:
            self.active_zones.pop(zone.id)
            self.archived_zones[zone.id] = zone

    def create_zone(self, **kwargs) -> Zone:
        zone_id = str(uuid.uuid4())
        zone = Zone(id=zone_id, **kwargs)
        self.active_zones[zone_id] = zone
        return zone
