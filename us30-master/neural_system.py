"""
US30 Neural Trading System - Neural Network System

This module implements multiple neural network architectures for US30 price prediction,
including LSTM, GRU, Transformer, and CNN-LSTM hybrid models with automatic selection
and ensemble methods.
"""

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers, Model, callbacks
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_squared_error, mean_absolute_error
import logging
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass
import warnings
import joblib
from pathlib import Path
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Suppress TensorFlow warnings
tf.get_logger().setLevel('ERROR')
warnings.filterwarnings('ignore')

@dataclass
class ModelConfig:
    """Configuration for neural network models"""
    sequence_length: int = 60
    prediction_horizon: int = 30
    features_count: int = 100
    batch_size: int = 32
    epochs: int = 100
    validation_split: float = 0.2
    early_stopping_patience: int = 15
    learning_rate: float = 0.001
    dropout_rate: float = 0.2
    l2_regularization: float = 0.01

@dataclass
class ModelPerformance:
    """Model performance metrics"""
    model_name: str
    mse: float
    mae: float
    rmse: float
    sharpe_ratio: float
    information_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    training_time: float
    validation_score: float

@dataclass
class PredictionResult:
    """Prediction result with uncertainty"""
    predictions: np.ndarray
    confidence_intervals: Tuple[np.ndarray, np.ndarray]
    confidence_scores: np.ndarray
    model_weights: Dict[str, float]
    timestamp: pd.Timestamp


