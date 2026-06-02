"""
US30 Neural Trading System - Feature Engineering Engine

This module provides comprehensive technical indicator calculations and feature engineering
for the neural network trading system. Implements efficient vectorized calculations
using numpy and pandas for optimal performance.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
import logging
from dataclasses import dataclass
import warnings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class TechnicalIndicators:
    """Container for all technical indicators"""
    trend_indicators: Dict[str, pd.Series]
    momentum_indicators: Dict[str, pd.Series]
    volatility_indicators: Dict[str, pd.Series]
    volume_indicators: Dict[str, pd.Series]
    pattern_signals: Dict[str, pd.Series]


class TrendIndicators:
    """
    Trend indicators calculation module.
    Implements SMA, EMA, MACD, ADX, and Parabolic SAR with efficient vectorized operations.
    """
    
    @staticmethod
    def sma(data: pd.Series, window: int) -> pd.Series:
        """
        Simple Moving Average calculation.
        
        Args:
            data: Price series (typically close prices)
            window: Period for moving average
            
        Returns:
            pd.Series: Simple moving average values
        """
        if len(data) < window:
            logger.warning(f"Data length ({len(data)}) is less than window ({window})")
            return pd.Series(index=data.index, dtype=float)
        
        return data.rolling(window=window, min_periods=window).mean()
    
    @staticmethod
    def ema(data: pd.Series, window: int, adjust: bool = True) -> pd.Series:
        """
        Exponential Moving Average calculation.
        
        Args:
            data: Price series (typically close prices)
            window: Period for exponential moving average
            adjust: Whether to use adjustment factor (default: True)
            
        Returns:
            pd.Series: Exponential moving average values
        """
        if len(data) < window:
            logger.warning(f"Data length ({len(data)}) is less than window ({window})")
            return pd.Series(index=data.index, dtype=float)
        
        return data.ewm(span=window, adjust=adjust).mean()
    
    @staticmethod
    def macd(data: pd.Series, fast_period: int = 12, slow_period: int = 26, 
             signal_period: int = 9) -> Dict[str, pd.Series]:
        """
        MACD (Moving Average Convergence Divergence) calculation.
        
        Args:
            data: Price series (typically close prices)
            fast_period: Fast EMA period (default: 12)
            slow_period: Slow EMA period (default: 26)
            signal_period: Signal line EMA period (default: 9)
            
        Returns:
            Dict containing MACD line, signal line, and histogram
        """
        # Calculate fast and slow EMAs
        ema_fast = TrendIndicators.ema(data, fast_period)
        ema_slow = TrendIndicators.ema(data, slow_period)
        
        # MACD line
        macd_line = ema_fast - ema_slow
        
        # Signal line
        signal_line = TrendIndicators.ema(macd_line, signal_period)
        
        # MACD histogram
        histogram = macd_line - signal_line
        
        return {
            'macd': macd_line,
            'signal': signal_line,
            'histogram': histogram
        }
    
    @staticmethod
    def adx(high: pd.Series, low: pd.Series, close: pd.Series, 
            window: int = 14) -> Dict[str, pd.Series]:
        """
        Average Directional Index (ADX) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            window: Period for ADX calculation (default: 14)
            
        Returns:
            Dict containing ADX, +DI, and -DI values
        """
        # Calculate True Range (TR)
        high_low = high - low
        high_close = np.abs(high - close.shift(1))
        low_close = np.abs(low - close.shift(1))
        
        tr = np.maximum(high_low, np.maximum(high_close, low_close))
        
        # Calculate Directional Movement
        plus_dm = high.diff()
        minus_dm = -low.diff()
        
        # Set DM to 0 when movement is not directional
        plus_dm = np.where((plus_dm > minus_dm) & (plus_dm > 0), plus_dm, 0)
        minus_dm = np.where((minus_dm > plus_dm) & (minus_dm > 0), minus_dm, 0)
        
        # Convert to Series for rolling operations
        plus_dm = pd.Series(plus_dm, index=high.index)
        minus_dm = pd.Series(minus_dm, index=high.index)
        tr = pd.Series(tr, index=high.index)
        
        # Calculate smoothed TR and DM using Wilder's smoothing
        atr = tr.ewm(alpha=1/window, adjust=False).mean()
        plus_di_raw = plus_dm.ewm(alpha=1/window, adjust=False).mean()
        minus_di_raw = minus_dm.ewm(alpha=1/window, adjust=False).mean()
        
        # Calculate +DI and -DI
        plus_di = 100 * (plus_di_raw / atr)
        minus_di = 100 * (minus_di_raw / atr)
        
        # Calculate DX
        dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di)
        
        # Calculate ADX using Wilder's smoothing
        adx = dx.ewm(alpha=1/window, adjust=False).mean()
        
        return {
            'adx': adx,
            'plus_di': plus_di,
            'minus_di': minus_di
        }
    
    @staticmethod
    def parabolic_sar(high: pd.Series, low: pd.Series, close: pd.Series,
                      af_start: float = 0.02, af_increment: float = 0.02,
                      af_max: float = 0.2) -> pd.Series:
        """
        Parabolic SAR (Stop and Reverse) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            af_start: Starting acceleration factor (default: 0.02)
            af_increment: Acceleration factor increment (default: 0.02)
            af_max: Maximum acceleration factor (default: 0.2)
            
        Returns:
            pd.Series: Parabolic SAR values
        """
        length = len(high)
        if length < 2:
            return pd.Series(index=high.index, dtype=float)
        
        # Initialize arrays
        psar = np.zeros(length)
        trend = np.zeros(length)  # 1 for uptrend, -1 for downtrend
        af = np.zeros(length)
        ep = np.zeros(length)  # Extreme Point
        
        # Initialize first values
        psar[0] = low.iloc[0]
        trend[0] = 1
        af[0] = af_start
        ep[0] = high.iloc[0]
        
        for i in range(1, length):
            # Previous values
            prev_psar = psar[i-1]
            prev_trend = trend[i-1]
            prev_af = af[i-1]
            prev_ep = ep[i-1]
            
            # Current prices
            curr_high = high.iloc[i]
            curr_low = low.iloc[i]
            
            if prev_trend == 1:  # Uptrend
                # Calculate PSAR
                psar[i] = prev_psar + prev_af * (prev_ep - prev_psar)
                
                # Check for trend reversal
                if curr_low <= psar[i]:
                    # Trend reversal to downtrend
                    trend[i] = -1
                    psar[i] = prev_ep
                    af[i] = af_start
                    ep[i] = curr_low
                else:
                    # Continue uptrend
                    trend[i] = 1
                    
                    # Update extreme point and acceleration factor
                    if curr_high > prev_ep:
                        ep[i] = curr_high
                        af[i] = min(prev_af + af_increment, af_max)
                    else:
                        ep[i] = prev_ep
                        af[i] = prev_af
                    
                    # Ensure PSAR doesn't exceed previous two lows
                    if i >= 2:
                        psar[i] = min(psar[i], low.iloc[i-1], low.iloc[i-2])
            
            else:  # Downtrend
                # Calculate PSAR
                psar[i] = prev_psar + prev_af * (prev_ep - prev_psar)
                
                # Check for trend reversal
                if curr_high >= psar[i]:
                    # Trend reversal to uptrend
                    trend[i] = 1
                    psar[i] = prev_ep
                    af[i] = af_start
                    ep[i] = curr_high
                else:
                    # Continue downtrend
                    trend[i] = -1
                    
                    # Update extreme point and acceleration factor
                    if curr_low < prev_ep:
                        ep[i] = curr_low
                        af[i] = min(prev_af + af_increment, af_max)
                    else:
                        ep[i] = prev_ep
                        af[i] = prev_af
                    
                    # Ensure PSAR doesn't exceed previous two highs
                    if i >= 2:
                        psar[i] = max(psar[i], high.iloc[i-1], high.iloc[i-2])
        
        return pd.Series(psar, index=high.index)


class MomentumIndicators:
    """
    Momentum indicators calculation module.
    Implements RSI, Stochastic, Williams %R, CCI, and MFI with optimized calculations.
    """
    
    @staticmethod
    def rsi(data: pd.Series, window: int = 14) -> pd.Series:
        """
        Relative Strength Index (RSI) calculation.
        
        Args:
            data: Price series (typically close prices)
            window: Period for RSI calculation (default: 14)
            
        Returns:
            pd.Series: RSI values (0-100)
        """
        if len(data) < window + 1:
            logger.warning(f"Data length ({len(data)}) is insufficient for RSI calculation")
            return pd.Series(index=data.index, dtype=float)
        
        # Calculate price changes
        delta = data.diff()
        
        # Separate gains and losses
        gains = delta.where(delta > 0, 0)
        losses = -delta.where(delta < 0, 0)
        
        # Calculate average gains and losses using Wilder's smoothing
        avg_gains = gains.ewm(alpha=1/window, adjust=False).mean()
        avg_losses = losses.ewm(alpha=1/window, adjust=False).mean()
        
        # Calculate RS and RSI
        rs = avg_gains / avg_losses
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    @staticmethod
    def stochastic(high: pd.Series, low: pd.Series, close: pd.Series,
                   k_window: int = 14, d_window: int = 3) -> Dict[str, pd.Series]:
        """
        Stochastic Oscillator calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            k_window: Period for %K calculation (default: 14)
            d_window: Period for %D smoothing (default: 3)
            
        Returns:
            Dict containing %K and %D values
        """
        # Calculate %K
        lowest_low = low.rolling(window=k_window, min_periods=k_window).min()
        highest_high = high.rolling(window=k_window, min_periods=k_window).max()
        
        k_percent = 100 * ((close - lowest_low) / (highest_high - lowest_low))
        
        # Calculate %D (smoothed %K)
        d_percent = k_percent.rolling(window=d_window, min_periods=d_window).mean()
        
        return {
            'stoch_k': k_percent,
            'stoch_d': d_percent
        }
    
    @staticmethod
    def williams_r(high: pd.Series, low: pd.Series, close: pd.Series,
                   window: int = 14) -> pd.Series:
        """
        Williams %R calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            window: Period for Williams %R calculation (default: 14)
            
        Returns:
            pd.Series: Williams %R values (-100 to 0)
        """
        highest_high = high.rolling(window=window, min_periods=window).max()
        lowest_low = low.rolling(window=window, min_periods=window).min()
        
        williams_r = -100 * ((highest_high - close) / (highest_high - lowest_low))
        
        return williams_r
    
    @staticmethod
    def cci(high: pd.Series, low: pd.Series, close: pd.Series,
            window: int = 20, constant: float = 0.015) -> pd.Series:
        """
        Commodity Channel Index (CCI) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            window: Period for CCI calculation (default: 20)
            constant: CCI constant factor (default: 0.015)
            
        Returns:
            pd.Series: CCI values
        """
        # Calculate Typical Price
        typical_price = (high + low + close) / 3
        
        # Calculate Simple Moving Average of Typical Price
        sma_tp = typical_price.rolling(window=window, min_periods=window).mean()
        
        # Calculate Mean Deviation
        mean_deviation = typical_price.rolling(window=window).apply(
            lambda x: np.mean(np.abs(x - x.mean())), raw=True
        )
        
        # Calculate CCI
        cci = (typical_price - sma_tp) / (constant * mean_deviation)
        
        return cci
    
    @staticmethod
    def mfi(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series,
            window: int = 14) -> pd.Series:
        """
        Money Flow Index (MFI) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            volume: Volume series
            window: Period for MFI calculation (default: 14)
            
        Returns:
            pd.Series: MFI values (0-100)
        """
        # Calculate Typical Price
        typical_price = (high + low + close) / 3
        
        # Calculate Raw Money Flow
        raw_money_flow = typical_price * volume
        
        # Determine positive and negative money flow
        price_change = typical_price.diff()
        
        positive_flow = raw_money_flow.where(price_change > 0, 0)
        negative_flow = raw_money_flow.where(price_change < 0, 0)
        
        # Calculate Money Flow Ratio
        positive_mf = positive_flow.rolling(window=window, min_periods=window).sum()
        negative_mf = negative_flow.rolling(window=window, min_periods=window).sum()
        
        # Avoid division by zero
        money_flow_ratio = positive_mf / negative_mf.replace(0, np.nan)
        
        # Calculate MFI
        mfi = 100 - (100 / (1 + money_flow_ratio))
        
        return mfi


class VolatilityVolumeIndicators:
    """
    Volatility and volume indicators calculation module.
    Implements Bollinger Bands, ATR, Keltner Channels, OBV, VWAP, A/D Line, and Chaikin Money Flow.
    """
    
    @staticmethod
    def bollinger_bands(data: pd.Series, window: int = 20, 
                       num_std: float = 2) -> Dict[str, pd.Series]:
        """
        Bollinger Bands calculation.
        
        Args:
            data: Price series (typically close prices)
            window: Period for moving average (default: 20)
            num_std: Number of standard deviations (default: 2)
            
        Returns:
            Dict containing upper band, lower band, middle band, and bandwidth
        """
        # Calculate middle band (SMA)
        middle_band = data.rolling(window=window, min_periods=window).mean()
        
        # Calculate standard deviation
        std_dev = data.rolling(window=window, min_periods=window).std()
        
        # Calculate upper and lower bands
        upper_band = middle_band + (std_dev * num_std)
        lower_band = middle_band - (std_dev * num_std)
        
        # Calculate bandwidth and %B
        bandwidth = (upper_band - lower_band) / middle_band
        percent_b = (data - lower_band) / (upper_band - lower_band)
        
        return {
            'bb_upper': upper_band,
            'bb_middle': middle_band,
            'bb_lower': lower_band,
            'bb_bandwidth': bandwidth,
            'bb_percent_b': percent_b
        }
    
    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series,
            window: int = 14) -> pd.Series:
        """
        Average True Range (ATR) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            window: Period for ATR calculation (default: 14)
            
        Returns:
            pd.Series: ATR values
        """
        # Calculate True Range components
        high_low = high - low
        high_close = np.abs(high - close.shift(1))
        low_close = np.abs(low - close.shift(1))
        
        # True Range is the maximum of the three components
        true_range = np.maximum(high_low, np.maximum(high_close, low_close))
        
        # Convert to Series for rolling operations
        tr_series = pd.Series(true_range, index=high.index)
        
        # Calculate ATR using Wilder's smoothing (EMA with alpha = 1/window)
        atr = tr_series.ewm(alpha=1/window, adjust=False).mean()
        
        return atr
    
    @staticmethod
    def keltner_channels(high: pd.Series, low: pd.Series, close: pd.Series,
                        window: int = 20, multiplier: float = 2) -> Dict[str, pd.Series]:
        """
        Keltner Channels calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            window: Period for EMA and ATR calculation (default: 20)
            multiplier: ATR multiplier (default: 2)
            
        Returns:
            Dict containing upper channel, lower channel, and middle line
        """
        # Calculate middle line (EMA of close)
        middle_line = close.ewm(span=window).mean()
        
        # Calculate ATR
        atr = VolatilityVolumeIndicators.atr(high, low, close, window)
        
        # Calculate upper and lower channels
        upper_channel = middle_line + (multiplier * atr)
        lower_channel = middle_line - (multiplier * atr)
        
        return {
            'kc_upper': upper_channel,
            'kc_middle': middle_line,
            'kc_lower': lower_channel
        }
    
    @staticmethod
    def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
        """
        On-Balance Volume (OBV) calculation.
        
        Args:
            close: Close price series
            volume: Volume series
            
        Returns:
            pd.Series: OBV values
        """
        # Calculate price changes
        price_change = close.diff()
        
        # Determine volume direction
        volume_direction = np.where(price_change > 0, volume,
                                  np.where(price_change < 0, -volume, 0))
        
        # Calculate cumulative OBV
        obv = pd.Series(volume_direction, index=close.index).cumsum()
        
        return obv
    
    @staticmethod
    def vwap(high: pd.Series, low: pd.Series, close: pd.Series, 
             volume: pd.Series, window: Optional[int] = None) -> pd.Series:
        """
        Volume Weighted Average Price (VWAP) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            volume: Volume series
            window: Rolling window (None for cumulative VWAP)
            
        Returns:
            pd.Series: VWAP values
        """
        # Calculate typical price
        typical_price = (high + low + close) / 3
        
        # Calculate price * volume
        pv = typical_price * volume
        
        if window is None:
            # Cumulative VWAP
            vwap = pv.cumsum() / volume.cumsum()
        else:
            # Rolling VWAP
            vwap = pv.rolling(window=window).sum() / volume.rolling(window=window).sum()
        
        return vwap
    
    @staticmethod
    def ad_line(high: pd.Series, low: pd.Series, close: pd.Series,
                volume: pd.Series) -> pd.Series:
        """
        Accumulation/Distribution Line calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            volume: Volume series
            
        Returns:
            pd.Series: A/D Line values
        """
        # Calculate Money Flow Multiplier
        clv = ((close - low) - (high - close)) / (high - low)
        
        # Handle division by zero (when high == low)
        clv = clv.fillna(0)
        
        # Calculate Money Flow Volume
        mfv = clv * volume
        
        # Calculate A/D Line (cumulative sum)
        ad_line = mfv.cumsum()
        
        return ad_line
    
    @staticmethod
    def chaikin_money_flow(high: pd.Series, low: pd.Series, close: pd.Series,
                          volume: pd.Series, window: int = 20) -> pd.Series:
        """
        Chaikin Money Flow (CMF) calculation.
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            volume: Volume series
            window: Period for CMF calculation (default: 20)
            
        Returns:
            pd.Series: CMF values
        """
        # Calculate Money Flow Multiplier
        clv = ((close - low) - (high - close)) / (high - low)
        
        # Handle division by zero
        clv = clv.fillna(0)
        
        # Calculate Money Flow Volume
        mfv = clv * volume
        
        # Calculate CMF
        cmf = (mfv.rolling(window=window).sum() / 
               volume.rolling(window=window).sum())
        
        return cmf


class PatternDetection:
    """
    Price pattern detection system.
    Implements candlestick pattern recognition, support/resistance levels, and Fibonacci retracements.
    """
    
    @staticmethod
    def doji(open_prices: pd.Series, high: pd.Series, low: pd.Series, 
             close: pd.Series, threshold: float = 0.1) -> pd.Series:
        """
        Doji candlestick pattern detection.
        
        Args:
            open_prices: Open price series
            high: High price series
            low: Low price series
            close: Close price series
            threshold: Body size threshold as percentage of range (default: 0.1)
            
        Returns:
            pd.Series: Boolean series indicating Doji patterns
        """
        body_size = np.abs(close - open_prices)
        range_size = high - low
        
        # Avoid division by zero
        range_size = range_size.replace(0, np.nan)
        
        # Doji when body is very small relative to the range
        doji_pattern = (body_size / range_size) <= threshold
        
        return doji_pattern.fillna(False)
    
    @staticmethod
    def hammer(open_prices: pd.Series, high: pd.Series, low: pd.Series,
               close: pd.Series, body_ratio: float = 0.3, 
               shadow_ratio: float = 2.0) -> pd.Series:
        """
        Hammer candlestick pattern detection.
        
        Args:
            open_prices: Open price series
            high: High price series
            low: Low price series
            close: Close price series
            body_ratio: Maximum body size relative to total range (default: 0.3)
            shadow_ratio: Minimum lower shadow to body ratio (default: 2.0)
            
        Returns:
            pd.Series: Boolean series indicating Hammer patterns
        """
        body_size = np.abs(close - open_prices)
        total_range = high - low
        upper_shadow = high - np.maximum(open_prices, close)
        lower_shadow = np.minimum(open_prices, close) - low
        
        # Avoid division by zero
        body_size_safe = body_size.replace(0, 0.001)
        total_range_safe = total_range.replace(0, np.nan)
        
        # Hammer conditions
        small_body = (body_size / total_range_safe) <= body_ratio
        long_lower_shadow = (lower_shadow / body_size_safe) >= shadow_ratio
        short_upper_shadow = upper_shadow <= (body_size * 0.1)
        
        hammer_pattern = small_body & long_lower_shadow & short_upper_shadow
        
        return hammer_pattern.fillna(False)
    
    @staticmethod
    def shooting_star(open_prices: pd.Series, high: pd.Series, low: pd.Series,
                     close: pd.Series, body_ratio: float = 0.3,
                     shadow_ratio: float = 2.0) -> pd.Series:
        """
        Shooting Star candlestick pattern detection.
        
        Args:
            open_prices: Open price series
            high: High price series
            low: Low price series
            close: Close price series
            body_ratio: Maximum body size relative to total range (default: 0.3)
            shadow_ratio: Minimum upper shadow to body ratio (default: 2.0)
            
        Returns:
            pd.Series: Boolean series indicating Shooting Star patterns
        """
        body_size = np.abs(close - open_prices)
        total_range = high - low
        upper_shadow = high - np.maximum(open_prices, close)
        lower_shadow = np.minimum(open_prices, close) - low
        
        # Avoid division by zero
        body_size_safe = body_size.replace(0, 0.001)
        total_range_safe = total_range.replace(0, np.nan)
        
        # Shooting Star conditions
        small_body = (body_size / total_range_safe) <= body_ratio
        long_upper_shadow = (upper_shadow / body_size_safe) >= shadow_ratio
        short_lower_shadow = lower_shadow <= (body_size * 0.1)
        
        shooting_star_pattern = small_body & long_upper_shadow & short_lower_shadow
        
        return shooting_star_pattern.fillna(False)
    
    @staticmethod
    def engulfing_bullish(open_prices: pd.Series, close: pd.Series) -> pd.Series:
        """
        Bullish Engulfing pattern detection.
        
        Args:
            open_prices: Open price series
            close: Close price series
            
        Returns:
            pd.Series: Boolean series indicating Bullish Engulfing patterns
        """
        # Previous candle is bearish
        prev_bearish = open_prices.shift(1) > close.shift(1)
        
        # Current candle is bullish
        curr_bullish = close > open_prices
        
        # Current candle engulfs previous candle
        engulfs = (open_prices < close.shift(1)) & (close > open_prices.shift(1))
        
        bullish_engulfing = prev_bearish & curr_bullish & engulfs
        
        return bullish_engulfing.fillna(False)
    
    @staticmethod
    def engulfing_bearish(open_prices: pd.Series, close: pd.Series) -> pd.Series:
        """
        Bearish Engulfing pattern detection.
        
        Args:
            open_prices: Open price series
            close: Close price series
            
        Returns:
            pd.Series: Boolean series indicating Bearish Engulfing patterns
        """
        # Previous candle is bullish
        prev_bullish = open_prices.shift(1) < close.shift(1)
        
        # Current candle is bearish
        curr_bearish = close < open_prices
        
        # Current candle engulfs previous candle
        engulfs = (open_prices > close.shift(1)) & (close < open_prices.shift(1))
        
        bearish_engulfing = prev_bullish & curr_bearish & engulfs
        
        return bearish_engulfing.fillna(False)
    
    @staticmethod
    def support_resistance_levels(high: pd.Series, low: pd.Series, 
                                 window: int = 20, min_touches: int = 2,
                                 tolerance: float = 0.02) -> Dict[str, List[float]]:
        """
        Support and resistance level detection.
        
        Args:
            high: High price series
            low: Low price series
            window: Rolling window for local extrema detection (default: 20)
            min_touches: Minimum touches required for a valid level (default: 2)
            tolerance: Price tolerance as percentage (default: 0.02 = 2%)
            
        Returns:
            Dict containing support and resistance levels
        """
        # Find local maxima (resistance) and minima (support)
        local_maxima = high.rolling(window=window, center=True).max() == high
        local_minima = low.rolling(window=window, center=True).min() == low
        
        # Get resistance levels (local maxima)
        resistance_prices = high[local_maxima].dropna().values
        
        # Get support levels (local minima)
        support_prices = low[local_minima].dropna().values
        
        # Cluster similar levels
        def cluster_levels(levels, tolerance):
            if len(levels) == 0:
                return []
            
            clustered = []
            levels_sorted = np.sort(levels)
            
            current_cluster = [levels_sorted[0]]
            
            for price in levels_sorted[1:]:
                if abs(price - np.mean(current_cluster)) / np.mean(current_cluster) <= tolerance:
                    current_cluster.append(price)
                else:
                    if len(current_cluster) >= min_touches:
                        clustered.append(np.mean(current_cluster))
                    current_cluster = [price]
            
            # Add the last cluster
            if len(current_cluster) >= min_touches:
                clustered.append(np.mean(current_cluster))
            
            return clustered
        
        support_levels = cluster_levels(support_prices, tolerance)
        resistance_levels = cluster_levels(resistance_prices, tolerance)
        
        return {
            'support_levels': support_levels,
            'resistance_levels': resistance_levels
        }
    
    @staticmethod
    def fibonacci_retracements(high: pd.Series, low: pd.Series,
                              lookback: int = 50) -> Dict[str, pd.Series]:
        """
        Fibonacci retracement levels calculation.
        
        Args:
            high: High price series
            low: Low price series
            lookback: Period to look back for swing high/low (default: 50)
            
        Returns:
            Dict containing Fibonacci retracement levels
        """
        # Find swing highs and lows
        swing_high = high.rolling(window=lookback).max()
        swing_low = low.rolling(window=lookback).min()
        
        # Calculate Fibonacci levels
        fib_range = swing_high - swing_low
        
        fib_levels = {
            'fib_0': swing_high,
            'fib_236': swing_high - (fib_range * 0.236),
            'fib_382': swing_high - (fib_range * 0.382),
            'fib_500': swing_high - (fib_range * 0.500),
            'fib_618': swing_high - (fib_range * 0.618),
            'fib_786': swing_high - (fib_range * 0.786),
            'fib_100': swing_low
        }
        
        return fib_levels


class FeatureEngine:
    """
    Main feature engineering engine that orchestrates all indicator calculations
    and feature preparation for the neural network system.
    """
    
    def __init__(self):
        self.trend_calc = TrendIndicators()
        self.momentum_calc = MomentumIndicators()
        self.volatility_volume_calc = VolatilityVolumeIndicators()
        self.pattern_calc = PatternDetection()
        self.features_cache = {}
        
    def calculate_trend_indicators(self, df: pd.DataFrame, 
                                 config: Optional[Dict] = None) -> Dict[str, pd.Series]:
        """
        Calculate all trend indicators for the given dataset.
        
        Args:
            df: DataFrame with OHLCV data
            config: Optional configuration for indicator parameters
            
        Returns:
            Dict containing all calculated trend indicators
        """
        if config is None:
            config = {
                'sma_periods': [10, 20, 50, 100, 200],
                'ema_periods': [12, 26, 50, 100],
                'macd_config': {'fast': 12, 'slow': 26, 'signal': 9},
                'adx_period': 14,
                'psar_config': {'af_start': 0.02, 'af_increment': 0.02, 'af_max': 0.2}
            }
        
        logger.info("Calculating trend indicators")
        
        trend_indicators = {}
        
        try:
            # Simple Moving Averages
            for period in config['sma_periods']:
                trend_indicators[f'sma_{period}'] = self.trend_calc.sma(df['close'], period)
            
            # Exponential Moving Averages
            for period in config['ema_periods']:
                trend_indicators[f'ema_{period}'] = self.trend_calc.ema(df['close'], period)
            
            # MACD
            macd_config = config['macd_config']
            macd_result = self.trend_calc.macd(
                df['close'], 
                macd_config['fast'], 
                macd_config['slow'], 
                macd_config['signal']
            )
            trend_indicators.update({
                'macd': macd_result['macd'],
                'macd_signal': macd_result['signal'],
                'macd_histogram': macd_result['histogram']
            })
            
            # ADX
            adx_result = self.trend_calc.adx(
                df['high'], df['low'], df['close'], config['adx_period']
            )
            trend_indicators.update({
                'adx': adx_result['adx'],
                'plus_di': adx_result['plus_di'],
                'minus_di': adx_result['minus_di']
            })
            
            # Parabolic SAR
            psar_config = config['psar_config']
            trend_indicators['parabolic_sar'] = self.trend_calc.parabolic_sar(
                df['high'], df['low'], df['close'],
                psar_config['af_start'],
                psar_config['af_increment'],
                psar_config['af_max']
            )
            
            logger.info(f"Successfully calculated {len(trend_indicators)} trend indicators")
            return trend_indicators
            
        except Exception as e:
            logger.error(f"Error calculating trend indicators: {str(e)}")
            raise
    
    def calculate_momentum_indicators(self, df: pd.DataFrame,
                                    config: Optional[Dict] = None) -> Dict[str, pd.Series]:
        """
        Calculate all momentum indicators for the given dataset.
        
        Args:
            df: DataFrame with OHLCV data
            config: Optional configuration for indicator parameters
            
        Returns:
            Dict containing all calculated momentum indicators
        """
        if config is None:
            config = {
                'rsi_periods': [14, 21],
                'stoch_config': {'k_window': 14, 'd_window': 3},
                'williams_r_periods': [14, 21],
                'cci_config': {'window': 20, 'constant': 0.015},
                'mfi_period': 14
            }
        
        logger.info("Calculating momentum indicators")
        
        momentum_indicators = {}
        
        try:
            # RSI for different periods
            for period in config['rsi_periods']:
                momentum_indicators[f'rsi_{period}'] = self.momentum_calc.rsi(df['close'], period)
            
            # Stochastic Oscillator
            stoch_config = config['stoch_config']
            stoch_result = self.momentum_calc.stochastic(
                df['high'], df['low'], df['close'],
                stoch_config['k_window'], stoch_config['d_window']
            )
            momentum_indicators.update({
                'stoch_k': stoch_result['stoch_k'],
                'stoch_d': stoch_result['stoch_d']
            })
            
            # Williams %R for different periods
            for period in config['williams_r_periods']:
                momentum_indicators[f'williams_r_{period}'] = self.momentum_calc.williams_r(
                    df['high'], df['low'], df['close'], period
                )
            
            # Commodity Channel Index
            cci_config = config['cci_config']
            momentum_indicators['cci'] = self.momentum_calc.cci(
                df['high'], df['low'], df['close'],
                cci_config['window'], cci_config['constant']
            )
            
            # Money Flow Index
            momentum_indicators['mfi'] = self.momentum_calc.mfi(
                df['high'], df['low'], df['close'], df['volume'],
                config['mfi_period']
            )
            
            logger.info(f"Successfully calculated {len(momentum_indicators)} momentum indicators")
            return momentum_indicators
            
        except Exception as e:
            logger.error(f"Error calculating momentum indicators: {str(e)}")
            raise
    
    def calculate_volatility_volume_indicators(self, df: pd.DataFrame,
                                             config: Optional[Dict] = None) -> Dict[str, pd.Series]:
        """
        Calculate all volatility and volume indicators for the given dataset.
        
        Args:
            df: DataFrame with OHLCV data
            config: Optional configuration for indicator parameters
            
        Returns:
            Dict containing all calculated volatility and volume indicators
        """
        if config is None:
            config = {
                'bb_config': {'window': 20, 'num_std': 2},
                'atr_periods': [14, 21],
                'kc_config': {'window': 20, 'multiplier': 2},
                'vwap_windows': [20, 50],  # None for cumulative VWAP
                'cmf_period': 20
            }
        
        logger.info("Calculating volatility and volume indicators")
        
        vol_volume_indicators = {}
        
        try:
            # Bollinger Bands
            bb_config = config['bb_config']
            bb_result = self.volatility_volume_calc.bollinger_bands(
                df['close'], bb_config['window'], bb_config['num_std']
            )
            vol_volume_indicators.update(bb_result)
            
            # Average True Range for different periods
            for period in config['atr_periods']:
                vol_volume_indicators[f'atr_{period}'] = self.volatility_volume_calc.atr(
                    df['high'], df['low'], df['close'], period
                )
            
            # Keltner Channels
            kc_config = config['kc_config']
            kc_result = self.volatility_volume_calc.keltner_channels(
                df['high'], df['low'], df['close'],
                kc_config['window'], kc_config['multiplier']
            )
            vol_volume_indicators.update(kc_result)
            
            # On-Balance Volume
            vol_volume_indicators['obv'] = self.volatility_volume_calc.obv(
                df['close'], df['volume']
            )
            
            # VWAP (cumulative and rolling)
            vol_volume_indicators['vwap_cumulative'] = self.volatility_volume_calc.vwap(
                df['high'], df['low'], df['close'], df['volume']
            )
            
            for window in config['vwap_windows']:
                vol_volume_indicators[f'vwap_{window}'] = self.volatility_volume_calc.vwap(
                    df['high'], df['low'], df['close'], df['volume'], window
                )
            
            # Accumulation/Distribution Line
            vol_volume_indicators['ad_line'] = self.volatility_volume_calc.ad_line(
                df['high'], df['low'], df['close'], df['volume']
            )
            
            # Chaikin Money Flow
            vol_volume_indicators['cmf'] = self.volatility_volume_calc.chaikin_money_flow(
                df['high'], df['low'], df['close'], df['volume'], config['cmf_period']
            )
            
            logger.info(f"Successfully calculated {len(vol_volume_indicators)} volatility/volume indicators")
            return vol_volume_indicators
            
        except Exception as e:
            logger.error(f"Error calculating volatility/volume indicators: {str(e)}")
            raise
    
    def calculate_pattern_signals(self, df: pd.DataFrame,
                                config: Optional[Dict] = None) -> Dict[str, pd.Series]:
        """
        Calculate all price pattern signals for the given dataset.
        
        Args:
            df: DataFrame with OHLCV data
            config: Optional configuration for pattern parameters
            
        Returns:
            Dict containing all calculated pattern signals
        """
        if config is None:
            config = {
                'doji_threshold': 0.1,
                'hammer_config': {'body_ratio': 0.3, 'shadow_ratio': 2.0},
                'shooting_star_config': {'body_ratio': 0.3, 'shadow_ratio': 2.0},
                'support_resistance_config': {
                    'window': 20, 'min_touches': 2, 'tolerance': 0.02
                },
                'fibonacci_lookback': 50
            }
        
        logger.info("Calculating price pattern signals")
        
        pattern_signals = {}
        
        try:
            # Candlestick patterns
            pattern_signals['doji'] = self.pattern_calc.doji(
                df['open'], df['high'], df['low'], df['close'],
                config['doji_threshold']
            )
            
            hammer_config = config['hammer_config']
            pattern_signals['hammer'] = self.pattern_calc.hammer(
                df['open'], df['high'], df['low'], df['close'],
                hammer_config['body_ratio'], hammer_config['shadow_ratio']
            )
            
            shooting_star_config = config['shooting_star_config']
            pattern_signals['shooting_star'] = self.pattern_calc.shooting_star(
                df['open'], df['high'], df['low'], df['close'],
                shooting_star_config['body_ratio'], shooting_star_config['shadow_ratio']
            )
            
            pattern_signals['bullish_engulfing'] = self.pattern_calc.engulfing_bullish(
                df['open'], df['close']
            )
            
            pattern_signals['bearish_engulfing'] = self.pattern_calc.engulfing_bearish(
                df['open'], df['close']
            )
            
            # Support and resistance levels (convert to signals)
            sr_config = config['support_resistance_config']
            sr_levels = self.pattern_calc.support_resistance_levels(
                df['high'], df['low'],
                sr_config['window'], sr_config['min_touches'], sr_config['tolerance']
            )
            
            # Create signals for proximity to support/resistance
            pattern_signals['near_support'] = pd.Series(False, index=df.index)
            pattern_signals['near_resistance'] = pd.Series(False, index=df.index)
            
            tolerance = sr_config['tolerance']
            for support_level in sr_levels['support_levels']:
                near_support = (np.abs(df['close'] - support_level) / df['close']) <= tolerance
                pattern_signals['near_support'] = pattern_signals['near_support'] | near_support
            
            for resistance_level in sr_levels['resistance_levels']:
                near_resistance = (np.abs(df['close'] - resistance_level) / df['close']) <= tolerance
                pattern_signals['near_resistance'] = pattern_signals['near_resistance'] | near_resistance
            
            # Fibonacci retracement levels
            fib_levels = self.pattern_calc.fibonacci_retracements(
                df['high'], df['low'], config['fibonacci_lookback']
            )
            
            # Add Fibonacci levels as features (not boolean signals)
            for level_name, level_series in fib_levels.items():
                pattern_signals[level_name] = level_series
            
            # Create signals for price near Fibonacci levels
            fib_tolerance = 0.01  # 1% tolerance
            pattern_signals['near_fib_382'] = (
                np.abs(df['close'] - fib_levels['fib_382']) / df['close']
            ) <= fib_tolerance
            
            pattern_signals['near_fib_618'] = (
                np.abs(df['close'] - fib_levels['fib_618']) / df['close']
            ) <= fib_tolerance
            
            logger.info(f"Successfully calculated {len(pattern_signals)} pattern signals")
            return pattern_signals
            
        except Exception as e:
            logger.error(f"Error calculating pattern signals: {str(e)}")
            raise
    
    def create_lagged_features(self, df: pd.DataFrame, 
                             feature_columns: List[str],
                             lags: List[int] = [1, 2, 3, 5, 10]) -> pd.DataFrame:
        """
        Create lagged features for time series analysis.
        
        Args:
            df: DataFrame with features
            feature_columns: List of column names to create lags for
            lags: List of lag periods (default: [1, 2, 3, 5, 10])
            
        Returns:
            pd.DataFrame: DataFrame with lagged features added
        """
        logger.info(f"Creating lagged features for {len(feature_columns)} columns")
        
        # Create all lagged features at once using pd.concat for better performance
        lagged_dfs = [df]
        
        for column in feature_columns:
            if column in df.columns:
                column_lags = {}
                for lag in lags:
                    column_lags[f"{column}_lag_{lag}"] = df[column].shift(lag)
                
                if column_lags:
                    lagged_dfs.append(pd.DataFrame(column_lags, index=df.index))
        
        # Concatenate all DataFrames at once
        lagged_df = pd.concat(lagged_dfs, axis=1)
        
        return lagged_df
    
    def create_multi_timeframe_features(self, df: pd.DataFrame,
                                      timeframes: List[str] = ['5T', '15T', '1H', '4H', '1D']) -> pd.DataFrame:
        """
        Create multi-timeframe features by resampling data.
        
        Args:
            df: DataFrame with timestamp and OHLCV data
            timeframes: List of timeframe strings (default: ['5T', '15T', '1H', '4H', '1D'])
            
        Returns:
            pd.DataFrame: DataFrame with multi-timeframe features
        """
        logger.info(f"Creating multi-timeframe features for {len(timeframes)} timeframes")
        
        # Ensure timestamp is the index
        if 'timestamp' in df.columns:
            df_indexed = df.set_index('timestamp')
        else:
            df_indexed = df.copy()
        
        multi_tf_features = df.copy()
        
        for tf in timeframes:
            try:
                # Resample to higher timeframe
                resampled = df_indexed.resample(tf).agg({
                    'open': 'first',
                    'high': 'max',
                    'low': 'min',
                    'close': 'last',
                    'volume': 'sum'
                }).dropna()
                
                # Calculate basic indicators for this timeframe
                tf_sma_20 = resampled['close'].rolling(20).mean()
                tf_rsi = self.momentum_calc.rsi(resampled['close'], 14)
                
                # Forward fill to match original timeframe
                tf_sma_20_filled = tf_sma_20.reindex(df_indexed.index, method='ffill')
                tf_rsi_filled = tf_rsi.reindex(df_indexed.index, method='ffill')
                
                # Add to features
                multi_tf_features[f'sma_20_{tf}'] = tf_sma_20_filled.values
                multi_tf_features[f'rsi_14_{tf}'] = tf_rsi_filled.values
                
            except Exception as e:
                logger.warning(f"Could not create features for timeframe {tf}: {str(e)}")
                continue
        
        return multi_tf_features
    
    def normalize_features(self, df: pd.DataFrame, 
                         method: str = 'robust',
                         exclude_columns: Optional[List[str]] = None) -> Tuple[pd.DataFrame, Dict]:
        """
        Normalize features for neural network input.
        
        Args:
            df: DataFrame with features to normalize
            method: Normalization method ('robust', 'standard', 'minmax')
            exclude_columns: Columns to exclude from normalization
            
        Returns:
            Tuple of (normalized DataFrame, normalization parameters)
        """
        from sklearn.preprocessing import RobustScaler, StandardScaler, MinMaxScaler
        
        logger.info(f"Normalizing features using {method} scaling")
        
        if exclude_columns is None:
            exclude_columns = ['timestamp', 'datetime', 'open', 'high', 'low', 'close', 'volume']
        
        # Separate numeric and non-numeric columns
        numeric_columns = df.select_dtypes(include=[np.number]).columns.tolist()
        numeric_columns = [col for col in numeric_columns if col not in exclude_columns]
        
        normalized_df = df.copy()
        scalers = {}
        
        # Choose scaler
        if method == 'robust':
            scaler_class = RobustScaler
        elif method == 'standard':
            scaler_class = StandardScaler
        elif method == 'minmax':
            scaler_class = MinMaxScaler
        else:
            raise ValueError(f"Unknown normalization method: {method}")
        
        # Normalize each numeric column
        for column in numeric_columns:
            if column in df.columns:
                scaler = scaler_class()
                
                # Handle NaN values
                valid_mask = df[column].notna()
                if valid_mask.sum() > 0:
                    # Fit scaler on valid data
                    valid_data = df.loc[valid_mask, column].values.reshape(-1, 1)
                    scaler.fit(valid_data)
                    
                    # Transform all data (NaN will remain NaN)
                    normalized_values = df[column].copy()
                    valid_data_reshaped = df.loc[valid_mask, column].values.reshape(-1, 1)
                    transformed_data = scaler.transform(valid_data_reshaped).flatten()
                    normalized_values.loc[valid_mask] = transformed_data
                    
                    normalized_df[column] = normalized_values
                    scalers[column] = scaler
        
        normalization_params = {
            'method': method,
            'scalers': scalers,
            'numeric_columns': numeric_columns
        }
        
        return normalized_df, normalization_params
    
    def prepare_features_for_ml(self, df: pd.DataFrame,
                              config: Optional[Dict] = None) -> Tuple[pd.DataFrame, Dict]:
        """
        Complete feature preparation pipeline for machine learning.
        
        Args:
            df: DataFrame with OHLCV data
            config: Optional configuration for feature preparation
            
        Returns:
            Tuple of (prepared features DataFrame, preparation metadata)
        """
        if config is None:
            config = {
                'calculate_all_indicators': True,
                'create_lags': True,
                'lag_periods': [1, 2, 3, 5, 10],
                'multi_timeframe': False,  # Disabled by default due to complexity
                'normalization_method': 'robust',
                'exclude_from_normalization': ['timestamp']
            }
        
        logger.info("Starting complete feature preparation pipeline")
        
        try:
            prepared_df = df.copy()
            metadata = {'steps_completed': []}
            
            # Calculate all technical indicators
            if config['calculate_all_indicators']:
                logger.info("Calculating all technical indicators")
                
                # Trend indicators
                trend_indicators = self.calculate_trend_indicators(prepared_df)
                for name, series in trend_indicators.items():
                    prepared_df[name] = series
                
                # Momentum indicators
                momentum_indicators = self.calculate_momentum_indicators(prepared_df)
                for name, series in momentum_indicators.items():
                    prepared_df[name] = series
                
                # Volatility and volume indicators
                vol_volume_indicators = self.calculate_volatility_volume_indicators(prepared_df)
                for name, series in vol_volume_indicators.items():
                    prepared_df[name] = series
                
                # Pattern signals
                pattern_signals = self.calculate_pattern_signals(prepared_df)
                for name, series in pattern_signals.items():
                    prepared_df[name] = series
                
                metadata['steps_completed'].append('technical_indicators')
                logger.info(f"Added {len(trend_indicators) + len(momentum_indicators) + len(vol_volume_indicators) + len(pattern_signals)} technical features")
            
            # Create lagged features
            if config['create_lags']:
                feature_columns = [col for col in prepared_df.columns 
                                 if col not in ['timestamp', 'open', 'high', 'low', 'close', 'volume']]
                
                prepared_df = self.create_lagged_features(
                    prepared_df, feature_columns, config['lag_periods']
                )
                metadata['steps_completed'].append('lagged_features')
                logger.info(f"Added lagged features for {len(feature_columns)} columns")
            
            # Multi-timeframe features (optional)
            if config['multi_timeframe']:
                prepared_df = self.create_multi_timeframe_features(prepared_df)
                metadata['steps_completed'].append('multi_timeframe_features')
                logger.info("Added multi-timeframe features")
            
            # Normalize features
            normalized_df, norm_params = self.normalize_features(
                prepared_df, 
                config['normalization_method'],
                config['exclude_from_normalization']
            )
            
            metadata['normalization_params'] = norm_params
            metadata['steps_completed'].append('normalization')
            
            # Final cleanup
            # Remove rows with too many NaN values
            nan_threshold = 0.5  # Remove rows with more than 50% NaN values
            nan_ratio = normalized_df.isnull().sum(axis=1) / len(normalized_df.columns)
            clean_df = normalized_df[nan_ratio <= nan_threshold].copy()
            
            metadata['original_rows'] = len(df)
            metadata['final_rows'] = len(clean_df)
            metadata['features_count'] = len(clean_df.columns)
            metadata['rows_removed'] = len(df) - len(clean_df)
            
            logger.info(f"Feature preparation complete: {metadata['features_count']} features, {metadata['final_rows']} samples")
            
            return clean_df, metadata
            
        except Exception as e:
            logger.error(f"Error in feature preparation pipeline: {str(e)}")
            raise


# Example usage and testing
if __name__ == "__main__":
    # Test with sample data
    from data_manager import DataManager
    
    try:
        # Load data
        dm = DataManager()
        df = dm.load_csv_data("dataz.csv")
        
        # Initialize feature engine
        fe = FeatureEngine()
        
        # Calculate trend indicators
        trend_indicators = fe.calculate_trend_indicators(df)
        
        print(f"Calculated {len(trend_indicators)} trend indicators:")
        for name, series in trend_indicators.items():
            valid_count = series.notna().sum()
            print(f"  {name}: {valid_count} valid values")
        
        # Calculate momentum indicators
        momentum_indicators = fe.calculate_momentum_indicators(df)
        
        print(f"\nCalculated {len(momentum_indicators)} momentum indicators:")
        for name, series in momentum_indicators.items():
            valid_count = series.notna().sum()
            print(f"  {name}: {valid_count} valid values")
        
        # Calculate volatility and volume indicators
        vol_volume_indicators = fe.calculate_volatility_volume_indicators(df)
        
        print(f"\nCalculated {len(vol_volume_indicators)} volatility/volume indicators:")
        for name, series in vol_volume_indicators.items():
            valid_count = series.notna().sum()
            print(f"  {name}: {valid_count} valid values")
        
        # Calculate pattern signals
        pattern_signals = fe.calculate_pattern_signals(df)
        
        print(f"\nCalculated {len(pattern_signals)} pattern signals:")
        for name, series in pattern_signals.items():
            if series.dtype == bool:
                true_count = series.sum()
                print(f"  {name}: {true_count} pattern occurrences")
            else:
                valid_count = series.notna().sum()
                print(f"  {name}: {valid_count} valid values")
        
        # Test complete feature preparation pipeline
        print("\n" + "="*50)
        print("Testing complete feature preparation pipeline...")
        
        prepared_features, metadata = fe.prepare_features_for_ml(df)
        
        print(f"\nFeature preparation results:")
        print(f"  Original rows: {metadata['original_rows']}")
        print(f"  Final rows: {metadata['final_rows']}")
        print(f"  Total features: {metadata['features_count']}")
        print(f"  Rows removed: {metadata['rows_removed']}")
        print(f"  Steps completed: {', '.join(metadata['steps_completed'])}")
        
        # Show sample of prepared features
        print(f"\nSample of prepared features (first 5 rows, first 10 columns):")
        print(prepared_features.iloc[:5, :10])
        
    except Exception as e:
        print(f"Error in testing: {str(e)}")