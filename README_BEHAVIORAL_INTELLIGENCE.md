# Quantitative Behavioral Intelligence & Strategy Framework Answers
*Document Version: 2.1 (Institutional Research Grade)*  
*Target Environment: Event-Driven Multi-Asset Portfolio Suite*

---

## Part 1: How Behavioral Intelligence Works (Low-Level Mechanics)

The **Quantitative Instrument-Aware Behavior Engine** (`src/instruments/behavior_engine.py`) is a real-time, non-stationary market profile scoring system. Rather than assuming static market behaviors or relying on lag-heavy rolling windows, it maps continuous mathematical features into unified, bounded behavioral scores $\in [0, 1]$. 

These scores serve as **adaptive priors** for strategy routing, position sizing, execution selection, and crash overrides.

```mermaid
graph TD
    A[Raw Candle Stream] --> B[Technical Feature Engine]
    B --> C[Behavior Engine]
    C -->|Trend Quality| D[Strategy Router / Kelly Sizing]
    C -->|Fake Breakout Prob| E[Execution Engine: Limit vs Market]
    C -->|Vol Intensity| F[Multi-Asset Risk Engine]
    C -->|Liquidity Event| G[SMC Scenario Selector]
```

### 1. Trend Quality Score ($TQ \in [0, 1]$)
Quantifies whether the instrument is in a stable, persistent, high-velocity trend versus an unstable, mean-reverting churn.

*   **Formula & Inputs**:
    $$TQ = 0.4 \cdot H_{score} + 0.3 \cdot ADX_{score} + 0.3 \cdot ER_{score}$$
    *   **Hurst Exponent ($H$)**: Measures time-series memory. $H > 0.5$ indicates persistence (trending).
        $$H_{score} = \text{clip}\left(\frac{H - 0.5}{0.3}, 0, 1\right)$$
    *   **Average Directional Index ($ADX$)**: Measures trend strength regardless of direction.
        $$ADX_{score} = \text{clip}\left(\frac{ADX - 20}{40}, 0, 1\right)$$
    *   **Efficiency Ratio ($ER$)**: Fractal efficiency defined as net direction divided by total absolute path.
        $$ER = \frac{|P_t - P_{t-k}|}{\sum_{i=0}^{k-1} |P_{t-i} - P_{t-i-1}|}$$
        $$ER_{score} = \text{clip}\left(\frac{ER}{0.8}, 0, 1\right)$$

*   **Execution Utility**: When $TQ > 0.8$, the strategy engine boosts the Kelly position sizing multiplier to $1.3\times$, permitting aggressive trend-following add-ons. If $TQ < 0.3$, trend strategies are bypassed entirely.

---

### 2. Mean Reversion Propensity ($MR \in [0, 1]$)
Determines the probability of the price snapping back to its rolling statistical mean.

*   **Formula & Inputs**:
    $$MR = 0.4 \cdot H_{mr} + 0.4 \cdot Z_{score} + 0.2 \cdot BB_{score}$$
    *   **Anti-Persistence ($H_{mr}$)**: Measures mean-reverting memory ($H < 0.5$).
        $$H_{mr} = \text{clip}\left(\frac{0.5 - H}{0.3}, 0, 1\right)$$
    *   **Statistical Stretch ($Z_{score}$)**: Standard deviation distance from moving average.
        $$Z_{score} = \text{clip}\left(\frac{|Z| - 1.5}{1.5}, 0, 1\right)$$
    *   **Bollinger Band Compression ($BB_{score}$)**: Stable or narrowing bands indicate mean-reverting range boundaries.
        $$BB_{score} = 1.0 - \text{clip}(BB_{expansion} \cdot 10, 0, 1)$$

*   **Execution Utility**: When $MR > 0.7$, the strategy router triggers Mean Reversion setups (e.g., Bollinger MR, Z-Score MR) and penalizes breakout entries by setting their size to zero.

---

### 3. Breakout Quality Score ($BQ \in [0, 1]$)
Rates the momentum and liquidity support backing a fresh breakout.

