from datetime import datetime, timedelta
from typing import List, Dict, Any, Tuple, Optional
from src.data.contracts import TradeCandidate, Position, Zone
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
        
        self.open_positions: List[Position] = []
        self.last_trade_index: int = -1

    def validate_candidate(self, 
                           candidate: TradeCandidate, 
                           current_index: int,
                           current_equity: float,
                           zone: Optional[Zone] = None,
                           fib_zone: int = 0,
                           session_type: int = 0,
                           allow_overnight: bool = False,
                           validity_score: float = 0.5,
                           regime: Optional[Any] = None,
                           setup_type: str = "") -> Tuple[bool, str, float]:
        """Validate a trade candidate against risk limits, cooldowns, and asset-aware rules."""
        
        # 1. Global Capacity Checks
        if len(self.open_positions) >= self.max_open_trades:
            return False, f"Risk: Max open trades ({self.max_open_trades}) reached.", 0.0

        # 2. Cooldown
        if current_index - self.last_trade_index < self.cooldown_bars:
            return False, f"Risk: Cooldown active.", 0.0

        # 3. Crash Protection
        current_vol = 1.0
        if regime and regime.volatility_state == "shock":
            current_vol = 3.0
        elif regime and regime.volatility_state == "chaotic":
            current_vol = 2.0
            
        crash_check = self.crash_protection.should_block(candidate.symbol, current_vol=current_vol)
        if crash_check["block"] or (regime and regime.regime_type == "panic_volatility"):
            return False, f"Risk: Blocked by Crash Protection", 0.0

        # 4. Multi-Asset / SMC Rules
        self.asset_risk.active_trades = self.open_positions  # Sync state
        is_valid, reason = self.asset_risk.validate_trade(
            candidate=candidate,
            zone=zone,
            fib_zone=fib_zone,
            session_type=session_type,
            allow_overnight=allow_overnight,
            equity=current_equity,
            meta_prob=validity_score
        )
        
        if not is_valid:
            return False, f"Risk: {reason}", 0.0

        # 5. Kelly Sizing check
        kelly_f = self.asset_risk.get_position_sizing(validity_score, candidate.rr_target, current_equity, regime, setup_type)
        if kelly_f <= 0.0:
            return False, "Risk: Edge too low for Kelly sizing.", 0.0
            
        if kelly_f > self.max_exposure:
            kelly_f = self.max_exposure

        return True, "Passed Risk Gates", kelly_f

    def record_trade(self, position: Position, current_index: int):
        self.open_positions.append(position)
        self.last_trade_index = current_index

    def close_trade(self, pos_id: str):
        self.open_positions = [p for p in self.open_positions if p.id != pos_id]
