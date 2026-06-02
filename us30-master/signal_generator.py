"""
US30 Neural Trading System - Signal Generator

This module converts neural network predictions into actionable trading signals
with confidence scores, risk management, and 30-day price targets.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
from scipy import stats
import warnings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
warnings.filterwarnings('ignore')

@dataclass
class TradingSignal:
    """Trading signal with comprehensive information"""
    signal_type: str  # 'BUY', 'SELL', 'HOLD'
    confidence: float  # 0.0 to 1.0
    target_price: float
    current_price: float
    stop_loss: float
    take_profit: float
    position_size: float
    risk_reward_ratio: float
    expected_return: float
    time_horizon: int  # days
    probability_up: float
    probability_down: float
    max_drawdown_risk: float
    var_95: float  # Value at Risk 95%
    timestamp: datetime
    model_ensemble_weights: Dict[str, float]
    technical_confirmation: Dict[str, bool]

@dataclass
class PriceTarget:
    """30-day price target with probability distribution"""
    target_price: float
    probability: float
    confidence_interval_lower: float
    confidence_interval_upper: float
    days_to_target: int
    risk_adjusted_target: float

@dataclass
class RiskMetrics:
    """Comprehensive risk metrics for position"""
    value_at_risk_95: float
    value_at_risk_99: float
    expected_shortfall: float
    maximum_drawdown: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    volatility: float
    beta: float
    correlation_market: float


class SignalGenerator:
    """
    Converts neural network predictions into actionable trading signals
    with confidence scores and 30-day price targets.
    """
    
    def __init__(self, 
                 confidence_threshold: float = 0.6,
                 risk_free_rate: float = 0.02,
                 market_volatility: float = 0.20):
        """
        Initialize signal generator with configuration.
        
        Args:
            confidence_threshold: Minimum confidence for signal generation
            risk_free_rate: Risk-free rate for Sharpe ratio calculation
            market_volatility: Market volatility for risk calculations
        """
        self.confidence_threshold = confidence_threshold
        self.risk_free_rate = risk_free_rate
        self.market_volatility = market_volatility
        self.signal_history: List[TradingSignal] = []
        
    def generate_signals(self, 
                        predictions: np.ndarray,
                        current_price: float,
                        prediction_uncertainty: Tuple[np.ndarray, np.ndarray],
                        model_weights: Dict[str, float],
                        technical_indicators: Optional[Dict[str, float]] = None,
                        timestamp: Optional[datetime] = None) -> TradingSignal:
        """
        Generate trading signal from neural network predictions.
        
        Args:
            predictions: Array of price predictions for next 30 days
            current_price: Current market price
            prediction_uncertainty: Tuple of (lower_bound, upper_bound) predictions
            model_weights: Weights of ensemble models
            technical_indicators: Optional technical analysis indicators
            timestamp: Signal generation timestamp
            
        Returns:
            TradingSignal: Complete trading signal with all metrics
        """
        if timestamp is None:
            timestamp = datetime.now()
            
        # Calculate price targets and probabilities
        price_targets = self._calculate_price_targets(predictions, current_price, prediction_uncertainty)
        
        # Determine signal type and confidence
        signal_type, confidence = self._determine_signal_type(predictions, current_price, prediction_uncertainty)
        
        # Calculate risk metrics
        risk_metrics = self._calculate_risk_metrics(predictions, current_price, prediction_uncertainty)
        
        # Calculate position sizing
        position_size = self._calculate_position_size(confidence, risk_metrics, current_price)
        
        # Set stop loss and take profit levels
        stop_loss, take_profit = self._calculate_stop_loss_take_profit(
            signal_type, current_price, predictions, risk_metrics
        )
        
        # Calculate expected return and risk-reward ratio
        expected_return = self._calculate_expected_return(predictions, current_price)
        risk_reward_ratio = self._calculate_risk_reward_ratio(
            current_price, take_profit, stop_loss, signal_type
        )
        
        # Technical confirmation
        technical_confirmation = self._get_technical_confirmation(
            technical_indicators, signal_type
        ) if technical_indicators else {}
        
        # Create trading signal
        signal = TradingSignal(
            signal_type=signal_type,
            confidence=confidence,
            target_price=price_targets['30_day_target'],
            current_price=current_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            position_size=position_size,
            risk_reward_ratio=risk_reward_ratio,
            expected_return=expected_return,
            time_horizon=30,
            probability_up=price_targets['probability_up'],
            probability_down=price_targets['probability_down'],
            max_drawdown_risk=risk_metrics.maximum_drawdown,
            var_95=risk_metrics.value_at_risk_95,
            timestamp=timestamp,
            model_ensemble_weights=model_weights,
            technical_confirmation=technical_confirmation
        )
        
        # Store signal in history
        self.signal_history.append(signal)
        
        logger.info(f"Generated {signal_type} signal with {confidence:.2f} confidence at ${current_price:.2f}")
        
        return signal
    
    def _calculate_price_targets(self, 
                               predictions: np.ndarray,
                               current_price: float,
                               uncertainty: Tuple[np.ndarray, np.ndarray]) -> Dict[str, float]:
        """
        Calculate 30-day price targets with probability distributions.
        
        Args:
            predictions: Price predictions array
            current_price: Current market price
            uncertainty: Prediction uncertainty bounds
            
        Returns:
            Dict: Price targets and probabilities
        """
        lower_bound, upper_bound = uncertainty
        
        # 30-day target (final prediction)
        target_30_day = predictions[-1] if len(predictions) > 0 else current_price
        
        # Calculate probability distributions
        mean_prediction = np.mean(predictions)
        std_prediction = np.std(predictions)
        
        # Probability of upward movement
        prob_up = 1 - stats.norm.cdf(current_price, mean_prediction, std_prediction)
        prob_down = 1 - prob_up
        
        # Confidence intervals for 30-day target
        confidence_lower = lower_bound[-1] if len(lower_bound) > 0 else current_price * 0.95
        confidence_upper = upper_bound[-1] if len(upper_bound) > 0 else current_price * 1.05
        
        # Risk-adjusted target (conservative estimate)
        risk_adjustment = 0.8  # 20% haircut for risk
        if target_30_day > current_price:
            risk_adjusted_target = current_price + (target_30_day - current_price) * risk_adjustment
        else:
            risk_adjusted_target = current_price - (current_price - target_30_day) * risk_adjustment
        
        return {
            '30_day_target': float(target_30_day),
            'probability_up': float(prob_up),
            'probability_down': float(prob_down),
            'confidence_lower': float(confidence_lower),
            'confidence_upper': float(confidence_upper),
            'risk_adjusted_target': float(risk_adjusted_target),
            'expected_return': float((target_30_day - current_price) / current_price)
        }
    
    def _determine_signal_type(self, 
                             predictions: np.ndarray,
                             current_price: float,
                             uncertainty: Tuple[np.ndarray, np.ndarray]) -> Tuple[str, float]:
        """
        Determine signal type (BUY/SELL/HOLD) and confidence score.
        
        Args:
            predictions: Price predictions array
            current_price: Current market price
            uncertainty: Prediction uncertainty bounds
            
        Returns:
            Tuple: (signal_type, confidence_score)
        """
        if len(predictions) == 0:
            return "HOLD", 0.0
            
        lower_bound, upper_bound = uncertainty
        
        # Calculate expected price change
        final_prediction = predictions[-1]
        price_change_pct = (final_prediction - current_price) / current_price
        
        # Calculate confidence based on uncertainty
        if len(lower_bound) > 0 and len(upper_bound) > 0:
            uncertainty_range = upper_bound[-1] - lower_bound[-1]
            relative_uncertainty = uncertainty_range / current_price
            base_confidence = max(0.0, 1.0 - relative_uncertainty * 2)  # Higher uncertainty = lower confidence
        else:
            base_confidence = 0.5
        
        # Adjust confidence based on magnitude of predicted change
        magnitude_boost = min(abs(price_change_pct) * 5, 0.3)  # Up to 30% boost for large moves
        confidence = min(base_confidence + magnitude_boost, 1.0)
        
        # Determine signal type based on predicted change and confidence
        if confidence < self.confidence_threshold:
            return "HOLD", confidence
        
        if price_change_pct > 0.02:  # 2% threshold for BUY
            return "BUY", confidence
        elif price_change_pct < -0.02:  # 2% threshold for SELL
            return "SELL", confidence
        else:
            return "HOLD", confidence
    
    def _calculate_risk_metrics(self, 
                              predictions: np.ndarray,
                              current_price: float,
                              uncertainty: Tuple[np.ndarray, np.ndarray]) -> RiskMetrics:
        """
        Calculate comprehensive risk metrics for the position.
        
        Args:
            predictions: Price predictions array
            current_price: Current market price
            uncertainty: Prediction uncertainty bounds
            
        Returns:
            RiskMetrics: Comprehensive risk assessment
        """
        if len(predictions) == 0:
            return RiskMetrics(0, 0, 0, 0, 0, 0, 0, self.market_volatility, 1.0, 0.5)
        
        # Calculate returns
        returns = np.diff(predictions) / predictions[:-1]
        
        # Value at Risk calculations
        var_95 = np.percentile(returns, 5) if len(returns) > 0 else 0.0
        var_99 = np.percentile(returns, 1) if len(returns) > 0 else 0.0
        
        # Expected Shortfall (Conditional VaR)
        expected_shortfall = np.mean(returns[returns <= var_95]) if len(returns[returns <= var_95]) > 0 else var_95
        
        # Maximum Drawdown
        cumulative_returns = np.cumprod(1 + returns) if len(returns) > 0 else np.array([1.0])
        running_max = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0.0
        
        # Volatility
        volatility = np.std(returns) * np.sqrt(252) if len(returns) > 0 else self.market_volatility
        
        # Sharpe Ratio
        mean_return = np.mean(returns) * 252 if len(returns) > 0 else 0.0
        sharpe_ratio = (mean_return - self.risk_free_rate) / volatility if volatility > 0 else 0.0
        
        # Sortino Ratio (downside deviation)
        downside_returns = returns[returns < 0] if len(returns) > 0 else np.array([])
        downside_deviation = np.std(downside_returns) * np.sqrt(252) if len(downside_returns) > 0 else volatility
        sortino_ratio = (mean_return - self.risk_free_rate) / downside_deviation if downside_deviation > 0 else 0.0
        
        # Calmar Ratio
        calmar_ratio = mean_return / abs(max_drawdown) if max_drawdown != 0 else 0.0
        
        # Beta (assuming market correlation)
        beta = volatility / self.market_volatility if self.market_volatility > 0 else 1.0
        
        # Market correlation (simplified)
        correlation_market = min(0.8, max(0.2, 1.0 - abs(volatility - self.market_volatility)))
        
        return RiskMetrics(
            value_at_risk_95=float(var_95),
            value_at_risk_99=float(var_99),
            expected_shortfall=float(expected_shortfall),
            maximum_drawdown=float(max_drawdown),
            sharpe_ratio=float(sharpe_ratio),
            sortino_ratio=float(sortino_ratio),
            calmar_ratio=float(calmar_ratio),
            volatility=float(volatility),
            beta=float(beta),
            correlation_market=float(correlation_market)
        )
    
    def _calculate_position_size(self, 
                               confidence: float,
                               risk_metrics: RiskMetrics,
                               current_price: float,
                               max_risk_per_trade: float = 0.02) -> float:
        """
        Calculate optimal position size based on confidence and risk metrics.
        
        Args:
            confidence: Signal confidence score
            risk_metrics: Risk assessment metrics
            current_price: Current market price
            max_risk_per_trade: Maximum risk per trade (2% default)
            
        Returns:
            float: Position size as percentage of portfolio
        """
        # Base position size from confidence
        base_size = confidence * 0.1  # Max 10% of portfolio
        
        # Adjust for risk metrics
        risk_adjustment = 1.0
        
        # Reduce size for high volatility
        if risk_metrics.volatility > self.market_volatility * 1.5:
            risk_adjustment *= 0.7
        
        # Reduce size for high drawdown risk
        if abs(risk_metrics.maximum_drawdown) > 0.1:  # 10% drawdown
            risk_adjustment *= 0.8
        
        # Reduce size for poor Sharpe ratio
        if risk_metrics.sharpe_ratio < 0.5:
            risk_adjustment *= 0.6
        
        # Apply Kelly Criterion for optimal sizing
        if risk_metrics.sharpe_ratio > 0:
            kelly_fraction = risk_metrics.sharpe_ratio / (risk_metrics.volatility ** 2)
            kelly_fraction = min(kelly_fraction, 0.25)  # Cap at 25%
            base_size = min(base_size, kelly_fraction)
        
        # Final position size
        position_size = base_size * risk_adjustment
        
        # Ensure position size respects maximum risk
        max_position = max_risk_per_trade / abs(risk_metrics.value_at_risk_95) if risk_metrics.value_at_risk_95 != 0 else 0.02
        position_size = min(position_size, max_position)
        
        return max(0.001, min(position_size, 0.1))  # Between 0.1% and 10%
    
    def _calculate_stop_loss_take_profit(self, 
                                       signal_type: str,
                                       current_price: float,
                                       predictions: np.ndarray,
                                       risk_metrics: RiskMetrics) -> Tuple[float, float]:
        """
        Calculate dynamic stop loss and take profit levels.
        
        Args:
            signal_type: BUY, SELL, or HOLD
            current_price: Current market price
            predictions: Price predictions array
            risk_metrics: Risk assessment metrics
            
        Returns:
            Tuple: (stop_loss, take_profit) prices
        """
        if signal_type == "HOLD" or len(predictions) == 0:
            return current_price, current_price
        
        # Base stop loss using ATR-like calculation
        volatility_stop = risk_metrics.volatility / np.sqrt(252) * current_price * 2  # 2x daily volatility
        
        # Dynamic stop based on maximum drawdown
        drawdown_stop = abs(risk_metrics.maximum_drawdown) * current_price
        
        # Use the more conservative stop
        base_stop_distance = max(volatility_stop, drawdown_stop, current_price * 0.02)  # Min 2%
        
        if signal_type == "BUY":
            stop_loss = current_price - base_stop_distance
            
            # Take profit based on prediction and risk-reward ratio
            target_price = predictions[-1] if len(predictions) > 0 else current_price * 1.05
            min_take_profit = current_price + base_stop_distance * 2  # 2:1 risk-reward minimum
            take_profit = max(target_price, min_take_profit)
            
        else:  # SELL
            stop_loss = current_price + base_stop_distance
            
            # Take profit for short position
            target_price = predictions[-1] if len(predictions) > 0 else current_price * 0.95
            max_take_profit = current_price - base_stop_distance * 2  # 2:1 risk-reward minimum
            take_profit = min(target_price, max_take_profit)
        
        return float(stop_loss), float(take_profit)
    
    def _calculate_expected_return(self, predictions: np.ndarray, current_price: float) -> float:
        """Calculate expected return from predictions."""
        if len(predictions) == 0:
            return 0.0
        
        final_price = predictions[-1]
        return float((final_price - current_price) / current_price)
    
    def _calculate_risk_reward_ratio(self, 
                                   current_price: float,
                                   take_profit: float,
                                   stop_loss: float,
                                   signal_type: str) -> float:
        """Calculate risk-reward ratio for the trade."""
        if signal_type == "HOLD":
            return 0.0
        
        if signal_type == "BUY":
            potential_profit = take_profit - current_price
            potential_loss = current_price - stop_loss
        else:  # SELL
            potential_profit = current_price - take_profit
            potential_loss = stop_loss - current_price
        
        if potential_loss <= 0:
            return float('inf')
        
        return float(potential_profit / potential_loss)
    
    def _get_technical_confirmation(self, 
                                  technical_indicators: Dict[str, float],
                                  signal_type: str) -> Dict[str, bool]:
        """
        Get technical analysis confirmation for the signal.
        
        Args:
            technical_indicators: Dictionary of technical indicator values
            signal_type: BUY, SELL, or HOLD signal
            
        Returns:
            Dict: Technical confirmation flags
        """
        confirmation = {}
        
        if not technical_indicators:
            return confirmation
        
        # RSI confirmation
        if 'rsi' in technical_indicators:
            rsi = technical_indicators['rsi']
            if signal_type == "BUY":
                confirmation['rsi_bullish'] = rsi < 70 and rsi > 30  # Not overbought
            elif signal_type == "SELL":
                confirmation['rsi_bearish'] = rsi > 30 and rsi < 70  # Not oversold
        
        # MACD confirmation
        if 'macd' in technical_indicators and 'macd_signal' in technical_indicators:
            macd = technical_indicators['macd']
            macd_signal = technical_indicators['macd_signal']
            if signal_type == "BUY":
                confirmation['macd_bullish'] = macd > macd_signal
            elif signal_type == "SELL":
                confirmation['macd_bearish'] = macd < macd_signal
        
        # Moving average confirmation
        if 'sma_20' in technical_indicators and 'sma_50' in technical_indicators:
            sma_20 = technical_indicators['sma_20']
            sma_50 = technical_indicators['sma_50']
            if signal_type == "BUY":
                confirmation['ma_bullish'] = sma_20 > sma_50
            elif signal_type == "SELL":
                confirmation['ma_bearish'] = sma_20 < sma_50
        
        # Volume confirmation
        if 'volume_sma' in technical_indicators and 'current_volume' in technical_indicators:
            volume_sma = technical_indicators['volume_sma']
            current_volume = technical_indicators['current_volume']
            confirmation['volume_confirmation'] = current_volume > volume_sma * 1.2  # 20% above average
        
        return confirmation
    
    def create_30_day_price_targets(self, 
                                  predictions: np.ndarray,
                                  uncertainty: Tuple[np.ndarray, np.ndarray],
                                  current_price: float) -> List[PriceTarget]:
        """
        Create detailed 30-day price targets with probability distributions.
        
        Args:
            predictions: Daily price predictions for 30 days
            uncertainty: Prediction uncertainty bounds
            current_price: Current market price
            
        Returns:
            List[PriceTarget]: Price targets for different time horizons
        """
        targets = []
        lower_bound, upper_bound = uncertainty
        
        # Create targets for different time horizons
        time_horizons = [7, 14, 21, 30]  # Weekly intervals
        
        for days in time_horizons:
            if days <= len(predictions):
                target_price = predictions[days - 1]
                
                # Calculate probability based on normal distribution
                returns = np.diff(predictions[:days]) / predictions[:days-1] if days > 1 else [0]
                mean_return = np.mean(returns) if len(returns) > 0 else 0
                std_return = np.std(returns) if len(returns) > 0 else 0.02
                
                # Probability of reaching target
                z_score = (target_price - current_price) / (current_price * std_return * np.sqrt(days)) if std_return > 0 else 0
                probability = 1 - stats.norm.cdf(abs(z_score)) if z_score != 0 else 0.5
                
                # Confidence intervals
                conf_lower = lower_bound[days - 1] if days <= len(lower_bound) else target_price * 0.95
                conf_upper = upper_bound[days - 1] if days <= len(upper_bound) else target_price * 1.05
                
                # Risk-adjusted target
                risk_adjustment = max(0.7, 1.0 - std_return * 2)  # Reduce target for high volatility
                risk_adjusted = current_price + (target_price - current_price) * risk_adjustment
                
                target = PriceTarget(
                    target_price=float(target_price),
                    probability=float(probability),
                    confidence_interval_lower=float(conf_lower),
                    confidence_interval_upper=float(conf_upper),
                    days_to_target=days,
                    risk_adjusted_target=float(risk_adjusted)
                )
                
                targets.append(target)
        
        return targets
    
    def get_signal_summary(self, signal: TradingSignal) -> Dict[str, Union[str, float]]:
        """
        Get a summary of the trading signal for easy interpretation.
        
        Args:
            signal: TradingSignal object
            
        Returns:
            Dict: Signal summary
        """
        return {
            'action': signal.signal_type,
            'confidence': f"{signal.confidence:.1%}",
            'current_price': f"${signal.current_price:.2f}",
            'target_price': f"${signal.target_price:.2f}",
            'expected_return': f"{signal.expected_return:.1%}",
            'stop_loss': f"${signal.stop_loss:.2f}",
            'take_profit': f"${signal.take_profit:.2f}",
            'risk_reward_ratio': f"{signal.risk_reward_ratio:.1f}:1",
            'position_size': f"{signal.position_size:.1%}",
            'max_risk': f"{signal.var_95:.1%}",
            'time_horizon': f"{signal.time_horizon} days",
            'probability_up': f"{signal.probability_up:.1%}",
            'timestamp': signal.timestamp.strftime('%Y-%m-%d %H:%M:%S')
        }


# Example usage and testing
if __name__ == "__main__":
    # Test signal generator
    generator = SignalGenerator(confidence_threshold=0.6)
    
    # Create dummy prediction data
    np.random.seed(42)
    current_price = 35000.0
    
    # Simulate 30-day predictions with upward trend
    predictions = np.array([current_price * (1 + 0.001 * i + np.random.normal(0, 0.01)) for i in range(30)])
    
    # Simulate uncertainty bounds
    lower_bound = predictions * 0.98
    upper_bound = predictions * 1.02
    
    # Model weights
    model_weights = {'LSTM': 0.4, 'GRU': 0.3, 'Transformer': 0.3}
    
    # Technical indicators
    technical_indicators = {
        'rsi': 45.0,
        'macd': 0.5,
        'macd_signal': 0.3,
        'sma_20': 34800.0,
        'sma_50': 34500.0,
        'volume_sma': 1000000,
        'current_volume': 1200000
    }
    
    try:
        # Generate signal
        signal = generator.generate_signals(
            predictions=predictions,
            current_price=current_price,
            prediction_uncertainty=(lower_bound, upper_bound),
            model_weights=model_weights,
            technical_indicators=technical_indicators
        )
        
        # Print signal summary
        summary = generator.get_signal_summary(signal)
        print("Trading Signal Summary:")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        
        # Test 30-day price targets
        targets = generator.create_30_day_price_targets(predictions, (lower_bound, upper_bound), current_price)
        print(f"\n30-Day Price Targets:")
        for target in targets:
            print(f"  {target.days_to_target} days: ${target.target_price:.2f} (prob: {target.probability:.1%})")
        
        print("\nSignal generation test completed successfully!")
        
    except Exception as e:
        print(f"Error in signal generation test: {str(e)}")