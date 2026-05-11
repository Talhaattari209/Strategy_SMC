import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import joblib
import os

from sklearn.model_selection import TimeSeriesSplit
import numpy as np

class MLPipeline:
    def __init__(self, model_path: str = "models/meta_model.joblib"):
        self.model_path = model_path
        self.model = RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42)
        self.version = datetime.now().strftime("%Y%m%d_%H%M")

    def train_walk_forward(self, data_path: str):
        """Train using walk-forward validation (TimeSeriesSplit)."""
        df = pd.read_parquet(data_path)
        X, y = self._prepare_data(df)
        
        tscv = TimeSeriesSplit(n_splits=5)
        scores = []
        
        for train_index, test_index in tscv.split(X):
            X_train, X_test = X.iloc[train_index], X.iloc[test_index]
            y_train, y_test = y.iloc[train_index], y.iloc[test_index]
            
            # Apply embargo if needed
            self.model.fit(X_train, y_train)
            scores.append(self.model.score(X_test, y_test))
            
        print(f"Average Walk-Forward Accuracy: {np.mean(scores):.4f}")
        
        # Final fit on all data
        self.model.fit(X, y)
        self.save()

    def _prepare_data(self, df: pd.DataFrame):
        exclude = ["candidate_id", "symbol", "entry_time", "binary_label", "rr_bucket", "drawdown_bucket", "scenario"]
        X = df.drop(columns=[c for c in exclude if c in df.columns])
        y = df["binary_label"]
        return X, y

    def save(self):
        path = f"models/meta_model_v{self.version}.joblib"
        os.makedirs("models", exist_ok=True)
        joblib.dump(self.model, path)
        print(f"Model saved as v{self.version}")

    def predict_probability(self, features: dict) -> float:
        """Predict the probability of a trade being successful."""
        df_features = pd.DataFrame([features])
        return self.model.predict_proba(df_features)[0][1]
