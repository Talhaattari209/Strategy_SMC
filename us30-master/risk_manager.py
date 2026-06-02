"""
US30 Neural Trading System - Risk Management System

This module implements comprehensive risk management including Value at Risk (VaR) calculations,
maximum drawdown monitoring, and position sizing algorithms.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
from scipy import stats
from scipy.optimize import minimize
import warnings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
warnings.filterwarnings('ignore')

@dataclass
class PortfolioMetrics:
    """Portfolio-level risk metrics"""
    total_value: float
    total_exposure: float
    cash_available: float
    leverage_ratio: float
    portfolio_var_95: float
    portfolio_var_99: float
    portfolio_beta: float
    portfolio_sharpe: float
    max_drawdown: float
    correlation_matrix: Dict[str, Dict[str, float]]
    sector_exposure: Dict[str, float]

@dataclass
class PositionRisk:
    """Individual position risk assessment"""
    symbol: str
    position_size: float
    market_value: float
    unrealized_pnl: float
    var_95_daily: float
    var_99_daily: float
    expected_shortfall: float
    beta: float
    correlation_spy: float
    volatility_30d: float
    max_loss_scenario: float
    stress_test_results: Dict[str, float]

@dataclass
class RiskLimits:
    """Risk management limits and thresholds"""
    max_position_size: float = 0.1  # 10% max per position
    max_portfolio_var: float = 0.02  # 2% daily VaR limit
    max_leverage: float = 2.0  # 2x leverage limit
    max_drawdown_limit: float = 0.15  # 15% max drawdown
    max_correlation: float = 0.7  # Max correlation between positions
    min_cash_reserve: float = 0.1  # 10% cash reserve
    max_sector_exposure: float = 0.3  # 30% max per sector


class RiskManager:
    """
    Comprehensive risk management system with VaR calculations,
    drawdown monitoring, and position sizing algorithms.
    """
    
    def __init__(self, 
                 portfolio_value: float = 100000.0,
                 risk_limits: Optional[RiskLimits] = None,
                 confidence_level: float = 0.95):
        """
        Initialize risk manager with portfolio parameters.
        
        Args:
            portfolio_value: Total portfolio value
            risk_limits: Risk management limits
            confidence_level: Confidence level for VaR calculations
        """
        self.portfolio_value = portfolio_value
        self.risk_limits = risk_limits or RiskLimits()
        self.confidence_level = confidence_level
        self.positions: Dict[str, PositionRisk] = {}
        self.price_history: Dict[str, pd.Series] = {}
        self.portfolio_history: List[float] = []
        self.risk_events: List[Dict] = []
        
    def calculate_var(self, 
                     returns: np.ndarray,
                     confidence_level: float = None,
                     method: str = 'historical') -> Tuple[float, float]:
        """
        Calculate Value at Risk using multiple methods.
        
        Args:
            returns: Array of historical returns
            confidence_level: Confidence level (default: self.confidence_level)
            method: VaR calculation method ('historical', 'parametric', 'monte_carlo')
            
        Returns:
            Tuple: (VaR_95, VaR_99)
        """
        if confidence_level is None:
            confidence_level = self.confidence_level
            
        if len(returns) == 0:
            return 0.0, 0.0
        
        # Remove any infinite or NaN values
        returns = returns[np.isfinite(returns)]
        
        if len(returns) == 0:
            return 0.0, 0.0
        
        if method == 'historical':
            var_95 = np.percentile(returns, (1 - 0.95) * 100)
            var_99 = np.percentile(returns, (1 - 0.99) * 100)
            
        elif method == 'parametric':
            mean_return = np.mean(returns)
            std_return = np.std(returns)
            var_95 = stats.norm.ppf(1 - 0.95, mean_return, std_return)
            var_99 = stats.norm.ppf(1 - 0.99, mean_return, std_return)
            
        elif method == 'monte_carlo':
            # Monte Carlo simulation
            n_simulations = 10000
            mean_return = np.mean(returns)
            std_return = np.std(returns)
            
            simulated_returns = np.random.normal(mean_return, std_return, n_simulations)
            var_95 = np.percentile(simulated_returns, (1 - 0.95) * 100)
            var_99 = np.percentile(simulated_returns, (1 - 0.99) * 100)
            
        else:
            raise ValueError(f"Unknown VaR method: {method}")
        
        return float(var_95), float(var_99)
    
    def calculate_expected_shortfall(self, 
                                   returns: np.ndarray,
                                   confidence_level: float = 0.95) -> float:
        """
        Calculate Expected Shortfall (Conditional VaR).
        
        Args:
            returns: Array of historical returns
            confidence_level: Confidence level
            
        Returns:
            float: Expected Shortfall
        """
        if len(returns) == 0:
            return 0.0
        
        var_threshold = np.percentile(returns, (1 - confidence_level) * 100)
        tail_losses = returns[returns <= var_threshold]
        
        if len(tail_losses) == 0:
            return var_threshold
        
        return float(np.mean(tail_losses))
    
    def calculate_maximum_drawdown(self, 
                                 price_series: Union[np.ndarray, pd.Series]) -> Dict[str, float]:
        """
        Calculate maximum drawdown and related metrics.
        
        Args:
            price_series: Series of prices or portfolio values
            
        Returns:
            Dict: Drawdown metrics
        """
        if len(price_series) == 0:
            return {'max_drawdown': 0.0, 'drawdown_duration': 0, 'current_drawdown': 0.0}
        
        # Convert to numpy array if pandas Series
        if isinstance(price_series, pd.Series):
            prices = price_series.values
        else:
            prices = np.array(price_series)
        
        # Calculate running maximum
        running_max = np.maximum.accumulate(prices)
        
        # Calculate drawdown
        drawdown = (prices - running_max) / running_max
        
        # Maximum drawdown
        max_drawdown = np.min(drawdown)
        
        # Current drawdown
        current_drawdown = drawdown[-1]
        
        # Drawdown duration (simplified)
        drawdown_periods = np.where(drawdown < -0.01)[0]  # Periods with >1% drawdown
        drawdown_duration = len(drawdown_periods)
        
        return {
            'max_drawdown': float(max_drawdown),
            'current_drawdown': float(current_drawdown),
            'drawdown_duration': int(drawdown_duration),
            'recovery_factor': float(prices[-1] / np.max(prices)) if len(prices) > 0 else 1.0
        }
    
    def calculate_position_size(self, 
                              signal_confidence: float,
                              expected_return: float,
                              volatility: float,
                              correlation_portfolio: float = 0.0,
                              method: str = 'kelly') -> float:
        """
        Calculate optimal position size using various methods.
        
        Args:
            signal_confidence: Confidence in the trading signal (0-1)
            expected_return: Expected return of the position
            volatility: Expected volatility of the position
            correlation_portfolio: Correlation with existing portfolio
            method: Position sizing method ('kelly', 'fixed_fractional', 'var_based')
            
        Returns:
            float: Optimal position size as fraction of portfolio
        """
        if method == 'kelly':
            # Kelly Criterion with confidence adjustment
            if volatility <= 0:
                return 0.0
            
            # Basic Kelly fraction
            kelly_fraction = expected_return / (volatility ** 2)
            
            # Adjust for confidence
            confidence_adjusted = kelly_fraction * signal_confidence
            
            # Adjust for correlation (reduce size if highly correlated)
            correlation_adjustment = 1.0 - abs(correlation_portfolio) * 0.5
            
            position_size = confidence_adjusted * correlation_adjustment
            
        elif method == 'fixed_fractional':
            # Fixed fractional method based on confidence
            base_fraction = 0.02  # 2% base risk
            position_size = base_fraction * signal_confidence
            
        elif method == 'var_based':
            # Position size based on VaR contribution
            target_var_contribution = 0.005  # 0.5% VaR contribution
            
            if volatility > 0:
                position_size = target_var_contribution / volatility
            else:
                position_size = 0.0
                
        else:
            raise ValueError(f"Unknown position sizing method: {method}")
        
        # Apply risk limits
        position_size = min(position_size, self.risk_limits.max_position_size)
        position_size = max(position_size, 0.0)
        
        return float(position_size)
    
    def assess_position_risk(self, 
                           symbol: str,
                           position_size: float,
                           current_price: float,
                           price_history: pd.Series) -> PositionRisk:
        """
        Assess comprehensive risk metrics for a position.
        
        Args:
            symbol: Trading symbol
            position_size: Position size as fraction of portfolio
            current_price: Current market price
            price_history: Historical price data
            
        Returns:
            PositionRisk: Comprehensive risk assessment
        """
        # Calculate returns
        returns = price_history.pct_change().dropna()
        
        # Market value
        market_value = position_size * self.portfolio_value
        
        # VaR calculations
        var_95, var_99 = self.calculate_var(returns.values)
        var_95_daily = var_95 * market_value
        var_99_daily = var_99 * market_value
        
        # Expected Shortfall
        expected_shortfall = self.calculate_expected_shortfall(returns.values) * market_value
        
        # Volatility (30-day)
        volatility_30d = returns.tail(30).std() * np.sqrt(252) if len(returns) >= 30 else returns.std() * np.sqrt(252)
        
        # Beta calculation (simplified - assume market correlation)
        market_returns = np.random.normal(0.0008, 0.02, len(returns))  # Simulated market returns
        if len(returns) > 1 and len(market_returns) == len(returns):
            covariance = np.cov(returns.values, market_returns)[0, 1]
            market_variance = np.var(market_returns)
            beta = covariance / market_variance if market_variance > 0 else 1.0
        else:
            beta = 1.0
        
        # Correlation with SPY (simplified)
        correlation_spy = min(0.9, max(-0.9, beta * 0.7))  # Approximate correlation
        
        # Stress test scenarios
        stress_scenarios = {
            'market_crash_20': -0.20 * market_value * beta,
            'volatility_spike_2x': -2 * volatility_30d * market_value / np.sqrt(252),
            'liquidity_crisis': -0.10 * market_value,
            'sector_rotation': -0.15 * market_value * abs(correlation_spy)
        }
        
        # Maximum loss scenario
        max_loss_scenario = min(stress_scenarios.values())
        
        # Unrealized P&L (simplified - assume entry at average price)
        avg_price = price_history.mean()
        unrealized_pnl = (current_price - avg_price) / avg_price * market_value
        
        return PositionRisk(
            symbol=symbol,
            position_size=position_size,
            market_value=market_value,
            unrealized_pnl=unrealized_pnl,
            var_95_daily=var_95_daily,
            var_99_daily=var_99_daily,
            expected_shortfall=expected_shortfall,
            beta=beta,
            correlation_spy=correlation_spy,
            volatility_30d=volatility_30d,
            max_loss_scenario=max_loss_scenario,
            stress_test_results=stress_scenarios
        )
    
    def calculate_portfolio_var(self, positions: Dict[str, PositionRisk]) -> Tuple[float, float]:
        """
        Calculate portfolio-level VaR considering correlations.
        
        Args:
            positions: Dictionary of position risks
            
        Returns:
            Tuple: (Portfolio VaR 95%, Portfolio VaR 99%)
        """
        if not positions:
            return 0.0, 0.0
        
        # Individual position VaRs
        individual_vars_95 = [pos.var_95_daily for pos in positions.values()]
        individual_vars_99 = [pos.var_99_daily for pos in positions.values()]
        
        # Simplified correlation matrix (assume moderate correlation)
        n_positions = len(positions)
        correlation_matrix = np.full((n_positions, n_positions), 0.3)  # 30% correlation
        np.fill_diagonal(correlation_matrix, 1.0)
        
        # Portfolio VaR calculation with correlation
        vars_95_array = np.array(individual_vars_95)
        vars_99_array = np.array(individual_vars_99)
        
        portfolio_var_95 = np.sqrt(vars_95_array.T @ correlation_matrix @ vars_95_array)
        portfolio_var_99 = np.sqrt(vars_99_array.T @ correlation_matrix @ vars_99_array)
        
        return float(portfolio_var_95), float(portfolio_var_99)
    
    def check_risk_limits(self, 
                         positions: Dict[str, PositionRisk],
                         portfolio_metrics: PortfolioMetrics) -> Dict[str, bool]:
        """
        Check if current positions violate risk limits.
        
        Args:
            positions: Current positions
            portfolio_metrics: Portfolio-level metrics
            
        Returns:
            Dict: Risk limit violations
        """
        violations = {}
        
        # Check individual position size limits
        for symbol, position in positions.items():
            if position.position_size > self.risk_limits.max_position_size:
                violations[f'{symbol}_position_size'] = True
        
        # Check portfolio VaR limit
        if portfolio_metrics.portfolio_var_95 > self.risk_limits.max_portfolio_var * self.portfolio_value:
            violations['portfolio_var_limit'] = True
        
        # Check leverage limit
        if portfolio_metrics.leverage_ratio > self.risk_limits.max_leverage:
            violations['leverage_limit'] = True
        
        # Check drawdown limit
        if abs(portfolio_metrics.max_drawdown) > self.risk_limits.max_drawdown_limit:
            violations['drawdown_limit'] = True
        
        # Check cash reserve
        cash_ratio = portfolio_metrics.cash_available / portfolio_metrics.total_value
        if cash_ratio < self.risk_limits.min_cash_reserve:
            violations['cash_reserve'] = True
        
        return violations
    
    def calculate_optimal_portfolio(self, 
                                  expected_returns: np.ndarray,
                                  covariance_matrix: np.ndarray,
                                  risk_aversion: float = 1.0) -> np.ndarray:
        """
        Calculate optimal portfolio weights using mean-variance optimization.
        
        Args:
            expected_returns: Array of expected returns
            covariance_matrix: Covariance matrix of returns
            risk_aversion: Risk aversion parameter
            
        Returns:
            np.ndarray: Optimal portfolio weights
        """
        n_assets = len(expected_returns)
        
        # Objective function (negative utility)
        def objective(weights):
            portfolio_return = np.dot(weights, expected_returns)
            portfolio_variance = np.dot(weights.T, np.dot(covariance_matrix, weights))
            return -(portfolio_return - 0.5 * risk_aversion * portfolio_variance)
        
        # Constraints
        constraints = [
            {'type': 'eq', 'fun': lambda x: np.sum(x) - 1.0},  # Weights sum to 1
        ]
        
        # Bounds (no short selling, max position size)
        bounds = [(0.0, self.risk_limits.max_position_size) for _ in range(n_assets)]
        
        # Initial guess (equal weights)
        initial_weights = np.ones(n_assets) / n_assets
        
        # Optimization
        result = minimize(
            objective,
            initial_weights,
            method='SLSQP',
            bounds=bounds,
            constraints=constraints
        )
        
        if result.success:
            return result.x
        else:
            logger.warning("Portfolio optimization failed, using equal weights")
            return initial_weights
    
    def generate_risk_report(self, 
                           positions: Dict[str, PositionRisk],
                           portfolio_metrics: PortfolioMetrics) -> Dict[str, Union[str, float, Dict]]:
        """
        Generate comprehensive risk report.
        
        Args:
            positions: Current positions
            portfolio_metrics: Portfolio metrics
            
        Returns:
            Dict: Risk report
        """
        # Check violations
        violations = self.check_risk_limits(positions, portfolio_metrics)
        
        # Calculate portfolio statistics
        total_var_95 = sum(pos.var_95_daily for pos in positions.values())
        total_var_99 = sum(pos.var_99_daily for pos in positions.values())
        
        # Risk concentration
        position_sizes = [pos.position_size for pos in positions.values()]
        concentration_hhi = sum(size ** 2 for size in position_sizes)  # Herfindahl index
        
        # Stress test summary
        stress_losses = {}
        for pos in positions.values():
            for scenario, loss in pos.stress_test_results.items():
                if scenario not in stress_losses:
                    stress_losses[scenario] = 0.0
                stress_losses[scenario] += loss
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'portfolio_value': portfolio_metrics.total_value,
            'total_exposure': portfolio_metrics.total_exposure,
            'leverage_ratio': portfolio_metrics.leverage_ratio,
            'cash_available': portfolio_metrics.cash_available,
            'portfolio_var_95': portfolio_metrics.portfolio_var_95,
            'portfolio_var_99': portfolio_metrics.portfolio_var_99,
            'max_drawdown': portfolio_metrics.max_drawdown,
            'number_of_positions': len(positions),
            'concentration_index': concentration_hhi,
            'risk_violations': violations,
            'individual_positions': {
                symbol: {
                    'position_size': pos.position_size,
                    'market_value': pos.market_value,
                    'var_95': pos.var_95_daily,
                    'beta': pos.beta,
                    'volatility': pos.volatility_30d
                } for symbol, pos in positions.items()
            },
            'stress_test_results': stress_losses,
            'risk_recommendations': self._generate_risk_recommendations(positions, portfolio_metrics, violations)
        }
        
        return report
    
    def _generate_risk_recommendations(self, 
                                     positions: Dict[str, PositionRisk],
                                     portfolio_metrics: PortfolioMetrics,
                                     violations: Dict[str, bool]) -> List[str]:
        """Generate risk management recommendations."""
        recommendations = []
        
        if violations:
            recommendations.append("URGENT: Risk limit violations detected!")
            
            if 'portfolio_var_limit' in violations:
                recommendations.append("Reduce portfolio VaR by decreasing position sizes or hedging")
            
            if 'leverage_limit' in violations:
                recommendations.append("Reduce leverage by closing positions or adding capital")
            
            if 'drawdown_limit' in violations:
                recommendations.append("Consider stopping trading until drawdown recovers")
        
        # Portfolio concentration
        position_sizes = [pos.position_size for pos in positions.values()]
        if position_sizes and max(position_sizes) > 0.15:  # 15% concentration
            recommendations.append("High concentration risk - consider diversifying")
        
        # Correlation risk
        high_beta_positions = [pos for pos in positions.values() if abs(pos.beta) > 1.5]
        if len(high_beta_positions) > len(positions) * 0.5:
            recommendations.append("High market beta exposure - consider hedging")
        
        # Cash management
        cash_ratio = portfolio_metrics.cash_available / portfolio_metrics.total_value
        if cash_ratio < 0.05:  # Less than 5% cash
            recommendations.append("Low cash reserves - maintain higher cash buffer")
        
        if not recommendations:
            recommendations.append("Risk profile within acceptable limits")
        
        return recommendations
    
    def update_portfolio_history(self, current_value: float):
        """Update portfolio value history for drawdown tracking."""
        self.portfolio_history.append(current_value)
        
        # Keep only last 252 days (1 year)
        if len(self.portfolio_history) > 252:
            self.portfolio_history = self.portfolio_history[-252:]
    
    def log_risk_event(self, event_type: str, description: str, severity: str = 'INFO'):
        """Log risk management events."""
        event = {
            'timestamp': datetime.now().isoformat(),
            'event_type': event_type,
            'description': description,
            'severity': severity,
            'portfolio_value': self.portfolio_value
        }
        
        self.risk_events.append(event)
        logger.info(f"Risk Event [{severity}]: {event_type} - {description}")


# Example usage and testing
if __name__ == "__main__":
    # Test risk manager
    risk_manager = RiskManager(portfolio_value=100000.0)
    
    # Create dummy data for testing
    np.random.seed(42)
    
    # Generate sample price history
    dates = pd.date_range('2023-01-01', periods=100, freq='D')
    prices = pd.Series(
        35000 * np.cumprod(1 + np.random.normal(0.001, 0.02, 100)),
        index=dates
    )
    
    try:
        # Test VaR calculation
        returns = prices.pct_change().dropna()
        var_95, var_99 = risk_manager.calculate_var(returns.values)
        print(f"VaR 95%: {var_95:.4f}, VaR 99%: {var_99:.4f}")
        
        # Test Expected Shortfall
        es = risk_manager.calculate_expected_shortfall(returns.values)
        print(f"Expected Shortfall: {es:.4f}")
        
        # Test Maximum Drawdown
        dd_metrics = risk_manager.calculate_maximum_drawdown(prices)
        print(f"Maximum Drawdown: {dd_metrics['max_drawdown']:.2%}")
        
        # Test Position Sizing
        position_size = risk_manager.calculate_position_size(
            signal_confidence=0.8,
            expected_return=0.05,
            volatility=0.20
        )
        print(f"Optimal Position Size: {position_size:.2%}")
        
        # Test Position Risk Assessment
        position_risk = risk_manager.assess_position_risk(
            symbol='US30',
            position_size=0.05,
            current_price=prices.iloc[-1],
            price_history=prices
        )
        print(f"Position VaR 95%: ${position_risk.var_95_daily:.2f}")
        
        # Test Portfolio Metrics
        positions = {'US30': position_risk}
        portfolio_var_95, portfolio_var_99 = risk_manager.calculate_portfolio_var(positions)
        print(f"Portfolio VaR 95%: ${portfolio_var_95:.2f}")
        
        print("Risk management system test completed successfully!")
        
    except Exception as e:
        print(f"Error in risk management test: {str(e)}")