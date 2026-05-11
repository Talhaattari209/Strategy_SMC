# Backtesting & Validation

The engine supports high-fidelity backtesting with multi-timeframe synchronization.

## Multi-timeframe Sync

The `BacktestEngine` processes candles from primary (e.g., H1) and secondary (e.g., M5) timeframes in chronological order. This ensures that:
- HTF structure and zones are always up-to-date.
- LTF confirmations can be used for entry without lookahead.
- Realistic fills are modeled using the lowest available resolution.

## Realism Modeling

- **Spread & Commission**: Configurable per symbol.
- **Slippage**: Stochastic modeling of fill quality based on volatility.
- **Exposure Limits**: Enforces risk management constraints during the run.

## Validation Metrics

- **Sharpe / Sortino Ratio**
- **Profit Factor**
- **Max Drawdown (Duration & Magnitude)**
- **Recovery Factor**
- **SMC Accuracy**: Percentage of successful trades per scenario type.
