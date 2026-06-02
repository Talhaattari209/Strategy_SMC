"""
US30 Neural Trading System - Main Execution Script

This script demonstrates how to use the complete trading system including
data management, feature engineering, neural networks, signal generation,
risk management, and trading output.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import logging
import sys
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import all system components
try:
    from data_manager import DataManager
    from feature_engine import FeatureEngine
    from neural_system import LSTMModel, ModelConfig
    from signal_generator import SignalGenerator
    from risk_manager import RiskManager, RiskLimits
    from trading_output import TradingOutputSystem
except ImportError as e:
    logger.error(f"Failed to import system components: {e}")
    sys.exit(1)


class US30TradingSystem:
    """
    Complete US30 Neural Trading System that integrates all components
    for end-to-end trading signal generation and execution.
    Supports both swing trading and day trading modes.
    """
    
    def __init__(self, 
                 portfolio_value: float = 100000.0,
                 data_file: str = "dataz.csv",
                 output_directory: str = "trading_results",
                 day_trading_mode: bool = False):
        """
        Initialize the complete trading system.
        
        Args:
            portfolio_value: Total portfolio value
            data_file: Path to historical data CSV file
            output_directory: Directory for output files
            day_trading_mode: Enable day trading optimizations
        """
        self.portfolio_value = portfolio_value
        self.data_file = data_file
        self.output_directory = output_directory
        self.day_trading_mode = day_trading_mode
        
        # Initialize all system components
        logger.info(f"Initializing US30 Neural Trading System ({'Day Trading' if day_trading_mode else 'Swing Trading'} mode)...")
        
        # Import day trading components if needed
        if day_trading_mode:
            try:
                from day_trading_config import (
                    create_day_trading_configs, 
                    DayTradingDataManager, 
                    DayTradingSignalGenerator,
                    DayTradingRiskManager
                )
                
                # Create day trading configurations
                self.configs = create_day_trading_configs()
                
                # Initialize day trading components
                self.data_manager = DayTradingDataManager(self.configs['day_trading'])
                self.signal_generator = DayTradingSignalGenerator(self.configs['day_trading'])
                self.risk_manager = DayTradingRiskManager(self.configs['day_trading'], portfolio_value)
                self.model_config = self.configs['model']
                
                logger.info("✅ Day trading components initialized")
                
            except (ImportError, AttributeError) as e:
                logger.error(f"Failed to import day trading components: {e}")
                logger.info("Falling back to swing trading mode")
                day_trading_mode = False
                self.day_trading_mode = False
        
        if not day_trading_mode:
            # Initialize standard components
            self.data_manager = DataManager()
            self.signal_generator = SignalGenerator(confidence_threshold=0.65)
            self.risk_manager = RiskManager(
                portfolio_value=portfolio_value,
                risk_limits=RiskLimits()
            )
            
            # Neural network configuration for swing trading
            self.model_config = ModelConfig(
                sequence_length=60,
                prediction_horizon=30,
                features_count=50,  # Will be updated based on actual features
                batch_size=32,
                epochs=50
            )
        
        # Common components
        self.feature_engine = FeatureEngine()
        self.output_system = TradingOutputSystem(
            output_directory=output_directory,
            portfolio_value=portfolio_value
        )
        
        # Initialize adaptive learning
        try:
            from adaptive_learning import AdaptiveLearningSystem, AdaptiveLearningConfig
            if hasattr(self, 'configs') and 'adaptive_learning' in self.configs:
                adaptive_config = self.configs['adaptive_learning']
            else:
                adaptive_config = AdaptiveLearningConfig()
            self.adaptive_system = AdaptiveLearningSystem(adaptive_config)
            logger.info("✅ Adaptive learning system initialized")
        except (ImportError, AttributeError) as e:
            self.adaptive_system = None
            logger.warning(f"Adaptive learning system not available: {e}")
        
        self.lstm_model = None
        self.is_trained = False
        
        logger.info("✅ US30 Neural Trading System initialized successfully")
    
    def load_and_prepare_data(self) -> pd.DataFrame:
        """
        Load historical data and prepare features for training and prediction.
        
        Returns:
            pd.DataFrame: Prepared data with features
        """
        logger.info("📊 Loading and preparing market data...")
        
        try:
            if self.day_trading_mode and hasattr(self.data_manager, 'fetch_intraday_data'):
                # Load intraday data for day trading
                data = self.data_manager.fetch_intraday_data("^DJI", period="5d")
                if data.empty:
                    logger.warning("No intraday data available, generating simulated data")
                    data = self._generate_simulated_intraday_data()
                
                logger.info(f"Loaded {len(data)} intraday records")
                
            else:
                # Load historical data for swing trading
                if os.path.exists(self.data_file):
                    data = self.data_manager.load_csv_data(self.data_file)
                    logger.info(f"Loaded {len(data)} historical records from {self.data_file}")
                else:
                    logger.warning(f"Data file {self.data_file} not found, using simulated data")
                    data = self._generate_simulated_data()
                
                # Fetch live data (in real implementation)
                try:
                    live_data = self.data_manager.fetch_live_data("^DJI", period="1mo")
                    if live_data is not None and not live_data.empty:
                        merged_data = self.data_manager.merge_datasets()
                        if merged_data is not None and not merged_data.empty:
                            data = merged_data
                            logger.info("✅ Live data integrated successfully")
                except Exception as e:
                    logger.warning(f"Could not fetch live data: {e}")
            
            # Generate comprehensive features
            logger.info("🔧 Engineering features...")
            
            # Calculate all technical indicators
            trend_indicators = self.feature_engine.calculate_trend_indicators(data)
            momentum_indicators = self.feature_engine.calculate_momentum_indicators(data)
            volatility_volume_indicators = self.feature_engine.calculate_volatility_volume_indicators(data)
            pattern_signals = self.feature_engine.calculate_pattern_signals(data)
            
            # Add all indicators to the main DataFrame
            for name, series in trend_indicators.items():
                data[name] = series
            for name, series in momentum_indicators.items():
                data[name] = series
            for name, series in volatility_volume_indicators.items():
                data[name] = series
            for name, series in pattern_signals.items():
                data[name] = series
            
            # Create lagged features and normalize
            # Get feature columns (exclude basic OHLCV and timestamp columns)
            feature_columns = [col for col in data.columns if col not in ['timestamp', 'datetime', 'close', 'open', 'high', 'low', 'volume', 'dividends', 'stock splits']]
            
            if self.day_trading_mode:
                # Shorter lags for day trading
                data = self.feature_engine.create_lagged_features(data, feature_columns, lags=[1, 2, 3, 6, 12])
            else:
                # Longer lags for swing trading
                data = self.feature_engine.create_lagged_features(data, feature_columns, lags=[1, 2, 3, 5, 10])
            
            # Store original prices before normalization
            original_prices = data[['timestamp', 'open', 'high', 'low', 'close', 'volume']].copy()
            
            data, normalization_params = self.feature_engine.normalize_features(data)
            
            # Restore original OHLCV prices (don't normalize price columns for display)
            data[['open', 'high', 'low', 'close', 'volume']] = original_prices[['open', 'high', 'low', 'close', 'volume']]
            
            # Update model configuration with actual feature count
            feature_columns = [col for col in data.columns if col not in ['timestamp', 'datetime', 'close', 'open', 'high', 'low', 'volume']]
            self.model_config.features_count = len(feature_columns)
            
            logger.info(f"✅ Generated {len(feature_columns)} features for {len(data)} data points")
            
            return data
            
        except Exception as e:
            logger.error(f"Error in data preparation: {e}")
            raise
    
    def train_neural_network(self, data: pd.DataFrame) -> bool:
        """
        Train the neural network model on prepared data.
        
        Args:
            data: Prepared data with features
            
        Returns:
            bool: True if training successful
        """
        logger.info("🧠 Training neural network model...")
        
        try:
            # Initialize LSTM model
            self.lstm_model = LSTMModel(self.model_config)
            
            # Prepare training data
            X, y = self.lstm_model.prepare_data(data, target_column='close')
            
            if len(X) < 100:  # Minimum data requirement
                logger.warning("Insufficient data for training, using pre-trained weights")
                return False
            
            # Split data for training and validation
            split_idx = int(0.8 * len(X))
            X_train, X_val = X[:split_idx], X[split_idx:]
            y_train, y_val = y[:split_idx], y[split_idx:]
            
            # Train the model
            logger.info(f"Training on {len(X_train)} samples, validating on {len(X_val)} samples")
            
            history = self.lstm_model.train(
                X_train, y_train,
                validation_data=(X_val, y_val)
            )
            
            # Evaluate model performance
            metrics = self.lstm_model.evaluate_model(X_val, y_val)
            
            logger.info("✅ Neural network training completed")
            logger.info(f"   Validation MSE: {metrics['mse']:.6f}")
            logger.info(f"   Win Rate: {metrics['win_rate']:.1%}")
            logger.info(f"   Sharpe Ratio: {metrics['sharpe_ratio']:.2f}")
            
            self.is_trained = True
            return True
            
        except Exception as e:
            logger.error(f"Error in neural network training: {e}")
            return False
    
    def generate_trading_signals(self, data: pd.DataFrame) -> dict:
        """
        Generate trading signals using the trained model.
        
        Args:
            data: Current market data
            
        Returns:
            dict: Trading signals and recommendations
        """
        logger.info("🎯 Generating trading signals...")
        
        try:
            if not self.is_trained or self.lstm_model is None:
                logger.warning("Model not trained, using simplified signal generation")
                return self._generate_fallback_signals(data)
            
            # Prepare recent data for prediction
            recent_data = data.tail(self.model_config.sequence_length + self.model_config.prediction_horizon)
            X, _ = self.lstm_model.prepare_data(recent_data, target_column='close')
            
            if len(X) == 0:
                logger.warning("Insufficient recent data for prediction")
                return self._generate_fallback_signals(data)
            
            # Make predictions with uncertainty
            latest_sequence = X[-1:] if len(X) > 0 else X
            predictions = self.lstm_model.predict(latest_sequence)
            pred_mean, pred_lower, pred_upper = self.lstm_model.predict_with_uncertainty(latest_sequence)
            
            # Get current market data
            current_price = float(data['close'].iloc[-1])
            current_data = data.iloc[-1]
            
            # Prepare technical indicators for signal generation
            technical_indicators = {
                'rsi': float(current_data.get('rsi', 50.0)),
                'macd': float(current_data.get('macd', 0.0)),
                'macd_signal': float(current_data.get('macd_signal', 0.0)),
                'sma_20': float(current_data.get('sma_20', current_price)),
                'sma_50': float(current_data.get('sma_50', current_price)),
                'volume_sma': float(current_data.get('volume_sma', 1000000)),
                'current_volume': float(current_data.get('volume', 1000000))
            }
            
            # Model ensemble weights (simplified for single model)
            model_weights = {'LSTM': 1.0}
            
            if self.day_trading_mode and hasattr(self.signal_generator, 'generate_intraday_signals'):
                # Get market conditions for day trading
                if hasattr(self.data_manager, 'get_current_market_conditions'):
                    market_conditions = self.data_manager.get_current_market_conditions()
                else:
                    market_conditions = {'current_price': current_price, 'is_high_volume': True, 'is_volatile_enough': True}
                
                # Generate intraday signal
                trading_signal = self.signal_generator.generate_intraday_signals(
                    predictions=predictions.flatten() if len(predictions.shape) > 1 else predictions,
                    current_price=current_price,
                    market_conditions=market_conditions,
                    technical_indicators=technical_indicators
                )
                
                if trading_signal is None:
                    logger.info("No intraday signal generated (filtered out)")
                    return self._generate_fallback_signals(data)
                
                logger.info(f"✅ Generated intraday {trading_signal['action']} signal")
                
                return {
                    'signal': trading_signal,
                    'predictions': predictions,
                    'current_price': current_price,
                    'technical_indicators': technical_indicators,
                    'market_conditions': market_conditions
                }
                
            else:
                # Generate standard signal for swing trading
                trading_signal = self.signal_generator.generate_signals(
                    predictions=predictions.flatten() if len(predictions.shape) > 1 else predictions,
                    current_price=current_price,
                    prediction_uncertainty=(pred_lower.flatten(), pred_upper.flatten()),
                    model_weights=model_weights,
                    technical_indicators=technical_indicators,
                    timestamp=datetime.now()
                )
                
                logger.info(f"✅ Generated {trading_signal.signal_type} signal with {trading_signal.confidence:.1%} confidence")
                
                return {
                    'signal': trading_signal,
                    'predictions': predictions,
                    'current_price': current_price,
                    'technical_indicators': technical_indicators
                }
            
        except Exception as e:
            logger.error(f"Error in signal generation: {e}")
            return self._generate_fallback_signals(data)
    
    def assess_risk_and_generate_recommendation(self, signal_data: dict, data: pd.DataFrame) -> dict:
        """
        Assess risk and generate comprehensive trading recommendation.
        
        Args:
            signal_data: Trading signal data
            data: Historical market data
            
        Returns:
            dict: Complete trading recommendation
        """
        logger.info("⚠️  Assessing risk and generating recommendation...")
        
        try:
            trading_signal = signal_data['signal']
            current_price = signal_data['current_price']
            
            # Assess position risk
            price_history = data['close'].tail(100)  # Last 100 days
            
            position_risk = self.risk_manager.assess_position_risk(
                symbol='US30',
                position_size=trading_signal.position_size,
                current_price=current_price,
                price_history=price_history
            )
            
            # Generate price targets
            predictions = signal_data['predictions']
            pred_lower = predictions * 0.98  # Simplified uncertainty
            pred_upper = predictions * 1.02
            
            price_targets = self.signal_generator.create_30_day_price_targets(
                predictions=predictions.flatten() if len(predictions.shape) > 1 else predictions,
                uncertainty=(pred_lower.flatten(), pred_upper.flatten()),
                current_price=current_price
            )
            
            # Generate comprehensive recommendation
            recommendation = self.output_system.generate_trading_recommendation(
                trading_signal=trading_signal,
                position_risk=position_risk,
                price_targets=price_targets,
                symbol="US30"
            )
            
            logger.info("✅ Risk assessment and recommendation generation completed")
            
            return {
                'recommendation': recommendation,
                'position_risk': position_risk,
                'price_targets': price_targets
            }
            
        except Exception as e:
            logger.error(f"Error in risk assessment: {e}")
            raise
    
    def run_complete_analysis(self) -> dict:
        """
        Run the complete trading system analysis pipeline.
        
        Returns:
            dict: Complete analysis results
        """
        logger.info("🚀 Starting complete US30 trading system analysis...")
        
        try:
            # Step 1: Load and prepare data
            data = self.load_and_prepare_data()
            
            # Step 2: Train neural network (if sufficient data)
            training_success = self.train_neural_network(data)
            
            # Step 3: Generate trading signals
            signal_data = self.generate_trading_signals(data)
            
            # Step 4: Assess risk and generate recommendation
            recommendation_data = self.assess_risk_and_generate_recommendation(signal_data, data)
            
            # Step 5: Display results
            recommendation = recommendation_data['recommendation']
            formatted_output = self.output_system.format_recommendation_for_display(recommendation)
            
            print("\n" + "="*80)
            print("US30 NEURAL TRADING SYSTEM - ANALYSIS RESULTS")
            print("="*80)
            print(formatted_output)
            
            # Step 6: Export results
            csv_file = self.output_system.export_to_csv()
            json_file = self.output_system.export_to_json()
            
            logger.info(f"📁 Results exported to: {csv_file}, {json_file}")
            
            # Step 7: Generate performance summary
            results_summary = {
                'timestamp': datetime.now(),
                'signal_type': recommendation.action,
                'confidence': recommendation.confidence_score,
                'expected_return': recommendation.expected_return_pct,
                'risk_reward_ratio': recommendation.risk_reward_ratio,
                'position_size': recommendation.position_size_pct,
                'current_price': recommendation.current_price,
                'target_price': recommendation.target_price,
                'model_trained': training_success,
                'data_points': len(data),
                'features_count': self.model_config.features_count
            }
            
            logger.info("🎉 Complete analysis finished successfully!")
            
            return results_summary
            
        except Exception as e:
            logger.error(f"Error in complete analysis: {e}")
            raise
    
    def _generate_simulated_data(self, days: int = 365) -> pd.DataFrame:
        """Generate simulated market data for demonstration."""
        logger.info(f"Generating {days} days of simulated market data...")
        
        dates = pd.date_range(end=datetime.now(), periods=days, freq='D')
        
        # Simulate realistic price movement
        np.random.seed(42)
        base_price = 35000.0
        returns = np.random.normal(0.0005, 0.018, days)  # Slight upward bias with realistic volatility
        
        prices = [base_price]
        for ret in returns[1:]:
            prices.append(prices[-1] * (1 + ret))
        
        # Create OHLCV data
        data = pd.DataFrame({
            'timestamp': dates,
            'open': [p * (1 + np.random.normal(0, 0.002)) for p in prices],
            'high': [p * (1 + abs(np.random.normal(0.005, 0.003))) for p in prices],
            'low': [p * (1 - abs(np.random.normal(0.005, 0.003))) for p in prices],
            'close': prices,
            'volume': np.random.randint(800000, 2000000, days)
        })
        
        return data
    
    def _generate_simulated_intraday_data(self, periods: int = 500) -> pd.DataFrame:
        """Generate simulated intraday data for day trading demonstration."""
        logger.info(f"Generating {periods} periods of simulated intraday data...")
        
        # Generate 5-minute intervals for the last few days
        end_time = datetime.now().replace(second=0, microsecond=0)
        start_time = end_time - timedelta(days=3)
        
        # Create trading hours only (9:30 AM to 4:00 PM EST)
        dates = []
        current = start_time.replace(hour=9, minute=30)
        
        while len(dates) < periods and current <= end_time:
            # Only add times during trading hours
            if 9.5 <= current.hour + current.minute/60 <= 16:
                dates.append(current)
            
            current += timedelta(minutes=5)
            
            # Skip to next day if after market close
            if current.hour >= 16:
                current = current.replace(hour=9, minute=30) + timedelta(days=1)
                # Skip weekends
                while current.weekday() >= 5:
                    current += timedelta(days=1)
        
        # Simulate realistic intraday price movement
        np.random.seed(42)
        base_price = 35000.0
        
        # Higher frequency, lower volatility per period
        returns = np.random.normal(0.00002, 0.003, len(dates))  # Much smaller moves per 5-min period
        
        prices = [base_price]
        for ret in returns[1:]:
            prices.append(prices[-1] * (1 + ret))
        
        # Ensure we have the right number of prices
        if len(prices) < len(dates):
            prices.extend([prices[-1]] * (len(dates) - len(prices)))
        elif len(prices) > len(dates):
            prices = prices[:len(dates)]
        
        # Create intraday OHLCV data
        data = pd.DataFrame({
            'datetime': dates,
            'open': [p * (1 + np.random.normal(0, 0.0005)) for p in prices],
            'high': [p * (1 + abs(np.random.normal(0.001, 0.0005))) for p in prices],
            'low': [p * (1 - abs(np.random.normal(0.001, 0.0005))) for p in prices],
            'close': prices,
            'volume': np.random.randint(50000, 200000, len(dates))  # Lower volume per 5-min period
        })
        
        return data
    
    def _generate_fallback_signals(self, data: pd.DataFrame) -> dict:
        """Generate simplified signals when model is not available."""
        logger.info("Using fallback signal generation...")
        
        current_price = float(data['close'].iloc[-1])
        
        # Simple trend-following signal
        sma_20 = data['close'].tail(20).mean()
        sma_50 = data['close'].tail(50).mean()
        
        if current_price > sma_20 > sma_50:
            signal_type = "BUY"
            confidence = 0.6
            expected_return = 0.03
        elif current_price < sma_20 < sma_50:
            signal_type = "SELL"
            confidence = 0.6
            expected_return = -0.03
        else:
            signal_type = "HOLD"
            confidence = 0.5
            expected_return = 0.0
        
        # Create simplified trading signal
        from signal_generator import TradingSignal
        
        signal = TradingSignal(
            signal_type=signal_type,
            confidence=confidence,
            target_price=current_price * (1 + expected_return),
            current_price=current_price,
            stop_loss=current_price * 0.98,
            take_profit=current_price * 1.02,
            position_size=0.05,  # 5% position
            risk_reward_ratio=2.0,
            expected_return=expected_return,
            time_horizon=30,
            probability_up=0.6 if signal_type == "BUY" else 0.4,
            probability_down=0.4 if signal_type == "BUY" else 0.6,
            max_drawdown_risk=0.02,
            var_95=0.015,
            timestamp=datetime.now(),
            model_ensemble_weights={'Simple': 1.0},
            technical_confirmation={}
        )
        
        return {
            'signal': signal,
            'predictions': np.array([current_price * (1 + expected_return)]),
            'current_price': current_price,
            'technical_indicators': {}
        }


def main(day_trading_mode: bool = False):
    """Main execution function."""
    mode_name = "Day Trading" if day_trading_mode else "Swing Trading"
    print(f"🚀 US30 Neural Trading System - {mode_name} Mode")
    print("="*60)
    
    try:
        # Initialize trading system
        trading_system = US30TradingSystem(
            portfolio_value=100000.0,
            data_file="dataz.csv",
            output_directory="trading_results",
            day_trading_mode=day_trading_mode
        )
        
        # Run complete analysis
        results = trading_system.run_complete_analysis()
        
        # Print summary
        print("\n" + "="*60)
        print(f"ANALYSIS SUMMARY - {mode_name.upper()}")
        print("="*60)
        
        if day_trading_mode and isinstance(results.get('signal_type'), dict):
            # Day trading signal format
            signal = results['signal_type']
            print(f"Action: {signal.get('action', 'HOLD')}")
            print(f"Confidence: {signal.get('confidence', 0):.1%}")
            print(f"Current Price: ${signal.get('current_price', 0):.2f}")
            print(f"Stop Loss: ${signal.get('stop_loss', 0):.2f}")
            print(f"Take Profit: ${signal.get('take_profit', 0):.2f}")
            print(f"Risk/Reward: {signal.get('risk_reward_ratio', 0):.1f}:1")
            print(f"Expected Duration: {signal.get('expected_duration_minutes', 0)} minutes")
        else:
            # Standard signal format
            print(f"Signal: {results['signal_type']}")
            print(f"Confidence: {results['confidence']:.1%}")
            print(f"Expected Return: {results['expected_return']:.1f}%")
            print(f"Current Price: ${results['current_price']:.2f}")
            print(f"Target Price: ${results['target_price']:.2f}")
        
        print(f"Position Size: {results['position_size']:.1f}%")
        print(f"Model Trained: {'Yes' if results['model_trained'] else 'No'}")
        print(f"Data Points: {results['data_points']:,}")
        print(f"Features: {results['features_count']}")
        
        if day_trading_mode:
            print(f"Data Interval: 5 minutes")
            print(f"Prediction Horizon: 1 hour")
            print(f"Sequence Length: 6 hours")
        else:
            print(f"Data Interval: Daily")
            print(f"Prediction Horizon: 30 days")
            print(f"Sequence Length: 60 days")
        
        print("="*60)
        
        return results
        
    except Exception as e:
        logger.error(f"System execution failed: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    import sys
    
    # Check for day trading mode argument
    day_trading_mode = len(sys.argv) > 1 and sys.argv[1].lower() in ['day', 'daytrading', 'intraday']
    
    results = main(day_trading_mode=day_trading_mode)
    
    mode_name = "Day Trading" if day_trading_mode else "Swing Trading"
    if results:
        print(f"\n✅ US30 Neural Trading System ({mode_name}) completed successfully!")
        print("\nUsage:")
        print("  python main_trading_system.py          # Swing trading mode")
        print("  python main_trading_system.py day      # Day trading mode")
    else:
        print(f"\n❌ US30 Neural Trading System ({mode_name}) failed!")