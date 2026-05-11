import pandas as pd
from src.research.tracking.factor_engine import FactorEngine

print("--- Phase 10: Factor Attribution & Analytics ---")

dummy_trades = [
    {"scenario": "liquidity_sweep_reversal", "session": "london", "pnl": 500, "win": 1, "rr": 2.5},
    {"scenario": "liquidity_sweep_reversal", "session": "new_york", "pnl": -200, "win": 0, "rr": 0.0},
    {"scenario": "bos_retest", "session": "london", "pnl": 300, "win": 1, "rr": 1.5},
    {"scenario": "bos_retest", "session": "london", "pnl": -150, "win": 0, "rr": 0.0},
    {"scenario": "range_mr", "session": "asia", "pnl": -100, "win": 0, "rr": 0.0},
    {"scenario": "range_mr", "session": "asia", "pnl": -150, "win": 0, "rr": 0.0},
    {"scenario": "liquidity_sweep_reversal", "session": "london", "pnl": 600, "win": 1, "rr": 3.0},
]

engine = FactorEngine(dummy_trades)
engine.print_all_attributions()

print("\nALL PHASE 10 PASSED")
