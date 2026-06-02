"""
US30 Neural Trading System - Day Trading Configuration

This module adapts the entire trading system for day trading by modifying
timeframes, risk parameters, and signal generation for intraday operations.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, time
import logging
import yfinance as yf
from neural_system import ModelConfig
from signal_generator import SignalGenerator
from risk_manager import RiskLimits
# Import will be done conditionally to avoid circular imports

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class DayTradingConfig:
    """Configuration specifically optimized for day trading"""
    # Timeframe settings
    data_interval: str = "5m"  # 5-minute candles
    sequence_length: int = 72  # 6 hours of 5-min data (72 * 5min = 360min)
    prediction_horizon: int = 12  # 1 hour ahead (12 * 5min = 60min)
    
    # Trading session settings
    market_open: time = time(9, 30)  # 9:30 AM EST
    market_close: time = time(16, 0)  # 4:00 PM EST
    pre_market_start: time = time(4, 0)  # 4:00 AM EST
    after_hours_end: time = time(20, 0)  # 8:00 PM EST
    
    # Signal generation settings
    signal_update_frequency: int = 5  # Update signals every 5 minutes
    min_confidence_threshold: float = 0.70  # Higher confidence for day trading
    max_signals_per_day: int = 10  # Limit number of trades per day
    
    # Risk management settings
    max_position_size: float = 0.05  # 5% max position for day trading
    stop_loss_pct: float = 0.005  # 0.5% stop loss
    take_profit_pct: float = 0.015  # 1.5% take profit (3:1 risk-reward)
    max_daily_loss: float = 0.02  # 2% max daily loss
    max_drawdown_intraday: float = 0.01  # 1% max intraday drawdown
    
    # Performance settings
    min_trade_duration: int = 15  # Minimum 15 minutes per trade
    max_trade_duration: int = 240  # Maximum 4 hours per trade
    scalping_mode: bool = False  # Enable for very short-term trades
    
    # Market condition filters
    min_volume_multiplier: float = 1.5  # Minimum 1.5x average volume
    max_spread_bps: float = 2.0  # Maximum 2 basis points spread
    volatility_filter: bool = True  # Filter out low volatility periods

@dataclass
class TradingSession:
    """Represents a trading session with performance tracking"""
    date: datetime
    session_start: datetime
    session_end: datetime
    trades_executed: int
    total_pnl: float
    max_drawdown: float
    win_rate: float
    avg_trade_duration: float
    volume_traded: int
    best_trade: float
    worst_trade: float
    session_notes: str


class DayTradingDataManager:
    """
    Specialized data manager for day trading with real-time intraday data.
    """
    
    def __init__(self, config: DayTradingConfig):
        """
        Initialize day trading data manager.
        
        Args:
            config: Day trading configuration
        """
        self.config = config
        self.current_data: Optional[pd.DataFrame] = None
        self.live_data_cache: Dict[str, pd.DataFrame] = {}
        self.last_update: Optional[datetime] = None
        
    def fetch_intraday_data(self, 
                           symbol: str = "^DJI",
                           period: str = "5d") -> pd.DataFrame:
        """
        Fetch intraday data for day trading.
        
        Args:
            symbol: Trading symbol
            period: Data period
            
        Returns:
            pd.DataFrame: Intraday market data
        """
        try:
            logger.info(f"📊 Fetching intraday data for {symbol}...")
            
            ticker = yf.Ticker(symbol)
            data = ticker.history(
                period=period,
                interval=self.config.data_interval,
                prepost=True  # Include pre/post market data
            )
            
            if data.empty:
                logger.warning(f"No data received for {symbol}")
                return pd.DataFrame()
            
            # Clean and prepare data
            data = data.reset_index()
            data.columns = [col.lower() for col in data.columns]
            
            # Filter trading hours if needed
            if not self.config.scalping_mode:
                data = self._filter_trading_hours(data)
            
            # Add derived features
            data = self._add_intraday_features(data)
            
            self.current_data = data
            self.last_update = datetime.now()
            
            logger.info(f"✅ Fetched {len(data)} intraday data points")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching intraday data: {e}")
            return pd.DataFrame()
    
    def _filter_trading_hours(self, data: pd.DataFrame) -> pd.DataFrame:
        """Filter data to trading hours only."""
        if 'datetime' not in data.columns:
            return data
        
        # Convert to datetime if needed
        data['datetime'] = pd.to_datetime(data['datetime'])
        
        # Filter to regular trading hours
        mask = (
            (data['datetime'].dt.time >= self.config.market_open) &
            (data['datetime'].dt.time <= self.config.market_close)
        )
        
        return data[mask].reset_index(drop=True)
    
    def _add_intraday_features(self, data: pd.DataFrame) -> pd.DataFrame:
        """Add intraday-specific features."""
        # Time-based features
        if 'datetime' in data.columns:
            data['hour'] = data['datetime'].dt.hour
            data['minute'] = data['datetime'].dt.minute
            data['time_of_day'] = data['hour'] * 60 + data['minute']
            
            # Market session indicators
            data['is_opening'] = (data['time_of_day'] >= 570) & (data['time_of_day'] <= 600)  # 9:30-10:00
            data['is_lunch'] = (data['time_of_day'] >= 720) & (data['time_of_day'] <= 780)   # 12:00-13:00
            data['is_closing'] = (data['time_of_day'] >= 930) & (data['time_of_day'] <= 960) # 15:30-16:00
        
        # Intraday momentum
        data['price_change_5m'] = data['close'].pct_change(1)
        data['price_change_15m'] = data['close'].pct_change(3)
        data['price_change_1h'] = data['close'].pct_change(12)
        
        # Volume analysis
        data['volume_sma_20'] = data['volume'].rolling(20).mean()
        data['volume_ratio'] = data['volume'] / data['volume_sma_20']
        data['volume_spike'] = data['volume_ratio'] > 2.0
        
        # Volatility measures
        data['true_range'] = np.maximum(
            data['high'] - data['low'],
            np.maximum(
                abs(data['high'] - data['close'].shift(1)),
                abs(data['low'] - data['close'].shift(1))
            )
        )
        data['atr_14'] = data['true_range'].rolling(14).mean()
        data['volatility_pct'] = data['atr_14'] / data['close']
        
        # Price action patterns
        data['doji'] = abs(data['close'] - data['open']) < (data['high'] - data['low']) * 0.1
        data['hammer'] = (
            (data['close'] > data['open']) &
            ((data['close'] - data['open']) < (data['high'] - data['low']) * 0.3) &
            ((data['open'] - data['low']) > (data['high'] - data['low']) * 0.6)
        )
        
        return data
    
    def get_current_market_conditions(self) -> Dict[str, Any]:
        """Get current market conditions for filtering trades."""
        if self.current_data is None or len(self.current_data) == 0:
            return {}
        
        latest = self.current_data.iloc[-1]
        recent_data = self.current_data.tail(20)  # Last 20 periods
        
        conditions = {
            'current_price': float(latest['close']),
            'volume_ratio': float(latest.get('volume_ratio', 1.0)),
            'volatility_pct': float(latest.get('volatility_pct', 0.01)),
            'is_high_volume': latest.get('volume_ratio', 1.0) > self.config.min_volume_multiplier,
            'is_volatile_enough': latest.get('volatility_pct', 0.01) > 0.005,  # 0.5% minimum volatility
            'recent_trend': float(recent_data['close'].iloc[-1] - recent_data['close'].iloc[0]) / recent_data['close'].iloc[0],
            'time_of_day': latest.get('time_of_day', 600),
            'is_opening_session': latest.get('is_opening', False),
            'is_closing_session': latest.get('is_closing', False),
            'last_update': self.last_update
        }
        
        return conditions


class DayTradingSignalGenerator:
    """
    Signal generator optimized for day trading with faster response times
    and intraday-specific logic.
    """
    
    def __init__(self, config: DayTradingConfig):
        """
        Initialize day trading signal generator.
        
        Args:
            config: Day trading configuration
        """
        self.config = config
        self.base_generator = SignalGenerator(confidence_threshold=config.min_confidence_threshold)
        self.daily_signals_count = 0
        self.last_signal_time: Optional[datetime] = None
        self.active_positions: List[Dict[str, Any]] = []
        
    def generate_intraday_signals(self, 
                                 predictions: np.ndarray,
                                 current_price: float,
                                 market_conditions: Dict[str, Any],
                                 technical_indicators: Dict[str, float]) -> Optional[Dict[str, Any]]:
        """
        Generate intraday trading signals with day trading specific filters.
        
        Args:
            predictions: Neural network predictions
            current_price: Current market price
            market_conditions: Current market conditions
            technical_indicators: Technical indicators
            
        Returns:
            Dict: Intraday trading signal or None
        """
        # Check daily limits
        if self.daily_signals_count >= self.config.max_signals_per_day:
            logger.info("📊 Daily signal limit reached")
            return None
        
        # Check time since last signal
        if self.last_signal_time:
            minutes_since_last = (datetime.now() - self.last_signal_time).total_seconds() / 60
            if minutes_since_last < self.config.signal_update_frequency:
                return None
        
        # Market condition filters
        if not self._check_market_conditions(market_conditions):
            return None
        
        # Generate base signal
        uncertainty = (predictions * 0.99, predictions * 1.01)  # Tighter uncertainty for day trading
        model_weights = {'LSTM': 1.0}  # Simplified for day trading
        
        base_signal = self.base_generator.generate_signals(
            predictions=predictions,
            current_price=current_price,
            prediction_uncertainty=uncertainty,
            model_weights=model_weights,
            technical_indicators=technical_indicators,
            timestamp=datetime.now()
        )
        
        # Apply day trading specific modifications
        if base_signal.signal_type != "HOLD":
            day_trading_signal = self._adapt_signal_for_day_trading(base_signal, market_conditions)
            
            if day_trading_signal:
                self.daily_signals_count += 1
                self.last_signal_time = datetime.now()
                
                logger.info(f"🎯 Generated day trading signal: {day_trading_signal['action']} at ${current_price:.2f}")
                
                return day_trading_signal
        
        return None
    
    def _check_market_conditions(self, conditions: Dict[str, Any]) -> bool:
        """Check if market conditions are suitable for day trading."""
        # Volume filter
        if not conditions.get('is_high_volume', False):
            logger.debug("❌ Volume too low for day trading")
            return False
        
        # Volatility filter
        if self.config.volatility_filter and not conditions.get('is_volatile_enough', False):
            logger.debug("❌ Volatility too low for day trading")
            return False
        
        # Time of day filter
        time_of_day = conditions.get('time_of_day', 600)
        
        # Avoid lunch hour (low volume period)
        if 720 <= time_of_day <= 780:  # 12:00-13:00
            logger.debug("❌ Lunch hour - avoiding trades")
            return False
        
        # Avoid first 30 minutes (high volatility, wide spreads)
        if not self.config.scalping_mode and 570 <= time_of_day <= 600:  # 9:30-10:00
            logger.debug("❌ Opening volatility - waiting for stability")
            return False
        
        return True
    
    def _adapt_signal_for_day_trading(self, 
                                    base_signal,
                                    market_conditions: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Adapt base signal for day trading requirements."""
        current_price = base_signal.current_price
        
        # Tighter stop loss and take profit for day trading
        if base_signal.signal_type == "BUY":
            stop_loss = current_price * (1 - self.config.stop_loss_pct)
            take_profit = current_price * (1 + self.config.take_profit_pct)
        else:  # SELL
            stop_loss = current_price * (1 + self.config.stop_loss_pct)
            take_profit = current_price * (1 - self.config.take_profit_pct)
        
        # Smaller position size for day trading
        position_size = min(base_signal.position_size, self.config.max_position_size)
        
        # Calculate expected trade duration
        volatility = market_conditions.get('volatility_pct', 0.01)
        expected_duration = max(
            self.config.min_trade_duration,
            min(self.config.max_trade_duration, int(self.config.take_profit_pct / volatility * 60))
        )
        
        # Risk-reward check
        risk = abs(current_price - stop_loss) / current_price
        reward = abs(take_profit - current_price) / current_price
        risk_reward_ratio = reward / risk if risk > 0 else 0
        
        if risk_reward_ratio < 2.0:  # Minimum 2:1 for day trading
            logger.debug(f"❌ Poor risk-reward ratio: {risk_reward_ratio:.1f}")
            return None
        
        return {
            'action': base_signal.signal_type,
            'current_price': current_price,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'position_size': position_size,
            'confidence': base_signal.confidence,
            'expected_duration_minutes': expected_duration,
            'risk_reward_ratio': risk_reward_ratio,
            'market_conditions': market_conditions,
            'timestamp': datetime.now(),
            'signal_id': f"DT_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        }
    
    def reset_daily_counters(self):
        """Reset daily counters at market open."""
        self.daily_signals_count = 0
        self.last_signal_time = None
        logger.info("🔄 Daily signal counters reset")


class DayTradingRiskManager:
    """
    Risk manager specifically designed for day trading with intraday
    risk controls and position management.
    """
    
    def __init__(self, config: DayTradingConfig, portfolio_value: float = 100000.0):
        """
        Initialize day trading risk manager.
        
        Args:
            config: Day trading configuration
            portfolio_value: Total portfolio value
        """
        self.config = config
        self.portfolio_value = portfolio_value
        self.daily_pnl = 0.0
        self.max_daily_drawdown = 0.0
        self.trades_today = 0
        self.risk_limits_breached = False
        
    def check_intraday_risk_limits(self, 
                                  current_pnl: float,
                                  open_positions: List[Dict[str, Any]]) -> Dict[str, bool]:
        """
        Check intraday risk limits and return violations.
        
        Args:
            current_pnl: Current day's P&L
            open_positions: List of open positions
            
        Returns:
            Dict: Risk limit violations
        """
        violations = {}
        
        # Daily loss limit
        daily_loss_pct = current_pnl / self.portfolio_value
        if daily_loss_pct < -self.config.max_daily_loss:
            violations['daily_loss_limit'] = True
            logger.warning(f"⚠️ Daily loss limit breached: {daily_loss_pct:.2%}")
        
        # Intraday drawdown limit
        if self.max_daily_drawdown < -self.config.max_drawdown_intraday:
            violations['intraday_drawdown_limit'] = True
            logger.warning(f"⚠️ Intraday drawdown limit breached: {self.max_daily_drawdown:.2%}")
        
        # Position size limits
        total_exposure = sum(pos.get('market_value', 0) for pos in open_positions)
        exposure_pct = total_exposure / self.portfolio_value
        
        if exposure_pct > self.config.max_position_size * 3:  # Max 3 positions
            violations['total_exposure_limit'] = True
            logger.warning(f"⚠️ Total exposure limit breached: {exposure_pct:.2%}")
        
        # Update risk status
        self.risk_limits_breached = len(violations) > 0
        
        return violations
    
    def calculate_intraday_position_size(self, 
                                       signal_confidence: float,
                                       volatility: float,
                                       current_pnl: float) -> float:
        """
        Calculate position size for intraday trading.
        
        Args:
            signal_confidence: Confidence in the signal
            volatility: Current market volatility
            current_pnl: Current day's P&L
            
        Returns:
            float: Optimal position size
        """
        # Base position size
        base_size = self.config.max_position_size * signal_confidence
        
        # Adjust for volatility
        volatility_adjustment = max(0.5, min(1.5, 0.02 / volatility))
        
        # Adjust for current P&L (reduce size if losing)
        pnl_adjustment = 1.0
        if current_pnl < 0:
            loss_pct = abs(current_pnl) / self.portfolio_value
            pnl_adjustment = max(0.3, 1.0 - loss_pct * 2)  # Reduce size when losing
        
        # Final position size
        position_size = base_size * volatility_adjustment * pnl_adjustment
        
        return min(position_size, self.config.max_position_size)
    
    def should_close_all_positions(self) -> bool:
        """Check if all positions should be closed due to risk limits."""
        return self.risk_limits_breached
    
    def update_daily_metrics(self, pnl_change: float):
        """Update daily risk metrics."""
        self.daily_pnl += pnl_change
        
        # Update max drawdown
        if self.daily_pnl < self.max_daily_drawdown:
            self.max_daily_drawdown = self.daily_pnl
    
    def reset_daily_metrics(self):
        """Reset daily metrics at market open."""
        self.daily_pnl = 0.0
        self.max_daily_drawdown = 0.0
        self.trades_today = 0
        self.risk_limits_breached = False
        logger.info("🔄 Daily risk metrics reset")


def create_day_trading_configs() -> Dict[str, Any]:
    """
    Create all configuration objects optimized for day trading.
    
    Returns:
        Dict: All day trading configurations
    """
    # Day trading specific config
    day_config = DayTradingConfig()
    
    # Neural network config for day trading
    model_config = ModelConfig(
        sequence_length=day_config.sequence_length,  # 6 hours of 5-min data
        prediction_horizon=day_config.prediction_horizon,  # 1 hour ahead
        features_count=50,  # Will be updated based on actual features
        batch_size=64,  # Larger batch for faster training
        epochs=30,  # Fewer epochs for faster retraining
        validation_split=0.15,  # Smaller validation set
        early_stopping_patience=5,  # Faster stopping
        learning_rate=0.002,  # Higher learning rate
        dropout_rate=0.3,  # Higher dropout for regularization
        l2_regularization=0.005  # Lighter regularization
    )
    
    # Risk limits for day trading
    risk_limits = RiskLimits(
        max_position_size=day_config.max_position_size,
        max_portfolio_var=0.01,  # 1% daily VaR for day trading
        max_leverage=1.5,  # Lower leverage for day trading
        max_drawdown_limit=day_config.max_drawdown_intraday,
        max_correlation=0.8,  # Allow higher correlation for day trading
        min_cash_reserve=0.2,  # Higher cash reserve
        max_sector_exposure=0.5  # Higher sector exposure allowed
    )
    
    # Adaptive learning config for day trading
    try:
        from adaptive_learning import AdaptiveLearningConfig
        adaptive_config = AdaptiveLearningConfig(
            regime_detection_window=60,  # 60 periods (5 hours of 5-min data)
            regime_update_frequency=1,   # Check every period
            volatility_threshold=0.005,  # 0.5% volatility change
            trend_threshold=0.003,       # 0.3% trend change
            min_regime_duration=12,      # Minimum 1 hour
            retraining_threshold=0.10,   # 10% performance degradation
            online_learning_rate=0.005,  # Higher rate for faster adaptation
            max_regimes=3               # Fewer regimes for intraday
        )
    except ImportError:
        # Fallback configuration if adaptive learning is not available
        adaptive_config = {
            'regime_detection_window': 60,
            'regime_update_frequency': 1,
            'volatility_threshold': 0.005,
            'trend_threshold': 0.003,
            'min_regime_duration': 12,
            'retraining_threshold': 0.10,
            'online_learning_rate': 0.005,
            'max_regimes': 3
        }
    
    return {
        'day_trading': day_config,
        'model': model_config,
        'risk_limits': risk_limits,
        'adaptive_learning': adaptive_config
    }


def validate_day_trading_setup() -> bool:
    """
    Validate that the system is properly configured for day trading.
    
    Returns:
        bool: True if setup is valid
    """
    try:
        configs = create_day_trading_configs()
        
        # Check timeframe compatibility
        day_config = configs['day_trading']
        model_config = configs['model']
        
        assert day_config.sequence_length == model_config.sequence_length
        assert day_config.prediction_horizon == model_config.prediction_horizon
        
        # Check risk parameters
        risk_limits = configs['risk_limits']
        assert risk_limits.max_position_size <= 0.1  # Max 10% for safety
        assert day_config.stop_loss_pct < day_config.take_profit_pct
        
        # Check timing parameters
        assert day_config.min_trade_duration < day_config.max_trade_duration
        assert day_config.signal_update_frequency >= 1
        
        logger.info("✅ Day trading configuration validation passed")
        return True
        
    except Exception as e:
        logger.error(f"❌ Day trading configuration validation failed: {e}")
        return False


# Example usage and testing
if __name__ == "__main__":
    print("🚀 Day Trading Configuration System Test")
    print("=" * 50)
    
    try:
        # Validate configuration
        if validate_day_trading_setup():
            print("✅ Day trading setup validation passed")
        
        # Create configurations
        configs = create_day_trading_configs()
        print(f"✅ Created {len(configs)} configuration objects")
        
        # Test data manager
        data_manager = DayTradingDataManager(configs['day_trading'])
        
        # Test with simulated data (in real use, this would fetch live data)
        print("📊 Testing intraday data simulation...")
        
        # Create sample intraday data
        dates = pd.date_range(
            start=datetime.now().replace(hour=9, minute=30, second=0, microsecond=0),
            periods=100,
            freq='5T'  # 5-minute intervals
        )
        
        sample_data = pd.DataFrame({
            'datetime': dates,
            'open': 35000 + np.random.randn(100) * 50,
            'high': 35000 + np.random.randn(100) * 50 + 20,
            'low': 35000 + np.random.randn(100) * 50 - 20,
            'close': 35000 + np.random.randn(100) * 50,
            'volume': np.random.randint(100000, 500000, 100)
        })
        
        # Add intraday features
        enhanced_data = data_manager._add_intraday_features(sample_data)
        print(f"✅ Enhanced data with {len(enhanced_data.columns)} features")
        
        # Test market conditions
        data_manager.current_data = enhanced_data
        conditions = data_manager.get_current_market_conditions()
        print(f"✅ Current market conditions: {len(conditions)} metrics")
        
        # Test signal generator
        signal_gen = DayTradingSignalGenerator(configs['day_trading'])
        
        # Test risk manager
        risk_manager = DayTradingRiskManager(configs['day_trading'])
        
        # Test risk limits
        violations = risk_manager.check_intraday_risk_limits(0.0, [])
        print(f"✅ Risk limit check: {len(violations)} violations")
        
        print("\n🎉 Day Trading Configuration System test completed successfully!")
        
        # Print configuration summary
        print("\n📋 Day Trading Configuration Summary:")
        print(f"   Data Interval: {configs['day_trading'].data_interval}")
        print(f"   Sequence Length: {configs['day_trading'].sequence_length} periods")
        print(f"   Prediction Horizon: {configs['day_trading'].prediction_horizon} periods")
        print(f"   Max Position Size: {configs['day_trading'].max_position_size:.1%}")
        print(f"   Stop Loss: {configs['day_trading'].stop_loss_pct:.1%}")
        print(f"   Take Profit: {configs['day_trading'].take_profit_pct:.1%}")
        print(f"   Max Daily Loss: {configs['day_trading'].max_daily_loss:.1%}")
        
    except Exception as e:
        print(f"❌ Error in day trading configuration test: {str(e)}")
        import traceback
        traceback.print_exc()