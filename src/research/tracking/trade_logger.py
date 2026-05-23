import json
import os
from datetime import datetime
from typing import Dict, Any

class TradeLogger:
    """
    Phase 9: Detailed JSON payload logging for every trade decision.
    Ensures complete deterministic explainability of the system.
    """
    def __init__(self, log_dir: str = "logs/trades"):
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)
        self.log_file = os.path.join(self.log_dir, f"trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl")
        
    def log_trade_decision(self, 
                           candidate_id: str, 
                           ts: datetime, 
                           smc_context: Any, 
                           regime: Any, 
                           routing: Any, 
                           fusion_result: Any, 
                           is_executed: bool, 
                           execution_reason: str):
        payload = {
            "timestamp": ts.isoformat() if isinstance(ts, datetime) else str(ts),
            "candidate_id": candidate_id,
            "is_executed": is_executed,
            "execution_reason": execution_reason,
            "smc_context": {
                "structure_bias": smc_context.structure_bias,
                "liquidity_state": smc_context.liquidity_state,
                "bos_strength": smc_context.bos_strength,
                "structural_phase": smc_context.structural_phase
            } if smc_context else {},
            "regime_health": {
                "regime_type": regime.regime_type if isinstance(regime.regime_type, str) else regime.regime_type.value,
                "lifecycle_stage": regime.lifecycle_stage,
                "momentum_phase": regime.momentum_phase,
                "acceleration": regime.acceleration,
                "hurst": regime.hurst,
                "volatility_state": regime.volatility_state,
                "health_score": regime.health_score,
                "exhaustion_score": regime.exhaustion_score
            } if regime else {},
            "routing": {
                "allowed_families": [f.value for f in routing.allowed_families] if hasattr(routing, 'allowed_families') else [],
                "blocked_families": [f.value for f in routing.blocked_families] if hasattr(routing, 'blocked_families') else [],
                "reason": routing.reason if hasattr(routing, 'reason') else ""
            } if routing else {},
            "fusion": {
                "is_valid": fusion_result.is_valid if fusion_result else False,
                "score": fusion_result.trade_validity_score if fusion_result else 0.0,
                "classification": fusion_result.setup_classification if fusion_result else "unknown",
                "explanation": fusion_result.explanation if fusion_result else "none",
                "breakdown": fusion_result.score_breakdown if fusion_result else {}
            } if fusion_result else {}
        }
        
        with open(self.log_file, "a") as f:
            f.write(json.dumps(payload) + "\n")
