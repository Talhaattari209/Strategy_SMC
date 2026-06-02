"""
US30 Neural Trading System - Data Management Module

This module handles data ingestion from CSV files and yfinance API,
providing unified data structures and quality validation.
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import Optional, Dict, List, Tuple
import logging
import warnings
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class MarketData:
    """Unified market data structure for OHLCV data"""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    
    def __post_init__(self):
        """Validate data integrity after initialization"""
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError(f"Invalid OHLC data: High={self.high}, Low={self.low}, Open={self.open}, Close={self.close}")
        if self.volume < 0:
            raise ValueError(f"Invalid volume: {self.volume}")

@dataclass
class DataQualityReport:
    """Data quality assessment report"""
    total_records: int
    missing_values: Dict[str, int]
    outliers_detected: int
    data_gaps: List[Tuple[datetime, datetime]]
    quality_score: float
    issues: List[str]


class DataManager:
    """
    Comprehensive data management system for US30 trading data.
    Handles CSV parsing, yfinance integration, and data quality validation.
    """
    
    def __init__(self):
        self.historical_data: Optional[pd.DataFrame] = None
        self.live_data: Optional[pd.DataFrame] = None
        self.merged_data: Optional[pd.DataFrame] = None
        self.quality_report: Optional[DataQualityReport] = None
        
    def load_csv_data(self, csv_path: str) -> pd.DataFrame:
        """
        Load and validate historical OHLCV data from CSV file.
        
        Args:
            csv_path: Path to the CSV file containing historical data
            
        Returns:
            pd.DataFrame: Validated historical market data
            
        Raises:
            FileNotFoundError: If CSV file doesn't exist
            ValueError: If data validation fails
        """
        try:
            # Check if file exists
            if not Path(csv_path).exists():
                raise FileNotFoundError(f"CSV file not found: {csv_path}")
            
            logger.info(f"Loading historical data from {csv_path}")
            
            # Load CSV with robust parsing
            df = pd.read_csv(csv_path)
            
            # Standardize column names
            df.columns = df.columns.str.strip().str.lower()
            column_mapping = {
                'local time': 'timestamp',
                'open': 'open',
                'high': 'high', 
                'low': 'low',
                'close': 'close',
                'volume': 'volume'
            }
            
            df = df.rename(columns=column_mapping)
            
            # Parse timestamp with timezone handling
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce', utc=True)
            
            # Convert to timezone-naive for consistency
            if df['timestamp'].dt.tz is not None:
                df['timestamp'] = df['timestamp'].dt.tz_localize(None)
            
            # Remove rows with invalid timestamps
            initial_count = len(df)
            df = df.dropna(subset=['timestamp'])
            if len(df) < initial_count:
                logger.warning(f"Removed {initial_count - len(df)} rows with invalid timestamps")
            
            # Sort by timestamp
            df = df.sort_values('timestamp').reset_index(drop=True)
            
            # Validate OHLCV data
            df = self._validate_ohlcv_data(df)
            
            # Store historical data
            self.historical_data = df
            
            logger.info(f"Successfully loaded {len(df)} historical records")
            return df
            
        except Exception as e:
            logger.error(f"Error loading CSV data: {str(e)}")
            raise
    
    def fetch_live_data(self, symbol: str = "^DJI", period: str = "1mo") -> pd.DataFrame:
        """
        Fetch current US30 data using yfinance API with error handling.
        
        Args:
            symbol: Yahoo Finance symbol for US30 (default: ^DJI)
            period: Data period to fetch (default: 1mo)
            
        Returns:
            pd.DataFrame: Live market data
            
        Raises:
            ConnectionError: If API call fails
            ValueError: If no data is returned
        """
        try:
            logger.info(f"Fetching live data for {symbol}")
            
            # Create yfinance ticker object
            ticker = yf.Ticker(symbol)
            
            # Fetch historical data (yfinance doesn't provide true real-time)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                df = ticker.history(period=period, interval="1d")
            
            if df.empty:
                raise ValueError(f"No data returned for symbol {symbol}")
            
            # Standardize column names and structure
            df = df.reset_index()
            df.columns = df.columns.str.lower()
            df = df.rename(columns={'date': 'timestamp'})
            
            # Ensure timestamp is timezone-naive for consistency
            if df['timestamp'].dt.tz is not None:
                df['timestamp'] = df['timestamp'].dt.tz_localize(None)
            
            # Validate the fetched data
            df = self._validate_ohlcv_data(df)
            
            # Store live data
            self.live_data = df
            
            logger.info(f"Successfully fetched {len(df)} live records")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching live data: {str(e)}")
            raise ConnectionError(f"Failed to fetch live data: {str(e)}")
    
    def merge_datasets(self) -> pd.DataFrame:
        """
        Combine historical and live data streams into unified dataset.
        
        Returns:
            pd.DataFrame: Merged and deduplicated market data
            
        Raises:
            ValueError: If no data is available to merge
        """
        try:
            if self.historical_data is None and self.live_data is None:
                raise ValueError("No data available to merge. Load historical or live data first.")
            
            logger.info("Merging historical and live datasets")
            
            datasets = []
            
            if self.historical_data is not None:
                datasets.append(self.historical_data)
                logger.info(f"Historical data: {len(self.historical_data)} records")
            
            if self.live_data is not None:
                datasets.append(self.live_data)
                logger.info(f"Live data: {len(self.live_data)} records")
            
            # Concatenate datasets
            merged_df = pd.concat(datasets, ignore_index=True)
            
            # Remove duplicates based on timestamp, keeping the most recent
            merged_df = merged_df.sort_values('timestamp')
            merged_df = merged_df.drop_duplicates(subset=['timestamp'], keep='last')
            
            # Sort by timestamp
            merged_df = merged_df.sort_values('timestamp').reset_index(drop=True)
            
            # Store merged data
            self.merged_data = merged_df
            
            logger.info(f"Successfully merged datasets: {len(merged_df)} total records")
            return merged_df
            
        except Exception as e:
            logger.error(f"Error merging datasets: {str(e)}")
            raise
    
    def validate_data_quality(self, df: Optional[pd.DataFrame] = None) -> DataQualityReport:
        """
        Comprehensive data quality validation and reporting.
        
        Args:
            df: DataFrame to validate (uses merged_data if None)
            
        Returns:
            DataQualityReport: Detailed quality assessment
        """
        try:
            if df is None:
                df = self.merged_data
            
            if df is None or df.empty:
                raise ValueError("No data available for quality validation")
            
            logger.info("Performing data quality validation")
            
            # Initialize quality metrics
            total_records = len(df)
            missing_values = {}
            outliers_detected = 0
            data_gaps = []
            issues = []
            
            # Check for missing values
            for column in ['open', 'high', 'low', 'close', 'volume']:
                missing_count = df[column].isna().sum()
                missing_values[column] = missing_count
                if missing_count > 0:
                    issues.append(f"Missing values in {column}: {missing_count}")
            
            # Detect outliers using IQR method
            numeric_columns = ['open', 'high', 'low', 'close', 'volume']
            for column in numeric_columns:
                if column in df.columns:
                    Q1 = df[column].quantile(0.25)
                    Q3 = df[column].quantile(0.75)
                    IQR = Q3 - Q1
                    lower_bound = Q1 - 1.5 * IQR
                    upper_bound = Q3 + 1.5 * IQR
                    
                    outliers = df[(df[column] < lower_bound) | (df[column] > upper_bound)]
                    outliers_detected += len(outliers)
            
            # Detect data gaps (missing trading days)
            df_sorted = df.sort_values('timestamp')
            timestamps = df_sorted['timestamp'].dt.date
            
            for i in range(1, len(timestamps)):
                current_date = timestamps.iloc[i]
                previous_date = timestamps.iloc[i-1]
                gap_days = (current_date - previous_date).days
                
                # Flag gaps longer than 3 days (accounting for weekends)
                if gap_days > 3:
                    data_gaps.append((previous_date, current_date))
                    issues.append(f"Data gap detected: {previous_date} to {current_date} ({gap_days} days)")
            
            # Validate OHLC relationships
            invalid_ohlc = 0
            for _, row in df.iterrows():
                if (row['high'] < max(row['open'], row['close']) or 
                    row['low'] > min(row['open'], row['close'])):
                    invalid_ohlc += 1
            
            if invalid_ohlc > 0:
                issues.append(f"Invalid OHLC relationships: {invalid_ohlc} records")
            
            # Calculate quality score (0-100)
            quality_score = 100.0
            
            # Penalize for missing values
            missing_penalty = sum(missing_values.values()) / total_records * 20
            quality_score -= missing_penalty
            
            # Penalize for outliers
            outlier_penalty = outliers_detected / total_records * 15
            quality_score -= outlier_penalty
            
            # Penalize for data gaps
            gap_penalty = len(data_gaps) * 5
            quality_score -= gap_penalty
            
            # Penalize for invalid OHLC
            ohlc_penalty = invalid_ohlc / total_records * 25
            quality_score -= ohlc_penalty
            
            quality_score = max(0, quality_score)
            
            # Create quality report
            self.quality_report = DataQualityReport(
                total_records=total_records,
                missing_values=missing_values,
                outliers_detected=outliers_detected,
                data_gaps=data_gaps,
                quality_score=quality_score,
                issues=issues
            )
            
            logger.info(f"Data quality validation complete. Score: {quality_score:.2f}/100")
            
            return self.quality_report
            
        except Exception as e:
            logger.error(f"Error in data quality validation: {str(e)}")
            raise
    
    def _validate_ohlcv_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Internal method to validate and clean OHLCV data.
        
        Args:
            df: DataFrame with OHLCV data
            
        Returns:
            pd.DataFrame: Validated and cleaned data
        """
        try:
            # Ensure required columns exist
            required_columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
            missing_columns = [col for col in required_columns if col not in df.columns]
            
            if missing_columns:
                raise ValueError(f"Missing required columns: {missing_columns}")
            
            # Convert numeric columns to float
            numeric_columns = ['open', 'high', 'low', 'close', 'volume']
            for col in numeric_columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # Remove rows with any NaN values in OHLCV columns
            initial_count = len(df)
            df = df.dropna(subset=numeric_columns)
            
            if len(df) < initial_count:
                logger.warning(f"Removed {initial_count - len(df)} rows with invalid OHLCV data")
            
            # Validate OHLC relationships and fix minor inconsistencies
            for idx, row in df.iterrows():
                # Ensure high is the maximum and low is the minimum
                max_price = max(row['open'], row['close'])
                min_price = min(row['open'], row['close'])
                
                if row['high'] < max_price:
                    df.at[idx, 'high'] = max_price
                    logger.warning(f"Fixed high price at index {idx}")
                
                if row['low'] > min_price:
                    df.at[idx, 'low'] = min_price
                    logger.warning(f"Fixed low price at index {idx}")
            
            # Ensure volume is non-negative
            df['volume'] = df['volume'].abs()
            
            return df
            
        except Exception as e:
            logger.error(f"Error validating OHLCV data: {str(e)}")
            raise
    
    def get_data_summary(self) -> Dict:
        """
        Get comprehensive summary of loaded data.
        
        Returns:
            Dict: Summary statistics and information
        """
        summary = {
            'historical_data': None,
            'live_data': None,
            'merged_data': None,
            'quality_report': None
        }
        
        if self.historical_data is not None:
            summary['historical_data'] = {
                'records': len(self.historical_data),
                'date_range': (
                    self.historical_data['timestamp'].min(),
                    self.historical_data['timestamp'].max()
                ),
                'columns': list(self.historical_data.columns)
            }
        
        if self.live_data is not None:
            summary['live_data'] = {
                'records': len(self.live_data),
                'date_range': (
                    self.live_data['timestamp'].min(),
                    self.live_data['timestamp'].max()
                ),
                'columns': list(self.live_data.columns)
            }
        
        if self.merged_data is not None:
            summary['merged_data'] = {
                'records': len(self.merged_data),
                'date_range': (
                    self.merged_data['timestamp'].min(),
                    self.merged_data['timestamp'].max()
                ),
                'columns': list(self.merged_data.columns)
            }
        
        if self.quality_report is not None:
            summary['quality_report'] = {
                'quality_score': self.quality_report.quality_score,
                'total_issues': len(self.quality_report.issues),
                'outliers': self.quality_report.outliers_detected
            }
        
        return summary


# Example usage and testing functions
if __name__ == "__main__":
    # Initialize data manager
    dm = DataManager()
    
    try:
        # Load historical data
        historical_df = dm.load_csv_data("dataz.csv")
        print(f"Loaded {len(historical_df)} historical records")
        
        # Fetch live data
        live_df = dm.fetch_live_data("^DJI", period="1mo")
        print(f"Fetched {len(live_df)} live records")
        
        # Merge datasets
        merged_df = dm.merge_datasets()
        print(f"Merged dataset contains {len(merged_df)} records")
        
        # Validate data quality
        quality_report = dm.validate_data_quality()
        print(f"Data quality score: {quality_report.quality_score:.2f}/100")
        
        # Print summary
        summary = dm.get_data_summary()
        print("\nData Summary:")
        for key, value in summary.items():
            if value is not None:
                print(f"{key}: {value}")
        
    except Exception as e:
        print(f"Error: {str(e)}")