import numpy as np
from typing import List, Dict

def calculate_sharpe(returns: np.ndarray, risk_free_rate: float = 0.0) -> float:
    if len(returns) < 2:
        return 0.0
    stdev = np.std(returns)
    if stdev == 0:
        return 0.0
    return float((np.mean(returns) - risk_free_rate) / stdev * np.sqrt(252)) # Annualized

def calculate_max_drawdown(equity_curve: np.ndarray) -> float:
    if len(equity_curve) == 0:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for value in equity_curve:
        if value > peak:
            peak = value
        dd = (peak - value) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    return float(max_dd)

class PerformanceTracker:
    def __init__(self):
        self.equity_history = []
        self.trades_history = []

    def add_trade(self, trade_result: Dict):
        self.trades_history.append(trade_result)
        self.equity_history.append(trade_result.get("pnl", 0.0))

    def get_metrics(self) -> Dict[str, float]:
        returns = np.array(self.equity_history)
        if len(returns) == 0:
            return {"sharpe": 0.0, "max_drawdown": 0.0, "win_rate": 0.0}
        
        return {
            "sharpe": calculate_sharpe(returns),
            "max_drawdown": calculate_max_drawdown(np.cumsum(returns) + 100000),
            "win_rate": float(len([r for r in returns if r > 0]) / len(returns))
        }
