import uuid
import numpy as np
from datetime import datetime
from typing import Dict, Literal
from src.data.contracts import TradeCandidate, ExecutionOrder, FillResult
from src.core.math_engine.stochastic_calculus import MicrostructureSDE
from src.core.contracts.spec import InstrumentSpec, SessionType

class ExecutionEngine:
    """
    Simulates realistic fills for CFD and Stock instruments (Phase 8).
    Includes session-aware spreads, SDE-based slippage, and SMC order logic.
    """
    def __init__(self, specs: Dict[str, InstrumentSpec], commission_per_lot: float = 5.0):
        self.specs = specs
        self.commission_per_lot = commission_per_lot
        # theta=0.5 (reversion speed), mu=base_spread, sigma=vol
        self.sde_model = MicrostructureSDE(theta=0.5, mu=0.0001, sigma=0.0001)

    def get_realtime_spread(self, symbol: str, session: SessionType) -> float:
        spec = self.specs.get(symbol)
        if not spec:
            return 0.0001
        
        base = spec.spread_base
        # Session Multipliers (Phase 8.2)
        multipliers = {
            SessionType.ASIA: 1.5,
            SessionType.LONDON: 1.0,
            SessionType.NEW_YORK: 1.0,
            SessionType.OVERLAP_LN_NY: 0.8,
            SessionType.CLOSE: 5.0
        }
        return base * multipliers.get(session, 1.0)

    def decide_order_type(self, candidate: TradeCandidate) -> Literal["market", "limit"]:
        """
        SMC-specific order type decision (Phase 8.4).
        """
        scenario = candidate.scenario_type.lower()
        
        if "fvg" in scenario:
            # FVG Mitigation → limit order at zone midpoint
            return "limit"
        elif "sweep" in scenario:
            # Liquidity Sweep → market order (fast entry required)
            return "market"
        elif "bos" in scenario or "retest" in scenario:
            # BOS Retest → limit order at BOS level
            return "limit"
            
        # Default to market for safety in unknown scenarios
        return "market"

    def estimate_slippage(self, order: ExecutionOrder, current_vol: float = 0.0001) -> float:
        """
        Volatility-scaled slippage model using SDE simulation logic (Phase 8.3).
        """
        spec = self.specs.get(order.symbol)
        base_spread = spec.spread_base if spec else 0.0001
        
        # Model spread mean-reversion using SDE
        simulated_spreads = self.sde_model.simulate_path(base_spread, dt=1/60, steps=10)
        expected_spread = float(np.mean(simulated_spreads))
        
        # Scale by volatility (Fast markets increase slippage)
        # vol_scaler: 1.0 at low vol, grows with vol
        vol_scaler = 1.0 + (current_vol * 1000)
        
        return expected_spread * 0.5 * vol_scaler

    def execute(self, order: ExecutionOrder, session: SessionType, vol: float = 0.0001) -> FillResult:
        """
        Simulates execution with session and volatility context.
        """
        slippage = self.estimate_slippage(order, vol)
        spread = self.get_realtime_spread(order.symbol, session)
        
        # Fill price adjusted for spread and slippage
        # Buy at Ask, Sell at Bid
        if order.side == "buy":
            fill_price = order.price + (spread / 2) + slippage
        else:
            fill_price = order.price - (spread / 2) - slippage
            
        # Session-based Liquidity / Fill Probability
        liquidity_map = {
            SessionType.ASIA: 0.8,
            SessionType.LONDON: 1.0,
            SessionType.NEW_YORK: 1.0,
            SessionType.OVERLAP_LN_NY: 1.1,
            SessionType.CLOSE: 0.1
        }
        fill_prob = liquidity_map.get(session, 1.0)
        
        # Determine actual fill size (partial fills in thin markets)
        fill_size = order.size
        if vol > 0.005 or fill_prob < 1.0:
            # Random fill ratio between (prob-0.4) and 1.0
            actual_fill_ratio = float(np.random.uniform(max(0.05, fill_prob - 0.4), 1.0))
            fill_size = order.size * actual_fill_ratio
            
        return FillResult(
            fill_price=fill_price,
            fill_size=fill_size,
            slippage=slippage,
            commission=self.commission_per_lot * fill_size,
            order_type=order.order_type,
            partial=(fill_size < order.size)
        )
