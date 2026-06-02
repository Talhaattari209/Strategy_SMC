"""
US30 Neural Trading System - Trading Recommendations Output System

This module generates actionable trading signals with entry/exit points,
formats output for easy interpretation and execution, and provides
performance logging and metrics tracking.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
import json
import csv
from pathlib import Path
try:
    import matplotlib.pyplot as plt
    import seaborn as sns
    PLOTTING_AVAILABLE = True
except ImportError:
    PLOTTING_AVAILABLE = False

from signal_generator import TradingSignal, PriceTarget
from risk_manager import PositionRisk, PortfolioMetrics
import warnings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
warnings.filterwarnings('ignore')

@dataclass
class TradingRecommendation:
    """Complete trading recommendation with all details"""
    signal_id: str
    timestamp: datetime
    action: str  # 'BUY', 'SELL', 'HOLD', 'CLOSE'
    symbol: str
    current_price: float
    target_price: float
    stop_loss: float
    take_profit: float
    position_size_pct: float
    position_size_shares: int
    confidence_score: float
    risk_reward_ratio: float
    expected_return_pct: float
    max_risk_pct: float
    time_horizon_days: int
    entry_reason: str
    technical_confirmation: Dict[str, bool]
    risk_metrics: Dict[str, float]
    price_targets: List[Dict[str, Any]]
    execution_instructions: Dict[str, str]
    alerts: List[str]

@dataclass
class PerformanceMetrics:
    """Trading performance tracking metrics"""
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_return: float
    annualized_return: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    profit_factor: float
    average_win: float
    average_loss: float
    largest_win: float
    largest_loss: float
    consecutive_wins: int
    consecutive_losses: int
    total_fees: float
    net_profit: float

@dataclass
class TradeExecution:
    """Individual trade execution record"""
    trade_id: str
    signal_id: str
    symbol: str
    action: str
    entry_time: datetime
    exit_time: Optional[datetime]
    entry_price: float
    exit_price: Optional[float]
    quantity: int
    realized_pnl: Optional[float]
    fees: float
    duration_hours: Optional[float]
    exit_reason: str
    notes: str


class TradingOutputSystem:
    """
    Comprehensive trading recommendations output system with performance tracking,
    formatted output generation, and execution monitoring.
    """
    
    def __init__(self, 
                 output_directory: str = "trading_output",
                 portfolio_value: float = 100000.0,
                 commission_per_trade: float = 1.0):
        """
        Initialize trading output system.
        
        Args:
            output_directory: Directory for output files
            portfolio_value: Total portfolio value
            commission_per_trade: Commission cost per trade
        """
        self.output_directory = Path(output_directory)
        self.output_directory.mkdir(exist_ok=True)
        self.portfolio_value = portfolio_value
        self.commission_per_trade = commission_per_trade
        
        # Initialize tracking
        self.recommendations_history: List[TradingRecommendation] = []
        self.trades_history: List[TradeExecution] = []
        self.performance_history: List[PerformanceMetrics] = []
        self.daily_portfolio_values: List[Tuple[datetime, float]] = []
        
        # Load existing data if available
        self._load_existing_data()
    
    def generate_trading_recommendation(self, 
                                     trading_signal: TradingSignal,
                                     position_risk: PositionRisk,
                                     price_targets: List[PriceTarget],
                                     symbol: str = "US30") -> TradingRecommendation:
        """
        Generate comprehensive trading recommendation from signal and risk data.
        
        Args:
            trading_signal: Trading signal from signal generator
            position_risk: Risk assessment from risk manager
            price_targets: Price targets with probabilities
            symbol: Trading symbol
            
        Returns:
            TradingRecommendation: Complete trading recommendation
        """
        # Generate unique signal ID
        signal_id = f"{symbol}_{trading_signal.timestamp.strftime('%Y%m%d_%H%M%S')}"
        
        # Calculate position size in shares
        position_value = trading_signal.position_size * self.portfolio_value
        position_shares = int(position_value / trading_signal.current_price)
        
        # Generate entry reason
        entry_reason = self._generate_entry_reason(trading_signal)
        
        # Format price targets
        formatted_targets = [
            {
                'days': target.days_to_target,
                'price': target.target_price,
                'probability': target.probability,
                'confidence_lower': target.confidence_interval_lower,
                'confidence_upper': target.confidence_interval_upper
            }
            for target in price_targets
        ]
        
        # Risk metrics summary
        risk_metrics = {
            'var_95_daily': position_risk.var_95_daily,
            'expected_shortfall': position_risk.expected_shortfall,
            'beta': position_risk.beta,
            'volatility_30d': position_risk.volatility_30d,
            'correlation_spy': position_risk.correlation_spy,
            'max_loss_scenario': position_risk.max_loss_scenario
        }
        
        # Execution instructions
        execution_instructions = self._generate_execution_instructions(trading_signal, position_shares)
        
        # Generate alerts
        alerts = self._generate_alerts(trading_signal, position_risk)
        
        recommendation = TradingRecommendation(
            signal_id=signal_id,
            timestamp=trading_signal.timestamp,
            action=trading_signal.signal_type,
            symbol=symbol,
            current_price=trading_signal.current_price,
            target_price=trading_signal.target_price,
            stop_loss=trading_signal.stop_loss,
            take_profit=trading_signal.take_profit,
            position_size_pct=trading_signal.position_size * 100,
            position_size_shares=position_shares,
            confidence_score=trading_signal.confidence,
            risk_reward_ratio=trading_signal.risk_reward_ratio,
            expected_return_pct=trading_signal.expected_return * 100,
            max_risk_pct=abs(trading_signal.var_95) * 100,
            time_horizon_days=trading_signal.time_horizon,
            entry_reason=entry_reason,
            technical_confirmation=trading_signal.technical_confirmation,
            risk_metrics=risk_metrics,
            price_targets=formatted_targets,
            execution_instructions=execution_instructions,
            alerts=alerts
        )
        
        # Store recommendation
        self.recommendations_history.append(recommendation)
        
        # Save to file
        self._save_recommendation_to_file(recommendation)
        
        logger.info(f"Generated trading recommendation: {recommendation.action} {symbol} at ${recommendation.current_price:.2f}")
        
        return recommendation
    
    def format_recommendation_for_display(self, recommendation: TradingRecommendation) -> str:
        """
        Format trading recommendation for easy reading and execution.
        
        Args:
            recommendation: Trading recommendation to format
            
        Returns:
            str: Formatted recommendation text
        """
        # Header
        output = f"\n{'='*60}\n"
        output += f"TRADING RECOMMENDATION - {recommendation.symbol}\n"
        output += f"{'='*60}\n"
        output += f"Signal ID: {recommendation.signal_id}\n"
        output += f"Generated: {recommendation.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        # Main recommendation
        output += f"🎯 ACTION: {recommendation.action}\n"
        output += f"💰 Current Price: ${recommendation.current_price:.2f}\n"
        output += f"🎯 Target Price: ${recommendation.target_price:.2f}\n"
        output += f"📈 Expected Return: {recommendation.expected_return_pct:.1f}%\n"
        output += f"⭐ Confidence: {recommendation.confidence_score:.1%}\n\n"
        
        # Position sizing
        output += f"📊 POSITION SIZING:\n"
        output += f"   Portfolio Allocation: {recommendation.position_size_pct:.1f}%\n"
        output += f"   Position Value: ${recommendation.position_size_shares * recommendation.current_price:,.0f}\n"
        output += f"   Number of Shares: {recommendation.position_size_shares:,}\n\n"
        
        # Risk management
        output += f"⚠️  RISK MANAGEMENT:\n"
        output += f"   Stop Loss: ${recommendation.stop_loss:.2f}\n"
        output += f"   Take Profit: ${recommendation.take_profit:.2f}\n"
        output += f"   Risk/Reward Ratio: {recommendation.risk_reward_ratio:.1f}:1\n"
        output += f"   Maximum Risk: {recommendation.max_risk_pct:.1f}%\n"
        output += f"   Time Horizon: {recommendation.time_horizon_days} days\n\n"
        
        # Price targets
        if recommendation.price_targets:
            output += f"🎯 PRICE TARGETS:\n"
            for target in recommendation.price_targets:
                output += f"   {target['days']} days: ${target['price']:.2f} "
                output += f"(Probability: {target['probability']:.1%})\n"
            output += "\n"
        
        # Technical confirmation
        if recommendation.technical_confirmation:
            output += f"📊 TECHNICAL CONFIRMATION:\n"
            for indicator, confirmed in recommendation.technical_confirmation.items():
                status = "✅" if confirmed else "❌"
                output += f"   {status} {indicator.replace('_', ' ').title()}\n"
            output += "\n"
        
        # Execution instructions
        output += f"📋 EXECUTION INSTRUCTIONS:\n"
        for instruction_type, instruction in recommendation.execution_instructions.items():
            output += f"   {instruction_type.replace('_', ' ').title()}: {instruction}\n"
        output += "\n"
        
        # Alerts
        if recommendation.alerts:
            output += f"🚨 ALERTS:\n"
            for alert in recommendation.alerts:
                output += f"   ⚠️  {alert}\n"
            output += "\n"
        
        # Entry reason
        output += f"💡 ENTRY REASON:\n"
        output += f"   {recommendation.entry_reason}\n\n"
        
        output += f"{'='*60}\n"
        
        return output
    
    def export_to_csv(self, filename: Optional[str] = None) -> str:
        """
        Export recommendations to CSV file.
        
        Args:
            filename: Optional filename, defaults to timestamped file
            
        Returns:
            str: Path to exported file
        """
        if filename is None:
            filename = f"trading_recommendations_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        filepath = self.output_directory / filename
        
        # Prepare data for CSV
        csv_data = []
        for rec in self.recommendations_history:
            row = {
                'signal_id': rec.signal_id,
                'timestamp': rec.timestamp.isoformat(),
                'action': rec.action,
                'symbol': rec.symbol,
                'current_price': rec.current_price,
                'target_price': rec.target_price,
                'stop_loss': rec.stop_loss,
                'take_profit': rec.take_profit,
                'position_size_pct': rec.position_size_pct,
                'position_size_shares': rec.position_size_shares,
                'confidence_score': rec.confidence_score,
                'risk_reward_ratio': rec.risk_reward_ratio,
                'expected_return_pct': rec.expected_return_pct,
                'max_risk_pct': rec.max_risk_pct,
                'time_horizon_days': rec.time_horizon_days,
                'entry_reason': rec.entry_reason
            }
            csv_data.append(row)
        
        # Write to CSV
        if csv_data:
            df = pd.DataFrame(csv_data)
            df.to_csv(filepath, index=False)
            logger.info(f"Exported {len(csv_data)} recommendations to {filepath}")
        
        return str(filepath)
    
    def export_to_json(self, filename: Optional[str] = None) -> str:
        """
        Export recommendations to JSON file.
        
        Args:
            filename: Optional filename, defaults to timestamped file
            
        Returns:
            str: Path to exported file
        """
        if filename is None:
            filename = f"trading_recommendations_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        filepath = self.output_directory / filename
        
        # Convert recommendations to JSON-serializable format
        json_data = []
        for rec in self.recommendations_history:
            rec_dict = asdict(rec)
            rec_dict['timestamp'] = rec.timestamp.isoformat()
            json_data.append(rec_dict)
        
        # Write to JSON
        with open(filepath, 'w') as f:
            json.dump(json_data, f, indent=2, default=str)
        
        logger.info(f"Exported {len(json_data)} recommendations to {filepath}")
        return str(filepath)
    
    def record_trade_execution(self, 
                             signal_id: str,
                             action: str,
                             entry_price: float,
                             quantity: int,
                             exit_price: Optional[float] = None,
                             exit_reason: str = "Manual",
                             notes: str = "") -> TradeExecution:
        """
        Record actual trade execution for performance tracking.
        
        Args:
            signal_id: ID of the original signal
            action: Trade action (BUY/SELL)
            entry_price: Actual entry price
            quantity: Number of shares traded
            exit_price: Exit price if trade is closed
            exit_reason: Reason for exit
            notes: Additional notes
            
        Returns:
            TradeExecution: Trade execution record
        """
        trade_id = f"TRADE_{len(self.trades_history) + 1:06d}"
        
        # Find original recommendation
        original_rec = None
        for rec in self.recommendations_history:
            if rec.signal_id == signal_id:
                original_rec = rec
                break
        
        symbol = original_rec.symbol if original_rec else "US30"
        
        # Calculate P&L if exit price provided
        realized_pnl = None
        duration_hours = None
        exit_time = None
        
        if exit_price is not None:
            if action == "BUY":
                realized_pnl = (exit_price - entry_price) * quantity - (2 * self.commission_per_trade)
            else:  # SELL
                realized_pnl = (entry_price - exit_price) * quantity - (2 * self.commission_per_trade)
            
            exit_time = datetime.now()
            if original_rec:
                duration_hours = (exit_time - original_rec.timestamp).total_seconds() / 3600
        
        trade = TradeExecution(
            trade_id=trade_id,
            signal_id=signal_id,
            symbol=symbol,
            action=action,
            entry_time=datetime.now(),
            exit_time=exit_time,
            entry_price=entry_price,
            exit_price=exit_price,
            quantity=quantity,
            realized_pnl=realized_pnl,
            fees=self.commission_per_trade if exit_price is None else 2 * self.commission_per_trade,
            duration_hours=duration_hours,
            exit_reason=exit_reason,
            notes=notes
        )
        
        self.trades_history.append(trade)
        self._save_trade_to_file(trade)
        
        logger.info(f"Recorded trade execution: {action} {quantity} shares at ${entry_price:.2f}")
        
        return trade
    
    def calculate_performance_metrics(self) -> PerformanceMetrics:
        """
        Calculate comprehensive performance metrics from trade history.
        
        Returns:
            PerformanceMetrics: Performance statistics
        """
        if not self.trades_history:
            return PerformanceMetrics(0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0.0, 0.0)
        
        # Filter completed trades
        completed_trades = [trade for trade in self.trades_history if trade.realized_pnl is not None]
        
        if not completed_trades:
            return PerformanceMetrics(len(self.trades_history), 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0.0, 0.0)
        
        # Basic statistics
        total_trades = len(completed_trades)
        winning_trades = len([t for t in completed_trades if t.realized_pnl > 0])
        losing_trades = len([t for t in completed_trades if t.realized_pnl < 0])
        win_rate = winning_trades / total_trades if total_trades > 0 else 0.0
        
        # P&L calculations
        total_pnl = sum(trade.realized_pnl for trade in completed_trades)
        total_fees = sum(trade.fees for trade in completed_trades)
        net_profit = total_pnl - total_fees
        total_return = net_profit / self.portfolio_value
        
        # Annualized return (assuming average holding period)
        avg_duration_days = np.mean([trade.duration_hours / 24 for trade in completed_trades if trade.duration_hours])
        if avg_duration_days and avg_duration_days > 0:
            annualized_return = total_return * (365 / avg_duration_days)
        else:
            annualized_return = 0.0
        
        # Win/Loss statistics
        winning_pnls = [t.realized_pnl for t in completed_trades if t.realized_pnl > 0]
        losing_pnls = [t.realized_pnl for t in completed_trades if t.realized_pnl < 0]
        
        average_win = np.mean(winning_pnls) if winning_pnls else 0.0
        average_loss = np.mean(losing_pnls) if losing_pnls else 0.0
        largest_win = max(winning_pnls) if winning_pnls else 0.0
        largest_loss = min(losing_pnls) if losing_pnls else 0.0
        
        # Profit factor
        gross_profit = sum(winning_pnls) if winning_pnls else 0.0
        gross_loss = abs(sum(losing_pnls)) if losing_pnls else 0.0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf') if gross_profit > 0 else 0.0
        
        # Risk-adjusted metrics
        returns = [trade.realized_pnl / self.portfolio_value for trade in completed_trades]
        
        if len(returns) > 1:
            returns_std = np.std(returns)
            sharpe_ratio = np.mean(returns) / returns_std * np.sqrt(252) if returns_std > 0 else 0.0
            
            # Sortino ratio (downside deviation)
            negative_returns = [r for r in returns if r < 0]
            downside_std = np.std(negative_returns) if negative_returns else returns_std
            sortino_ratio = np.mean(returns) / downside_std * np.sqrt(252) if downside_std > 0 else 0.0
        else:
            sharpe_ratio = 0.0
            sortino_ratio = 0.0
        
        # Maximum drawdown
        cumulative_pnl = np.cumsum([trade.realized_pnl for trade in completed_trades])
        running_max = np.maximum.accumulate(cumulative_pnl)
        drawdown = cumulative_pnl - running_max
        max_drawdown = np.min(drawdown) / self.portfolio_value if len(drawdown) > 0 else 0.0
        
        # Consecutive wins/losses
        consecutive_wins = 0
        consecutive_losses = 0
        current_win_streak = 0
        current_loss_streak = 0
        
        for trade in completed_trades:
            if trade.realized_pnl > 0:
                current_win_streak += 1
                current_loss_streak = 0
                consecutive_wins = max(consecutive_wins, current_win_streak)
            else:
                current_loss_streak += 1
                current_win_streak = 0
                consecutive_losses = max(consecutive_losses, current_loss_streak)
        
        metrics = PerformanceMetrics(
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            total_return=total_return,
            annualized_return=annualized_return,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            profit_factor=profit_factor,
            average_win=average_win,
            average_loss=average_loss,
            largest_win=largest_win,
            largest_loss=largest_loss,
            consecutive_wins=consecutive_wins,
            consecutive_losses=consecutive_losses,
            total_fees=total_fees,
            net_profit=net_profit
        )
        
        self.performance_history.append(metrics)
        return metrics
    
    def generate_performance_report(self) -> str:
        """
        Generate comprehensive performance report.
        
        Returns:
            str: Formatted performance report
        """
        metrics = self.calculate_performance_metrics()
        
        report = f"\n{'='*60}\n"
        report += f"TRADING PERFORMANCE REPORT\n"
        report += f"{'='*60}\n"
        report += f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        # Overall performance
        report += f"📊 OVERALL PERFORMANCE:\n"
        report += f"   Total Trades: {metrics.total_trades}\n"
        report += f"   Winning Trades: {metrics.winning_trades}\n"
        report += f"   Losing Trades: {metrics.losing_trades}\n"
        report += f"   Win Rate: {metrics.win_rate:.1%}\n"
        report += f"   Total Return: {metrics.total_return:.2%}\n"
        report += f"   Annualized Return: {metrics.annualized_return:.2%}\n"
        report += f"   Net Profit: ${metrics.net_profit:,.2f}\n\n"
        
        # Risk metrics
        report += f"⚠️  RISK METRICS:\n"
        report += f"   Sharpe Ratio: {metrics.sharpe_ratio:.2f}\n"
        report += f"   Sortino Ratio: {metrics.sortino_ratio:.2f}\n"
        report += f"   Maximum Drawdown: {metrics.max_drawdown:.2%}\n"
        report += f"   Profit Factor: {metrics.profit_factor:.2f}\n\n"
        
        # Trade statistics
        report += f"📈 TRADE STATISTICS:\n"
        report += f"   Average Win: ${metrics.average_win:.2f}\n"
        report += f"   Average Loss: ${metrics.average_loss:.2f}\n"
        report += f"   Largest Win: ${metrics.largest_win:.2f}\n"
        report += f"   Largest Loss: ${metrics.largest_loss:.2f}\n"
        report += f"   Consecutive Wins: {metrics.consecutive_wins}\n"
        report += f"   Consecutive Losses: {metrics.consecutive_losses}\n"
        report += f"   Total Fees: ${metrics.total_fees:.2f}\n\n"
        
        report += f"{'='*60}\n"
        
        return report
    
    def _generate_entry_reason(self, signal: TradingSignal) -> str:
        """Generate human-readable entry reason."""
        reasons = []
        
        if signal.confidence > 0.8:
            reasons.append("High confidence neural network prediction")
        elif signal.confidence > 0.6:
            reasons.append("Moderate confidence neural network prediction")
        
        if signal.expected_return > 0.05:
            reasons.append("Strong expected return potential")
        elif signal.expected_return > 0.02:
            reasons.append("Positive expected return")
        
        if signal.risk_reward_ratio > 2.0:
            reasons.append("Favorable risk-reward ratio")
        
        # Technical confirmations
        confirmations = sum(1 for confirmed in signal.technical_confirmation.values() if confirmed)
        if confirmations > len(signal.technical_confirmation) * 0.7:
            reasons.append("Strong technical confirmation")
        elif confirmations > len(signal.technical_confirmation) * 0.5:
            reasons.append("Moderate technical confirmation")
        
        return "; ".join(reasons) if reasons else "Neural network signal generated"
    
    def _generate_execution_instructions(self, signal: TradingSignal, shares: int) -> Dict[str, str]:
        """Generate specific execution instructions."""
        instructions = {}
        
        if signal.signal_type == "BUY":
            instructions['order_type'] = "Market Buy Order"
            instructions['quantity'] = f"{shares:,} shares"
            instructions['stop_loss_order'] = f"Stop Loss at ${signal.stop_loss:.2f}"
            instructions['take_profit_order'] = f"Limit Sell at ${signal.take_profit:.2f}"
            instructions['timing'] = "Execute at market open or during high volume periods"
            
        elif signal.signal_type == "SELL":
            instructions['order_type'] = "Market Sell Order"
            instructions['quantity'] = f"{shares:,} shares"
            instructions['stop_loss_order'] = f"Stop Loss at ${signal.stop_loss:.2f}"
            instructions['take_profit_order'] = f"Limit Buy at ${signal.take_profit:.2f}"
            instructions['timing'] = "Execute at market open or during high volume periods"
            
        else:  # HOLD
            instructions['action'] = "No action required - maintain current positions"
            instructions['monitoring'] = "Continue monitoring for signal changes"
        
        return instructions
    
    def _generate_alerts(self, signal: TradingSignal, position_risk: PositionRisk) -> List[str]:
        """Generate important alerts and warnings."""
        alerts = []
        
        # High risk alerts
        if abs(position_risk.var_95_daily) > self.portfolio_value * 0.05:  # 5% daily VaR
            alerts.append("HIGH RISK: Daily VaR exceeds 5% of portfolio")
        
        if position_risk.volatility_30d > 0.4:  # 40% annualized volatility
            alerts.append("HIGH VOLATILITY: 30-day volatility above 40%")
        
        if abs(position_risk.beta) > 2.0:
            alerts.append("HIGH BETA: Position beta exceeds 2.0")
        
        # Low confidence alerts
        if signal.confidence < 0.7:
            alerts.append("MODERATE CONFIDENCE: Signal confidence below 70%")
        
        # Risk-reward alerts
        if signal.risk_reward_ratio < 1.5:
            alerts.append("LOW RISK-REWARD: Risk-reward ratio below 1.5:1")
        
        # Market condition alerts
        if signal.signal_type != "HOLD" and len(signal.technical_confirmation) > 0:
            confirmed_indicators = sum(1 for confirmed in signal.technical_confirmation.values() if confirmed)
            if confirmed_indicators < len(signal.technical_confirmation) * 0.5:
                alerts.append("LIMITED TECHNICAL CONFIRMATION: Less than 50% of indicators confirm")
        
        return alerts
    
    def _save_recommendation_to_file(self, recommendation: TradingRecommendation):
        """Save individual recommendation to file."""
        filename = f"recommendation_{recommendation.signal_id}.txt"
        filepath = self.output_directory / filename
        
        formatted_text = self.format_recommendation_for_display(recommendation)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(formatted_text)
    
    def _save_trade_to_file(self, trade: TradeExecution):
        """Save trade execution to CSV file."""
        trades_file = self.output_directory / "trades_log.csv"
        
        # Check if file exists to write header
        write_header = not trades_file.exists()
        
        with open(trades_file, 'a', newline='') as f:
            writer = csv.writer(f)
            
            if write_header:
                writer.writerow([
                    'trade_id', 'signal_id', 'symbol', 'action', 'entry_time',
                    'exit_time', 'entry_price', 'exit_price', 'quantity',
                    'realized_pnl', 'fees', 'duration_hours', 'exit_reason', 'notes'
                ])
            
            writer.writerow([
                trade.trade_id, trade.signal_id, trade.symbol, trade.action,
                trade.entry_time.isoformat(), 
                trade.exit_time.isoformat() if trade.exit_time else '',
                trade.entry_price, trade.exit_price or '', trade.quantity,
                trade.realized_pnl or '', trade.fees, trade.duration_hours or '',
                trade.exit_reason, trade.notes
            ])
    
    def _load_existing_data(self):
        """Load existing recommendations and trades from files."""
        # Load trades log if exists
        trades_file = self.output_directory / "trades_log.csv"
        if trades_file.exists():
            try:
                df = pd.read_csv(trades_file)
                # Convert back to TradeExecution objects (simplified)
                logger.info(f"Loaded {len(df)} existing trades from {trades_file}")
            except Exception as e:
                logger.warning(f"Could not load existing trades: {e}")


# Example usage and testing
if __name__ == "__main__":
    # Test trading output system
    from signal_generator import SignalGenerator, TradingSignal
    from risk_manager import RiskManager, PositionRisk
    
    # Initialize systems
    output_system = TradingOutputSystem()
    signal_generator = SignalGenerator()
    risk_manager = RiskManager()
    
    # Create test data
    np.random.seed(42)
    current_price = 35000.0
    predictions = np.array([current_price * (1 + 0.001 * i + np.random.normal(0, 0.01)) for i in range(30)])
    
    try:
        # Generate test signal
        signal = signal_generator.generate_signals(
            predictions=predictions,
            current_price=current_price,
            prediction_uncertainty=(predictions * 0.98, predictions * 1.02),
            model_weights={'LSTM': 0.5, 'GRU': 0.5}
        )
        
        # Generate test price history
        dates = pd.date_range('2023-01-01', periods=100, freq='D')
        prices = pd.Series(
            current_price * np.cumprod(1 + np.random.normal(0.001, 0.02, 100)),
            index=dates
        )
        
        # Assess position risk
        position_risk = risk_manager.assess_position_risk(
            symbol='US30',
            position_size=0.05,
            current_price=current_price,
            price_history=prices
        )
        
        # Generate price targets
        price_targets = signal_generator.create_30_day_price_targets(
            predictions, (predictions * 0.98, predictions * 1.02), current_price
        )
        
        # Generate recommendation
        recommendation = output_system.generate_trading_recommendation(
            trading_signal=signal,
            position_risk=position_risk,
            price_targets=price_targets
        )
        
        # Display formatted recommendation
        print(output_system.format_recommendation_for_display(recommendation))
        
        # Export to files
        csv_file = output_system.export_to_csv()
        json_file = output_system.export_to_json()
        print(f"Exported to: {csv_file}, {json_file}")
        
        # Record a test trade
        trade = output_system.record_trade_execution(
            signal_id=recommendation.signal_id,
            action="BUY",
            entry_price=current_price,
            quantity=recommendation.position_size_shares,
            exit_price=current_price * 1.03,  # 3% profit
            exit_reason="Take Profit Hit"
        )
        
        # Generate performance report
        performance_report = output_system.generate_performance_report()
        print(performance_report)
        
        print("Trading output system test completed successfully!")
        
    except Exception as e:
        print(f"Error in trading output system test: {str(e)}")