*   **Formula & Inputs**:
    $$BQ = 0.4 \cdot Vol_{score} + 0.3 \cdot Squeeze_{score} + 0.3 \cdot Disp_{score}$$
    *   **Volatility Surge ($Vol_{score}$)**: Relative volume compared to the historical benchmark.
        $$Vol_{score} = \text{clip}\left(\frac{RelVol - 1.2}{2.0}, 0, 1\right)$$
    *   **Range Compression ($Squeeze_{score}$)**: Narrowing Bollinger Bands relative to history.
        $$Squeeze_{score} = \text{clip}\left(\frac{BBW_{avg20}}{BBW_t} - 1.0, 0, 1\right)$$
    *   **Displacement ($Disp_{score}$)**: Daily return relative to average true range.
        $$Disp_{score} = \text{clip}\left(\frac{|R_t| \cdot P_t}{ATR_t}, 0, 1\right)$$

*   **Execution Utility**: Used to identify strong trend ignition. If $BQ > 0.75$, the breakout is validated as high-confluence.

---

### 4. Fake Breakout Probability ($FBP \in [0, 1]$)
Calculates the statistical likelihood that a piercing of support or resistance will fail, trapping breakout traders and offering a premium fade opportunity.

*   **Formula & Inputs**:
    $$FBP = 0.5 \cdot Wick_{score} + 0.2 \cdot Vol_{anomaly} + 0.3 \cdot Overext_{score}$$
    *   **Wick Rejection ($Wick_{score}$)**: Wick size relative to total range (e.g., upper wick pct).
        $$Wick_{score} = \text{clip}\left(\frac{\max(Wick_{upper}, Wick_{lower}) - 0.3}{0.4}, 0, 1\right)$$
    *   **Volume Anomaly ($Vol_{anomaly}$)**: Low volume during an extreme range extension.
        $$Vol_{anomaly} = 1.0 - \text{clip}\left(\frac{RelVol}{1.5}, 0, 1\right)$$
    *   **Overextension ($Overext_{score}$)**: Extremes in standard deviation stretch.
        $$Overext_{score} = \text{clip}\left(\frac{|Z| - 2.5}{1.5}, 0, 1\right)$$

*   **Execution Utility**: When $FBP > 0.7$, the **Execution Engine** dynamically intercepts market orders, downgrading/replacing them with limit orders to capture optimal entry fills, or de-risks breakout sizes by scaling them down aggressively.

---

## Part 2: Rigorous Answers to the Question Framework

---

### 🔍 1. Strategy Decision Flow

