import pandas as pd
from typing import List, Optional
from src.data.contracts import Candle, StructurePoint, LiquidityPool, MarketRegime, Timeframe

class MarketModel:
    def __init__(self, symbol: str, timeframe: Timeframe):
        self.symbol = symbol
        self.timeframe = timeframe
        self.candles: List[Candle] = []
        self.structure_points: List[StructurePoint] = []
        self.liquidity_pools: List[LiquidityPool] = []
        self.current_regime: Optional[MarketRegime] = None
        self.session_stats: Dict[str, Dict[str, float]] = {
            "Asia": {"high": -float('inf'), "low": float('inf')},
            "London": {"high": -float('inf'), "low": float('inf')},
            "NewYork": {"high": -float('inf'), "low": float('inf')}
        }
        self.equilibrium: float = 0.0
        self.premium_zone: float = 0.0
        self.discount_zone: float = 0.0
        self.bos_strength: float = 0.0

    def update(self, candle: Candle):
        """Update the market model with a new candle."""
        self.candles.append(candle)
        self._detect_structure()
        self._detect_liquidity()
        self._update_regime()

    def _detect_structure(self):
        """Detect BOS, CHoCH, HH, HL, LH, LL and Displacement."""
        if len(self.candles) < 5:
            return
        
        # 1. Displacement detection & Move Classification
        curr = self.candles[-1]
        body_size = abs(curr.close - curr.open)
        avg_body = sum(abs(c.close - c.open) for c in self.candles[-10:-1]) / 9 if len(self.candles) > 10 else body_size
        
        is_impulse = body_size > avg_body * 1.5
        move_type = "impulse" if is_impulse else "corrective"
        self.bos_strength = min(1.0, body_size / (avg_body * 2.0 + 1e-9))
        pass

        # 2. Fractal detection (3-bar) for Swing Points
        i = len(self.candles) - 3
        p1, p2, p3 = self.candles[i-1], self.candles[i], self.candles[i+1]

        # Swing High
        if p2.high > p1.high and p2.high > p3.high:
            self._add_structure_point(p2.timestamp, p2.high, "SH")

        # Swing Low
        if p2.low < p1.low and p2.low < p3.low:
            self._add_structure_point(p2.timestamp, p2.low, "SL")

        # 3. BOS / CHoCH detection
        self._check_breaks(curr)

    def _add_structure_point(self, ts, price, type_str):
        pt = StructurePoint(timestamp=ts, price=price, type=type_str, timeframe=self.timeframe)
        self.structure_points.append(pt)

    def _check_breaks(self, candle: Candle):
        """Check if current candle breaks previous structural highs or lows."""
        # Find last swing high/low
        last_sh = next((p for p in reversed(self.structure_points) if p.type == "SH"), None)
        last_sl = next((p for p in reversed(self.structure_points) if p.type == "SL"), None)

        if last_sh and candle.close > last_sh.price:
            # Bullish Break
            pt_type = "BOS" if self._current_bias() == 1 else "CHoCH"
            self._add_structure_point(candle.timestamp, candle.close, pt_type)
            
        if last_sl and candle.close < last_sl.price:
            # Bearish Break
            pt_type = "BOS" if self._current_bias() == -1 else "CHoCH"
            self._add_structure_point(candle.timestamp, candle.close, pt_type)

    def _current_bias(self) -> int:
        """Determine current structural bias (1 for bullish, -1 for bearish)."""
        if not self.structure_points:
            return 0
            
        # Look for the last BOS or CHoCH
        for pt in reversed(self.structure_points):
            if pt.type == "BOS":
                # BOS follows the trend
                prev_pts = [p for p in self.structure_points if p.timestamp < pt.timestamp]
                if prev_pts:
                    return 1 if pt.price > prev_pts[-1].price else -1
            elif pt.type == "CHoCH":
                # CHoCH reverses the trend
                prev_pts = [p for p in self.structure_points if p.timestamp < pt.timestamp]
                if prev_pts:
                    return 1 if pt.price > prev_pts[-1].price else -1
                    
        # Fallback to last swing point relation if no BOS yet
        sh = [p for p in self.structure_points if p.type == "SH"]
        sl = [p for p in self.structure_points if p.type == "SL"]
        if sh and sl:
            return 1 if sh[-1].timestamp > sl[-1].timestamp else -1
            
        return 0

    def _detect_liquidity(self):
        """Detect equal highs/lows and session liquidity."""
        if len(self.candles) < 20:
            return

        curr = self.candles[-1]
        
        # 1. Equal Highs / Lows (EQH/EQL)
        # Look for multiple peaks/troughs at roughly the same level
        peaks = [p for p in self.structure_points[-10:] if p.type == "SH"]
        for p in peaks:
            if abs(curr.high - p.price) < (curr.high * 0.0001): # 0.01% tolerance
                self.liquidity_pools.append(LiquidityPool(
                    id=f"EQH_{curr.timestamp}",
                    type="EQH",
                    upper_bound=max(curr.high, p.price),
                    lower_bound=min(curr.high, p.price)
                ))

        # 2. Check for Sweeps
        for lp in self.liquidity_pools:
            if not lp.is_swept:
                if lp.type in ["EQH", "PDH", "SESSION_HIGH", "INDUCEMENT"]:
                    if curr.high > lp.upper_bound:
                        lp.is_swept = True
                        lp.swept_at = curr.timestamp
                elif lp.type in ["EQL", "PDL", "SESSION_LOW"]:
                    if curr.low < lp.lower_bound:
                        lp.is_swept = True
                        lp.swept_at = curr.timestamp

        # 2. Session Highs / Lows
        self._update_session_liquidity(curr)

        # 3. Fibonacci Zones (Premium/Discount)
        self._update_fib_zones()

        # 4. Inducement (Internal Liquidity)
        self._detect_inducement()

    def _update_fib_zones(self):
        """Calculate Premium, Equilibrium, and Discount zones for the current range."""
        last_sh = next((p for p in reversed(self.structure_points) if p.type == "SH"), None)
        last_sl = next((p for p in reversed(self.structure_points) if p.type == "SL"), None)
        
        if last_sh and last_sl:
            high, low = last_sh.price, last_sl.price
            # If current structure is bullish, range is from SL up to SH
            if high > low:
                self.equilibrium = (high + low) / 2
                # Premium: > 50%, Discount: < 50%
                self.premium_zone = self.equilibrium + (high - self.equilibrium) / 2
                self.discount_zone = self.equilibrium - (self.equilibrium - low) / 2

    def _detect_inducement(self):
        """Detect internal liquidity points that act as inducement for HTF zones."""
        # Inducement is often the first swing point after a BOS
        last_bos_idx = -1
        for i, pt in enumerate(reversed(self.structure_points)):
            if pt.type in ["BOS", "CHoCH"]:
                last_bos_idx = len(self.structure_points) - 1 - i
                break
                
        if last_bos_idx != -1 and last_bos_idx < len(self.structure_points) - 1:
            # Look for the first SH or SL after the BOS
            for pt in self.structure_points[last_bos_idx+1:]:
                if pt.type in ["SH", "SL"]:
                    # Create a liquidity pool for this inducement
                    pool_id = f"INDUCEMENT_{pt.timestamp}"
                    if not any(lp.id == pool_id for lp in self.liquidity_pools):
                        self.liquidity_pools.append(LiquidityPool(
                            id=pool_id,
                            type="INDUCEMENT",
                            upper_bound=pt.price,
                            lower_bound=pt.price
                        ))
                    break


    def _update_session_liquidity(self, candle: Candle):
        """Update highs and lows for the current session and track session transitions."""
        hour = candle.timestamp.hour
        session_name = None
        if 0 <= hour < 8: session_name = "Asia"
        elif 8 <= hour < 16: session_name = "London"
        elif 16 <= hour < 24: session_name = "NewYork"

        if session_name:
            stats = self.session_stats[session_name]
            if candle.high > stats["high"]:
                stats["high"] = candle.high
            if candle.low < stats["low"]:
                stats["low"] = candle.low
            
            # Create/Update liquidity pool for session high/low
            self._sync_session_liquidity_pools(session_name, stats)

    def _sync_session_liquidity_pools(self, session: str, stats: dict):
        """Maintain liquidity pools for session boundaries."""
        # Update existing or create new pools for session H/L
        pass

    def _update_regime(self):
        """Determine trend and volatility."""
        # Will be fully wired in Phase 3. Setting placeholder for now.
        from src.data.contracts import RegimeType
        
        # Simple heuristic fallback if RegimeEngine is not yet wired
        bias = self._current_bias()
        if bias == 1:
            self.current_regime = RegimeType.TRENDING_BULL
        elif bias == -1:
            self.current_regime = RegimeType.TRENDING_BEAR
        else:
            self.current_regime = RegimeType.RANGING

    def get_context(self):
        return {
            "regime": self.current_regime,
            "last_structure": self.structure_points[-1] if self.structure_points else None,
            "active_liquidity": [lp for lp in self.liquidity_pools if not lp.is_swept]
        }
