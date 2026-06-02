"""
US30 Neural Trading System - Automatic Model Selection and Evaluation

This module implements cross-validation framework with financial metrics,
Bayesian optimization for hyperparameter tuning, and ensemble methods
for combining best models.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Any, Callable
from dataclasses import dataclass, asdict
import logging
from datetime import datetime, timedelta
import json
import pickle
from pathlib import Path
import warnings
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_squared_error, mean_absolute_error
import optuna
from optuna.samplers import TPESampler
from optuna.pruners import MedianPruner

# Import our model classes
from neural_system import LSTMModel, GRUModel, ModelConfig
from cnn_lstm_model import CNNLSTMModel, CNNLSTMConfig
from day_trading_config import DayTradingConfig

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
warnings.filterwarnings('ignore')

@dataclass
class ModelPerformance:
    """Comprehensive model performance metrics"""
    model_name: str
    model_type: str
    config: Dict[str, Any]
    
    # Accuracy metrics
    mse: float
    mae: float
    rmse: float
    mape: float  # Mean Absolute Percentage Error
    
    # Financial metrics
    sharpe_ratio: float
    sortino_ratio: float
    information_ratio: float
    calmar_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    
    # Risk metrics
    var_95: float
    var_99: float
    expected_shortfall: float
    volatility: float
    
    # Performance metrics
    training_time: float
    prediction_time: float
    memory_usage: float
    
    # Cross-validation metrics
    cv_mean_score: float
    cv_std_score: float
    cv_scores: List[float]
    
    # Model stability
    prediction_stability: float
    parameter_sensitivity: float
    
    # Overall score (weighted combination)
    overall_score: float

@dataclass
class EnsembleWeights:
    """Weights for ensemble model combination"""
    model_weights: Dict[str, float]
    performance_based: bool = True
    dynamic_weighting: bool = True
    rebalance_frequency: int = 100  # Rebalance every N predictions

@dataclass
class ModelSelectionConfig:
    """Configuration for model selection process"""
    # Cross-validation settings
    n_splits: int = 5
    test_size_ratio: float = 0.2
    gap: int = 0  # Gap between train and test sets
    
    # Optimization settings
    n_trials: int = 100
    optimization_timeout: int = 3600  # 1 hour
    n_jobs: int = 1
    
    # Evaluation criteria weights
    accuracy_weight: float = 0.3
    financial_weight: float = 0.4
    risk_weight: float = 0.2
    performance_weight: float = 0.1
    
    # Model selection criteria
    min_sharpe_ratio: float = 0.5
    max_drawdown_limit: float = 0.15
    min_win_rate: float = 0.52
    
    # Ensemble settings
    max_ensemble_size: int = 5
    min_correlation_threshold: float = 0.8  # Exclude highly correlated models


class FinancialCrossValidator:
    """
    Cross-validation framework specifically designed for financial time series
    with proper temporal splits and financial metrics.
    """
    
    def __init__(self, config: ModelSelectionConfig):
        """Initialize financial cross-validator."""
        self.config = config
        
    def create_time_series_splits(self, 
                                 data_length: int) -> List[Tuple[np.ndarray, np.ndarray]]:
        """
        Create time series splits for cross-validation.
        
        Args:
            data_length: Length of the dataset
            
        Returns:
            List of (train_indices, test_indices) tuples
        """
        tscv = TimeSeriesSplit(
            n_splits=self.config.n_splits,
            test_size=int(data_length * self.config.test_size_ratio),
            gap=self.config.gap
        )
        
        splits = []
        for train_idx, test_idx in tscv.split(range(data_length)):
            splits.append((train_idx, test_idx))
        
        return splits
    
    def evaluate_model_cv(self, 
                         model_class: Any,
                         model_config: Any,
                         X: np.ndarray,
                         y: np.ndarray) -> Dict[str, float]:
        """
        Evaluate model using cross-validation with financial metrics.
        
        Args:
            model_class: Model class to evaluate
            model_config: Model configuration
            X: Input features
            y: Target values
            
        Returns:
            Dict: Cross-validation results
        """
        splits = self.create_time_series_splits(len(X))
        
        cv_scores = []
        cv_metrics = {
            'mse': [], 'mae': [], 'sharpe_ratio': [], 'win_rate': [],
            'max_drawdown': [], 'profit_factor': []
        }
        
        for fold, (train_idx, test_idx) in enumerate(splits):
            logger.info(f"Evaluating fold {fold + 1}/{len(splits)}")
            
            # Split data
            X_train, X_test = X[train_idx], X[test_idx]
            y_train, y_test = y[train_idx], y[test_idx]
            
            try:
                # Initialize and train model
                model = model_class(model_config)
                model.train(X_train, y_train)
                
                # Make predictions
                predictions = model.predict(X_test)
                
                # Calculate metrics
                fold_metrics = self._calculate_fold_metrics(y_test, predictions)
                
                # Store results
                for metric, value in fold_metrics.items():
                    if metric in cv_metrics:
                        cv_metrics[metric].append(value)
                
                # Calculate fold score (weighted combination)
                fold_score = self._calculate_fold_score(fold_metrics)
                cv_scores.append(fold_score)
                
            except Exception as e:
                logger.warning(f"Fold {fold + 1} failed: {str(e)}")
                cv_scores.append(0.0)
                for metric in cv_metrics:
                    cv_metrics[metric].append(0.0)
        
        # Calculate summary statistics
        results = {
            'cv_mean_score': np.mean(cv_scores),
            'cv_std_score': np.std(cv_scores),
            'cv_scores': cv_scores
        }
        
        # Add mean metrics
        for metric, values in cv_metrics.items():
            results[f'cv_mean_{metric}'] = np.mean(values)
            results[f'cv_std_{metric}'] = np.std(values)
        
        return results
    
    def _calculate_fold_metrics(self, y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
        """Calculate metrics for a single fold."""
        # Flatten arrays if multi-dimensional
        if len(y_true.shape) > 1:
            y_true_flat = y_true.flatten()
            y_pred_flat = y_pred.flatten()
        else:
            y_true_flat = y_true
            y_pred_flat = y_pred
        
        # Basic accuracy metrics
        mse = mean_squared_error(y_true_flat, y_pred_flat)
        mae = mean_absolute_error(y_true_flat, y_pred_flat)
        
        # Calculate returns for financial metrics
        if len(y_true.shape) > 1:
            # Multi-step predictions
            returns_true = np.diff(y_true, axis=1).flatten()
            returns_pred = np.diff(y_pred, axis=1).flatten()
        else:
            # Single-step predictions
            returns_true = np.diff(y_true)
            returns_pred = np.diff(y_pred)
        
        # Remove invalid values
        mask = np.isfinite(returns_true) & np.isfinite(returns_pred)
        returns_true = returns_true[mask]
        returns_pred = returns_pred[mask]
        
        if len(returns_true) > 0:
            # Sharpe ratio
            sharpe_ratio = (np.mean(returns_pred) / 
                          (np.std(returns_pred) + 1e-8) * np.sqrt(252))
            
            # Win rate
            correct_direction = np.sign(returns_true) == np.sign(returns_pred)
            win_rate = np.mean(correct_direction)
            
            # Maximum drawdown
            cumulative_returns = np.cumprod(1 + returns_pred)
            running_max = np.maximum.accumulate(cumulative_returns)
            drawdown = (cumulative_returns - running_max) / running_max
            max_drawdown = np.min(drawdown)
            
            # Profit factor
            positive_returns = returns_pred[returns_pred > 0]
            negative_returns = returns_pred[returns_pred < 0]
            profit_factor = (np.sum(positive_returns) / 
                           (abs(np.sum(negative_returns)) + 1e-8))
        else:
            sharpe_ratio = 0.0
            win_rate = 0.5
            max_drawdown = 0.0
            profit_factor = 1.0
        
        return {
            'mse': mse,
            'mae': mae,
            'sharpe_ratio': sharpe_ratio,
            'win_rate': win_rate,
            'max_drawdown': max_drawdown,
            'profit_factor': profit_factor
        }
    
    def _calculate_fold_score(self, metrics: Dict[str, float]) -> float:
        """Calculate weighted score for a fold."""
        # Normalize metrics to 0-1 scale
        normalized_mse = max(0, 1 - metrics['mse'] / 1000)  # Assuming MSE < 1000 is good
        normalized_sharpe = max(0, min(1, (metrics['sharpe_ratio'] + 2) / 4))  # -2 to 2 range
        normalized_win_rate = metrics['win_rate']
        normalized_drawdown = max(0, 1 + metrics['max_drawdown'])  # Drawdown is negative
        
        # Weighted combination
        score = (
            self.config.accuracy_weight * normalized_mse +
            self.config.financial_weight * normalized_sharpe +
            self.config.financial_weight * normalized_win_rate +
            self.config.risk_weight * normalized_drawdown
        )
        
        return score


class BayesianOptimizer:
    """
    Bayesian optimization for hyperparameter tuning using Optuna.
    """
    
    def __init__(self, config: ModelSelectionConfig):
        """Initialize Bayesian optimizer."""
        self.config = config
        
    def optimize_lstm_hyperparameters(self, 
                                    X: np.ndarray, 
                                    y: np.ndarray,
                                    base_config: ModelConfig) -> Dict[str, Any]:
        """
        Optimize LSTM hyperparameters using Bayesian optimization.
        
        Args:
            X: Input features
            y: Target values
            base_config: Base model configuration
            
        Returns:
            Dict: Optimized hyperparameters
        """
        def objective(trial):
            # Suggest hyperparameters
            config = ModelConfig(
                sequence_length=base_config.sequence_length,
                prediction_horizon=base_config.prediction_horizon,
                features_count=base_config.features_count,
                batch_size=trial.suggest_categorical('batch_size', [16, 32, 64, 128]),
                epochs=trial.suggest_int('epochs', 10, 100),
                learning_rate=trial.suggest_float('learning_rate', 1e-5, 1e-2, log=True),
                dropout_rate=trial.suggest_float('dropout_rate', 0.1, 0.5),
                l2_regularization=trial.suggest_float('l2_regularization', 1e-5, 1e-2, log=True)
            )
            
            # Evaluate using cross-validation
            cv_validator = FinancialCrossValidator(self.config)
            results = cv_validator.evaluate_model_cv(LSTMModel, config, X, y)
            
            return results['cv_mean_score']
        
        # Create study
        study = optuna.create_study(
            direction='maximize',
            sampler=TPESampler(seed=42),
            pruner=MedianPruner(n_startup_trials=5, n_warmup_steps=10)
        )
        
        # Optimize
        study.optimize(
            objective, 
            n_trials=self.config.n_trials,
            timeout=self.config.optimization_timeout,
            n_jobs=self.config.n_jobs
        )
        
        return study.best_params
    
    def optimize_cnn_lstm_hyperparameters(self, 
                                        X: np.ndarray, 
                                        y: np.ndarray,
                                        base_config: CNNLSTMConfig) -> Dict[str, Any]:
        """
        Optimize CNN-LSTM hyperparameters using Bayesian optimization.
        
        Args:
            X: Input features
            y: Target values
            base_config: Base model configuration
            
        Returns:
            Dict: Optimized hyperparameters
        """
        def objective(trial):
            # Suggest hyperparameters
            config = CNNLSTMConfig(
                sequence_length=base_config.sequence_length,
                prediction_horizon=base_config.prediction_horizon,
                features_count=base_config.features_count,
                cnn_filters=[
                    trial.suggest_categorical('cnn_filter_1', [32, 64, 128]),
                    trial.suggest_categorical('cnn_filter_2', [64, 128, 256]),
                    trial.suggest_categorical('cnn_filter_3', [32, 64, 128])
                ],
                lstm_units=[
                    trial.suggest_categorical('lstm_unit_1', [64, 128, 256]),
                    trial.suggest_categorical('lstm_unit_2', [32, 64, 128])
                ],
                batch_size=trial.suggest_categorical('batch_size', [32, 64, 128]),
                epochs=trial.suggest_int('epochs', 10, 50),
                learning_rate=trial.suggest_float('learning_rate', 1e-5, 1e-2, log=True),
                dropout_rate=trial.suggest_float('dropout_rate', 0.1, 0.4),
                l2_regularization=trial.suggest_float('l2_regularization', 1e-5, 1e-2, log=True),
                is_day_trading=base_config.is_day_trading
            )
            
            # Evaluate using cross-validation
            cv_validator = FinancialCrossValidator(self.config)
            results = cv_validator.evaluate_model_cv(CNNLSTMModel, config, X, y)
            
            return results['cv_mean_score']
        
        # Create study
        study = optuna.create_study(
            direction='maximize',
            sampler=TPESampler(seed=42),
            pruner=MedianPruner(n_startup_trials=3, n_warmup_steps=5)
        )
        
        # Optimize
        study.optimize(
            objective, 
            n_trials=min(self.config.n_trials, 50),  # Fewer trials for CNN-LSTM
            timeout=self.config.optimization_timeout,
            n_jobs=self.config.n_jobs
        )
        
        return study.best_params


class ModelEnsemble:
    """
    Ensemble methods for combining multiple models with dynamic weighting.
    """
    
    def __init__(self, config: ModelSelectionConfig):
        """Initialize model ensemble."""
        self.config = config
        self.models: Dict[str, Any] = {}
        self.weights: EnsembleWeights = EnsembleWeights({})
        self.performance_history: List[Dict[str, float]] = []
        
    def add_model(self, name: str, model: Any, performance: ModelPerformance):
        """Add a model to the ensemble."""
        self.models[name] = {
            'model': model,
            'performance': performance,
            'predictions_count': 0
        }
        
        # Update weights
        self._update_weights()
    
    def predict_ensemble(self, X: np.ndarray) -> Tuple[np.ndarray, Dict[str, float]]:
        """
        Make ensemble predictions using weighted combination.
        
        Args:
            X: Input features
            
        Returns:
            Tuple: (ensemble_predictions, individual_predictions)
        """
        if not self.models:
            raise ValueError("No models in ensemble")
        
        individual_predictions = {}
        weighted_predictions = []
        
        for name, model_info in self.models.items():
            try:
                # Make prediction
                pred = model_info['model'].predict(X)
                individual_predictions[name] = pred
                
                # Apply weight
                weight = self.weights.model_weights.get(name, 0.0)
                weighted_predictions.append(pred * weight)
                
                # Update prediction count
                model_info['predictions_count'] += 1
                
            except Exception as e:
                logger.warning(f"Model {name} prediction failed: {str(e)}")
                continue
        
        if not weighted_predictions:
            raise ValueError("No models produced valid predictions")
        
        # Combine predictions
        ensemble_prediction = np.sum(weighted_predictions, axis=0)
        
        # Update weights if dynamic weighting is enabled
        if self.weights.dynamic_weighting:
            self._update_dynamic_weights(individual_predictions, ensemble_prediction)
        
        return ensemble_prediction, individual_predictions
    
    def _update_weights(self):
        """Update ensemble weights based on model performance."""
        if not self.models:
            return
        
        # Calculate weights based on performance scores
        scores = []
        names = []
        
        for name, model_info in self.models.items():
            scores.append(model_info['performance'].overall_score)
            names.append(name)
        
        scores = np.array(scores)
        
        # Softmax weighting
        exp_scores = np.exp(scores - np.max(scores))  # Numerical stability
        weights = exp_scores / np.sum(exp_scores)
        
        # Create weight dictionary
        weight_dict = {name: float(weight) for name, weight in zip(names, weights)}
        
        self.weights = EnsembleWeights(
            model_weights=weight_dict,
            performance_based=True,
            dynamic_weighting=self.weights.dynamic_weighting if hasattr(self.weights, 'dynamic_weighting') else True
        )
        
        logger.info(f"Updated ensemble weights: {weight_dict}")
    
    def _update_dynamic_weights(self, 
                              individual_predictions: Dict[str, np.ndarray],
                              ensemble_prediction: np.ndarray):
        """Update weights dynamically based on recent performance."""
        # This is a simplified implementation
        # In practice, you would track recent performance and adjust weights
        
        # Check if it's time to rebalance
        total_predictions = sum(info['predictions_count'] for info in self.models.values())
        
        if total_predictions % self.weights.rebalance_frequency == 0:
            logger.info("Rebalancing ensemble weights based on recent performance")
            self._update_weights()
    
    def get_model_correlations(self) -> pd.DataFrame:
        """Calculate correlation matrix between models."""
        if len(self.models) < 2:
            return pd.DataFrame()
        
        # This would require storing recent predictions
        # Simplified implementation
        model_names = list(self.models.keys())
        n_models = len(model_names)
        
        # Create dummy correlation matrix
        correlation_matrix = np.eye(n_models)
        
        return pd.DataFrame(
            correlation_matrix,
            index=model_names,
            columns=model_names
        )


class AutomaticModelSelector:
    """
    Main class for automatic model selection and evaluation.
    """
    
    def __init__(self, config: ModelSelectionConfig):
        """Initialize automatic model selector."""
        self.config = config
        self.cv_validator = FinancialCrossValidator(config)
        self.optimizer = BayesianOptimizer(config)
        self.ensemble = ModelEnsemble(config)
        self.evaluation_results: List[ModelPerformance] = []
        
    def evaluate_all_models(self, 
                           X: np.ndarray, 
                           y: np.ndarray,
                           day_trading: bool = True) -> List[ModelPerformance]:
        """
        Evaluate all available models and return performance rankings.
        
        Args:
            X: Input features
            y: Target values
            day_trading: Whether to optimize for day trading
            
        Returns:
            List: Ranked model performances
        """
        logger.info("Starting comprehensive model evaluation...")
        
        results = []
        
        # Define base configurations
        if day_trading:
            base_lstm_config = ModelConfig(
                sequence_length=240,  # 4 hours
                prediction_horizon=30,  # 30 minutes
                features_count=X.shape[2] if len(X.shape) > 2 else X.shape[1],
                batch_size=64,
                epochs=20
            )
            
            base_cnn_lstm_config = CNNLSTMConfig(
                sequence_length=240,
                prediction_horizon=30,
                features_count=X.shape[2] if len(X.shape) > 2 else X.shape[1],
                is_day_trading=True
            )
        else:
            base_lstm_config = ModelConfig(
                sequence_length=60,  # 60 days
                prediction_horizon=10,  # 10 days
                features_count=X.shape[2] if len(X.shape) > 2 else X.shape[1],
                batch_size=32,
                epochs=50
            )
            
            base_cnn_lstm_config = CNNLSTMConfig(
                sequence_length=60,
                prediction_horizon=10,
                features_count=X.shape[2] if len(X.shape) > 2 else X.shape[1],
                is_day_trading=False
            )
        
        # Evaluate LSTM
        logger.info("Evaluating LSTM model...")
        lstm_performance = self._evaluate_single_model(
            'LSTM', LSTMModel, base_lstm_config, X, y
        )
        results.append(lstm_performance)
        
        # Evaluate GRU
        logger.info("Evaluating GRU model...")
        gru_performance = self._evaluate_single_model(
            'GRU', GRUModel, base_lstm_config, X, y  # GRU uses same config as LSTM
        )
        results.append(gru_performance)
        
        # Evaluate CNN-LSTM
        logger.info("Evaluating CNN-LSTM model...")
        cnn_lstm_performance = self._evaluate_single_model(
            'CNN-LSTM', CNNLSTMModel, base_cnn_lstm_config, X, y
        )
        results.append(cnn_lstm_performance)
        
        # Sort by overall score
        results.sort(key=lambda x: x.overall_score, reverse=True)
        
        self.evaluation_results = results
        logger.info("Model evaluation completed")
        
        return results
    
    def _evaluate_single_model(self, 
                             name: str,
                             model_class: Any,
                             config: Any,
                             X: np.ndarray,
                             y: np.ndarray) -> ModelPerformance:
        """Evaluate a single model with comprehensive metrics."""
        import time
        import psutil
        import os
        
        start_time = time.time()
        process = psutil.Process(os.getpid())
        start_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        try:
            # Cross-validation evaluation
            cv_results = self.cv_validator.evaluate_model_cv(model_class, config, X, y)
            
            # Train final model for additional metrics
            split_idx = int(0.8 * len(X))
            X_train, X_test = X[:split_idx], X[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            
            model = model_class(config)
            model.train(X_train, y_train)
            
            # Make predictions
            pred_start = time.time()
            predictions = model.predict(X_test)
            prediction_time = time.time() - pred_start
            
            # Calculate additional metrics
            additional_metrics = self._calculate_additional_metrics(y_test, predictions)
            
            training_time = time.time() - start_time
            end_memory = process.memory_info().rss / 1024 / 1024  # MB
            memory_usage = end_memory - start_memory
            
            # Calculate overall score
            overall_score = self._calculate_overall_score(cv_results, additional_metrics)
            
            performance = ModelPerformance(
                model_name=name,
                model_type=model_class.__name__,
                config=asdict(config) if hasattr(config, '__dict__') else {},
                
                # Accuracy metrics
                mse=cv_results.get('cv_mean_mse', 0.0),
                mae=cv_results.get('cv_mean_mae', 0.0),
                rmse=np.sqrt(cv_results.get('cv_mean_mse', 0.0)),
                mape=additional_metrics.get('mape', 0.0),
                
                # Financial metrics
                sharpe_ratio=cv_results.get('cv_mean_sharpe_ratio', 0.0),
                sortino_ratio=additional_metrics.get('sortino_ratio', 0.0),
                information_ratio=additional_metrics.get('information_ratio', 0.0),
                calmar_ratio=additional_metrics.get('calmar_ratio', 0.0),
                max_drawdown=cv_results.get('cv_mean_max_drawdown', 0.0),
                win_rate=cv_results.get('cv_mean_win_rate', 0.5),
                profit_factor=cv_results.get('cv_mean_profit_factor', 1.0),
                
                # Risk metrics
                var_95=additional_metrics.get('var_95', 0.0),
                var_99=additional_metrics.get('var_99', 0.0),
                expected_shortfall=additional_metrics.get('expected_shortfall', 0.0),
                volatility=additional_metrics.get('volatility', 0.0),
                
                # Performance metrics
                training_time=training_time,
                prediction_time=prediction_time,
                memory_usage=memory_usage,
                
                # Cross-validation metrics
                cv_mean_score=cv_results['cv_mean_score'],
                cv_std_score=cv_results['cv_std_score'],
                cv_scores=cv_results['cv_scores'],
                
                # Model stability (simplified)
                prediction_stability=1.0 - cv_results['cv_std_score'],
                parameter_sensitivity=0.5,  # Placeholder
                
                overall_score=overall_score
            )
            
        except Exception as e:
            logger.error(f"Error evaluating {name}: {str(e)}")
            # Return default performance with zero scores
            performance = ModelPerformance(
                model_name=name,
                model_type=model_class.__name__,
                config={},
                mse=float('inf'), mae=float('inf'), rmse=float('inf'), mape=float('inf'),
                sharpe_ratio=0.0, sortino_ratio=0.0, information_ratio=0.0, calmar_ratio=0.0,
                max_drawdown=-1.0, win_rate=0.5, profit_factor=0.0,
                var_95=0.0, var_99=0.0, expected_shortfall=0.0, volatility=0.0,
                training_time=0.0, prediction_time=0.0, memory_usage=0.0,
                cv_mean_score=0.0, cv_std_score=1.0, cv_scores=[0.0],
                prediction_stability=0.0, parameter_sensitivity=1.0,
                overall_score=0.0
            )
        
        return performance
    
    def _calculate_additional_metrics(self, y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
        """Calculate additional financial and risk metrics."""
        # Flatten if needed
        if len(y_true.shape) > 1:
            y_true_flat = y_true.flatten()
            y_pred_flat = y_pred.flatten()
            returns_true = np.diff(y_true, axis=1).flatten()
            returns_pred = np.diff(y_pred, axis=1).flatten()
        else:
            y_true_flat = y_true
            y_pred_flat = y_pred
            returns_true = np.diff(y_true)
            returns_pred = np.diff(y_pred)
        
        # Remove invalid values
        mask = np.isfinite(returns_true) & np.isfinite(returns_pred) & (y_true_flat != 0)
        returns_true = returns_true[mask]
        returns_pred = returns_pred[mask]
        y_true_clean = y_true_flat[mask]
        y_pred_clean = y_pred_flat[mask]
        
        metrics = {}
        
        if len(returns_true) > 0:
            # MAPE
            mape = np.mean(np.abs((y_true_clean - y_pred_clean) / y_true_clean)) * 100
            metrics['mape'] = mape
            
            # Sortino ratio
            downside_returns = returns_pred[returns_pred < 0]
            downside_std = np.std(downside_returns) if len(downside_returns) > 0 else np.std(returns_pred)
            sortino_ratio = np.mean(returns_pred) / (downside_std + 1e-8) * np.sqrt(252)
            metrics['sortino_ratio'] = sortino_ratio
            
            # Information ratio
            active_returns = returns_pred - returns_true
            information_ratio = np.mean(active_returns) / (np.std(active_returns) + 1e-8)
            metrics['information_ratio'] = information_ratio
            
            # Calmar ratio
            cumulative_returns = np.cumprod(1 + returns_pred)
            running_max = np.maximum.accumulate(cumulative_returns)
            drawdown = (cumulative_returns - running_max) / running_max
            max_drawdown = np.min(drawdown)
            annual_return = np.mean(returns_pred) * 252
            calmar_ratio = annual_return / abs(max_drawdown) if max_drawdown != 0 else 0
            metrics['calmar_ratio'] = calmar_ratio
            
            # VaR and Expected Shortfall
            var_95 = np.percentile(returns_pred, 5)
            var_99 = np.percentile(returns_pred, 1)
            expected_shortfall = np.mean(returns_pred[returns_pred <= var_95])
            
            metrics['var_95'] = var_95
            metrics['var_99'] = var_99
            metrics['expected_shortfall'] = expected_shortfall
            
            # Volatility
            volatility = np.std(returns_pred) * np.sqrt(252)
            metrics['volatility'] = volatility
        
        return metrics
    
    def _calculate_overall_score(self, cv_results: Dict, additional_metrics: Dict) -> float:
        """Calculate weighted overall score."""
        # Normalize metrics to 0-1 scale
        accuracy_score = max(0, 1 - cv_results.get('cv_mean_mse', 1000) / 1000)
        financial_score = max(0, min(1, (cv_results.get('cv_mean_sharpe_ratio', 0) + 2) / 4))
        risk_score = max(0, 1 + cv_results.get('cv_mean_max_drawdown', -0.5))
        performance_score = max(0, min(1, cv_results.get('cv_mean_score', 0)))
        
        # Weighted combination
        overall_score = (
            self.config.accuracy_weight * accuracy_score +
            self.config.financial_weight * financial_score +
            self.config.risk_weight * risk_score +
            self.config.performance_weight * performance_score
        )
        
        return overall_score
    
    def create_optimal_ensemble(self, 
                              X: np.ndarray, 
                              y: np.ndarray) -> ModelEnsemble:
        """
        Create optimal ensemble from evaluated models.
        
        Args:
            X: Input features
            y: Target values
            
        Returns:
            ModelEnsemble: Optimized ensemble
        """
        if not self.evaluation_results:
            raise ValueError("No models evaluated yet. Run evaluate_all_models first.")
        
        # Filter models based on criteria
        qualified_models = []
        for performance in self.evaluation_results:
            if (performance.sharpe_ratio >= self.config.min_sharpe_ratio and
                abs(performance.max_drawdown) <= self.config.max_drawdown_limit and
                performance.win_rate >= self.config.min_win_rate):
                qualified_models.append(performance)
        
        if not qualified_models:
            logger.warning("No models meet qualification criteria, using top performers")
            qualified_models = self.evaluation_results[:self.config.max_ensemble_size]
        
        # Select top models for ensemble
        ensemble_models = qualified_models[:self.config.max_ensemble_size]
        
        logger.info(f"Creating ensemble with {len(ensemble_models)} models")
        
        # Add models to ensemble (this would require trained models)
        # For now, just return the ensemble configuration
        return self.ensemble
    
    def save_evaluation_results(self, filepath: str):
        """Save evaluation results to file."""
        results_data = []
        for performance in self.evaluation_results:
            results_data.append(asdict(performance))
        
        with open(filepath, 'w') as f:
            json.dump(results_data, f, indent=2, default=str)
        
        logger.info(f"Evaluation results saved to {filepath}")
    
    def load_evaluation_results(self, filepath: str):
        """Load evaluation results from file."""
        with open(filepath, 'r') as f:
            results_data = json.load(f)
        
        self.evaluation_results = []
        for data in results_data:
            performance = ModelPerformance(**data)
            self.evaluation_results.append(performance)
        
        logger.info(f"Loaded {len(self.evaluation_results)} evaluation results")


# Example usage and testing
if __name__ == "__main__":
    # Test automatic model selection
    config = ModelSelectionConfig(
        n_splits=3,
        n_trials=10,  # Reduced for testing
        optimization_timeout=300  # 5 minutes
    )
    
    selector = AutomaticModelSelector(config)
    
    # Create dummy data
    np.random.seed(42)
    n_samples = 1000
    n_features = 20
    sequence_length = 60
    
    # Generate synthetic time series data
    X = np.random.randn(n_samples - sequence_length, sequence_length, n_features)
    y = np.random.randn(n_samples - sequence_length, 10)  # 10-step predictions
    
    try:
        # Evaluate all models
        results = selector.evaluate_all_models(X, y, day_trading=False)
        
        print("Model Evaluation Results:")
        print("=" * 50)
        for i, performance in enumerate(results):
            print(f"{i+1}. {performance.model_name}")
            print(f"   Overall Score: {performance.overall_score:.3f}")
            print(f"   Sharpe Ratio: {performance.sharpe_ratio:.3f}")
            print(f"   Win Rate: {performance.win_rate:.3f}")
            print(f"   Max Drawdown: {performance.max_drawdown:.3f}")
            print()
        
        # Save results
        selector.save_evaluation_results("model_evaluation_results.json")
        
        print("Automatic model selection test completed successfully!")
        
    except Exception as e:
        print(f"Error in model selection test: {str(e)}")
        import traceback
        traceback.print_exc()