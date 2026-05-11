import numpy as np
from datetime import datetime
from src.risk.manager import RiskManager
from src.data.contracts import TradeCandidate, Zone, Timeframe, ZoneType

print("--- Phase 7: Multi-Asset Risk Engine Validation ---")

rm = RiskManager(max_exposure=0.05, max_open_trades=5, cooldown_bars=0)

cand1 = TradeCandidate(
    candidate_id="c1", symbol="XAUUSD", side=1, scenario_type="liquidity_sweep_reversal",
    entry_time=datetime.now(), entry_price=2000.0, stop_loss=1980.0, take_profit=2050.0,
    rr_target=2.5, zone_id="z1", structure_context={}, session_context={},
    volatility_context={}, score_breakdown={"base": 1.0},
    reasoning_chain=[], rejected_alternatives=[], decision_reason=""
)

# Test 1: Zone Exhausted (touch_count >= 3)
z1 = Zone(id="z1", symbol="XAUUSD", timeframe=Timeframe.H1, zone_type=ZoneType.ORDER_BLOCK,
          origin_type="ob", direction=1, upper_bound=2010, lower_bound=1990, midpoint=2000,
          created_at=datetime.now(), created_index=0, strength=1.0)
z1.touch_count = 3

valid, reason = rm.validate_candidate(cand1, 10, 100000, zone=z1, meta_prob=0.6)
print(f"Test 1 (Zone Exhausted): valid={valid}, reason={reason}")
assert not valid and "ZONE_EXHAUSTED" in reason

# Test 2: Long in Premium
z1.touch_count = 1
valid, reason = rm.validate_candidate(cand1, 10, 100000, zone=z1, fib_zone=1, meta_prob=0.6)
print(f"Test 2 (Long in Premium): valid={valid}, reason={reason}")
assert not valid and "LONG_IN_PREMIUM" in reason

# Test 3: Kelly Sizing Edge too low
valid, reason = rm.validate_candidate(cand1, 10, 100000, zone=z1, fib_zone=-1, meta_prob=0.1)
print(f"Test 3 (Low Kelly Edge): valid={valid}, reason={reason}")
assert not valid and "Edge too low" in reason

# Test 4: Passed
valid, reason = rm.validate_candidate(cand1, 10, 100000, zone=z1, fib_zone=-1, meta_prob=0.8)
print(f"Test 4 (Valid): valid={valid}, reason={reason}")
assert valid

print("ALL PHASE 7 PASSED")
