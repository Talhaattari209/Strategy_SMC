import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from src.rl.execution_env import ExecutionEnv
from src.rl.bo_optimizer import BayesianOptimizer
from src.rl.models import ParameterSpace
from src.data.contracts import TradeCandidate

print("--- 6A & 6B: ExecutionEnv Upgrade ---")
# Synthetic df
dates = [datetime(2024,1,1) + timedelta(hours=i) for i in range(100)]
df = pd.DataFrame({
    'close': [2000 + i for i in range(100)],
    'high': [2002 + i for i in range(100)],
    'low': [1998 + i for i in range(100)],
    'kalman_velocity': [0.5] * 100,
    'kalman_acceleration': [0.1] * 100,
    'garch_vol_forecast': [0.01] * 100,
    'hurst_exponent': [0.6] * 100
}, index=dates)

cand = TradeCandidate(
    candidate_id="c1", symbol="XAUUSD", side=1, scenario_type="test",
    entry_time=dates[0], entry_price=2000.0, stop_loss=1980.0, take_profit=2050.0,
    rr_target=2.5, zone_id="z1", structure_context={}, session_context={},
    volatility_context={}, score_breakdown={"base": 1.0},
    reasoning_chain=[], rejected_alternatives=[], decision_reason=""
)

env = ExecutionEnv(cand, df)
obs, info = env.reset()
assert len(obs) == 15, f"Expected 15 obs, got {len(obs)}"
print(f"Observation space: {env.observation_space.shape}")
print(f"Action space: {env.action_space.n} actions")

# Enter trade
obs, rew, term, trunc, info = env.step(1)
print(f"After Enter -> Reward: {rew:.4f}, Terminated: {term}")

# Step until TP is hit
while not term:
    obs, rew, term, trunc, info = env.step(0)

print(f"Final step -> Reward: {rew:.4f}, Terminated: {term}")

print("--- 6C: Optuna BO Engine ---")
space = [
    ParameterSpace(name="x", type="float", low=-10, high=10, choices=None),
    ParameterSpace(name="y", type="int", low=0, high=5, choices=None)
]

def obj(params):
    # simple quadratic
    return {"sharpe": -(params["x"] - 2)**2 - (params["y"] - 3)**2}

bo = BayesianOptimizer(space, obj)
res = bo.run(n_trials=10)
print(f"BO Best params: {res.parameters}")
print(f"BO Best value: {res.metrics['sharpe']}")

print("ALL PHASE 6 PASSED")
