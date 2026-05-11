from typing import List, Optional
from src.data.contracts import Candle, Trade, LabelRecord, TradeCandidate, Zone

class Labeler:
    def __init__(self, barrier_config: dict = None):
        self.barrier_config = barrier_config or {"time_barrier_bars": 100}

    def label_trade(
        self,
        candidate: TradeCandidate,
        future_candles: List[Candle],
        entry_zone: Optional[Zone] = None,
    ) -> LabelRecord:
        """Label a trade candidate using future price action (triple-barrier).
        
        Now tracks:
          - mfe_bars  : bars until Maximum Favorable Excursion
          - mae_bars  : bars until Maximum Adverse Excursion
          - execution_quality : (entry_price - zone_lower) / zone_width for longs
        """
        binary_label = 0
        rr_bucket = "time_stop"
        max_favorable = 0.0   # MFE (price distance moved in profit direction)
        max_adverse   = 0.0   # MAE (price distance moved against position)
        mfe_bars      = 0
        mae_bars      = 0
        
        for bar_idx, candle in enumerate(future_candles):
            if candidate.side == 1:  # Long
                # Favorable
                favorable = candle.high - candidate.entry_price
                if favorable > max_favorable:
                    max_favorable = favorable
                    mfe_bars = bar_idx + 1
                # Adverse
                adverse = candidate.entry_price - candle.low
                if adverse > max_adverse:
                    max_adverse = adverse
                    mae_bars = bar_idx + 1
                # Barrier checks
                if candle.low <= candidate.stop_loss:
                    binary_label = 0
                    rr_bucket = "stopped"
                    break
                if candle.high >= candidate.take_profit:
                    binary_label = 1
                    rr_bucket = "hit_tp"
                    break
            else:  # Short
                favorable = candidate.entry_price - candle.low
                if favorable > max_favorable:
                    max_favorable = favorable
                    mfe_bars = bar_idx + 1
                adverse = candle.high - candidate.entry_price
                if adverse > max_adverse:
                    max_adverse = adverse
                    mae_bars = bar_idx + 1
                if candle.high >= candidate.stop_loss:
                    binary_label = 0
                    rr_bucket = "stopped"
                    break
                if candle.low <= candidate.take_profit:
                    binary_label = 1
                    rr_bucket = "hit_tp"
                    break
        
        # Execution quality: how precisely did we enter the zone?
        # 1.0 = perfect (at the extreme of the zone), 0.0 = worst
        exec_quality = 1.0
        if entry_zone is not None:
            zone_width = entry_zone.upper_bound - entry_zone.lower_bound
            if zone_width > 0:
                if candidate.side == 1:  # Long: lower = better
                    exec_quality = 1.0 - (candidate.entry_price - entry_zone.lower_bound) / zone_width
                else:  # Short: higher = better
                    exec_quality = (candidate.entry_price - entry_zone.lower_bound) / zone_width
                exec_quality = float(max(0.0, min(1.0, exec_quality)))
        
        drawdown_bucket = "low" if (max_adverse / max(candidate.entry_price, 1e-8)) < 0.01 else "high"
        
        return LabelRecord(
            trade_id=candidate.candidate_id,
            binary_label=binary_label,
            rr_bucket=rr_bucket,
            drawdown_bucket=drawdown_bucket,
            execution_quality=exec_quality,
            mfe_bars=mfe_bars,
            mae_bars=mae_bars,
            mfe_price=float(max_favorable),
            mae_price=float(max_adverse),
        )