class LSTMModel:
    """
    LSTM Neural Network Architecture for time series prediction.
    Implements LSTM model with dropout and regularization for US30 price prediction.
    """
    
    def __init__(self, config: ModelConfig):
        """
        Initialize LSTM model with configuration.
        
        Args:
            config: Model configuration parameters
        """
        self.config = config
        self.model: Optional[Model] = None
        self.scaler: Optional[MinMaxScaler] = None
        self.is_trained = False
        self.training_history = None
        
    def build_model(self) -> Model:
        """
        Build LSTM neural network architecture.
        
        Returns:
            Model: Compiled LSTM model
        """
        # Input layer
        inputs = keras.Input(shape=(self.config.sequence_length, self.config.features_count))
        
        # First LSTM layer with dropout and recurrent dropout
        x = layers.LSTM(
            units=128,
            return_sequences=True,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(inputs)
        
        # Batch normalization
        x = layers.BatchNormalization()(x)
        
        # Second LSTM layer
        x = layers.LSTM(
            units=64,
            return_sequences=True,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        
        # Batch normalization
        x = layers.BatchNormalization()(x)
        
        # Third LSTM layer (no return_sequences for final layer)
        x = layers.LSTM(
            units=32,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        
        # Dense layers with dropout
        x = layers.Dense(
            units=64,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        x = layers.Dense(
            units=32,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        # Output layer for multi-step prediction
        outputs = layers.Dense(
            units=self.config.prediction_horizon,
            activation='linear'
        )(x)
        
        # Create model
        model = Model(inputs=inputs, outputs=outputs, name='LSTM_Model')
        
        # Compile model with custom optimizer
        optimizer = keras.optimizers.Adam(
            learning_rate=self.config.learning_rate,
            beta_1=0.9,
            beta_2=0.999,
            epsilon=1e-7
        )
        
        model.compile(
            optimizer=optimizer,
            loss='mse',
            metrics=['mae', 'mse']
        )
        
        self.model = model
        logger.info(f"LSTM model built with {model.count_params()} parameters")
        
        return model
    
    def prepare_data(self, data: pd.DataFrame, target_column: str = 'close') -> Tuple[np.ndarray, np.ndarray]:
        """
        Prepare data for LSTM training with proper scaling and sequencing.
        
        Args:
            data: Input DataFrame with features and target
            target_column: Name of target column for prediction
            
        Returns:
            Tuple of (X, y) arrays for training
        """
        # Ensure data is sorted by timestamp
        if 'timestamp' in data.columns:
            data = data.sort_values('timestamp').reset_index(drop=True)
        
        # Separate features and target
        feature_columns = [col for col in data.columns if col not in ['timestamp', target_column]]
        features = data[feature_columns].values
        target = data[target_column].values
        
        # Initialize scaler if not exists
        if self.scaler is None:
            self.scaler = MinMaxScaler(feature_range=(0, 1))
            
        # Scale features
        features_scaled = self.scaler.fit_transform(features)
        
        # Create sequences
        X, y = [], []
        
        for i in range(self.config.sequence_length, len(features_scaled) - self.config.prediction_horizon + 1):
            # Input sequence
            X.append(features_scaled[i-self.config.sequence_length:i])
            
            # Target sequence (next prediction_horizon values)
            y.append(target[i:i+self.config.prediction_horizon])
        
        X = np.array(X)
        y = np.array(y)
        
        logger.info(f"Prepared data shapes - X: {X.shape}, y: {y.shape}")
        
        return X, y
    
    def train(self, X: np.ndarray, y: np.ndarray, validation_data: Optional[Tuple] = None) -> Dict:
        """
        Train LSTM model with early stopping and learning rate scheduling.
        
        Args:
            X: Input sequences
            y: Target sequences
            validation_data: Optional validation data tuple (X_val, y_val)
            
        Returns:
            Dict: Training history and metrics
        """
        if self.model is None:
            self.build_model()
        
        # Callbacks
        callbacks_list = [
            keras.callbacks.EarlyStopping(
                monitor='val_loss',
                patience=self.config.early_stopping_patience,
                restore_best_weights=True,
                verbose=1
            ),
            keras.callbacks.ReduceLROnPlateau(
                monitor='val_loss',
                factor=0.5,
                patience=7,
                min_lr=1e-7,
                verbose=1
            ),
            keras.callbacks.ModelCheckpoint(
                filepath='best_lstm_model.h5',
                monitor='val_loss',
                save_best_only=True,
                verbose=1
            )
        ]
        
        logger.info("Starting LSTM model training...")
        
        # Train model
        history = self.model.fit(
            X, y,
            batch_size=self.config.batch_size,
            epochs=self.config.epochs,
            validation_data=validation_data,
            validation_split=self.config.validation_split if validation_data is None else 0,
            callbacks=callbacks_list,
            verbose=1,
            shuffle=False  # Important for time series data
        )
        
        self.training_history = history.history
        self.is_trained = True
        
        logger.info("LSTM model training completed")
        
        return self.training_history
    
    def predict(self, X: np.ndarray, return_sequences: bool = False) -> np.ndarray:
        """
        Make predictions using trained LSTM model.
        
        Args:
            X: Input sequences for prediction
            return_sequences: Whether to return intermediate sequences
            
        Returns:
            np.ndarray: Predictions
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before making predictions")
        
        predictions = self.model.predict(X, batch_size=self.config.batch_size, verbose=0)
        
        return predictions
    
    def predict_with_uncertainty(self, X: np.ndarray, n_samples: int = 100) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Make predictions with uncertainty estimation using Monte Carlo Dropout.
        
        Args:
            X: Input sequences
            n_samples: Number of Monte Carlo samples
            
        Returns:
            Tuple of (predictions, lower_bound, upper_bound)
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before making predictions")
        
        # Enable dropout during inference for uncertainty estimation
        predictions = []
        
        for _ in range(n_samples):
            # Make prediction with dropout enabled
            pred = self.model(X, training=True)
            predictions.append(pred.numpy())
        
        predictions = np.array(predictions)
        
        # Calculate statistics
        mean_pred = np.mean(predictions, axis=0)
        std_pred = np.std(predictions, axis=0)
        
        # Calculate confidence intervals (95%)
        lower_bound = mean_pred - 1.96 * std_pred
        upper_bound = mean_pred + 1.96 * std_pred
        
        return mean_pred, lower_bound, upper_bound
    
    def evaluate_model(self, X_test: np.ndarray, y_test: np.ndarray) -> Dict[str, float]:
        """
        Evaluate model performance on test data.
        
        Args:
            X_test: Test input sequences
            y_test: Test target sequences
            
        Returns:
            Dict: Performance metrics
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before evaluation")
        
        # Make predictions
        predictions = self.predict(X_test)
        
        # Calculate metrics
        mse = mean_squared_error(y_test.flatten(), predictions.flatten())
        mae = mean_absolute_error(y_test.flatten(), predictions.flatten())
        rmse = np.sqrt(mse)
        
        # Calculate financial metrics
        returns_actual = np.diff(y_test, axis=1).flatten()
        returns_pred = np.diff(predictions, axis=1).flatten()
        
        # Sharpe ratio (assuming daily returns)
        sharpe_ratio = np.mean(returns_pred) / (np.std(returns_pred) + 1e-8) * np.sqrt(252)
        
        # Information ratio
        active_returns = returns_pred - returns_actual
        information_ratio = np.mean(active_returns) / (np.std(active_returns) + 1e-8)
        
        # Win rate
        correct_direction = np.sign(returns_actual) == np.sign(returns_pred)
        win_rate = np.mean(correct_direction)
        
        metrics = {
            'mse': mse,
            'mae': mae,
            'rmse': rmse,
            'sharpe_ratio': sharpe_ratio,
            'information_ratio': information_ratio,
            'win_rate': win_rate
        }
        
        logger.info(f"LSTM Model Evaluation - MSE: {mse:.6f}, MAE: {mae:.6f}, Win Rate: {win_rate:.3f}")
        
        return metrics
    
    def save_model(self, filepath: str):
        """Save trained model and scaler."""
        if self.model is None:
            raise ValueError("No model to save")
        
        # Save model
        self.model.save(f"{filepath}_lstm_model.h5")
        
        # Save scaler
        if self.scaler is not None:
            joblib.dump(self.scaler, f"{filepath}_lstm_scaler.pkl")
        
        # Save config
        config_dict = {
            'sequence_length': self.config.sequence_length,
            'prediction_horizon': self.config.prediction_horizon,
            'features_count': self.config.features_count,
            'batch_size': self.config.batch_size,
            'dropout_rate': self.config.dropout_rate,
            'l2_regularization': self.config.l2_regularization
        }
        
        with open(f"{filepath}_lstm_config.json", 'w') as f:
            json.dump(config_dict, f, indent=2)
        
        logger.info(f"LSTM model saved to {filepath}")
    
    def load_model(self, filepath: str):
        """Load trained model and scaler."""
        try:
            # Load model
            self.model = keras.models.load_model(f"{filepath}_lstm_model.h5")
            
            # Load scaler
            scaler_path = f"{filepath}_lstm_scaler.pkl"
            if Path(scaler_path).exists():
                self.scaler = joblib.load(scaler_path)
            
            # Load config
            config_path = f"{filepath}_lstm_config.json"
            if Path(config_path).exists():
                with open(config_path, 'r') as f:
                    config_dict = json.load(f)
                    
                # Update config
                for key, value in config_dict.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
            
            self.is_trained = True
            logger.info(f"LSTM model loaded from {filepath}")
            
        except Exception as e:
            logger.error(f"Error loading LSTM model: {str(e)}")
            raise


# Example usage and testing
if __name__ == "__main__":
    # Test LSTM model
    config = ModelConfig(
        sequence_length=60,
        prediction_horizon=30,
        features_count=50,  # Adjust based on actual feature count
        batch_size=32,
        epochs=10  # Reduced for testing
    )
    
    # Create dummy data for testing
    np.random.seed(42)
    n_samples = 1000
    n_features = 50
    
    # Generate synthetic time series data
    data = pd.DataFrame({
        'timestamp': pd.date_range('2020-01-01', periods=n_samples, freq='D'),
        'close': np.cumsum(np.random.randn(n_samples)) + 100
    })
    
    # Add synthetic features
    for i in range(n_features):
        data[f'feature_{i}'] = np.random.randn(n_samples)
    
    # Initialize and test LSTM model
    lstm_model = LSTMModel(config)
    
    try:
        # Prepare data
        X, y = lstm_model.prepare_data(data, target_column='close')
        
        # Split data
        split_idx = int(0.8 * len(X))
        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]
        
        # Build and train model
        model = lstm_model.build_model()
        print(f"Model summary:")
        model.summary()
        
        # Train model (reduced epochs for testing)
        history = lstm_model.train(X_train, y_train, validation_data=(X_test, y_test))
        
        # Evaluate model
        metrics = lstm_model.evaluate_model(X_test, y_test)
        print(f"Test metrics: {metrics}")
        
        # Test uncertainty prediction
        pred_mean, pred_lower, pred_upper = lstm_model.predict_with_uncertainty(X_test[:5])
        print(f"Uncertainty prediction shapes: {pred_mean.shape}, {pred_lower.shape}, {pred_upper.shape}")
        
        print("LSTM model test completed successfully!")
        
    except Exception as e:
        print(f"Error in LSTM model test: {str(e)}")

class GRUModel:
    """
    GRU Neural Network Architecture for time series prediction.
    Implements GRU model as faster alternative to LSTM with batch processing and memory optimization.
    """
    
    def __init__(self, config: ModelConfig):
        """
        Initialize GRU model with configuration.
        
        Args:
            config: Model configuration parameters
        """
        self.config = config
        self.model: Optional[Model] = None
        self.scaler: Optional[MinMaxScaler] = None
        self.is_trained = False
        self.training_history = None
        
    def build_model(self) -> Model:
        """
        Build GRU neural network architecture optimized for speed and memory efficiency.
        
        Returns:
            Model: Compiled GRU model
        """
        # Input layer
        inputs = keras.Input(shape=(self.config.sequence_length, self.config.features_count))
        
        # First GRU layer with dropout and recurrent dropout
        x = layers.GRU(
            units=128,
            return_sequences=True,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
            reset_after=True  # Use reset_after=True for better performance
        )(inputs)
        
        # Batch normalization for faster convergence
        x = layers.BatchNormalization()(x)
        
        # Second GRU layer with reduced units for efficiency
        x = layers.GRU(
            units=64,
            return_sequences=True,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
            reset_after=True
        )(x)
        
        # Batch normalization
        x = layers.BatchNormalization()(x)
        
        # Third GRU layer (final recurrent layer)
        x = layers.GRU(
            units=32,
            dropout=self.config.dropout_rate,
            recurrent_dropout=self.config.dropout_rate,
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
            reset_after=True
        )(x)
        
        # Dense layers with progressive size reduction
        x = layers.Dense(
            units=64,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        x = layers.Dense(
            units=32,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        # Output layer for multi-step prediction
        outputs = layers.Dense(
            units=self.config.prediction_horizon,
            activation='linear'
        )(x)
        
        # Create model
        model = Model(inputs=inputs, outputs=outputs, name='GRU_Model')
        
        # Compile with optimized settings for GRU
        optimizer = keras.optimizers.Adam(
            learning_rate=self.config.learning_rate * 1.2,  # Slightly higher LR for GRU
            beta_1=0.9,
            beta_2=0.999,
            epsilon=1e-7
        )
        
        model.compile(
            optimizer=optimizer,
            loss='mse',
            metrics=['mae', 'mse']
        )
        
        self.model = model
        logger.info(f"GRU model built with {model.count_params()} parameters")
        
        return model
    
    def prepare_data_batch_optimized(self, data: pd.DataFrame, target_column: str = 'close') -> Tuple[np.ndarray, np.ndarray]:
        """
        Prepare data for GRU training with batch processing optimization.
        
        Args:
            data: Input DataFrame with features and target
            target_column: Name of target column for prediction
            
        Returns:
            Tuple of (X, y) arrays optimized for batch processing
        """
        # Ensure data is sorted by timestamp
        if 'timestamp' in data.columns:
            data = data.sort_values('timestamp').reset_index(drop=True)
        
        # Separate features and target
        feature_columns = [col for col in data.columns if col not in ['timestamp', target_column]]
        features = data[feature_columns].values.astype(np.float32)  # Use float32 for memory efficiency
        target = data[target_column].values.astype(np.float32)
        
        # Initialize scaler if not exists
        if self.scaler is None:
            self.scaler = MinMaxScaler(feature_range=(0, 1))
            
        # Scale features
        features_scaled = self.scaler.fit_transform(features).astype(np.float32)
        
        # Pre-allocate arrays for better memory efficiency
        n_sequences = len(features_scaled) - self.config.sequence_length - self.config.prediction_horizon + 1
        X = np.zeros((n_sequences, self.config.sequence_length, self.config.features_count), dtype=np.float32)
        y = np.zeros((n_sequences, self.config.prediction_horizon), dtype=np.float32)
        
        # Vectorized sequence creation for better performance
        for i in range(n_sequences):
            X[i] = features_scaled[i:i+self.config.sequence_length]
            y[i] = target[i+self.config.sequence_length:i+self.config.sequence_length+self.config.prediction_horizon]
        
        logger.info(f"GRU batch-optimized data shapes - X: {X.shape}, y: {y.shape}")
        
        return X, y
    
    def train_with_memory_optimization(self, X: np.ndarray, y: np.ndarray, validation_data: Optional[Tuple] = None) -> Dict:
        """
        Train GRU model with memory optimization and efficient batch processing.
        
        Args:
            X: Input sequences
            y: Target sequences
            validation_data: Optional validation data tuple (X_val, y_val)
            
        Returns:
            Dict: Training history and metrics
        """
        if self.model is None:
            self.build_model()
        
        # Memory-optimized callbacks
        callbacks_list = [
            keras.callbacks.EarlyStopping(
                monitor='val_loss',
                patience=self.config.early_stopping_patience,
                restore_best_weights=True,
                verbose=1
            ),
            keras.callbacks.ReduceLROnPlateau(
                monitor='val_loss',
                factor=0.6,  # More aggressive LR reduction for GRU
                patience=5,   # Shorter patience for faster adaptation
                min_lr=1e-7,
                verbose=1
            ),
            keras.callbacks.ModelCheckpoint(
                filepath='best_gru_model.h5',
                monitor='val_loss',
                save_best_only=True,
                save_weights_only=True,  # Save only weights for memory efficiency
                verbose=1
            )
        ]
        
        logger.info("Starting GRU model training with memory optimization...")
        
        # Use mixed precision for memory efficiency (if supported)
        try:
            policy = keras.mixed_precision.Policy('mixed_float16')
            keras.mixed_precision.set_global_policy(policy)
            logger.info("Using mixed precision training for memory optimization")
        except:
            logger.info("Mixed precision not available, using standard training")
        
        # Train model with optimized batch size
        history = self.model.fit(
            X, y,
            batch_size=min(self.config.batch_size * 2, 64),  # Larger batch size for GRU efficiency
            epochs=self.config.epochs,
            validation_data=validation_data,
            validation_split=self.config.validation_split if validation_data is None else 0,
            callbacks=callbacks_list,
            verbose=1,
            shuffle=False,  # Important for time series data
            use_multiprocessing=True,  # Enable multiprocessing for faster training
            workers=2
        )
        
        self.training_history = history.history
        self.is_trained = True
        
        logger.info("GRU model training completed")
        
        return self.training_history
    
    def predict_batch_optimized(self, X: np.ndarray) -> np.ndarray:
        """
        Make batch-optimized predictions using trained GRU model.
        
        Args:
            X: Input sequences for prediction
            
        Returns:
            np.ndarray: Predictions
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before making predictions")
        
        # Use larger batch size for inference efficiency
        batch_size = min(self.config.batch_size * 4, 128)
        
        predictions = self.model.predict(X, batch_size=batch_size, verbose=0)
        
        return predictions.astype(np.float32)
    
    def evaluate_model_performance(self, X_test: np.ndarray, y_test: np.ndarray) -> Dict[str, float]:
        """
        Evaluate GRU model performance with financial metrics.
        
        Args:
            X_test: Test input sequences
            y_test: Test target sequences
            
        Returns:
            Dict: Performance metrics including speed benchmarks
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before evaluation")
        
        import time
        
        # Measure prediction speed
        start_time = time.time()
        predictions = self.predict_batch_optimized(X_test)
        prediction_time = time.time() - start_time
        
        # Calculate accuracy metrics
        mse = mean_squared_error(y_test.flatten(), predictions.flatten())
        mae = mean_absolute_error(y_test.flatten(), predictions.flatten())
        rmse = np.sqrt(mse)
        
        # Calculate financial metrics
        returns_actual = np.diff(y_test, axis=1).flatten()
        returns_pred = np.diff(predictions, axis=1).flatten()
        
        # Sharpe ratio
        sharpe_ratio = np.mean(returns_pred) / (np.std(returns_pred) + 1e-8) * np.sqrt(252)
        
        # Information ratio
        active_returns = returns_pred - returns_actual
        information_ratio = np.mean(active_returns) / (np.std(active_returns) + 1e-8)
        
        # Win rate
        correct_direction = np.sign(returns_actual) == np.sign(returns_pred)
        win_rate = np.mean(correct_direction)
        
        # Profit factor
        positive_returns = returns_pred[returns_pred > 0]
        negative_returns = returns_pred[returns_pred < 0]
        profit_factor = np.sum(positive_returns) / (abs(np.sum(negative_returns)) + 1e-8)
        
        # Maximum drawdown calculation
        cumulative_returns = np.cumprod(1 + returns_pred)
        running_max = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = np.min(drawdown)
        
        metrics = {
            'mse': float(mse),
            'mae': float(mae),
            'rmse': float(rmse),
            'sharpe_ratio': float(sharpe_ratio),
            'information_ratio': float(information_ratio),
            'win_rate': float(win_rate),
            'profit_factor': float(profit_factor),
            'max_drawdown': float(max_drawdown),
            'prediction_time': float(prediction_time),
            'predictions_per_second': float(len(X_test) / prediction_time)
        }
        
        logger.info(f"GRU Model Evaluation - MSE: {mse:.6f}, MAE: {mae:.6f}, Win Rate: {win_rate:.3f}, Speed: {metrics['predictions_per_second']:.1f} pred/sec")
        
        return metrics
    
    def save_model(self, filepath: str):
        """Save trained GRU model and scaler."""
        if self.model is None:
            raise ValueError("No model to save")
        
        # Save model
        self.model.save(f"{filepath}_gru_model.h5")
        
        # Save scaler
        if self.scaler is not None:
            joblib.dump(self.scaler, f"{filepath}_gru_scaler.pkl")
        
        # Save config
        config_dict = {
            'sequence_length': self.config.sequence_length,
            'prediction_horizon': self.config.prediction_horizon,
            'features_count': self.config.features_count,
            'batch_size': self.config.batch_size,
            'dropout_rate': self.config.dropout_rate,
            'l2_regularization': self.config.l2_regularization
        }
        
        with open(f"{filepath}_gru_config.json", 'w') as f:
            json.dump(config_dict, f, indent=2)
        
        logger.info(f"GRU model saved to {filepath}")
    
    def load_model(self, filepath: str):
        """Load trained GRU model and scaler."""
        try:
            # Load model
            self.model = keras.models.load_model(f"{filepath}_gru_model.h5")
            
            # Load scaler
            scaler_path = f"{filepath}_gru_scaler.pkl"
            if Path(scaler_path).exists():
                self.scaler = joblib.load(scaler_path)
            
            # Load config
            config_path = f"{filepath}_gru_config.json"
            if Path(config_path).exists():
                with open(config_path, 'r') as f:
                    config_dict = json.load(f)
                    
                # Update config
                for key, value in config_dict.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
            
            self.is_trained = True
            logger.info(f"GRU model loaded from {filepath}")
            
        except Exception as e:
            logger.error(f"Error loading GRU model: {str(e)}")
            raise
class TransformerModel:
    """
    Transformer Neural Network Architecture for time series prediction.
    Implements attention-based model for complex pattern recognition with 
    positional encoding and multi-head attention layers.
    """
    
    def __init__(self, config: ModelConfig):
        """
        Initialize Transformer model with configuration.
        
        Args:
            config: Model configuration parameters
        """
        self.config = config
        self.model: Optional[Model] = None
        self.scaler: Optional[StandardScaler] = None
        self.is_trained = False
        self.training_history = None
        
        # Transformer-specific parameters
        self.d_model = 128  # Model dimension
        self.num_heads = 8  # Number of attention heads
        self.num_layers = 4  # Number of transformer layers
        self.dff = 512      # Feed forward dimension
        
    def positional_encoding(self, length: int, depth: int) -> tf.Tensor:
        """
        Create positional encoding for transformer input.
        
        Args:
            length: Sequence length
            depth: Model dimension
            
        Returns:
            tf.Tensor: Positional encoding tensor
        """
        depth = depth / 2
        
        positions = np.arange(length)[:, np.newaxis]     # (seq, 1)
        depths = np.arange(depth)[np.newaxis, :] / depth   # (1, depth)
        
        angle_rates = 1 / (10000**depths)         # (1, depth)
        angle_rads = positions * angle_rates      # (pos, depth)
        
        pos_encoding = np.concatenate([
            np.sin(angle_rads), 
            np.cos(angle_rads)
        ], axis=-1)
        
        return tf.cast(pos_encoding, dtype=tf.float32)
    
    class MultiHeadAttention(layers.Layer):
        """Multi-head attention layer implementation."""
        
        def __init__(self, d_model, num_heads, **kwargs):
            super().__init__(**kwargs)
            self.num_heads = num_heads
            self.d_model = d_model
            
            assert d_model % self.num_heads == 0
            
            self.depth = d_model // self.num_heads
            
            self.wq = layers.Dense(d_model)
            self.wk = layers.Dense(d_model)
            self.wv = layers.Dense(d_model)
            
            self.dense = layers.Dense(d_model)
        
        def split_heads(self, x, batch_size):
            """Split the last dimension into (num_heads, depth)."""
            x = tf.reshape(x, (batch_size, -1, self.num_heads, self.depth))
            return tf.transpose(x, perm=[0, 2, 1, 3])
        
        def call(self, v, k, q, mask=None):
            batch_size = tf.shape(q)[0]
            
            q = self.wq(q)  # (batch_size, seq_len, d_model)
            k = self.wk(k)  # (batch_size, seq_len, d_model)
            v = self.wv(v)  # (batch_size, seq_len, d_model)
            
            q = self.split_heads(q, batch_size)  # (batch_size, num_heads, seq_len_q, depth)
            k = self.split_heads(k, batch_size)  # (batch_size, num_heads, seq_len_k, depth)
            v = self.split_heads(v, batch_size)  # (batch_size, num_heads, seq_len_v, depth)
            
            # Calculate attention
            matmul_qk = tf.matmul(q, k, transpose_b=True)
            dk = tf.cast(tf.shape(k)[-1], tf.float32)
            scaled_attention_logits = matmul_qk / tf.math.sqrt(dk)
            
            if mask is not None:
                scaled_attention_logits += (mask * -1e9)
            
            attention_weights = tf.nn.softmax(scaled_attention_logits, axis=-1)
            scaled_attention = tf.matmul(attention_weights, v)
            
            scaled_attention = tf.transpose(scaled_attention, perm=[0, 2, 1, 3])
            concat_attention = tf.reshape(scaled_attention, (batch_size, -1, self.d_model))
            
            output = self.dense(concat_attention)
            
            return output, attention_weights
    
    class EncoderLayer(layers.Layer):
        """Transformer encoder layer implementation."""
        
        def __init__(self, d_model, num_heads, dff, rate=0.1, **kwargs):
            super().__init__(**kwargs)
            
            self.mha = TransformerModel.MultiHeadAttention(d_model, num_heads)
            self.ffn = keras.Sequential([
                layers.Dense(dff, activation='relu'),
                layers.Dense(d_model)
            ])
            
            self.layernorm1 = layers.LayerNormalization(epsilon=1e-6)
            self.layernorm2 = layers.LayerNormalization(epsilon=1e-6)
            
            self.dropout1 = layers.Dropout(rate)
            self.dropout2 = layers.Dropout(rate)
        
        def call(self, x, training, mask=None):
            attn_output, _ = self.mha(x, x, x, mask)
            attn_output = self.dropout1(attn_output, training=training)
            out1 = self.layernorm1(x + attn_output)
            
            ffn_output = self.ffn(out1)
            ffn_output = self.dropout2(ffn_output, training=training)
            out2 = self.layernorm2(out1 + ffn_output)
            
            return out2
    
    def build_model(self) -> Model:
        """
        Build Transformer neural network architecture.
        
        Returns:
            Model: Compiled Transformer model
        """
        # Input layer
        inputs = keras.Input(shape=(self.config.sequence_length, self.config.features_count))
        
        # Input projection to model dimension
        x = layers.Dense(self.d_model)(inputs)
        
        # Add positional encoding
        pos_encoding = self.positional_encoding(self.config.sequence_length, self.d_model)
        x = x + pos_encoding
        
        # Dropout on embeddings
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        # Stack of encoder layers
        for i in range(self.num_layers):
            encoder_layer = self.EncoderLayer(
                self.d_model, 
                self.num_heads, 
                self.dff, 
                self.config.dropout_rate
            )
            x = encoder_layer(x, training=True)
        
        # Global average pooling to reduce sequence dimension
        x = layers.GlobalAveragePooling1D()(x)
        
        # Dense layers for final prediction
        x = layers.Dense(
            units=256,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        x = layers.Dense(
            units=128,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        x = layers.Dense(
            units=64,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization)
        )(x)
        x = layers.Dropout(self.config.dropout_rate)(x)
        
        # Output layer for multi-step prediction
        outputs = layers.Dense(
            units=self.config.prediction_horizon,
            activation='linear'
        )(x)
        
        # Create model
        model = Model(inputs=inputs, outputs=outputs, name='Transformer_Model')
        
        # Custom learning rate schedule for Transformer
        learning_rate = keras.optimizers.schedules.CosineDecay(
            initial_learning_rate=self.config.learning_rate,
            decay_steps=1000,
            alpha=0.1
        )
        
        # Compile model with Adam optimizer
        optimizer = keras.optimizers.Adam(
            learning_rate=learning_rate,
            beta_1=0.9,
            beta_2=0.98,
            epsilon=1e-9
        )
        
        model.compile(
            optimizer=optimizer,
            loss='mse',
            metrics=['mae', 'mse']
        )
        
        self.model = model
        logger.info(f"Transformer model built with {model.count_params()} parameters")
        
        return model
    
    def prepare_data(self, data: pd.DataFrame, target_column: str = 'close') -> Tuple[np.ndarray, np.ndarray]:
        """
        Prepare data for Transformer training with proper scaling and sequencing.
        
        Args:
            data: Input DataFrame with features and target
            target_column: Name of target column for prediction
            
        Returns:
            Tuple of (X, y) arrays for training
        """
        # Ensure data is sorted by timestamp
        if 'timestamp' in data.columns:
            data = data.sort_values('timestamp').reset_index(drop=True)
        
        # Separate features and target
        feature_columns = [col for col in data.columns if col not in ['timestamp', target_column]]
        features = data[feature_columns].values.astype(np.float32)
        target = data[target_column].values.astype(np.float32)
        
        # Initialize scaler if not exists
        if self.scaler is None:
            self.scaler = StandardScaler()  # Use StandardScaler for Transformer
            
        # Scale features
        features_scaled = self.scaler.fit_transform(features).astype(np.float32)
        
        # Create sequences
        X, y = [], []
        
        for i in range(self.config.sequence_length, len(features_scaled) - self.config.prediction_horizon + 1):
            # Input sequence
            X.append(features_scaled[i-self.config.sequence_length:i])
            
            # Target sequence (next prediction_horizon values)
            y.append(target[i:i+self.config.prediction_horizon])
        
        X = np.array(X, dtype=np.float32)
        y = np.array(y, dtype=np.float32)
        
        logger.info(f"Transformer prepared data shapes - X: {X.shape}, y: {y.shape}")
        
        return X, y
    
    def train(self, X: np.ndarray, y: np.ndarray, validation_data: Optional[Tuple] = None) -> Dict:
        """
        Train Transformer model with attention-based learning.
        
        Args:
            X: Input sequences
            y: Target sequences
            validation_data: Optional validation data tuple (X_val, y_val)
            
        Returns:
            Dict: Training history and metrics
        """
        if self.model is None:
            self.build_model()
        
        # Transformer-specific callbacks
        callbacks_list = [
            keras.callbacks.EarlyStopping(
                monitor='val_loss',
                patience=self.config.early_stopping_patience + 5,  # More patience for Transformer
                restore_best_weights=True,
                verbose=1
            ),
            keras.callbacks.ReduceLROnPlateau(
                monitor='val_loss',
                factor=0.8,
                patience=8,
                min_lr=1e-8,
                verbose=1
            ),
            keras.callbacks.ModelCheckpoint(
                filepath='best_transformer_model.h5',
                monitor='val_loss',
                save_best_only=True,
                verbose=1
            )
        ]
        
        logger.info("Starting Transformer model training...")
        
        # Train model with smaller batch size for Transformer
        history = self.model.fit(
            X, y,
            batch_size=max(self.config.batch_size // 2, 8),  # Smaller batch size for Transformer
            epochs=self.config.epochs + 20,  # More epochs for Transformer convergence
            validation_data=validation_data,
            validation_split=self.config.validation_split if validation_data is None else 0,
            callbacks=callbacks_list,
            verbose=1,
            shuffle=False  # Important for time series data
        )
        
        self.training_history = history.history
        self.is_trained = True
        
        logger.info("Transformer model training completed")
        
        return self.training_history
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Make predictions using trained Transformer model.
        
        Args:
            X: Input sequences for prediction
            
        Returns:
            np.ndarray: Predictions
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before making predictions")
        
        predictions = self.model.predict(X, batch_size=self.config.batch_size, verbose=0)
        
        return predictions.astype(np.float32)
    
    def evaluate_model(self, X_test: np.ndarray, y_test: np.ndarray) -> Dict[str, float]:
        """
        Evaluate Transformer model performance.
        
        Args:
            X_test: Test input sequences
            y_test: Test target sequences
            
        Returns:
            Dict: Performance metrics
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before evaluation")
        
        # Make predictions
        predictions = self.predict(X_test)
        
        # Calculate metrics
        mse = mean_squared_error(y_test.flatten(), predictions.flatten())
        mae = mean_absolute_error(y_test.flatten(), predictions.flatten())
        rmse = np.sqrt(mse)
        
        # Calculate financial metrics
        returns_actual = np.diff(y_test, axis=1).flatten()
        returns_pred = np.diff(predictions, axis=1).flatten()
        
        # Sharpe ratio
        sharpe_ratio = np.mean(returns_pred) / (np.std(returns_pred) + 1e-8) * np.sqrt(252)
        
        # Information ratio
        active_returns = returns_pred - returns_actual
        information_ratio = np.mean(active_returns) / (np.std(active_returns) + 1e-8)
        
        # Win rate
        correct_direction = np.sign(returns_actual) == np.sign(returns_pred)
        win_rate = np.mean(correct_direction)
        
        # Profit factor
        positive_returns = returns_pred[returns_pred > 0]
        negative_returns = returns_pred[returns_pred < 0]
        profit_factor = np.sum(positive_returns) / (abs(np.sum(negative_returns)) + 1e-8)
        
        # Maximum drawdown
        cumulative_returns = np.cumprod(1 + returns_pred)
        running_max = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = np.min(drawdown)
        
        metrics = {
            'mse': float(mse),
            'mae': float(mae),
            'rmse': float(rmse),
            'sharpe_ratio': float(sharpe_ratio),
            'information_ratio': float(information_ratio),
            'win_rate': float(win_rate),
            'profit_factor': float(profit_factor),
            'max_drawdown': float(max_drawdown)
        }
        
        logger.info(f"Transformer Model Evaluation - MSE: {mse:.6f}, MAE: {mae:.6f}, Win Rate: {win_rate:.3f}")
        
        return metrics
    
    def save_model(self, filepath: str):
        """Save trained Transformer model and scaler."""
        if self.model is None:
            raise ValueError("No model to save")
        
        # Save model
        self.model.save(f"{filepath}_transformer_model.h5")
        
        # Save scaler
        if self.scaler is not None:
            joblib.dump(self.scaler, f"{filepath}_transformer_scaler.pkl")
        
        # Save config
        config_dict = {
            'sequence_length': self.config.sequence_length,
            'prediction_horizon': self.config.prediction_horizon,
            'features_count': self.config.features_count,
            'batch_size': self.config.batch_size,
            'dropout_rate': self.config.dropout_rate,
            'l2_regularization': self.config.l2_regularization,
            'd_model': self.d_model,
            'num_heads': self.num_heads,
            'num_layers': self.num_layers,
            'dff': self.dff
        }
        
        with open(f"{filepath}_transformer_config.json", 'w') as f:
            json.dump(config_dict, f, indent=2)
        
        logger.info(f"Transformer model saved to {filepath}")
    
    def load_model(self, filepath: str):
        """Load trained Transformer model and scaler."""
        try:
            # Load model
            self.model = keras.models.load_model(f"{filepath}_transformer_model.h5")
            
            # Load scaler
            scaler_path = f"{filepath}_transformer_scaler.pkl"
            if Path(scaler_path).exists():
                self.scaler = joblib.load(scaler_path)
            
            # Load config
            config_path = f"{filepath}_transformer_config.json"
            if Path(config_path).exists():
                with open(config_path, 'r') as f:
                    config_dict = json.load(f)
                    
                # Update config
                for key, value in config_dict.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
                    elif hasattr(self, key):
                        setattr(self, key, value)
            
            self.is_trained = True
            logger.info(f"Transformer model loaded from {filepath}")
            
        except Exception as e:
            logger.error(f"Error loading Transformer model: {str(e)}")
            raise
