# Design Document

## Overview

The US30 Neural Trading System is a sophisticated machine learning platform that combines multiple neural network architectures to predict Dow Jones Industrial Average price movements. The system uses ensemble methods, advanced feature engineering, and adaptive learning to achieve world-class trading performance.

## Architecture

### System Components

```mermaid
graph TD
    A[CSV Data Loader] --> B[Data Preprocessor]
    C[YFinance API] --> B
    B --> D[Feature Engineer]
    D --> E[Model Selector]
    E --> F[Neural Network Ensemble]
    F --> G[Signal Generator]
    G --> H[Risk Manager]
    H --> I[Trading Output]
    
    J[Performance Monitor] --> E
    K[Market Regime Detector] --> F
```

### Data Flow Architecture

1. **Data Ingestion Layer**: Handles CSV parsing and yfinance API calls
2. **Feature Engineering Layer**: Creates 100+ technical and fundamental indicators
3. **Model Selection Layer**: Automatically chooses optimal neural network architecture
4. **Prediction Layer**: Ensemble of specialized neural networks
5. **Signal Generation Layer**: Converts predictions to actionable trading signals
6. **Risk Management Layer**: Applies position sizing and risk controls

## Components and Interfaces

### 1. Data Manager (`data_manager.py`)
- **Purpose**: Unified data handling for historical CSV and live market data
- **Key Methods**:
  - `load_csv_data()`: Parse and validate historical OHLCV data
  - `fetch_live_data()`: Get current US30 data via yfinance
  - `merge_datasets()`: Combine historical and live data streams
  - `validate_data_quality()`: Check for gaps, outliers, and inconsistencies

### 2. Feature Engineering Engine (`feature_engine.py`)
- **Purpose**: Generate comprehensive technical indicators and market features
- **Key Methods**:
  - `calculate_trend_indicators()`: SMA, EMA, MACD, ADX, Parabolic SAR
  - `calculate_momentum_indicators()`: RSI, Stochastic, Williams %R, CCI, MFI
  - `calculate_volatility_indicators()`: Bollinger Bands, ATR, Keltner Channels
  - `calculate_volume_indicators()`: OBV, VWAP, A/D Line, Chaikin Money Flow
  - `detect_price_patterns()`: Candlestick patterns, support/resistance
  - `create_lagged_features()`: Multi-timeframe feature engineering
  - `normalize_features()`: Robust scaling and normalization

### 3. Neural Network System (`neural_system.py`)
- **Purpose**: Advanced ML model selection, training, and ensemble prediction
- **Key Methods**:
  - `evaluate_architectures()`: Test LSTM, GRU, Transformer, CNN-LSTM models
  - `optimize_hyperparameters()`: Bayesian optimization for best parameters
  - `train_ensemble()`: Train multiple models with different architectures
  - `predict_with_uncertainty()`: Generate predictions with confidence intervals
  - `adaptive_learning()`: Online learning and model updates
  - `detect_regime_change()`: Market condition monitoring

### 4. Trading Signal Generator (`signal_generator.py`)
- **Purpose**: Convert ML predictions into actionable trading signals
- **Key Methods**:
  - `generate_signals()`: Create buy/sell/hold recommendations
  - `calculate_position_size()`: Risk-based position sizing
  - `set_stop_loss_take_profit()`: Dynamic risk management levels
  - `calculate_risk_metrics()`: VaR, Sharpe ratio, maximum drawdown
  - `output_trading_recommendations()`: Format signals for execution

## Data Models

### Market Data Structure
```python
@dataclass
class MarketData:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    
@dataclass
class TechnicalIndicators:
    trend_indicators: Dict[str, float]
    momentum_indicators: Dict[str, float]
    volatility_indicators: Dict[str, float]
    volume_indicators: Dict[str, float]
    pattern_signals: Dict[str, bool]
```

### Trading Signal Structure
```python
@dataclass
class TradingSignal:
    signal_type: str  # 'BUY', 'SELL', 'HOLD'
    confidence: float  # 0.0 to 1.0
    target_price: float
    stop_loss: float
    take_profit: float
    position_size: float
    risk_reward_ratio: float
    expected_return: float
    time_horizon: int  # days
```

## Neural Network Architecture Selection

### Model Candidates
1. **LSTM Networks**: For sequential pattern recognition in price data
2. **GRU Networks**: Faster training alternative to LSTM
3. **Transformer Models**: Attention-based architecture for complex patterns
4. **CNN-LSTM Hybrid**: Combines convolutional and recurrent layers
5. **Ensemble Methods**: Weighted combination of top-performing models

### Automatic Model Selection Criteria
- **Sharpe Ratio**: Risk-adjusted returns
- **Information Ratio**: Excess returns per unit of tracking error
- **Maximum Drawdown**: Worst peak-to-trough decline
- **Win Rate**: Percentage of profitable trades
- **Profit Factor**: Gross profit / Gross loss ratio

## Error Handling

### Data Quality Issues
- **Missing Data**: Forward fill, interpolation, or exclusion strategies
- **Outliers**: Statistical detection and robust handling methods
- **Market Gaps**: Weekend/holiday gap adjustment algorithms
- **API Failures**: Fallback data sources and retry mechanisms

### Model Performance Issues
- **Overfitting Detection**: Cross-validation and out-of-sample testing
- **Concept Drift**: Automatic model retraining triggers
- **Low Confidence Predictions**: Signal filtering and uncertainty quantification
- **Market Regime Changes**: Adaptive model switching

## Testing Strategy

### Backtesting Framework
- **Walk-Forward Analysis**: Progressive model training and testing
- **Monte Carlo Simulation**: Stress testing under various market conditions
- **Paper Trading**: Real-time validation without capital risk
- **Performance Attribution**: Detailed analysis of returns sources

### Validation Methods
- **Time Series Cross-Validation**: Respects temporal order of financial data
- **Purged Cross-Validation**: Prevents data leakage in overlapping samples
- **Combinatorial Purged Cross-Validation**: Advanced validation for financial ML

### Key Performance Metrics
- **Annualized Return**: Compound annual growth rate
- **Volatility**: Standard deviation of returns
- **Sharpe Ratio**: Risk-adjusted performance measure
- **Sortino Ratio**: Downside risk-adjusted returns
- **Calmar Ratio**: Return to maximum drawdown ratio
- **Information Ratio**: Active return per unit of active risk