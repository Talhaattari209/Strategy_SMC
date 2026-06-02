# Requirements Document

## Introduction

This feature implements a world-class neural network trading system for US30 (Dow Jones Industrial Average) that combines historical OHLCV data from CSV files with live market data from yfinance. The system will use advanced machine learning algorithms to predict price movements and generate trading signals for 30-day periods, optimized for maximum profitability and minimal risk.

## Requirements

### Requirement 1

**User Story:** As a trader, I want a neural network that processes historical US30 data and live market feeds, so that I can get accurate price predictions for profitable trading decisions.

#### Acceptance Criteria

1. WHEN the system starts THEN it SHALL load and validate historical OHLCV data from the provided CSV file
2. WHEN historical data is loaded THEN the system SHALL fetch current US30 data using yfinance library
3. WHEN data is processed THEN the system SHALL create comprehensive engineered features including:
   - Trend indicators (SMA, EMA, MACD, ADX, Parabolic SAR)
   - Momentum indicators (RSI, Stochastic, Williams %R, CCI, MFI)
   - Volatility indicators (Bollinger Bands, ATR, Keltner Channels, VIX correlation)
   - Volume indicators (OBV, VWAP, A/D Line, Chaikin Money Flow)
   - Price patterns (candlestick patterns, support/resistance levels, Fibonacci retracements)
   - Market microstructure features (bid-ask spreads, order flow imbalance)
   - Macro-economic indicators correlation (interest rates, inflation, GDP)
4. WHEN features are ready THEN the system SHALL normalize and prepare data for neural network input

### Requirement 2

**User Story:** As a trader, I want the system to automatically select the best ML algorithm, so that I get the highest possible prediction accuracy without manual tuning.

#### Acceptance Criteria

1. WHEN training begins THEN the system SHALL evaluate multiple neural network architectures (LSTM, GRU, Transformer, CNN-LSTM hybrid)
2. WHEN architectures are tested THEN the system SHALL use cross-validation to measure performance metrics (Sharpe ratio, accuracy, precision, recall)
3. WHEN evaluation completes THEN the system SHALL automatically select the best performing model based on risk-adjusted returns
4. WHEN model is selected THEN the system SHALL optimize hyperparameters using advanced techniques (Bayesian optimization or genetic algorithms)

### Requirement 3

**User Story:** As a trader, I want real-time trading signals for 30-day periods, so that I can execute profitable trades with confidence.

#### Acceptance Criteria

1. WHEN the model is trained THEN the system SHALL generate buy/sell/hold signals with confidence scores
2. WHEN signals are generated THEN the system SHALL provide 30-day price targets and probability distributions
3. WHEN predictions are made THEN the system SHALL calculate risk metrics including Value at Risk (VaR) and maximum drawdown
4. WHEN trading signals are ready THEN the system SHALL output actionable recommendations with entry/exit points

### Requirement 4

**User Story:** As a trader, I want the system to continuously learn and adapt, so that it maintains peak performance in changing market conditions.

#### Acceptance Criteria

1. WHEN new market data arrives THEN the system SHALL update the model with online learning techniques
2. WHEN model performance degrades THEN the system SHALL trigger automatic retraining with expanded datasets
3. WHEN market regime changes are detected THEN the system SHALL adapt trading strategies accordingly
4. WHEN system runs THEN it SHALL log performance metrics and maintain prediction accuracy above 65% for directional moves