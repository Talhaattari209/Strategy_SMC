"""
US30 Neural Trading System - CNN-LSTM Hybrid Architecture

This module implements a hybrid CNN-LSTM model that combines convolutional layers
for local pattern detection with LSTM layers for sequential modeling, optimized
for both day trading and swing trading scenarios.
"""

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers, Model, callbacks
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import mean_squared_error, mean_absolute_error
import logging
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass
import warnings
import joblib
from pathlib import Path
import json
from day_trading_config import DayTradingConfig

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Suppress TensorFlow warnings
tf.get_logger().setLevel('ERROR')
warnings.filterwarnings('ignore')

@dataclass
class CNNLSTMConfig:
    """Configuration for CNN-LSTM hybrid model"""
    # Sequence parameters
    sequence_length: int = 240  # For day trading: 4 hours of 1-minute data
    prediction_horizon: int = 60  # Predict next 1 hour
    features_count: int = 50
    
    # CNN parameters
    cnn_filters: List[int] = None  # [64, 128, 64]
    cnn_kernel_sizes: List[int] = None  # [3, 3, 3]
    cnn_strides: List[int] = None  # [1, 1, 1]
    pool_sizes: List[int] = None  # [2, 2, 2]
    
    # LSTM parameters
    lstm_units: List[int] = None  # [128, 64]
    
    # Training parameters
    batch_size: int = 64
    epochs: int = 30
    validation_split: float = 0.2
    early_stopping_patience: int = 8
    learning_rate: float = 0.001
    dropout_rate: float = 0.2
    l2_regularization: float = 0.01
    
    # Day trading specific
    is_day_trading: bool = True
    update_frequency_minutes: int = 15
    
    def __post_init__(self):
        """Set default values for list parameters"""
        if self.cnn_filters is None:
            self.cnn_filters = [64, 128, 64]
        if self.cnn_kernel_sizes is None:
            self.cnn_kernel_sizes = [3, 3, 3]
        if self.cnn_strides is None:
            self.cnn_strides = [1, 1, 1]
        if self.pool_sizes is None:
            self.pool_sizes = [2, 2, 2]
        if self.lstm_units is None:
            self.lstm_units = [128, 64]


