import numpy as np
from src.ml.meta_labeling.model import MetaModel
from src.ml.pattern_recognition.model import PatternRecognizer
from src.labels.labeler import Labeler
from src.data.contracts import TradeCandidate, Candle, Timeframe, Zone, ZoneType
from datetime import datetime, timedelta

print("--- 5A: MetaModel ---")
mm = MetaModel()
features = {
    "zone_quality_score": 1.2, "zone_touch_count": 1, "htf_confluence": 2,
    "displacement_body_pct": 0.70, "sweep_depth_pct": 0.002, "scenario_type_enc": 0,
    "dist_to_inducement": 0.001, "fib_zone": -1.0, "kalman_velocity": 0.5,
    "kalman_acceleration": 0.1, "hurst_exponent": 0.6, "garch_vol_forecast": 0.012,
    "session_type": 3, "atr_14": 0.003, "rsi_14": 55.0, "bb_width": 0.008
}
prob, accepted = mm.predict(features, last_return=0.001, entry_price=2000.0, rr=2.5)
print("  Final prob:", round(prob, 4), "accepted:", accepted)

bd = mm.predict_with_breakdown(features, 0.001, 2000.0, 2.5)
print("  RF:", round(bd["rf_prob"], 3), "MC:", round(bd["mc_prob"], 3), "Heuristic:", round(bd["heuristic"], 3))
print("  Adjustments:", bd["adjustments"])

print("--- 5B: PatternRecognizer ---")
pr = PatternRecognizer()
prices = [2000 + i * 0.3 + np.random.randn() for i in range(30)]
candidate = TradeCandidate(
    candidate_id="c1", symbol="XAUUSD", side=1,
    scenario_type="liquidity_sweep_reversal",
    entry_time=datetime.now(), entry_price=2009.0,
    stop_loss=2000.0, take_profit=2030.0, rr_target=2.3,
    zone_id="z1", structure_context={}, session_context={},
    volatility_context={}, score_breakdown={"base": 1.0},
    reasoning_chain=[], rejected_alternatives=[], decision_reason=""
)
result = pr.calculate_score(candidate, prices)
print("  Pattern:", result["label"], "prob:", round(result["probability"], 4))
boost = pr.get_probability_boost(result["label"], candidate.scenario_type)
print("  Boost:", boost)

print("--- 5C: Labeler ---")
lb = Labeler()
zone = Zone(id="z1", symbol="XAUUSD", timeframe=Timeframe.H1, zone_type=ZoneType.ORDER_BLOCK,
            origin_type="ob", direction=1, upper_bound=2015, lower_bound=2005,
            midpoint=2010, created_at=datetime.now(), created_index=0, strength=1.5)
future = [Candle(timestamp=datetime.now()+timedelta(hours=k), open=2009,
                 high=2009+k*2, low=2005, close=2009+k, volume=100,
                 symbol="XAUUSD", timeframe=Timeframe.H1) for k in range(1, 20)]
label = lb.label_trade(candidate, future, entry_zone=zone)
print("  Label:", label.binary_label, "rr_bucket:", label.rr_bucket)
print("  MFE:", round(label.mfe_price, 2), "pts @ bar", label.mfe_bars)
print("  MAE:", round(label.mae_price, 2), "pts @ bar", label.mae_bars)
print("  exec_quality:", round(label.execution_quality, 4))
print("ALL PHASE 5 PASSED")
