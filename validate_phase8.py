import numpy as np
from datetime import datetime
from src.execution.engine import ExecutionEngine
from src.core.contracts.spec import InstrumentSpec, AssetClass, SessionType
from src.data.contracts import TradeCandidate, ExecutionOrder

print("--- Phase 8: Execution Engine Validation ---")

# Setup dummy spec
gold_spec = InstrumentSpec(
    symbol="XAUUSD",
    asset_class=AssetClass.CFD,
    venue="Exness",
    tick_size=0.01,
    point_value=1.0,
    contract_size=100.0,
    min_lot=0.01,
    lot_step=0.01,
    base_currency="USD",
    leverage_max=500,
    commission_per_lot=7.0,
    spread_base=0.20,
    swap_long=-10.0,
    swap_short=-5.0,
    trading_hours={"mon": ["00:00-23:59"]}
)

engine = ExecutionEngine(specs={"XAUUSD": gold_spec})

# 1. Test Session-aware Spreads
spread_asia = engine.get_realtime_spread("XAUUSD", SessionType.ASIA)
spread_overlap = engine.get_realtime_spread("XAUUSD", SessionType.OVERLAP_LN_NY)
spread_close = engine.get_realtime_spread("XAUUSD", SessionType.CLOSE)

print(f"Spread Asia: {spread_asia:.2f}")
print(f"Spread Overlap: {spread_overlap:.2f}")
print(f"Spread Close: {spread_close:.2f}")

assert spread_asia == 0.20 * 1.5
assert spread_overlap == 0.20 * 0.8
assert spread_close == 0.20 * 5.0

# 2. Test SMC Order Type Decision
cand_sweep = TradeCandidate(
    candidate_id="c1", symbol="XAUUSD", side=1, scenario_type="liquidity_sweep_reversal",
    entry_time=datetime.now(), entry_price=2000.0, stop_loss=1980.0, take_profit=2050.0,
    rr_target=2.5, zone_id="z1", structure_context={}, session_context={},
    volatility_context={}, score_breakdown={}, decision_reason=""
)
cand_fvg = TradeCandidate(
    candidate_id="c2", symbol="XAUUSD", side=1, scenario_type="fvg_mitigation",
    entry_time=datetime.now(), entry_price=2000.0, stop_loss=1980.0, take_profit=2050.0,
    rr_target=2.5, zone_id="z2", structure_context={}, session_context={},
    volatility_context={}, score_breakdown={}, decision_reason=""
)

type_sweep = engine.decide_order_type(cand_sweep)
type_fvg = engine.decide_order_type(cand_fvg)

print(f"Order Type (Sweep): {type_sweep}")
print(f"Order Type (FVG): {type_fvg}")

assert type_sweep == "market"
assert type_fvg == "limit"

# 3. Test Execution and Slippage
order = ExecutionOrder(
    id="o1", symbol="XAUUSD", side="buy", order_type="market",
    price=2000.0, size=1.0, timestamp=datetime.now()
)

# Low vol
fill_low = engine.execute(order, SessionType.LONDON, vol=0.0001)
# High vol
fill_high = engine.execute(order, SessionType.LONDON, vol=0.01)

print(f"Low Vol Slippage: {fill_low.slippage:.4f}, Fill Price: {fill_low.fill_price:.2f}")
print(f"High Vol Slippage: {fill_high.slippage:.4f}, Fill Price: {fill_high.fill_price:.2f}")

assert fill_high.slippage > fill_low.slippage

# 4. Test Partial Fills
fill_thin = engine.execute(order, SessionType.CLOSE, vol=0.01)
print(f"Thin Market Fill Size: {fill_thin.fill_size:.2f} (Partial: {fill_thin.partial})")

print("ALL PHASE 8 PASSED")
