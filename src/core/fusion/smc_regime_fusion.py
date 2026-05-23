from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from src.data.contracts import SMCContext, RegimeHealth, RegimeType

@dataclass
class FusionResult:
    is_valid: bool
    trade_validity_score: float
    setup_classification: str
    rejection_reason: str
    score_breakdown: Dict[str, float]
    explanation: str

class SMCRegimeFusionGate:
    """
    PHASE 6: Probabilistic SMC-Regime Fusion Gate.
    Evaluates setups through a 6-layer validation engine calculating a TradeValidityScore.
    """
    
    # Base Weights
    W_STRUCTURE = 0.22
    W_REGIME = 0.18
    W_PERSISTENCE = 0.15
    W_MOMENTUM = 0.15
    W_VOLATILITY = 0.10
    W_LIQUIDITY = 0.10
    W_HTF_ALIGNMENT = 0.05
    W_EXECUTION = 0.05
    
    EXECUTION_THRESHOLD = 0.60
    
    @classmethod
    def evaluate(cls, setup_type: str, smc_context: SMCContext, regime: RegimeHealth) -> FusionResult:
        # Layer Scores (0.0 to 1.0)
        
        # 1. Structural Validity
        structure_score = min(1.0, smc_context.bos_strength * 0.5 + smc_context.choch_probability * 0.5)
        if smc_context.structure_bias != 0:
            structure_score += 0.2
            
        # 2. Regime State Validation
        regime_score = regime.health_score
        
        # 3. Persistence Validation
        persistence_score = min(1.0, max(0.0, (regime.hurst - 0.4) / 0.3)) # Scale hurst 0.4-0.7 to 0-1
        
        # 4. Momentum Quality
        momentum_score = 0.8 if regime.momentum_phase == "acceleration" else (0.4 if regime.momentum_phase == "stable" else 0.1)
        
        # 5. Liquidity Context
        liquidity_score = 1.0 if smc_context.liquidity_state == "swept" else 0.4
        
        # 6. Volatility Regime
        vol_score = 0.9 if regime.volatility_state == "healthy_expansion" else (0.7 if regime.volatility_state == "compression" else 0.2)
        
        # HTF Alignment & Execution
        htf_score = 1.0 if smc_context.structure_bias != 0 else 0.5
        exec_score = 0.8 # Placeholder for execution risk
        
        base_score = (
            cls.W_STRUCTURE * structure_score +
            cls.W_REGIME * regime_score +
            cls.W_PERSISTENCE * persistence_score +
            cls.W_MOMENTUM * momentum_score +
            cls.W_VOLATILITY * vol_score +
            cls.W_LIQUIDITY * liquidity_score +
            cls.W_HTF_ALIGNMENT * htf_score +
            cls.W_EXECUTION * exec_score
        )
        
        classification = "unknown"
        explanation = f"Base Score: {base_score:.2f}."
        
        # ---------------------------------------------------------
        # Specific Validation Profiles
        # ---------------------------------------------------------
        
        # 1. Breakout Validation
        if setup_type == "breakout":
            if smc_context.bos_strength > 0.5 and regime.hurst > 0.58 and regime.acceleration > 0 and regime.volatility_state == "healthy_expansion" and smc_context.liquidity_state == "swept":
                classification = "VALID_BREAKOUT"
                base_score = max(base_score, 0.88)
                explanation += " Valid Breakout conditions met."
            elif regime.acceleration < 0 or regime.hurst < 0.5:
                classification = "FAKE_BREAKOUT"
                base_score = 0.15
                explanation += " Fake Breakout detected (negative acceleration or low hurst)."
                
        # 2. Trend Continuation
        elif setup_type == "trend":
            if htf_score > 0.8 and regime.volatility_state in ["compression", "healthy_expansion"] and regime.acceleration > -0.001:
                classification = "TREND_CONTINUATION"
                base_score = max(base_score, 0.85)
                explanation += " Valid Trend Continuation."
                
        # 3. Mean Reversion
        elif setup_type == "mean_reversion":
            if smc_context.liquidity_state == "swept" and regime.regime_type == RegimeType.RANGE_BALANCED and regime.hurst < 0.45:
                classification = "MEAN_REVERSION"
                base_score = max(base_score, 0.85)
                explanation += " Valid Mean Reversion conditions met."
                
        # 4. Exhaustion Reversal
        elif setup_type == "reversal":
            if regime.lifecycle_stage >= 5 and regime.acceleration < 0 and smc_context.liquidity_state == "swept" and smc_context.choch_probability > 0.7:
                classification = "EXHAUSTION_REVERSAL"
                base_score = max(base_score, 0.87)
                explanation += " Exhaustion Reversal conditions met."
                
        # ---------------------------------------------------------
        # Dynamic Penalty System
        # ---------------------------------------------------------
        
        final_score = base_score
        
        if regime.lifecycle_stage >= 6:
            final_score *= 0.65
            explanation += " Penalty: Regime mature (>0.8). "
            
        if regime.acceleration < 0 and setup_type in ["breakout", "trend"]:
            final_score *= 0.7
            explanation += " Penalty: Acceleration negative for trend. "
            
        if regime.volatility_state in ["chaotic", "shock"]:
            final_score *= 0.4
            explanation += " Penalty: Volatility chaotic/shock. "
            
        # Momentum Crash Warning
        if regime.acceleration < 0 and regime.volatility_state == "healthy_expansion" and regime.health_score < 0.4:
            classification = "MOMENTUM_CRASH_WARNING"
            final_score *= 0.4 # Reduce by 60%
            explanation += " WARNING: Momentum Crash detected. "
            
        # ---------------------------------------------------------
        # Final Decision
        # ---------------------------------------------------------
        
        is_valid = final_score >= cls.EXECUTION_THRESHOLD
        reason = "" if is_valid else "Score below execution threshold."
        
        if regime.regime_type == RegimeType.PANIC_VOLATILITY:
            is_valid = False
            reason = "Hard block: PANIC_VOLATILITY"
            explanation += " Hard blocked due to panic volatility."
            
        return FusionResult(
            is_valid=is_valid,
            trade_validity_score=final_score,
            setup_classification=classification,
            rejection_reason=reason,
            score_breakdown={
                "structure": structure_score,
                "regime": regime_score,
                "persistence": persistence_score,
                "momentum": momentum_score,
                "volatility": vol_score,
                "liquidity": liquidity_score,
                "htf_alignment": htf_score,
                "base_score": base_score
            },
            explanation=explanation.strip()
        )
