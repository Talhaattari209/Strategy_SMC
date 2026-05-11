import pandas as pd
import numpy as np
from typing import List, Dict, Any
from src.research.tracking.metrics import calculate_sharpe

class FactorEngine:
    """
    Phase 10: Performance Tracking & Analytics.
    Tracks performance by SMC scenario, zone type, session, regime, etc.
    """
    def __init__(self, trades_history: List[Dict[str, Any]]):
        self.trades = trades_history

    def get_attribution_table(self, dimension: str = "scenario") -> pd.DataFrame:
        """
        Group trades by the specified dimension and calculate metrics:
        Trades, Win%, Avg RR, Sharpe, Total PnL.
        """
        if not self.trades:
            return pd.DataFrame()
            
        df = pd.DataFrame(self.trades)
        if dimension not in df.columns:
            # Fallback if dimension is missing in trades
            df[dimension] = "unknown"
            
        grouped = df.groupby(dimension)
        
        results = []
        for name, group in grouped:
            trades_count = len(group)
            win_rate = group["win"].mean() if "win" in group.columns else 0.0
            avg_rr = group["rr"].mean() if "rr" in group.columns else 0.0
            total_pnl = group["pnl"].sum() if "pnl" in group.columns else 0.0
            
            # Simple approximation of Sharpe for attribution (assuming each trade is a return)
            # A more robust system would use a time-series equity curve per dimension.
            returns = group["pnl"].values
            sharpe = calculate_sharpe(returns) if len(returns) > 1 else 0.0
            
            # Information Coefficient (mock proxy logic for now)
            # Normally corr(prediction, actual return). Let's proxy with win rate variance.
            ic = float(win_rate - 0.5) * 2.0
            
            results.append({
                "Dimension": name,
                "Trades": trades_count,
                "Win%": f"{win_rate*100:.1f}%",
                "Avg RR": round(avg_rr, 2),
                "Sharpe": round(sharpe, 2),
                "IC": round(ic, 2),
                "Total PnL": round(total_pnl, 2)
            })
            
        df_res = pd.DataFrame(results)
        df_res.set_index("Dimension", inplace=True)
        return df_res

    def print_all_attributions(self):
        print("\n--- SMC Scenario Attribution ---")
        print(self.get_attribution_table("scenario").to_string())
        print("\n--- Session Attribution ---")
        print(self.get_attribution_table("session").to_string())
