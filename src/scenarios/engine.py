from typing import List, Optional, Dict
from src.data.contracts import Scenario, Zone, MarketRegime, Candle, TradeCandidate, StructurePoint, RegimeType
from datetime import datetime
import uuid

class ScenarioEngine:
    def __init__(self):
        pass

    def evaluate(self, 
                 candles: List[Candle], 
                 zones: List[Zone], 
                 regime: MarketRegime,
                 regime_type: RegimeType,
                 structure: List[StructurePoint]) -> List[TradeCandidate]:
        """Evaluate the current market state and active zones for potential trade setups."""
        candidates = []
        current_candle = candles[-1]
        
        # 1. Liquidity Sweep Reversal detection
        # Check if current candle swept a recent swing point and is now rejecting
        last_sh = next((p for p in reversed(structure) if p.type == "SH"), None)
        last_sl = next((p for p in reversed(structure) if p.type == "SL"), None)

        if regime_type in [RegimeType.TRENDING_BULL, RegimeType.TRENDING_BEAR]:
            if last_sh and current_candle.high > last_sh.price and current_candle.close < last_sh.price:
                # Possible Bearish Sweep Reversal
                if self._confirm_displacement(candles, -1):
                    matching_zones = [z for z in zones if z.direction == -1 and z.state == "fresh"]
                    if matching_zones:
                        candidates.append(self._create_candidate(current_candle, matching_zones[0], regime, "liquidity_sweep_reversal"))
            
            if last_sl and current_candle.low < last_sl.price and current_candle.close > last_sl.price:
                # Possible Bullish Sweep Reversal
                if self._confirm_displacement(candles, 1):
                    matching_zones = [z for z in zones if z.direction == 1 and z.state == "fresh"]
                    if matching_zones:
                        candidates.append(self._create_candidate(current_candle, matching_zones[0], regime, "liquidity_sweep_reversal"))

        # 2. Level Respect Continuation
        # Check if price tapped a zone and is moving in the trend direction
        if regime_type in [RegimeType.PULLBACK, RegimeType.TRENDING_BULL, RegimeType.TRENDING_BEAR]:
            for zone in zones:
                if zone.state == "mitigated" and zone.direction == self._get_bias(structure):
                    if self._is_rejecting(current_candle, zone):
                        candidates.append(self._create_candidate(current_candle, zone, regime, "level_respect_continuation"))

        # 3. Break and Retest
        # Check for a recently broken zone that is now being retested
        if regime_type == RegimeType.BREAKOUT:
            last_bos = next((p for p in reversed(structure) if p.type == "BOS"), None)
            if last_bos:
                for zone in zones:
                    if zone.state in ["fresh", "tapped"] and abs(zone.midpoint - last_bos.price) < (zone.upper_bound - zone.lower_bound):
                        if self._is_rejecting(current_candle, zone):
                            # Retest quality check
                            if zone.direction == 1 and current_candle.close > last_bos.price:
                                candidates.append(self._create_candidate(current_candle, zone, regime, "break_and_retest"))
                            elif zone.direction == -1 and current_candle.close < last_bos.price:
                                candidates.append(self._create_candidate(current_candle, zone, regime, "break_and_retest"))

        # 4. Range Mean Reversion
        # Check if price is at a range boundary (EQH/EQL) and rejecting
        if regime_type in [RegimeType.RANGING, RegimeType.MEAN_REVERSION]:
            if last_sh and abs(current_candle.high - last_sh.price) < (last_sh.price * 0.001):
                 for zone in zones:
                     if zone.direction == -1 and self._is_rejecting(current_candle, zone):
                         candidates.append(self._create_candidate(current_candle, zone, regime, "range_mean_reversion"))
            elif last_sl and abs(current_candle.low - last_sl.price) < (last_sl.price * 0.001):
                 for zone in zones:
                     if zone.direction == 1 and self._is_rejecting(current_candle, zone):
                         candidates.append(self._create_candidate(current_candle, zone, regime, "range_mean_reversion"))
                         
        # 5. HTF Confluence
        # Any regime: if LTF zone overlaps with HTF zone
        for zone in zones:
            if getattr(zone.timeframe, "value", zone.timeframe) in ["M1", "M5", "M15"]:
                htf_zones = [z for z in zones if getattr(z.timeframe, "value", z.timeframe) in ["H1", "H4", "D1"] and z.direction == zone.direction]
                for htf in htf_zones:
                    overlap_dist = abs(zone.midpoint - htf.midpoint) / zone.midpoint
                    if overlap_dist < 0.001 and self._is_rejecting(current_candle, zone):
                        c = self._create_candidate(current_candle, zone, regime, "htf_confluence")
                        c.score_breakdown["base"] += 0.2
                        candidates.append(c)
                        break

                
        return candidates

    def _get_bias(self, structure: List[StructurePoint]) -> int:
        """Helper to get current bias from structure."""
        for pt in reversed(structure):
            if pt.type in ["BOS", "CHoCH"]:
                return 1 if pt.price > structure[-2].price else -1 # Simplified
        return 0

    def _is_rejecting(self, candle: Candle, zone: Zone) -> bool:
        """Check for rejection candle (pin bar, engulfing, etc.) in a zone."""
        # Bullish rejection in demand zone
        if zone.direction == 1:
            if candle.close > zone.lower_bound and candle.low < zone.lower_bound:
                # Long lower wick
                wick_size = candle.open - candle.low if candle.close > candle.open else candle.close - candle.low
                body_size = abs(candle.close - candle.open)
                return wick_size > body_size
        # Bearish rejection in supply zone
        else:
            if candle.close < zone.upper_bound and candle.high > zone.upper_bound:
                # Long upper wick
                wick_size = candle.high - candle.open if candle.close > candle.open else candle.high - candle.close
                body_size = abs(candle.close - candle.open)
                return wick_size > body_size
        return False

    def _confirm_displacement(self, candles: List[Candle], side: int) -> bool:
        """The candle immediately after the sweep must have body > 55% of its total range."""
        if len(candles) < 2:
            return False
        c = candles[-1]
        c_range = c.high - c.low
        if c_range == 0:
            return False
            
        body = abs(c.close - c.open)
        if body / c_range > 0.55:
            # Also check if it closed in the correct direction
            if side == 1 and c.close > c.open: return True
            if side == -1 and c.close < c.open: return True
            
        return False

    def _create_candidate(self, candle: Candle, zone: Zone, regime: MarketRegime, scenario_type: str) -> TradeCandidate:
        entry_price = candle.close
        side = zone.direction
        
        # Simple SL/TP logic for now
        if side == 1:
            stop_loss = zone.lower_bound - (zone.upper_bound - zone.lower_bound) * 0.2
            take_profit = entry_price + (entry_price - stop_loss) * 3.0
        else:
            stop_loss = zone.upper_bound + (zone.upper_bound - zone.lower_bound) * 0.2
            take_profit = entry_price - (stop_loss - entry_price) * 3.0
            
        return TradeCandidate(
            candidate_id=str(uuid.uuid4()),
            symbol=candle.symbol,
            side=side,
            scenario_type=scenario_type,
            entry_time=candle.timestamp,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            rr_target=3.0,
            zone_id=zone.id,
            structure_context={},
            session_context={},
            volatility_context={"volatility": regime.volatility},
            score_breakdown={"base": 1.0},
            reasoning_chain=[
                f"Scenario matched: {scenario_type}",
                f"Price rejection in {zone.timeframe} {zone.zone_type}",
                f"Regime volatility: {regime.volatility:.2f}"
            ],
            rejected_alternatives=["continuation_failed" if scenario_type == "liquidity_sweep_reversal" else "sweep_not_found"],
            decision_reason=f"Rejection detected in {zone.zone_type} zone."
        )