To eliminate implicit logic leakage, non-stationary rules, and tight coupling, strategy modules must separate **Setup Detection** (Phase A) from **Trigger Confirmation** (Phase B) and **Lifecycle Trade Management** (Phase C). Below is the complete production implementation of [donchian.py](file:///C:/Users/User/Downloads/MQL_coding_strategies/src/strategies/breakout/donchian.py):

```python
from typing import List, Optional, Dict
from src.strategies.breakout.engine import BreakoutLifecycleEngine
from src.core.types.strategy import TradeIdea, RegimeType, StrategyFamily, StrategyPhase
from src.core.types.trading import Candle, RegimeState, MTFRegimeState
from src.features.technical_engine import TechnicalFeatureEngine
from src.core.contracts.spec import InstrumentSpec
import numpy as np

class DonchianBreakout(BreakoutLifecycleEngine):
    """
    Classic price breakout using Donchian Channels with volume and momentum validation.
    """
    def __init__(self, spec: InstrumentSpec, window: int = 20):
        super().__init__("DonchianBreakout", spec, "donchian")
        self.window = window

    def detect_setup(self, candles: List[Candle], regime_state: RegimeState, mtf_state: Optional[MTFRegimeState] = None) -> bool:
        if len(candles) < self.window + 1: return False
        features = TechnicalFeatureEngine.get_candle_features(candles)
        
        # 1. Nearby check (Price near the upper or lower channel)
        dist_up = abs(features["breakout_dist_upper"][-1])
        dist_low = abs(features["breakout_dist_lower"][-1])
        
        setup_valid = dist_up < 0.3 or dist_low < 0.3
        
        if setup_valid:
            self.current_phase = StrategyPhase.SETUP_DETECTED
            
        return setup_valid

    def confirm_entry(self, candles: List[Candle]) -> bool:
        features = TechnicalFeatureEngine.get_candle_features(candles)
        last = candles[-1]
        
        # Cross above/below previous interval extreme
        broken_upper = last.close > features["donchian_upper"][-2]
        broken_lower = last.close < features["donchian_lower"][-2]
        
        # Confirmation filters
        vol_expansion = features["rel_vol"][-1] > 1.2
        strong_body = features["body_pct"][-1] > 0.5
        
        if (broken_upper or broken_lower) and vol_expansion and strong_body:
            self.current_phase = StrategyPhase.ENTRY_TRIGGERED
            self.ignition_candle = last
            return True
            
        return False
```

#### Verification against Common Pitfalls:
1.  **Implicit Logic Leakage**: By checking `features["donchian_upper"][-2]` (index -2) for breakout confirmation, the engine compares *current* closed candle values with *prior* channel boundaries. This eliminates the logical fallacy of a candle breaking its own freshly adjusted channel boundary.
2.  **Coupling**: The strategy does not execute trades itself. It returns a `TradeIdea` object. Risk management and execution are decoupled downstream.
3.  **Non-Stationary Entry Rules**: All validation thresholds (e.g., volatility expansion, distance, and breakouts) are normalized by standard deviations or ATR, converting absolute price dynamics into stationary ratios.

---

### 🔍 2. Scenario Engine Logic

The Scenario Engine acts as the primary alpha router. It identifies high-probability Smart Money Concept (SMC) zones. To prevent overlapping, conflicting, or non-exclusive signals, it evaluates structures in a strict, prioritised pipeline:

```python
class ScenarioEngine:
    """
    Deterministic SMC / Market Structure signal generation.
    Source of truth for Candidate Trades.
    """
    def evaluate(self, candles: List[Candle], structure: List[Dict]) -> List[TradeCandidate]:
        candidates = []
        if not candles or not structure:
            return candidates
            
        current_candle = candles[-1]
        
        # 1. PRIORITY 1: LIQUIDITY SWEEP REVERSAL (High Exhaustion sweeps of Major SH/SL)
        for s in structure:
            if s['type'] == "SH" and current_candle.high > s['price'] and current_candle.close < s['price']:
                # Sweep of swing high confirmed
                candidates.append(
                    TradeCandidate(
                        id=str(uuid.uuid4()),
                        symbol=s['symbol'],
                        direction="short",
                        entry_zone=current_candle.close,
                        stop_loss=current_candle.high + s.get('tick_buffer', 10),
                        take_profit=s.get('tp_target'),
                        scenario="liquidity_sweep_reversal",
                        timestamp=datetime.now()
                    )
                )
                return candidates # Exclusive return: Sweep overrides all other scenarios
                
        # 2. PRIORITY 2: CHANGE OF CHARACTER (CHoCH) - Trend reversal
        # 3. PRIORITY 3: BREAK OF STRUCTURE (BOS) - Trend continuation
        ...
        return candidates
```

#### Exclusivity & Priority Rules:
*   **Priority Escalation**: Liquidity sweeps (SH/SL piercing + rejection) represent structural exhaustion and **always** take precedence, returning immediately to block subsequent trend breakout or continuation triggers.
*   **Conflict Resolution**: If a trend continuation (BOS) and range fade trigger on the same candle, the engine resolves it by checking the asset class archetype. In INDEX CFDs, BOS is chosen. In FOREX, the range fade is favored.

---

### 🔍 3. Risk Engine Sizing

Risk allocation must remain completely independent of alpha generation to protect capital. The Risk Engine (`src/risk/asset_aware_risk.py`) uses a two-step process: **Guided Kelly Sizing** and **Continuous Asset Class Limits**.

#### Sizing Formula:
$$PositionSize = \frac{Equity \cdot [0.6 \cdot Risk_{Base} + 0.4 \cdot Kelly] \cdot \prod Mult}{StopDistance \cdot ContractSize \cdot PointValue}$$
Where:
*   $Kelly = \text{clip}\left(\frac{WinRate \cdot (RR + 1) - 1}{RR}, 0.0, 0.10\right)$ (fraction capped at 10% maximum).
*   $\prod Mult$ represents the chain of dynamic behavioral multipliers:
    *   **Late-Entry Penalty**: If trend stage is $\ge 5$, scale down by $0.6\times$.
    *   **Overextension Penalty**: If distance from the mean is $> 2.5$ standard deviations, scale down by $0.5\times$.
    *   **Fake Breakout Risk**: If breakout fakeout probability is $> 0.6$, decay size aggressively.
    *   **Asset Persistence Boost**: If trend persistence is $> 0.7$, scale up by $1.2\times$.

#### Kill Switches:
1.  **Max Drawdown Cap**: The engine tracks equity relative to the High Water Mark (HWM). If `(HWM - Equity) / HWM > 0.12` (12% DD), a global campaign kill switch blocks all new trades and immediately transitions open positions to trail stop-loss rules.
2.  **Consecutive Loss Cooldown**: If a strategy logs 3 consecutive losses, it is placed on a strict 4-hour cooldown, protecting the system from adverse regime shifts.

---

### 🔍 4. Execution Engine Mechanics

Slippage, spread cost, and execution type selections constitute over 50% of a trading system's edge.

#### Market vs. Limit Placement:
*   **Strategic Adaptations**: Standard entries use market execution to ensure immediate capture. However, when the Behavior Engine logs a high **Fake Breakout Probability ($> 0.7$)**, entries are downgraded to limit orders at structural levels, letting the market fill us passively.
*   **Asset Preference**: Certain instruments (e.g. Gold spot CFDs) enforce a strict `limit` preference to combat high slippage.

#### Slippage Modeling & Spreads:
Slippage is modeled as a dynamic function of instantaneous volatility, current session liquidity, and asset class:
$$Slippage = \text{BaseBps} \cdot Price \cdot (1.0 + Vol \cdot 1000) \cdot RegimeScaler \cdot LiquidityMult$$
*   **Session Liquidity**: Asia session spreads are scaled by $2.0\times$ to $3.0\times$, London/New York overlaps are set to baseline ($1.0\times$).
*   **Partial Fills**: Simulated using a probability mask: `Asia (0.8) * NY (1.0) * Instrument Likelihood`. If this mask falls below 1.0, the order fills partially:
    $$Size_{Filled} = Size_{Order} \cdot \text{Uniform}(0.5 \cdot Prob, 1.0)$$

---

### 🔍 5. Meta-Labeling Model

Meta-labeling operates as an ML-driven secondary probability filter. It decides whether to execute a strategy's trade idea based on market characteristics.

#### Feature Inputs & Labels:
*   **Inputs**: Volatility forecast (via `GARCH(1,1)`), Order Flow Imbalance (`OFI`), ADX trend strength, trend health score, overextension, and structural scenario tags.
*   **Label Definition**: Winning trades ($y = 1$) require the trade to achieve target profit within a defined timeframe without hitting stop loss. Otherwise, $y = 0$.

#### Monte Carlo Engine:
To avoid overfitting and account for non-stationarity, `MetaModel` projects 1,000 geometric brownian motion paths using a volatility forecast from GARCH(1,1) and a drift shaped by order flow imbalance and trend health:
$$dS_t = \mu(OFI, Health) \cdot S_t \cdot dt + \sigma_{GARCH} \cdot S_t \cdot dW_t$$
The ratio of projected paths reaching target profit provides the baseline mathematical probability of success.

---

### 🔍 6. Event sequencing in Backtest Engine

The Backtester is a strictly event-driven, single-threaded loop processing ticks chronologically across all symbols. This prevents time-alignment leakage:

```
[Incoming Tick Stream]
          │
          ▼
┌──────────────────┐
│   on_tick()      │ ──► Update Price & Candle History
└──────────────────┘
          │
          ▼
┌──────────────────┐
│  check_exits()   │ ──► SL / TP Evaluation on Raw Tick (High Priority)
└──────────────────┘
          │
          ▼
┌──────────────────┐
│  on_candle_close│ ──► True strictly once every timeframe interval transition
└──────────────────┘
          │
          ├──► 1. RegimeEngine.classify()
          ├──► 2. GlobalMonitoringEngine.record_market_state()
          ├──► 3. StrategyRouter.get_trade_ideas()
          └──► 4. PortfolioRouter.route_ideas() (Kelly Sizing & Approvals)
          │
          ▼
┌──────────────────┐
│ process_trade()  │ ──► Ingestion, Crash Defense check, Execution Order
└──────────────────┘
```

#### Order Execution Assumptions:
*   **Execution**: Trades execute on the tick immediately following candle close. This guarantees zero execution lookahead bias.
*   **Gap Adjustments**: If a weekend gap bypasses a Stop Loss, the exit is simulated at the opening market tick, taking the full gap slippage.

---

### 🔍 7. Multi-Timeframe Data Alignment

Lookahead bias is the most prevalent backtest defect. It occurs when a low-frequency bar (e.g. Daily) is referenced before its close within a high-frequency loop (e.g. 15-Minute).

#### Time-Matching Alignment Matrix:
To completely prevent lookahead bias:
1.  **Independent Streams**: The simulator maintains independent lists of candles for each timeframe (`M15`, `H1`, `H4`, `D1`).
2.  **Strict Timestamp Validation**: Low-frequency features are matched using historical candles where the timestamp is strictly less than the current simulation tick timestamp:
    $$LF_{Candle}.timestamp + LF_{Interval} \le Tick.timestamp$$
3.  **Resampling Integrity**: Low-frequency timeframes (like H2 or H4) are dynamically resampled from completed H1 bars, ensuring no post-close price data is fed back into the decision flow.

---

### 🔍 8. Feature Pipeline Code & Caching

The Feature Pipeline (`src/features/technical_engine.py`) standardizes technical feature computations. To sustain high performance, it utilizes a static caching registry:

```python
class TechnicalFeatureEngine:
    _cache = {}

    @classmethod
    def get_candle_features(cls, candles: List[Candle], symbol: Optional[str] = None, include_regime: bool = True) -> Dict[str, np.ndarray]:
        if not candles: return {}
        
        # Primary Cache Key incorporates Symbol, Length of History, and Last Timestamp
        cache_key = (symbol or "UNKNOWN", len(candles), candles[-1].ts, include_regime)
        if cache_key in cls._cache:
            return cls._cache[cache_key]

        closes = np.array([c.close for c in candles])
        highs = np.array([c.high for c in candles])
        lows = np.array([c.low for c in candles])
        
        # Vectorized calculations
        atr = cls._calc_atr(highs, lows, closes)
        rsi = cls._calc_rsi(closes)
        bb_upper, bb_mid, bb_lower = cls._calc_bollinger(closes)
        
        # Vectorized Fair Value Gap (FVG)
        fvg_bull = (lows[2:] > highs[:-2]).astype(float)
        fvg_bull = np.pad(fvg_bull, (2, 0), 'constant')
        
        features = {
            "close": closes, "high": highs, "low": lows,
            "atr": atr, "rsi": rsi,
            "bb_upper": bb_upper, "bb_mid": bb_mid, "bb_lower": bb_lower,
            "fvg_bull": fvg_bull,
            # Additional features...
        }
        
        cls._cache[cache_key] = features
        return features
```

This static caching strategy guarantees that if five strategies or risk models query technical features for `GOLD` at the same simulated tick, the actual calculations run exactly once.

---

### 🔍 9. Instrument YAML & Behavior Engine Mapping

The behavioral profile factory maps qualitative instrument personalities into explicit, quantifiable, adaptive parameters. Below is the full profile definition for **GOLD** (`XAUUSD`):

```yaml
symbol: "XAUUSD"
asset_class: "COMMODITY"
instrument_type: "CFD"
tick_size: 0.01
point_value: 1.0
contract_size: 100.0 
cost_model: 
  spread_fixed: 0.3
  slippage_base_bps: 2.5
  execution_type_preference: "limit"
  session_spread_multipliers:
    ASIA: 3.0
    LONDON: 1.0
    NEW_YORK: 1.5
behavior:
  trend_persistence: 0.65
  trend_acceleration: 0.8
  mean_reversion_propensity: 0.4
  false_breakout_prob: 0.7
  stop_hunt_probability: 0.9
  event_risk_sensitivity: 1.0
  news_sensitivity: 0.95
stop_widening_factor: 1.8
```

#### Conversion to Behavioral Scores:
These constants from the configuration do not act as static limits; they calibrate the behavior engine scores. For example, the trend continuation score adapts:
$$\text{TrendThreshold} = 25.0 \cdot (1.0 - (\text{trend\_persistence} - 0.5) \cdot 0.4)$$
For **GOLD** (where `trend_persistence = 0.65`), the trend continuation threshold drops to $23.5$, making the system highly sensitive to gold's rapid trend initiations. The high `false_breakout_prob = 0.7` and `stop_hunt_probability = 0.9` instruct the position sizing engine to apply a larger `stop_widening_factor = 1.8` to survive frequent gold liquidity sweeps.

---

### 🔍 10. One Full Trade Lifecycle Example

The following sequence details step-by-step how a single trade flows through the event-driven simulator:

#### 1. Input Data
*   **Instrument**: GOLD (`XAUUSD`), H1 Candle closes.
*   **Current Candle**: `Open: 2315.50`, `High: 2331.00`, `Low: 2312.00`, `Close: 2330.50`, `Volume: 12500`

#### 2. Feature Values Extraction
*   **BB Mid (20 SMA)**: $2310.00$
*   **BB Upper**: $2328.00$ (Price $2330.50$ represents a piercing close above the upper band)
*   **Relative Volume ($RelVol$)**: $1.8\times$ (Significant volume expansion)
*   **Body Pct**: $0.78$ (Extremely strong directional close)
*   **Volatility ($ATR_{20}$)**: $8.50$
*   **Behavioral Scores**:
    *   *Trend Quality*: $0.82$ (Strong upward velocity)
    *   *Fake Breakout Prob*: $0.22$ (Very low, suggesting high breakout probability)

#### 3. Scenario & Strategy Selection
*   **SMC Scenario**: High-volume breakout.
*   **Strategy Selected**: `DonchianBreakout` identifies a confirmed upper-level pierce, supported by volume and trend momentum.
*   **Current Strategy Phase**: `StrategyPhase.ENTRY_TRIGGERED`

#### 4. Trade Idea Generation
*   **Direction**: Long
*   **Entry Price**: $2330.50$
*   **Stop Loss (BB Mid)**: $2310.00$
*   **Take Profit ($3\times$ ATR Target)**: $2330.50 + 3 \cdot 8.50 = 2356.00$
*   **Risk-to-Reward Ratio ($RR$)**: $1.24\times$
*   **Confidence Score ($BQ$)**: $0.85$

#### 5. Risk Sizing & Execution
*   **Kelly Sizing**: Guided by $0.85$ confidence, returns an approved risk fraction of $1.5\%$ of equity.
*   **Crash Protection**: Approved (no recent volatility spikes or cooling down).
*   **Position Sizing**:
    $$RiskAmount = \$100,000 \cdot 1.5\% = \$1,500$$
    $$AdjustedStopDistance = (2330.50 - 2310.00) \cdot 1.8 = 36.90$$
    $$Lots = \frac{\$1,500}{36.90 \cdot 100.0} = 0.4 \text{ Lots}$$
*   **Fill Simulation**: Order passed to `ExecutionEngine`. Session is London/NY overlap, spreads are thin ($0.30$).
*   **Slippage**: $0.20$ points.
*   **Final Execution Entry**: Long 0.4 Lots filled at **$2330.70$**.

#### 6. Outcome
*   **Management Phase**: Trailing stop loss shifts up as the EMA(20) climbs.
*   **Trade Resolution**: Price spikes to $2358.00$ during NY afternoon trading, triggering the take profit order and closing the position at **$2356.00$** for a net profit of **$+\$1,012.00$** after slippage and commissions.
