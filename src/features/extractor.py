import numpy as np
from typing import Dict, Any, List
from datetime import datetime

from src.data.contracts import Candle, Zone, TradeCandidate, FeatureVector, RegimeType, StructurePoint
from src.features.technical_engine import TechnicalFeatureEngine
from src.indicators.trend_filter import TrendModule
from src.core.math_engine.time_series import GARCH11
from src.core.contracts.spec import ContractManager

class FeatureExtractor:
    """
    Extracts 17 core deterministic features for ML Meta-Labeling.
    Combines technicals, stochastic models, and SMC structural context.
    """
    def __init__(self):
        self.trend_module = TrendModule()
        self.garch = GARCH11(omega=0.000001, alpha=0.1, beta=0.8)
        self.contract_manager = ContractManager()
        
        # Scenario encoder mapping
        self.scenario_map = {
            "liquidity_sweep_reversal": 0,
            "break_and_retest": 1,
            "level_respect_continuation": 2,
            "htf_confluence": 3,
            "range_mean_reversion": 4
        }

    def extract_features(self, 
                         candidate: TradeCandidate, 
                         candles: List[Candle], 
                         zones: List[Zone], 
                         structure: List[StructurePoint],
                         liquidity_pools: List[Any],
                         fib_equilibrium: float,
                         fib_premium: float,
                         fib_discount: float) -> FeatureVector:
        
        features = {}
        entry_price = candidate.entry_price
        c = candles[-1]
        
        # ── 1. Zone Features ─────────────────────────────────────────────────
        target_zone = next((z for z in zones if z.id == candidate.zone_id), None)
        if target_zone:
            # We already track quality score natively now
            features["zone_quality_score"] = getattr(target_zone, "quality_score", target_zone.freshness * target_zone.strength)
            features["zone_touch_count"] = target_zone.touch_count
        else:
            features["zone_quality_score"] = 0.0
            features["zone_touch_count"] = 0
            
        # ── 2. HTF Confluence ────────────────────────────────────────────────
        htf_zones = [z for z in zones if getattr(z.timeframe, "value", z.timeframe) in ["H1", "H4", "D1"]]
        confluence_count = sum(1 for z in htf_zones if abs(z.midpoint - entry_price) / entry_price < 0.001)
        features["htf_confluence"] = float(confluence_count)
        
        # ── 3. Scenario & Displacement Features ──────────────────────────────
        c_range = c.high - c.low
        body = abs(c.close - c.open)
        features["displacement_body_pct"] = body / c_range if c_range > 0 else 0.0
        
        # Sweep depth (if applicable)
        sweep_depth = 0.0
        if candidate.scenario_type == "liquidity_sweep_reversal":
            last_sh = next((p for p in reversed(structure) if p.type == "SH"), None)
            last_sl = next((p for p in reversed(structure) if p.type == "SL"), None)
            if candidate.side == -1 and last_sh and c.high > last_sh.price:
                sweep_depth = (c.high - last_sh.price) / last_sh.price
            elif candidate.side == 1 and last_sl and c.low < last_sl.price:
                sweep_depth = (last_sl.price - c.low) / last_sl.price
        features["sweep_depth_pct"] = sweep_depth
        
        features["scenario_type_enc"] = float(self.scenario_map.get(candidate.scenario_type, -1))
        
        # ── 4. Market Model Context ──────────────────────────────────────────
        # Dist to Inducement
        inducements = [lp for lp in liquidity_pools if getattr(lp, "type", "") == "INDUCEMENT"]
        if inducements:
            nearest = min(inducements, key=lambda lp: abs(lp.upper_bound - entry_price))
            features["dist_to_inducement"] = abs(nearest.upper_bound - entry_price) / entry_price
        else:
            features["dist_to_inducement"] = 0.0
            
        # Fib Zone (1 = Premium, -1 = Discount, 0 = Eq)
        if entry_price > fib_equilibrium * 1.0001:
            features["fib_zone"] = 1.0
        elif entry_price < fib_equilibrium * 0.9999:
            features["fib_zone"] = -1.0
        else:
            features["fib_zone"] = 0.0
            
        # ── 5. Trend & Persistence (Kalman/Hurst) ────────────────────────────
        closes = [x.close for x in candles]
        trend_state = self.trend_module.get_trend_state(candidate.symbol, c.close, closes)
        features["kalman_velocity"] = trend_state["direction"] * trend_state["strength"]
        features["kalman_acceleration"] = trend_state["acceleration"]
        features["hurst_exponent"] = trend_state["hurst"]
        
        # ── 6. Volatility & Technicals ───────────────────────────────────────
        techs = TechnicalFeatureEngine.get_candle_features(candles)
        
        # GARCH forecast (using log returns)
        if len(closes) > 5:
            returns = np.diff(np.log(closes[-20:] if len(closes) >= 20 else closes))
            try:
                # Basic variance forecast logic if actual GARCH takes too long
                # The GARCH11 module in time_series.py expects a single return or fits
                vol = np.std(returns)
                features["garch_vol_forecast"] = self.garch.forecast(returns[-1]) if hasattr(self.garch, 'forecast') else vol
            except:
                features["garch_vol_forecast"] = np.std(returns)
        else:
            features["garch_vol_forecast"] = 0.0
            
        # Session Type
        session_enum = ContractManager.get_session(c.timestamp)
        # 0=Asia, 1=London, 2=NY, 3=Overlap, 4=Close
        sess_map = {"asia": 0, "london": 1, "new_york": 2, "overlap_ln_ny": 3, "close": 4, "pre_market": 4, "after_market": 4}
        features["session_type"] = float(sess_map.get(getattr(session_enum, "value", session_enum), 0))
        
        # Technicals
        features["atr_14"] = techs.get("atr", [0])[-1] / entry_price if "atr" in techs else 0.0
        features["rsi_14"] = techs.get("rsi", [50])[-1] if "rsi" in techs and not np.isnan(techs["rsi"][-1]) else 50.0
        
        upper = techs.get("bb_upper", [entry_price])[-1]
        lower = techs.get("bb_lower", [entry_price])[-1]
        mid = techs.get("sma_20", [entry_price])[-1]
        features["bb_width"] = (upper - lower) / mid if mid > 0 else 0.0
        
        return FeatureVector(
            timestamp=candidate.entry_time,
            features=features
        )

    def reduce_features(self, feature_vectors: List[FeatureVector], n_components: int = 10) -> np.ndarray:
        """
        Apply PCAReducer to a batch of feature vectors for ML input.
        """
        from src.core.math_engine.linear_algebra import PCAReducer
        
        if not feature_vectors:
            return np.array([])
            
        # Extract keys in consistent order
        keys = sorted(feature_vectors[0].features.keys())
        X = np.array([[fv.features[k] for k in keys] for fv in feature_vectors])
        
        # Impute NaNs if any
        X = np.nan_to_num(X)
        
        # PCA
        pca = PCAReducer(variance_threshold=0.99)
        pca.fit(X)
        
        # Force exact n_components if required, but PCAReducer uses variance_threshold.
        # We can just slice the components
        reduced = pca.transform(X)
        if reduced.shape[1] > n_components:
            reduced = reduced[:, :n_components]
            
        return reduced
