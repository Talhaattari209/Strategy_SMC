from typing import Dict
from src.data.contracts import TradeCandidate, ScoreBreakdown

class ScoringEngine:
    def __init__(self, weights: Dict[str, float] = None):
        self.weights = weights or {
            "base": 1.0,
            "htf_alignment": 2.0,
            "fresh_zone": 1.5,
            "session_confluence": 1.0,
            "high_rr": 1.0
        }

    def score_candidate(self, 
                        candidate: TradeCandidate, 
                        context: Dict) -> ScoreBreakdown:
        """Assign a deterministic score to a trade candidate based on multiple confluence factors."""
        components = {}
        
        # 1. Base score from scenario engine
        components["base"] = candidate.score_breakdown.get("base", 1.0) * self.weights.get("base", 1.0)
        
        # 2. HTF Alignment
        if context.get("htf_bias") == candidate.side:
            components["htf_alignment"] = self.weights.get("htf_alignment", 2.0)
        else:
            components["htf_alignment"] = 0.0
            
        # 3. Liquidity Sweep Confluence
        if candidate.scenario_type == "liquidity_sweep_reversal":
            components["sweep_bonus"] = 1.5
            
        # 4. Session Timing
        hour = candidate.entry_time.hour
        if (8 <= hour <= 11) or (13 <= hour <= 16): # London or NY morning
            components["session_confluence"] = 1.0
        else:
            components["session_confluence"] = 0.0
            
        # 5. Zone Quality
        # (Assuming freshness and strength are passed in context or candidate)
        components["zone_quality"] = 1.0 # Placeholder
            
        total = sum(components.values())
        
        return ScoreBreakdown(
            total_score=total,
            components=components
        )
