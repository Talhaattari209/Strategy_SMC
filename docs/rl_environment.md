# RL Execution Environment

The Reinforcement Learning agent is restricted to **Execution Optimization**.

## State Vector (10 Dimensions)

The environment provides a snapshot of the current trade state:
1.  **Price Distance**: Relative distance to entry, SL, and TP.
2.  **Zone Proximity**: Current distance to the originating zone boundaries.
3.  **Trade Age**: Time elapsed since signal generation.
4.  **Unrealized PnL**: Current profit/loss in pips or percentage.
5.  **Volatility**: Current ATR or standard deviation.
6.  **Session State**: Time remaining in the current session.
7.  **Trailing Status**: Current distance of trailing stop from entry.
8.  **Drawdown**: Maximum drawdown experienced since entry.

## Action Space

- **HOLD**: Do nothing.
- **ENTER**: Execute the market entry order.
- **PARTIAL**: Close a portion (e.g., 50%) of the position.
- **MOVE_TO_BE**: Move the Stop Loss to the entry price.
- **CLOSE**: Exit the trade immediately.

## Reward Function

The agent is rewarded for:
- **Realized Profit**: Maximizing the final outcome.
- **Execution Efficiency**: Entering at a better price than the rule-engine's theoretical entry.
- **Risk Mitigation**: Closing or moving to BE before a hard stop is hit.
The agent is penalized for:
- **Drawdown**: Taking excessive heat.
- **Time Decay**: Holding for too long with no move.
