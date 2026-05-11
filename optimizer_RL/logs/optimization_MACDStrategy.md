# Optimization Log: MACDStrategy

## Run started at: 2026-04-27T15:37:42.420364
| Trial | Parameters | Sharpe | PnL | MaxDD% | Status |
|-------|------------|--------|-----|--------|--------|
| 1 | {'fast_length': 17, 'slow_length': 73, 'macd_length': 6} | 0.000 | 188.24 | 0.00% | Success |
| 2 | {'fast_length': 9, 'slow_length': 92, 'macd_length': 30} | 0.000 | 121.19 | 0.00% | Success |
| 3 | {'fast_length': 6, 'slow_length': 31, 'macd_length': 7} | 0.000 | 211.44 | 0.00% | Success |
| 4 | {'fast_length': 12, 'slow_length': 95, 'macd_length': 22} | 0.000 | 121.19 | 0.00% | Success |
| 5 | {'fast_length': 12, 'slow_length': 58, 'macd_length': 8} | 0.000 | 193.09 | 0.00% | Success |

## Run started at: 2026-04-27T15:37:50.302688
| Trial | Parameters | Sharpe | PnL | MaxDD% | Status |
|-------|------------|--------|-----|--------|--------|
| 6 | {'fast_length': 24, 'slow_length': 52, 'macd_length': 28} | 0.000 | 121.19 | 0.00% | Success |
| 7 | {'fast_length': 30, 'slow_length': 93, 'macd_length': 7} | 0.000 | 136.02 | 0.00% | Success |
| 8 | {'fast_length': 15, 'slow_length': 39, 'macd_length': 17} | 0.000 | 208.58 | 0.00% | Success |
| 9 | {'fast_length': 12, 'slow_length': 67, 'macd_length': 17} | 0.000 | 121.19 | 0.00% | Success |
| 10 | {'fast_length': 19, 'slow_length': 98, 'macd_length': 16} | 0.000 | 121.19 | 0.00% | Success |

## FULL PIPELINE RUN - 2026-04-27T22:28:59.591886
Best Static Params: {'fast_length': 17, 'slow_length': 73, 'macd_length': 6}
Train Sharpe: 0.000
Test Sharpe: 0.000
Robustness Score: 0.000
RL Policy: optimizer_RL/models/rl_policy.zip

### Summary of Steps:
- Split data into 80% Train, 20% Test.
- Ran BO on Train data (30 trials).
- Trained ML Scorer (RandomForest) on BO results.
- Trained RL Policy (PPO) on best static params.
- Verified performance on unseen Test data.

## FULL 3-WAY PIPELINE RUN - 2026-04-28T15:27:49.796735
Best Static Params: {'fast_length': 17, 'slow_length': 73, 'macd_length': 6}
Train Sharpe: 0.000
Test Sharpe: 0.000
Live Sharpe: 0.000
Live Trading Log: optimizer_RL/logs/live_trading_MACDStrategy.md