class CNNLSTMModel:
    """
    CNN-LSTM Hybrid Neural Network for financial time series prediction.
    
    Combines convolutional layers for local pattern detection with LSTM layers
    for sequential modeling. Optimized for both intraday and multi-day predictions.
    """
    
    def __init__(self, config: CNNLSTMConfig):
        """
        Initialize CNN-LSTM hybrid model.
        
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
        Build CNN-LSTM hybrid architecture.
        
        The architecture consists of:
        1. CNN layers for local pattern detection
        2. LSTM layers for sequential modeling
        3. Dense layers for final prediction
        
        Returns:
            Model: Compiled CNN-LSTM hybrid model
        """
        # Input layer
        inputs = keras.Input(
            shape=(self.config.sequence_length, self.config.features_count),
            name='input_sequences'
        )
        
        # Reshape for CNN processing (add channel dimension)
        x = layers.Reshape(
            (self.config.sequence_length, self.config.features_count, 1),
            name='reshape_for_cnn'
        )(inputs)
        
        # CNN layers for local pattern detection
        for i, (filters, kernel_size, stride, pool_size) in enumerate(
            zip(self.config.cnn_filters, 
                self.config.cnn_kernel_sizes,
                self.config.cnn_strides,
                self.config.pool_sizes)
        ):
            # Convolutional layer
            x = layers.Conv2D(
                filters=filters,
                kernel_size=(kernel_size, 1),  # Only convolve over time dimension
                strides=(stride, 1),
                padding='same',
                activation='relu',
                kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
                name=f'conv2d_{i+1}'
            )(x)
            
            # Batch normalization
            x = layers.BatchNormalization(name=f'bn_conv_{i+1}')(x)
            
            # Max pooling
            x = layers.MaxPooling2D(
                pool_size=(pool_size, 1),
                strides=(pool_size, 1),
                padding='same',
                name=f'maxpool_{i+1}'
            )(x)
            
            # Dropout for regularization
            x = layers.Dropout(
                self.config.dropout_rate,
                name=f'dropout_conv_{i+1}'
            )(x)
        
        # Reshape back to 3D for LSTM processing
        # Calculate the new sequence length after convolutions and pooling
        new_seq_length = self.config.sequence_length
        for pool_size in self.config.pool_sizes:
            new_seq_length = new_seq_length // pool_size
        
        # Get the number of features from the last CNN layer
        cnn_features = self.config.cnn_filters[-1]
        
        x = layers.Reshape(
            (new_seq_length, cnn_features * self.config.features_count),
            name='reshape_for_lstm'
        )(x)
        
        # LSTM layers for sequential modeling
        for i, units in enumerate(self.config.lstm_units):
            return_sequences = i < len(self.config.lstm_units) - 1  # Return sequences for all but last layer
            
            x = layers.LSTM(
                units=units,
                return_sequences=return_sequences,
                dropout=self.config.dropout_rate,
                recurrent_dropout=self.config.dropout_rate,
                kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
                name=f'lstm_{i+1}'
            )(x)
            
            # Batch normalization
            x = layers.BatchNormalization(name=f'bn_lstm_{i+1}')(x)
        
        # Dense layers for final prediction
        x = layers.Dense(
            units=128,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
            name='dense_1'
        )(x)
        x = layers.Dropout(self.config.dropout_rate, name='dropout_dense_1')(x)
        
        x = layers.Dense(
            units=64,
            activation='relu',
            kernel_regularizer=keras.regularizers.l2(self.config.l2_regularization),
            name='dense_2'
        )(x)
        x = layers.Dropout(self.config.dropout_rate, name='dropout_dense_2')(x)
        
        # Output layer
        outputs = layers.Dense(
            units=self.config.prediction_horizon,
            activation='linear',
            name='output_predictions'
        )(x)
        
        # Create model
        model = Model(inputs=inputs, outputs=outputs, name='CNN_LSTM_Hybrid')
        
        # Compile model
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
        logger.info(f"CNN-LSTM hybrid model built with {model.count_params()} parameters")
        
        return model
    
    def prepare_data_for_cnn_lstm(self, 
                                 data: pd.DataFrame, 
                                 target_column: str = 'close') -> Tuple[np.ndarray, np.ndarray]:
        """
        Prepare data specifically for CNN-LSTM hybrid model.
        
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
            self.scaler = MinMaxScaler(feature_range=(0, 1))
            
        # Scale features
        features_scaled = self.scaler.fit_transform(features).astype(np.float32)
        
        # Create sequences
        X, y = [], []
        
        for i in range(self.config.sequence_length, 
                      len(features_scaled) - self.config.prediction_horizon + 1):
            # Input sequence
            X.append(features_scaled[i-self.config.sequence_length:i])
            
            # Target sequence (next prediction_horizon values)
            y.append(target[i:i+self.config.prediction_horizon])
        
        X = np.array(X, dtype=np.float32)
        y = np.array(y, dtype=np.float32)
        
        logger.info(f"CNN-LSTM data prepared - X: {X.shape}, y: {y.shape}")
        
        return X, y
    
    def train(self, 
              X: np.ndarray, 
              y: np.ndarray, 
              validation_data: Optional[Tuple] = None) -> Dict:
        """
        Train CNN-LSTM hybrid model with optimized callbacks.
        
        Args:
            X: Input sequences
            y: Target sequences
            validation_data: Optional validation data tuple (X_val, y_val)
            
        Returns:
            Dict: Training history and metrics
        """
        if self.model is None:
            self.build_model()
        
        # Callbacks optimized for day trading
        callbacks_list = [
            keras.callbacks.EarlyStopping(
                monitor='val_loss',
                patience=self.config.early_stopping_patience,
                restore_best_weights=True,
                verbose=1
            ),
            keras.callbacks.ReduceLROnPlateau(
                monitor='val_loss',
                factor=0.7,  # More aggressive reduction for faster convergence
                patience=3,   # Shorter patience for day trading
                min_lr=1e-7,
                verbose=1
            ),
            keras.callbacks.ModelCheckpoint(
                filepath='best_cnn_lstm_model.h5',
                monitor='val_loss',
                save_best_only=True,
                verbose=1
            )
        ]
        
        # Add learning rate scheduling for day trading
        if self.config.is_day_trading:
            def lr_schedule(epoch, lr):
                """Learning rate schedule for day trading"""
                if epoch < 5:
                    return lr
                elif epoch < 15:
                    return lr * 0.9
                else:
                    return lr * 0.8
            
            callbacks_list.append(
                keras.callbacks.LearningRateScheduler(lr_schedule, verbose=1)
            )
        
        logger.info("Starting CNN-LSTM hybrid model training...")
        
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
        
        logger.info("CNN-LSTM hybrid model training completed")
        
        return self.training_history
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Make predictions using trained CNN-LSTM model.
        
        Args:
            X: Input sequences for prediction
            
        Returns:
            np.ndarray: Predictions
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before making predictions")
        
        predictions = self.model.predict(X, batch_size=self.config.batch_size, verbose=0)
        
        return predictions.astype(np.float32)
    
    def predict_with_uncertainty(self, 
                                X: np.ndarray, 
                                n_samples: int = 50) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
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
        
        return mean_pred.astype(np.float32), lower_bound.astype(np.float32), upper_bound.astype(np.float32)
    
    def evaluate_model(self, X_test: np.ndarray, y_test: np.ndarray) -> Dict[str, float]:
        """
        Evaluate CNN-LSTM model performance with financial metrics.
        
        Args:
            X_test: Test input sequences
            y_test: Test target sequences
            
        Returns:
            Dict: Performance metrics
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before evaluation")
        
        import time
        
        # Measure prediction speed
        start_time = time.time()
        predictions = self.predict(X_test)
        prediction_time = time.time() - start_time
        
        # Calculate accuracy metrics
        mse = mean_squared_error(y_test.flatten(), predictions.flatten())
        mae = mean_absolute_error(y_test.flatten(), predictions.flatten())
        rmse = np.sqrt(mse)
        
        # Calculate financial metrics
        returns_actual = np.diff(y_test, axis=1).flatten()
        returns_pred = np.diff(predictions, axis=1).flatten()
        
        # Remove any infinite or NaN values
        mask = np.isfinite(returns_actual) & np.isfinite(returns_pred)
        returns_actual = returns_actual[mask]
        returns_pred = returns_pred[mask]
        
        if len(returns_actual) > 0:
            # Sharpe ratio (annualized for day trading)
            if self.config.is_day_trading:
                # For intraday trading, annualize differently
                periods_per_year = 252 * (24 * 60 / self.config.prediction_horizon)  # Trading periods per year
            else:
                periods_per_year = 252
            
            sharpe_ratio = np.mean(returns_pred) / (np.std(returns_pred) + 1e-8) * np.sqrt(periods_per_year)
            
            # Information ratio
            active_returns = returns_pred - returns_actual
            information_ratio = np.mean(active_returns) / (np.std(active_returns) + 1e-8)
            
            # Win rate (directional accuracy)
            correct_direction = np.sign(returns_actual) == np.sign(returns_pred)
            win_rate = np.mean(correct_direction)
            
            # Profit factor
            positive_returns = returns_pred[returns_pred > 0]
            negative_returns = returns_pred[returns_pred < 0]
            profit_factor = (np.sum(positive_returns) / 
                           (abs(np.sum(negative_returns)) + 1e-8)) if len(negative_returns) > 0 else float('inf')
            
            # Maximum drawdown
            cumulative_returns = np.cumprod(1 + returns_pred)
            running_max = np.maximum.accumulate(cumulative_returns)
            drawdown = (cumulative_returns - running_max) / running_max
            max_drawdown = np.min(drawdown)
        else:
            sharpe_ratio = 0.0
            information_ratio = 0.0
            win_rate = 0.0
            profit_factor = 0.0
            max_drawdown = 0.0
        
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
            'predictions_per_second': float(len(X_test) / prediction_time) if prediction_time > 0 else 0.0
        }
        
        logger.info(f"CNN-LSTM Model Evaluation - MSE: {mse:.6f}, MAE: {mae:.6f}, Win Rate: {win_rate:.3f}")
        
        return metrics
    
    def extract_learned_patterns(self, X_sample: np.ndarray) -> Dict[str, np.ndarray]:
        """
        Extract learned patterns from CNN layers for interpretability.
        
        Args:
            X_sample: Sample input sequences
            
        Returns:
            Dict: Extracted patterns from different layers
        """
        if not self.is_trained or self.model is None:
            raise ValueError("Model must be trained before pattern extraction")
        
        # Create intermediate models to extract features
        patterns = {}
        
        # Extract CNN layer outputs
        for i, layer_name in enumerate(['conv2d_1', 'conv2d_2', 'conv2d_3']):
            try:
                intermediate_model = Model(
                    inputs=self.model.input,
                    outputs=self.model.get_layer(layer_name).output
                )
                
                features = intermediate_model.predict(X_sample[:1], verbose=0)  # Use first sample
                patterns[f'cnn_layer_{i+1}'] = features
                
            except ValueError:
                # Layer might not exist if fewer CNN layers
                continue
        
        # Extract LSTM layer outputs
        for i, layer_name in enumerate(['lstm_1', 'lstm_2']):
            try:
                intermediate_model = Model(
                    inputs=self.model.input,
                    outputs=self.model.get_layer(layer_name).output
                )
                
                features = intermediate_model.predict(X_sample[:1], verbose=0)
                patterns[f'lstm_layer_{i+1}'] = features
                
            except ValueError:
                # Layer might not exist
                continue
        
        return patterns
    
    def save_model(self, filepath: str):
        """Save trained CNN-LSTM model and configuration."""
        if self.model is None:
            raise ValueError("No model to save")
        
        # Save model
        self.model.save(f"{filepath}_cnn_lstm_model.h5")
        
        # Save scaler
        if self.scaler is not None:
            joblib.dump(self.scaler, f"{filepath}_cnn_lstm_scaler.pkl")
        
        # Save config
        config_dict = {
            'sequence_length': self.config.sequence_length,
            'prediction_horizon': self.config.prediction_horizon,
            'features_count': self.config.features_count,
            'cnn_filters': self.config.cnn_filters,
            'cnn_kernel_sizes': self.config.cnn_kernel_sizes,
            'lstm_units': self.config.lstm_units,
            'batch_size': self.config.batch_size,
            'dropout_rate': self.config.dropout_rate,
            'l2_regularization': self.config.l2_regularization,
            'is_day_trading': self.config.is_day_trading
        }
        
        with open(f"{filepath}_cnn_lstm_config.json", 'w') as f:
            json.dump(config_dict, f, indent=2)
        
        logger.info(f"CNN-LSTM model saved to {filepath}")
    
    def load_model(self, filepath: str):
        """Load trained CNN-LSTM model and configuration."""
        try:
            # Load model
            self.model = keras.models.load_model(f"{filepath}_cnn_lstm_model.h5")
            
            # Load scaler
            scaler_path = f"{filepath}_cnn_lstm_scaler.pkl"
            if Path(scaler_path).exists():
                self.scaler = joblib.load(scaler_path)
            
            # Load config
            config_path = f"{filepath}_cnn_lstm_config.json"
            if Path(config_path).exists():
                with open(config_path, 'r') as f:
                    config_dict = json.load(f)
                    
                # Update config
                for key, value in config_dict.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
            
            self.is_trained = True
            logger.info(f"CNN-LSTM model loaded from {filepath}")
            
        except Exception as e:
            logger.error(f"Error loading CNN-LSTM model: {str(e)}")
            raise


