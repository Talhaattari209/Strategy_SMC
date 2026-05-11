import pandas as pd
import json
from typing import List, Dict, Any
from src.data.contracts import TradeCandidate, FeatureVector, LabelRecord

class DatasetBuilder:
    def __init__(self):
        self.records = []

    def add_entry(self, 
                  candidate: TradeCandidate, 
                  features: FeatureVector, 
                  label: Optional[LabelRecord] = None):
        """Add a new trade record to the dataset."""
        record = {
            "candidate_id": candidate.candidate_id,
            "symbol": candidate.symbol,
            "side": candidate.side,
            "scenario": candidate.scenario_type,
            "entry_time": candidate.entry_time.isoformat(),
            "entry_price": candidate.entry_price,
            "stop_loss": candidate.stop_loss,
            "take_profit": candidate.take_profit,
            **features.features
        }
        
        if label:
            record.update({
                "binary_label": label.binary_label,
                "rr_bucket": label.rr_bucket,
                "execution_quality": label.execution_quality
            })
            
        self.records.append(record)

    def save(self, path: str):
        """Save the dataset to a parquet file."""
        df = pd.DataFrame(self.records)
        df.to_parquet(path)
        print(f"Dataset saved to {path} with {len(df)} records.")
