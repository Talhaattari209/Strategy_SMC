from datetime import datetime, timedelta
from typing import List, Dict, Any, Tuple, Optional
from src.data.contracts import TradeCandidate, Trade, Zone
from src.risk.asset_aware_risk import MultiAssetRiskEngine, CrashProtectionModule

class RiskManager:
    """
    Phase 7: Thin wrapper that delegates to MultiAssetRiskEngine and CrashProtectionModule.
    """
    def __init__(self, 
                 max_exposure: float = 0.05, 
                 max_open_trades: int = 5,
                 cooldown_bars: int = 10):
        self.max_exposure = max_exposure
        self.max_open_trades = max_open_trades
        self.cooldown_bars = cooldown_bars
        
        self.asset_risk = MultiAssetRiskEngine()
        self.crash_protection = CrashProtectionModule()
        
        self.open_trades: List[Trade] = []
        self.last_trade_time: Optional[datetime] = None
        self.last_trade_index: int = -1

    def validate_candidate(self, 
                           candidate: TradeCandidate, 
                           current_index: int,
                           current_equity: float,
                           zone: Optional[Zone] = None,
                           fib_zone: int = 0,
                           session_type: int = 0,
                           allow_overnight: bool = False,
                           meta_prob: float = 0.5) -> Tuple[bool, str]:
        """Validate a trade candidate against risk limits, cooldowns, and asset-aware rules."""
        
        # 1. Global Capacity Checks
        if len(self.open_trades) >= self.max_open_trades:
            return False, f"Risk: Max open trades ({self.max_open_trades}) reached."

        # 2. Cooldown
        if current_index - self.last_trade_index < self.cooldown_bars:
            return False, f"Risk: Cooldown active ({current_index - self.last_trade_index} < {self.cooldown_bars} bars)."

        # 3. Crash Protection (Mock current_vol)
        # In a real system, you'd pass actual volatility. Using a placeholder for now.
        crash_check = self.crash_protection.should_block(candidate.symbol, current_vol=1.0)
        if crash_check["block"]:
            return False, f"Risk: Blocked by Crash Protection ({crash_check['reason']})"

        # 4. Multi-Asset / SMC Rules
        self.asset_risk.active_trades = self.open_trades  # Sync state
        is_valid, reason = self.asset_risk.validate_trade(
            candidate=candidate,
            zone=zone,
            fib_zone=fib_zone,
            session_type=session_type,
            allow_overnight=allow_overnight,
            equity=current_equity,
            meta_prob=meta_prob
        )
        
        if not is_valid:
            return False, f"Risk: {reason}"

        # 5. Kelly Sizing check
        kelly_f = self.asset_risk.get_position_sizing(meta_prob, candidate.rr_target, current_equity)
        if kelly_f <= 0.0:
            return False, "Risk: Edge too low for Kelly sizing."
            
        if kelly_f > self.max_exposure:
            kelly_f = self.max_exposure  # Cap exposure

        return True, "Passed Risk Gates"

    def record_trade(self, trade: Trade, current_index: int):
        self.open_trades.append(trade)
        self.last_trade_index = current_index
        self.last_trade_time = trade.entry_time

    def close_trade(self, trade_id: str):
        self.open_trades = [t for t in self.open_trades if t.trade_id != trade_id]