# Day trading specific CNN-LSTM configurations
DAY_TRADING_CNN_LSTM_CONFIGS = {
    'scalping': CNNLSTMConfig(
        sequence_length=60,    # 1 hour of 1-minute data
        prediction_horizon=5,   # Predict next 5 minutes
        cnn_filters=[32, 64, 32],
        lstm_units=[64, 32],
        batch_size=128,
        epochs=20,
        is_day_trading=True,
        update_frequency_minutes=5
    ),
    
    'intraday': CNNLSTMConfig(
        sequence_length=240,   # 4 hours of 1-minute data
        prediction_horizon=30,  # Predict next 30 minutes
        cnn_filters=[64, 128, 64],
        lstm_units=[128, 64],
        batch_size=64,
        epochs=30,
        is_day_trading=True,
        update_frequency_minutes=15
    ),
    
    'swing': CNNLSTMConfig(
        sequence_length=60,    # 60 days of daily data
        prediction_horizon=10,  # Predict next 10 days
        cnn_filters=[128, 256, 128],
        lstm_units=[256, 128],
        batch_size=32,
        epochs=50,
        is_day_trading=False,
        update_frequency_minutes=1440  # Daily updates
    )
}


# Example usage and testing
if __name__ == "__main__":
    # Test CNN-LSTM model for day trading
    config = DAY_TRADING_CNN_LSTM_CONFIGS['intraday']
    
    # Create dummy intraday data
    np.random.seed(42)
    n_samples = 2000  # Simulating 2000 minutes of data
    n_features = 20
    
    # Generate synthetic intraday time series data
    data = pd.DataFrame({
        'timestamp': pd.date_range('2024-01-01 09:30', periods=n_samples, freq='1min'),
        'close': np.cumsum(np.random.randn(n_samples) * 0.1) + 35000  # Smaller moves for intraday
    })
    
    # Add synthetic features
    for i in range(n_features):
        data[f'feature_{i}'] = np.random.randn(n_samples) * 0.1
    
    # Update config with actual feature count
    config.features_count = n_features
    
    # Initialize and test CNN-LSTM model
    cnn_lstm_model = CNNLSTMModel(config)
    
    try:
        # Prepare data
        X, y = cnn_lstm_model.prepare_data_for_cnn_lstm(data, target_column='close')
        
        print(f"Data shapes - X: {X.shape}, y: {y.shape}")
        
        # Split data
        split_idx = int(0.8 * len(X))
        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]
        
        # Build and train model
        model = cnn_lstm_model.build_model()
        print(f"Model summary:")
        model.summary()
        
        # Train model (reduced epochs for testing)
        config.epochs = 5  # Reduce for testing
        history = cnn_lstm_model.train(X_train, y_train, validation_data=(X_test, y_test))
        
        # Evaluate model
        metrics = cnn_lstm_model.evaluate_model(X_test, y_test)
        print(f"Test metrics: {metrics}")
        
        # Test uncertainty prediction
        pred_mean, pred_lower, pred_upper = cnn_lstm_model.predict_with_uncertainty(X_test[:5])
        print(f"Uncertainty prediction shapes: {pred_mean.shape}, {pred_lower.shape}, {pred_upper.shape}")
        
        # Test pattern extraction
        patterns = cnn_lstm_model.extract_learned_patterns(X_test[:5])
        print(f"Extracted patterns: {list(patterns.keys())}")
        
        print("CNN-LSTM hybrid model test completed successfully!")
        
    except Exception as e:
        print(f"Error in CNN-LSTM model test: {str(e)}")
        import traceback
        traceback.print_exc()