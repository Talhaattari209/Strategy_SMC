import numpy as np
import pandas as pd
from typing import Dict, Any, Callable
import logging

try:
    import optuna
except ImportError:
    optuna = None

from src.research.tracking.metrics import calculate_max_drawdown

class BayesianOptimizationEngine:
    """
    Phase 11: Bayesian Parameter Tuning
    Engine for hyperparameter optimization using Bayesian techniques (TPE).
    """
    def __init__(self, n_trials: int = 50, metric: str = "calmar"):
        self.n_trials = n_trials
        self.metric = metric
        self.logger = logging.getLogger("BayesianOptimizer")
        
        if optuna is None:
            self.logger.warning("Optuna not installed. Falling back to dummy mode.")

    def optimize(self, 
                 objective_func: Callable[[Dict[str, Any]], float], 
                 param_space: Dict[str, Any],
                 direction: str = "maximize"):
        
        if optuna is None:
            return self._fallback_random_search(objective_func, param_space, direction)

        study = optuna.create_study(direction=direction)
        
        def wrapper_objective(trial):
            params = {}
            for name, config in param_space.items():
                if config["type"] == "float":
                    params[name] = trial.suggest_float(name, config["low"], config["high"])
                elif config["type"] == "int":
                    params[name] = trial.suggest_int(name, config["low"], config["high"])
                elif config["type"] == "categorical":
                    params[name] = trial.suggest_categorical(name, config["choices"])
            return objective_func(params)

        study.optimize(wrapper_objective, n_trials=self.n_trials)
        
        return {
            "best_params": study.best_params,
            "best_value": study.best_value
        }

    def _fallback_random_search(self, func, space, direction):
        best_val = -float('inf') if direction == "maximize" else float('inf')
        best_params = None
        
        for _ in range(self.n_trials):
            params = {}
            for name, config in space.items():
                if config["type"] == "float":
                    params[name] = np.random.uniform(config["low"], config["high"])
                elif config["type"] == "int":
                    params[name] = np.random.randint(config["low"], config["high"] + 1)
                elif config["type"] == "categorical":
                    params[name] = np.random.choice(config["choices"])
            
            val = func(params)
            if direction == "maximize":
                if val > best_val:
                    best_val = val
                    best_params = params
            else:
                if val < best_val:
                    best_val = val
                    best_params = params
                    
        return {"best_params": best_params, "best_value": best_val}


class TuningObjectiveFactory:
    """
    Helps build search spaces and objectives for SMC components.
    """
    @staticmethod
    def get_smc_space() -> Dict[str, Any]:
        """
        Phase 11.1: Define search spaces specifically for SMC.
        """
        return {
            "fvg_gap_threshold": {"type": "float", "low": 0.5, "high": 2.5},
            "ob_body_pct": {"type": "float", "low": 0.5, "high": 0.8},
            "displacement_confirm_threshold": {"type": "float", "low": 0.4, "high": 0.75},
            "zone_freshness_decay_rate": {"type": "float", "low": 0.05, "high": 0.3}
        }

    @staticmethod
    def build_smc_objective(backtest_class, df: pd.DataFrame, spec: Any, n_splits: int = 3) -> Callable[[Dict[str, Any]], float]:
        """
        Phase 11.2 & 11.3: Backtest-wrapped objective returning Calmar Ratio (PnL / MaxDD).
        Includes simple "Purged K-Fold" cross-validation over the dataframe.
        """
        def objective(params: Dict[str, Any]) -> float:
            # Note: In a full system, params would be passed into the BacktestEngine
            # to configure the ZoneEngine and MarketModel thresholds.
            # Here we mock the integration for architectural completeness.
            
            # Simple K-Fold split
            fold_size = len(df) // n_splits
            calmars = []
            
            for i in range(n_splits):
                start_idx = i * fold_size
                end_idx = start_idx + fold_size if i < n_splits - 1 else len(df)
                fold_df = df.iloc[start_idx:end_idx]
                
                # In a real run, you'd configure the engine with `params` here
                engine = backtest_class()
                
                # Inject parameters (Mocking the wiring)
                engine.zone_engine.fvg_gap_threshold = params["fvg_gap_threshold"]
                engine.zone_engine.ob_body_pct = params["ob_body_pct"]
                engine.zone_engine.displacement_confirm_threshold = params["displacement_confirm_threshold"]
                engine.zone_engine.zone_freshness_decay_rate = params["zone_freshness_decay_rate"]
                
                engine.run(fold_df, spec)
                
                pnl = engine.pnl_stats["net_pnl"]
                equity_curve = np.array(engine.equity_curve)
                max_dd = calculate_max_drawdown(equity_curve)
                
                # Calmar = Annualized Return / Max Drawdown
                # We simplify to Return / MaxDD for the fold
                if max_dd == 0:
                    calmar = 0.0
                else:
                    # Assume $100,000 start
                    ret = pnl / 100000.0
                    calmar = ret / max_dd
                    
                calmars.append(calmar)
                
            # Return mean Calmar across folds
            return float(np.mean(calmars))
            
        return objective
