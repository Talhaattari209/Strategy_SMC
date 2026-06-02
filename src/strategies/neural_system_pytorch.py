import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
import logging
import joblib
from pathlib import Path
import json
from typing import Dict, List, Optional, Tuple, Union

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PyTorchLSTM(nn.Module):
    """
    Standard PyTorch LSTM model matching the Keras stacked LSTM structure.
    LSTM(128) -> BatchNorm -> LSTM(64) -> BatchNorm -> LSTM(32) -> Dense(64) -> Dropout -> Dense(32) -> Dropout -> Dense(horizon)
    """
    def __init__(self, feature_count: int, seq_len: int, horizon: int, dropout_rate: float = 0.2):
        super().__init__()
        self.seq_len = seq_len
        self.feature_count = feature_count
        self.horizon = horizon
        
        # Stacked LSTMs
        self.lstm1 = nn.LSTM(feature_count, 128, batch_first=True)
        self.bn1 = nn.LayerNorm(128)
        self.lstm2 = nn.LSTM(128, 64, batch_first=True)
        self.bn2 = nn.LayerNorm(64)
        self.lstm3 = nn.LSTM(64, 32, batch_first=True)  # Final LSTM (we take the last hidden state)
        
        # Dense Layers
        self.fc1 = nn.Linear(32, 64)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout_rate)
        self.fc2 = nn.Linear(64, 32)
        self.fc_out = nn.Linear(32, horizon)
        
    def forward(self, x):
        # x shape: (batch, seq_len, features)
        x, _ = self.lstm1(x)
        x = self.bn1(x)
        x, _ = self.lstm2(x)
        x = self.bn2(x)
        x, _ = self.lstm3(x)  # x shape: (batch, seq_len, 32)
        
        # We take the output of the final time step
        x = x[:, -1, :]  # shape: (batch, 32)
        
        # Dense layers
        x = self.fc1(x)
        x = self.relu(x)
        x = self.dropout(x)
        
        x = self.fc2(x)
        x = self.relu(x)
        x = self.dropout(x)
        
        out = self.fc_out(x)
        return out

class PyTorchGRU(nn.Module):
    """
    Standard PyTorch GRU model matching the Keras stacked GRU structure.
    GRU(128) -> BatchNorm -> GRU(64) -> BatchNorm -> GRU(32) -> Dense(64) -> Dropout -> Dense(32) -> Dropout -> Dense(horizon)
    """
    def __init__(self, feature_count: int, seq_len: int, horizon: int, dropout_rate: float = 0.2):
        super().__init__()
        self.seq_len = seq_len
        self.feature_count = feature_count
        self.horizon = horizon
        
        # Stacked GRUs
        self.gru1 = nn.GRU(feature_count, 128, batch_first=True)
        self.bn1 = nn.LayerNorm(128)
        self.gru2 = nn.GRU(128, 64, batch_first=True)
        self.bn2 = nn.LayerNorm(64)
        self.gru3 = nn.GRU(64, 32, batch_first=True)
        
        # Dense Layers
        self.fc1 = nn.Linear(32, 64)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout_rate)
        self.fc2 = nn.Linear(64, 32)
        self.fc_out = nn.Linear(32, horizon)
        
    def forward(self, x):
        # x shape: (batch, seq_len, features)
        x, _ = self.gru1(x)
        x = self.bn1(x)
        x, _ = self.gru2(x)
        x = self.bn2(x)
        x, _ = self.gru3(x)
        
        # We take the output of the final time step
        x = x[:, -1, :]  # shape: (batch, 32)
        
        # Dense layers
        x = self.fc1(x)
        x = self.relu(x)
        x = self.dropout(x)
        
        x = self.fc2(x)
        x = self.relu(x)
        x = self.dropout(x)
        
        out = self.fc_out(x)
        return out

