import logging
import numpy as np
from typing import List, Dict, Any, Callable
from .models import ParameterSpace, OptimizationResult

try:
    import optuna
except ImportError:
    optuna = None

logger = logging.getLogger(__name__)

class BayesianOptimizer:
    """
    Handles static parameter optimization using Optuna (TPE search).
    Finds optimal static SMC parameters before handing off to ML/RL layers.
    """
    
    def __init__(self, search_space: List[ParameterSpace], objective_func: Callable):
        self.search_space = search_space
        self.objective_func = objective_func
        self.best_params = None
        self.best_score = -float('inf')
        self.trials = []
        
        if optuna is None:
            logger.warning("Optuna not installed. Falling back to random search.")

    def run(self, n_trials: int = 50, offset: int = 0) -> OptimizationResult:
        """
        Runs the optimization process using Optuna if available, else fallback.
        """
        logger.info(f"Starting Bayesian Optimization with {n_trials} trials.")
        
        if optuna is None:
            return self._fallback_random_search(n_trials, offset)
            
        study = optuna.create_study(direction="maximize")
        
        def wrapper_objective(trial):
            params = {}
            for p in self.search_space:
                if p.type == 'int':
                    params[p.name] = trial.suggest_int(p.name, int(p.low), int(p.high))
                elif p.type == 'float':
                    params[p.name] = trial.suggest_float(p.name, p.low, p.high)
                elif p.choices:
                    params[p.name] = trial.suggest_categorical(p.name, p.choices)
                    
            metrics = self.objective_func(params)
            score = metrics.get("sharpe", 0.0)
            
            # Store trial result for later use by ML Scorer
            trial_result = OptimizationResult(
                parameters=params,
                metrics=metrics,
                regime="unknown",
                robustness_score=0.0
            )
            self.trials.append(trial_result)
            return score

        study.optimize(wrapper_objective, n_trials=n_trials)
        
        self.best_score = study.best_value
        self.best_params = study.best_params
        
        logger.info(f"Optimization finished. Best score: {self.best_score}")
        return self.get_best_result()

    def _fallback_random_search(self, n_trials: int, offset: int) -> OptimizationResult:
        import random
        rng = random.Random(offset)
        
        for i in range(n_trials):
            params = {}
            for p in self.search_space:
                if p.type == 'int':
                    params[p.name] = rng.randint(int(p.low), int(p.high))
                elif p.type == 'float':
                    params[p.name] = rng.uniform(p.low, p.high)
                elif p.choices:
                    params[p.name] = rng.choice(p.choices)
                    
            metrics = self.objective_func(params)
            score = metrics.get("sharpe", 0.0)
            
            trial_result = OptimizationResult(
                parameters=params,
                metrics=metrics,
                regime="unknown",
                robustness_score=0.0
            )
            self.trials.append(trial_result)
            
            if score > self.best_score:
                self.best_score = score
                self.best_params = params
                logger.info(f"New best score: {self.best_score} with params: {params}")

        return self.get_best_result()

    def get_best_result(self) -> OptimizationResult:
        if not self.trials:
            raise ValueError("No trials have been run yet.")
        best = max(self.trials, key=lambda x: x.metrics.get("sharpe", 0.0))
        return best
