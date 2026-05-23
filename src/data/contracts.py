from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ── Phase-1 additions: Regime & Strategy classification ────────────────────────

class RegimeType(str, Enum):
    """
    Market regime classification produced by the RegimeEngine.
    Used to gate which SMC scenarios are allowed to fire.

    Mapping:
      TRENDING_BULL    → liquidity_sweep_reversal (bullish), level_respect (bullish)
      TRENDING_BEAR    → liquidity_sweep_reversal (bearish), level_respect (bearish)
      BREAKOUT         → break_and_retest
      PULLBACK         → level_respect_continuation in trend direction
      RANGING          → range_mean_reversion
      MEAN_REVERSION   → range_mean_reversion, bollinger squeeze
      VOLATILE_UNSTABLE→ NO signals allowed; crash protection module active
    """
    TRENDING_BULL = "trending_bull"
    TRENDING_BEAR = "trending_bear"
    BREAKOUT = "breakout"
    PULLBACK = "pullback"
    RANGING = "ranging"
    MEAN_REVERSION = "mean_reversion"
    VOLATILE_UNSTABLE = "volatile_unstable"
    # New detailed regimes
    PRE_BREAKOUT = "pre_breakout"
    BREAKOUT_IGNITION = "breakout_ignition"
    BREAKOUT_EXPANSION = "breakout_expansion"
    TREND_HEALTHY = "trend_healthy"
    TREND_MATURE = "trend_mature"
    TREND_EXHAUSTION = "trend_exhaustion"
    RANGE_BALANCED = "range_balanced"
    RANGE_UNSTABLE = "range_unstable"
    MEAN_REVERSION_ACTIVE = "mean_reversion_active"
    LIQUIDITY_SWEEP = "liquidity_sweep"
    VOLATILITY_COMPRESSION = "volatility_compression"
    VOLATILITY_EXPANSION = "volatility_expansion"
    PANIC_VOLATILITY = "panic_volatility"


class StrategyPhase(str, Enum):
    ANALYSIS = "analysis"
    PLANNING = "planning"
    SETUP_DETECTED = "setup_detected"
    ENTRY_TRIGGERED = "entry_triggered"
    POSITION_OPEN = "position_open"
    TRAILING = "trailing"
    EXHAUSTION = "exhaustion"
    FAILURE = "failure"
    CLOSED = "closed"
    INVALIDATED = "invalidated"
    CONTINUATION = "continuation"

class StrategyFamily(str, Enum):
    """
    Logical grouping of SMC scenarios for per-family risk exposure limits.

    SMC → StrategyFamily mapping:
      liquidity_sweep_reversal   → SMC_REVERSAL
      break_and_retest           → SMC_CONTINUATION
      level_respect_continuation → SMC_CONTINUATION
      range_mean_reversion       → SMC_MEAN_REVERSION
      htf_confluence             → SMC_HTF_CONFLUENCE
    """
    SMC_REVERSAL = "smc_reversal"
    SMC_CONTINUATION = "smc_continuation"
    SMC_MEAN_REVERSION = "smc_mean_reversion"
    SMC_HTF_CONFLUENCE = "smc_htf_confluence"
    # New strategy families
    TREND = "trend"
    BREAKOUT = "breakout"
    MEAN_REVERSION = "mean_reversion"
    RANGE = "range"

@dataclass
class SMCContext:
    structure_bias: int           # 1=bullish, -1=bearish, 0=neutral
    liquidity_state: str          # "EQH_above" | "EQL_below" | "swept" | "neutral"
    inducement_detected: bool
    bos_strength: float           # 0-1
    choch_probability: float      # 0-1
    sweep_probability: float      # 0-1
    structural_phase: str         # "expansion" | "retracement" | "range" | "reversal"
    active_zones: List[Any]       # List[Zone]
    premium_discount_bias: int    # 1=discount, -1=premium

@dataclass
class RegimeHealth:
    regime_type: str
    lifecycle_stage: int          # 0-7
    confidence: float
    transition_probability: float
    momentum_phase: str           # "acceleration" | "deceleration" | "stable"
    exhaustion_score: float       # 0.0 - 1.0
    breakout_probability: float
    mean_reversion_probability: float
    range_stability_score: float
    health_score: float
    acceleration: float           # 2nd derivative of trend strength
    overextension: float
    hurst: float
    signal_allowed: bool          # HMM gate from existing engine
    volatility_state: str         # "healthy_expansion" | "compression" | "chaotic" | "shock"


# ── Phase-1 additions: Execution contract types ────────────────────────────────

@dataclass
class Position:
    """
    Open position tracking for the event-driven backtester.
    id is set to the SMC scenario_type for attribution tracking.
    """
    symbol: str
    size: float                         # Signed lots (positive = long, negative = short)
    entry_price: float
    stop_loss: float
    take_profit: float
    entry_ts: datetime
    id: str = ""                        # scenario_type or strategy_name
    family: StrategyFamily = StrategyFamily.SMC_REVERSAL
    zone_id: str = ""


@dataclass
class FillResult:
    """
    Result returned by the execution engine after simulating a fill.
    """
    fill_price: float
    fill_size: float                    # Actual lots filled (may differ from ordered)
    slippage: float                     # Price slippage in points
    commission: float                   # $ commission charged
    order_type: str = "market"          # "market" | "limit" | "stop"
    partial: bool = False               # True if only partially filled