class PyTorchModelWrapper:
    """
    Wrapper for PyTorch LSTM/GRU models to match Keras training and prediction API.
    """
    def __init__(self, model_type: str = "LSTM", sequence_length: int = 60, prediction_horizon: int = 12, 
                 features_count: int = 50, batch_size: int = 256, epochs: int = 30, learning_rate: float = 0.001,
                 dropout_rate: float = 0.2, l2_regularization: float = 1e-4):
        self.model_type = model_type
        self.sequence_length = sequence_length
        self.prediction_horizon = prediction_horizon
        self.features_count = features_count
        self.batch_size = batch_size
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.dropout_rate = dropout_rate
        self.l2_regularization = l2_regularization
        
        self.scaler = MinMaxScaler(feature_range=(0, 1))
        self.target_scaler = MinMaxScaler(feature_range=(0, 1))
        self.is_trained = False
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        # Instantiate network
        if self.model_type.upper() == "GRU":
            self.network = PyTorchGRU(features_count, sequence_length, prediction_horizon, dropout_rate)
        else:
            self.network = PyTorchLSTM(features_count, sequence_length, prediction_horizon, dropout_rate)
            
        self.network.to(self.device)
        self.best_state = None

    def prepare_data(self, data: pd.DataFrame, target_column: str = 'close', is_inference: bool = False) -> Tuple[np.ndarray, np.ndarray]:
        """Prepare scaled sequences for PyTorch models."""
        if 'timestamp' in data.columns:
            data = data.sort_values('timestamp').reset_index(drop=True)
            
        # Extract features and targets
        feature_cols = [col for col in data.columns if col not in ['timestamp', 'datetime', target_column]]
        features = data[feature_cols].values
        
        # Fit or scale features
        if not self.is_trained:
            features_scaled = self.scaler.fit_transform(features)
        else:
            features_scaled = self.scaler.transform(features)
            
        self.features_count = len(feature_cols)
        
        # If the network features don't match the actual data features, rebuild it
        if not self.is_trained and hasattr(self.network, 'feature_count') and self.network.feature_count != self.features_count:
            if self.model_type.upper() == "GRU":
                self.network = PyTorchGRU(self.features_count, self.sequence_length, self.prediction_horizon, self.dropout_rate)
            else:
                self.network = PyTorchLSTM(self.features_count, self.sequence_length, self.prediction_horizon, self.dropout_rate)
            self.network.to(self.device)
            
        if is_inference:
            if len(features_scaled) < self.sequence_length:
                return np.array([], dtype=np.float32), np.array([], dtype=np.float32)
            X = [features_scaled[-self.sequence_length:]]
            return np.array(X, dtype=np.float32), np.array([], dtype=np.float32)

        # Standard training data extraction
        targets = data[target_column].values
        if not self.is_trained:
            targets_scaled = self.target_scaler.fit_transform(targets.reshape(-1, 1)).flatten()
        else:
            try:
                targets_scaled = self.target_scaler.transform(targets.reshape(-1, 1)).flatten()
            except Exception:
                targets_scaled = targets
                
        X, y = [], []
        for i in range(self.sequence_length, len(features_scaled) - self.prediction_horizon + 1):
            X.append(features_scaled[i - self.sequence_length : i])
            y.append(targets_scaled[i : i + self.prediction_horizon])
            
        return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)

    def train(self, X_train: np.ndarray, y_train: np.ndarray, 
              validation_data: Optional[Tuple[np.ndarray, np.ndarray]] = None) -> Dict[str, List[float]]:
        """Train the model with Early Stopping and Weight Decay (L2)."""
        logger.info(f"Training PyTorch {self.model_type} model on {len(X_train)} samples...")
        
        # Convert arrays to tensors
        train_dataset = TensorDataset(torch.from_numpy(X_train), torch.from_numpy(y_train))
        train_loader = DataLoader(train_dataset, batch_size=self.batch_size, shuffle=False)
        
        if validation_data:
            X_val, y_val = validation_data
            val_dataset = TensorDataset(torch.from_numpy(X_val), torch.from_numpy(y_val))
            val_loader = DataLoader(val_dataset, batch_size=self.batch_size, shuffle=False)
        else:
            val_loader = None
            
        # Optimizer with weight decay for L2 regularization
        optimizer = optim.Adam(
            self.network.parameters(), 
            lr=self.learning_rate, 
            weight_decay=self.l2_regularization
        )
        criterion = nn.MSELoss()
        
        history = {'loss': [], 'val_loss': []}
        best_val_loss = float('inf')
        patience = 8
        patience_counter = 0
        
        for epoch in range(1, self.epochs + 1):
            self.network.train()
            train_loss = 0.0
            for batch_X, batch_y in train_loader:
                batch_X, batch_y = batch_X.to(self.device), batch_y.to(self.device)
                
                optimizer.zero_grad()
                pred = self.network(batch_X)
                loss = criterion(pred, batch_y)
                loss.backward()
                optimizer.step()
                
                train_loss += loss.item() * batch_X.size(0)
                
            train_loss /= len(X_train)
            history['loss'].append(train_loss)
            
            # Validation
            if val_loader:
                self.network.eval()
                val_loss = 0.0
                with torch.no_grad():
                    for batch_X, batch_y in val_loader:
                        batch_X, batch_y = batch_X.to(self.device), batch_y.to(self.device)
                        pred = self.network(batch_X)
                        loss = criterion(pred, batch_y)
                        val_loss += loss.item() * batch_X.size(0)
                val_loss /= len(X_val)
                history['val_loss'].append(val_loss)
                logger.info(f"Epoch {epoch}/{self.epochs} | Train Loss: {train_loss:.6f} | Val Loss: {val_loss:.6f}")
                
                # Early stopping check
                if val_loss < best_val_loss:
                    best_val_loss = val_loss
                    self.best_state = {k: v.cpu().clone() for k, v in self.network.state_dict().items()}
                    patience_counter = 0
                else:
                    patience_counter += 1
                    if patience_counter >= patience:
                        logger.info(f"Early stopping triggered at epoch {epoch}")
                        break
            else:
                logger.info(f"Epoch {epoch}/{self.epochs} | Train Loss: {train_loss:.6f}")
                self.best_state = {k: v.cpu().clone() for k, v in self.network.state_dict().items()}
                
        # Restore best weights
        if self.best_state:
            self.network.load_state_dict(self.best_state)
            self.network.to(self.device)
            
        self.is_trained = True
        return history

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Generate prediction for input sequences."""
        self.network.eval()
        tensor_X = torch.from_numpy(X).to(self.device)
        with torch.no_grad():
            preds = self.network(tensor_X)
        preds_numpy = preds.cpu().numpy()
        # Inverse transform scaled outputs back to original close price scale
        return self.target_scaler.inverse_transform(preds_numpy)

    def predict_with_uncertainty(self, X: np.ndarray, n_samples: int = 50) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Generate prediction with uncertainty estimation via Monte Carlo Dropout."""
        self.network.train()  # Keep dropout layers active
        predictions = []
        
        tensor_X = torch.from_numpy(X).to(self.device)
        with torch.no_grad():
            for _ in range(n_samples):
                pred = self.network(tensor_X)
                predictions.append(pred.cpu().numpy())
                
        predictions = np.array(predictions)
        mean_pred = np.mean(predictions, axis=0)
        std_pred = np.std(predictions, axis=0)
        
        lower_bound = mean_pred - 1.96 * std_pred
        upper_bound = mean_pred + 1.96 * std_pred
        
        # Inverse transform all predictions back to original scale
        mean_orig = self.target_scaler.inverse_transform(mean_pred)
        lower_orig = self.target_scaler.inverse_transform(lower_bound)
        upper_orig = self.target_scaler.inverse_transform(upper_bound)
        
        return mean_orig, lower_orig, upper_orig

    def save_model(self, filepath: str):
        """Save PyTorch weights and MinMaxScaler."""
        # Save PyTorch state dict
        torch.save(self.network.state_dict(), f"{filepath}_pytorch_weights.pt")
        # Save MinMaxScaler
        joblib.dump(self.scaler, f"{filepath}_pytorch_scaler.pkl")
        joblib.dump(self.target_scaler, f"{filepath}_pytorch_target_scaler.pkl")
        
        # Save config
        config_dict = {
            'model_type': self.model_type,
            'sequence_length': self.sequence_length,
            'prediction_horizon': self.prediction_horizon,
            'features_count': self.features_count,
            'batch_size': self.batch_size,
            'dropout_rate': self.dropout_rate,
            'l2_regularization': self.l2_regularization
        }
        with open(f"{filepath}_pytorch_config.json", 'w') as f:
            json.dump(config_dict, f, indent=2)
            
        logger.info(f"PyTorch model saved to {filepath}")

    def load_model(self, filepath: str):
        """Load PyTorch weights and MinMaxScaler."""
        # Load config
        with open(f"{filepath}_pytorch_config.json", 'r') as f:
            config = json.load(f)
            
        self.model_type = config.get('model_type', 'LSTM')
        self.sequence_length = config.get('sequence_length', 60)
        self.prediction_horizon = config.get('prediction_horizon', 12)
        self.features_count = config.get('features_count', 50)
        
        # Re-build network
        if self.model_type.upper() == "GRU":
            self.network = PyTorchGRU(self.features_count, self.sequence_length, self.prediction_horizon, self.dropout_rate)
        else:
            self.network = PyTorchLSTM(self.features_count, self.sequence_length, self.prediction_horizon, self.dropout_rate)
            
        self.network.load_state_dict(torch.load(f"{filepath}_pytorch_weights.pt"))
        self.network.to(self.device)
        self.scaler = joblib.load(f"{filepath}_pytorch_scaler.pkl")
        
        # Safe load for target scaler
        target_scaler_path = f"{filepath}_pytorch_target_scaler.pkl"
        if os.path.exists(target_scaler_path):
            self.target_scaler = joblib.load(target_scaler_path)
        else:
            # Fallback if no target scaler exists (e.g. from legacy models)
            self.target_scaler = MinMaxScaler(feature_range=(0, 1))
            
        self.is_trained = True
        logger.info(f"PyTorch model loaded successfully from {filepath}")