class Timeframe(str, Enum):
    W1 = "W1"
    D1 = "D1"
    H4 = "H4"
    H1 = "H1"
    M15 = "M15"
    M5 = "M5"
    M1 = "M1"

class ZoneType(str, Enum):
    ORDER_BLOCK = "order_block"
    FVG = "fvg"
    SUPPORT_RESISTANCE = "sr"
    LIQUIDITY_POOL = "liquidity_pool"

class ZoneState(str, Enum):
    FRESH = "fresh"
    TAPPED = "tapped"
    MITIGATED = "mitigated"
    BROKEN = "broken"
    INVALID = "invalid"

class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    symbol: str
    timeframe: Timeframe

class Session(BaseModel):
    name: str
    start_time: datetime
    end_time: datetime
    high: float
    low: float

class MarketRegime(BaseModel):
    timestamp: datetime
    regime_type: str  # bullish, bearish, range, etc.
    volatility: float
    strength: float

class StructurePoint(BaseModel):
    timestamp: datetime
    price: float
    type: str  # HH, HL, LH, LL, BOS, CHoCH
    timeframe: Timeframe

class LiquidityPool(BaseModel):
    id: str
    type: str  # EQL, EQH, PDH, PDL, etc.
    upper_bound: float
    lower_bound: float
    is_swept: bool = False
    swept_at: Optional[datetime] = None

class ZoneStateTransition(BaseModel):
    timestamp: datetime
    from_state: ZoneState
    to_state: ZoneState
    reason: str

class Zone(BaseModel):
    id: str
    symbol: str
    timeframe: Timeframe
    zone_type: ZoneType
    origin_type: str
    direction: int  # 1 for bullish, -1 for bearish
    upper_bound: float
    lower_bound: float
    midpoint: float
    created_at: datetime
    created_index: int
    state: ZoneState = ZoneState.FRESH
    touch_count: int = 0
    last_touch_at: Optional[datetime] = None
    last_touch_index: Optional[int] = None
    freshness: float = 1.0
    strength: float
    quality_score: float = 1.0
    test_quality: Optional[float] = None
    invalidation_reason: Optional[str] = None
    source_structure: Optional[Dict[str, Any]] = None
    associated_liquidity: List[str] = []
    associated_session: Optional[str] = None
    history: List[ZoneStateTransition] = []

class Scenario(BaseModel):
    name: str
    confidence: float
    triggering_evidence: Dict[str, Any]
    rejected_alternatives: List[str]
    entry_conditions: Dict[str, Any]
    invalidation_conditions: Dict[str, Any]

class TradeCandidate(BaseModel):
    candidate_id: str
    symbol: str
    side: int  # 1 for long, -1 for short
    scenario_type: str
    entry_time: datetime
    entry_price: float
    stop_loss: float
    take_profit: float
    rr_target: float
    zone_id: str
    structure_context: Dict[str, Any]
    session_context: Dict[str, Any]
    volatility_context: Dict[str, Any]
    score_breakdown: Dict[str, float]
    model_probability: Optional[float] = None
    reasoning_chain: List[str] = []
    rejected_alternatives: List[str] = []
    decision_reason: str

class Trade(BaseModel):
    trade_id: str
    candidate_id: str
    entry_time: datetime
    exit_time: Optional[datetime] = None
    entry_price: float
    exit_price: Optional[float] = None
    stop_loss: float
    take_profit: float
    realized_rr: Optional[float] = None
    mfe: float = 0.0
    mae: float = 0.0
    label: Optional[str] = None
    exit_reason: Optional[str] = None
    fees: float = 0.0
    spread: float = 0.0
    slippage: float = 0.0
    partials: List[Dict[str, Any]] = []
    trailing_events: List[Dict[str, Any]] = []
    notes: Optional[str] = None

class FeatureVector(BaseModel):
    timestamp: datetime
    features: Dict[str, float]

class LabelRecord(BaseModel):
    trade_id: str
    binary_label: int
    rr_bucket: str
    drawdown_bucket: str
    execution_quality: float
    # Phase 5C additions
    mfe_bars: int = 0          # Bars until Maximum Favorable Excursion
    mae_bars: int = 0          # Bars until Maximum Adverse Excursion
    mfe_price: float = 0.0     # Max price move in profit direction
    mae_price: float = 0.0     # Max price move against position

class ScoreBreakdown(BaseModel):
    total_score: float
    components: Dict[str, float]

class PredictionRecord(BaseModel):
    candidate_id: str
    timestamp: datetime
    probability: float
    model_version: str

class RLState(BaseModel):
    timestamp: datetime
    state_vector: List[float]

class RLAction(BaseModel):
    action_type: str
    parameters: Dict[str, Any]

class ExecutionOrder(BaseModel):
    id: str
    symbol: str
    side: str  # "buy" | "sell"
    order_type: str  # "market" | "limit"
    price: float
    size: float
    timestamp: datetime

class RLRewardStep(BaseModel):
    timestamp: datetime
    reward: float
    components: Dict[str, float]
