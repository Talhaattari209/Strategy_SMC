import numpy as np
import pandas as pd
import uuid
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta

from src.market_model.engine import MarketModel
from src.zones.engine import ZoneEngine
from src.scenarios.engine import ScenarioEngine
from src.regime.engine import RegimeEngine
from src.ml.meta_labeling.model import MetaModel
from src.ml.pattern_recognition.model import PatternRecognizer
from src.data.yahoo_downloader import YahooDownloader
from src.data.contracts import (
    Candle, Timeframe, RegimeType, 
    Position, ExecutionOrder, FillResult, TradeCandidate
)
from src.features.extractor import FeatureExtractor
from src.labels.labeler import Labeler
from src.risk.manager import RiskManager
from src.execution.engine import ExecutionEngine
from src.core.contracts.spec import ContractManager, SessionType, AssetClass, InstrumentSpec
from src.research.tracking.factor_engine import FactorEngine


class BacktestEngine:
    """
    Phase 9: Event-Driven Backtester.
    Simulates realistic fills, gaps, swaps, and dividends while preserving SMC signal logic.
    """
    def __init__(self, primary_tf: Timeframe, secondary_tf: Optional[Timeframe] = None):
        # SMC Components
        self.market_models: Dict[Timeframe, MarketModel] = {}
        self.primary_tf = primary_tf
        self.secondary_tf = secondary_tf
        self.zone_engine = ZoneEngine()
        self.scenario_engine = ScenarioEngine()
        self.regime_engine = RegimeEngine()
        self.meta_model = MetaModel()
        self.pattern_recognizer = PatternRecognizer()
        self.feature_extractor = FeatureExtractor()
        self.labeler = Labeler()
        
        # Execution & Risk
        self.contract_manager = ContractManager()
        self.execution_engine = ExecutionEngine(self.contract_manager.specs)
        self.risk_manager = RiskManager()
        
        # State
        self.open_positions: List[Position] = []
        self.equity_curve = [100000.0]
        self.last_ts: Optional[datetime] = None
        
        # Stats
        self.pnl_stats = {
            "gross_pnl": 0.0,
            "net_pnl": 0.0,
            "commissions": 0.0,
            "financing_costs": 0.0,
            "slippage_total": 0.0,
            "dividend_gains": 0.0
        }
        self.scenario_pnl: Dict[str, float] = {} # Phase 9.4 attribution
        self.trades_history = []
        
        self.yahoo_downloader = YahooDownloader()

    def run_with_yahoo(self, symbol: str, timeframe: Timeframe, spec: InstrumentSpec, start: datetime, end: datetime):
        """Run backtest using data from Yahoo Finance."""
        self.contract_manager.register(spec)
        self.market_models[timeframe] = MarketModel(symbol, timeframe)
        
        print(f"Downloading data for {symbol} ({timeframe})...")
        candles = self.yahoo_downloader.download_data(symbol, timeframe, start, end)
        if not candles:
            print("No data downloaded.")
            return
        self._run_internal(candles)

    def run(self, data: pd.DataFrame, spec: InstrumentSpec):
        """Run backtest over a dataframe of candles."""
        self.contract_manager.register(spec)
        self.market_models[self.primary_tf] = MarketModel(spec.symbol, self.primary_tf)
        
        candles = self._df_to_candles(data, spec.symbol)
        self._run_internal(candles)

    def _run_internal(self, candles: List[Candle]):
        # Sort candles by timestamp for event loop
        candles.sort(key=lambda x: x.timestamp)
        
        for i in range(len(candles)):
            current_candle = candles[i]
            ts = current_candle.timestamp
            symbol = current_candle.symbol
            spec = self.contract_manager.get_spec(symbol)
            session = self.contract_manager.get_session(ts)
            
            # 1. Gap Detection (Phase 9.3)
            if self.last_ts and (ts - self.last_ts).total_seconds() > 3600 * 24:
                self._handle_gap(current_candle)
            
            # 2. Check Exits (SL/TP)
            self._check_exits(current_candle)
            
            # 3. Apply Swaps & Dividends (Phase 9.3)
            if self.last_ts and ts.day != self.last_ts.day:
                # Occurs at day rollover (simplified)
                self._apply_daily_costs(symbol, ts)
            
            # 4. Update Market Model & SMC State
            tf = current_candle.timeframe
            if tf in self.market_models:
                self.market_models[tf].update(current_candle)
            
            if tf == self.primary_tf:
                self.zone_engine.process_candle(current_candle)
                primary_mm = self.market_models[self.primary_tf]
                
                # Regime Gating
                regime_type, allowed = self.regime_engine.classify(primary_mm.candles)
                primary_mm.current_regime = regime_type
                
                if allowed:
                    active_zones = list(self.zone_engine.active_zones.values())
                    candidates = self.scenario_engine.evaluate(
                        primary_mm.candles,
                        active_zones,
                        regime_type,
                        regime_type,
                        primary_mm.structure_points
                    )
                    
                    for cand in candidates:
                        self._process_candidate(cand, i, current_candle, active_zones, primary_mm)

            self.last_ts = ts
            
        self._finalize()

    def _process_candidate(self, cand: TradeCandidate, idx: int, candle: Candle, active_zones: List[Any], mm: MarketModel):
        spec = self.contract_manager.get_spec(candle.symbol)
        session = self.contract_manager.get_session(candle.timestamp)
        
        # 1. Risk Manager Gate
        fib_zone = 0
        if candle.close >= mm.premium_zone: fib_zone = 1
        elif candle.close <= mm.discount_zone: fib_zone = -1
        
        # Extract features for MetaModel
        features_obj = self.feature_extractor.extract_features(
            candidate=cand,
            candles=mm.candles,
            zones=active_zones,
            structure=mm.structure_points,
            liquidity_pools=mm.liquidity_pools,
            fib_equilibrium=mm.equilibrium,
            fib_premium=mm.premium_zone,
            fib_discount=mm.discount_zone
        )
        
        # MetaModel Prob
        closes = [c.close for c in mm.candles]
        last_ret = np.log(closes[-1]/closes[-2]) if len(closes) >= 2 else 0.0
        prob, accepted = self.meta_model.predict(features_obj.features, last_ret, cand.entry_price, cand.rr_target)
        
        # Pattern Boost
        price_win = closes[-30:]
        pattern = self.pattern_recognizer.calculate_score(cand, price_win)
        boost = self.pattern_recognizer.get_probability_boost(pattern["label"], cand.scenario_type)
        final_prob = float(np.clip(prob + boost, 0, 1))
        
        # Final Risk Gate
        is_valid, reason = self.risk_manager.validate_candidate(
            cand, idx, self.equity_curve[-1], 
            zone=next((z for z in active_zones if z.id == cand.zone_id), None),
            fib_zone=fib_zone,
            session_type=session.value if isinstance(session, SessionType) else 0, # Assuming int map or direct compare
            meta_prob=final_prob
        )
        
        if not is_valid or final_prob < MetaModel.GATE:
            return

        # 2. Execution (Realistic Fills)
        order_type = self.execution_engine.decide_order_type(cand)
        # Position size from Kelly (Phase 7 integration)
        risk_f = self.risk_manager.asset_risk.get_position_sizing(final_prob, cand.rr_target, self.equity_curve[-1])
        if risk_f <= 0: return
        
        # Size in lots = (Equity * risk_f) / (StopDist * PointValue)
        stop_dist = abs(cand.entry_price - cand.stop_loss)
        lot_size = (self.equity_curve[-1] * risk_f) / (stop_dist * spec.point_value * spec.contract_size)
        lot_size = max(spec.min_lot, round(lot_size / spec.lot_step) * spec.lot_step)
        
        order = ExecutionOrder(
            id=uuid.uuid4().hex,
            symbol=candle.symbol,
            side="buy" if cand.side == 1 else "sell",
            order_type=order_type,
            price=cand.entry_price,
            size=lot_size,
            timestamp=candle.timestamp
        )
        
        vol = mm.candles[-1].high - mm.candles[-1].low # Simplified vol
        fill = self.execution_engine.execute(order, session, vol)
        
        # 3. Open Position
        pos = Position(
            symbol=candle.symbol,
            size=lot_size if cand.side == 1 else -lot_size,
            entry_price=fill.fill_price,
            stop_loss=cand.stop_loss,
            take_profit=cand.take_profit,
            entry_ts=candle.timestamp,
            id=cand.scenario_type, # Track scenario for attribution
            zone_id=cand.zone_id
        )
        self.open_positions.append(pos)
        self.risk_manager.record_trade(pos, idx) # Keep RiskManager in sync
        
        # Update Stats
        self.pnl_stats["commissions"] += fill.commission
        self.pnl_stats["slippage_total"] += fill.slippage * lot_size * spec.contract_size * spec.point_value
        self.equity_curve.append(self.equity_curve[-1] - fill.commission)

    def _check_exits(self, candle: Candle):
        remaining = []
        for pos in self.open_positions:
            spec = self.contract_manager.get_spec(pos.symbol)
            hit_tp = (pos.size > 0 and candle.high >= pos.take_profit) or (pos.size < 0 and candle.low <= pos.take_profit)
            hit_sl = (pos.size > 0 and candle.low <= pos.stop_loss) or (pos.size < 0 and candle.high >= pos.stop_loss)
            
            if hit_tp or hit_sl:
                exit_price = pos.take_profit if hit_tp else pos.stop_loss
                self._close_position(pos, exit_price, candle.timestamp, "TP" if hit_tp else "SL")
            else:
                remaining.append(pos)
        self.open_positions = remaining

    def _close_position(self, pos: Position, exit_price: float, ts: datetime, reason: str):
        spec = self.contract_manager.get_spec(pos.symbol)
        session = self.contract_manager.get_session(ts)
        
        # Simulate exit fill
        order = ExecutionOrder(
            id=uuid.uuid4().hex,
            symbol=pos.symbol,
            side="sell" if pos.size > 0 else "buy",
            order_type="market",
            price=exit_price,
            size=abs(pos.size),
            timestamp=ts
        )
        fill = self.execution_engine.execute(order, session, 0.0001)
        
        # PnL Calculation
        raw_pnl = (fill.fill_price - pos.entry_price) * pos.size * spec.contract_size * spec.point_value
        
        # Attribution (Phase 9.4)
        self.scenario_pnl[pos.id] = self.scenario_pnl.get(pos.id, 0.0) + raw_pnl
        
        # Stats (Phase 9.5)
        self.pnl_stats["gross_pnl"] += raw_pnl
        self.pnl_stats["commissions"] += fill.commission
        self.pnl_stats["slippage_total"] += fill.slippage * abs(pos.size) * spec.contract_size * spec.point_value
        
        net_trade_pnl = raw_pnl - fill.commission
        self.pnl_stats["net_pnl"] += net_trade_pnl
        self.equity_curve.append(self.equity_curve[-1] + net_trade_pnl)
        
        # Save trade to history for attribution
        trade_record = {
            "scenario": pos.id,
            "zone_id": pos.zone_id,
            "session": session.name if hasattr(session, 'name') else str(session),
            "pnl": net_trade_pnl,
            "win": int(net_trade_pnl > 0),
            "rr": abs(fill.fill_price - pos.entry_price) / abs(pos.entry_price - pos.stop_loss) if pos.stop_loss != pos.entry_price else 0,
            "entry_time": pos.entry_ts,
            "exit_time": ts,
        }
        self.trades_history.append(trade_record)
        
        self.risk_manager.close_trade(pos.id) # Cleanup RiskManager

    def _handle_gap(self, candle: Candle):
        # Phase 9.3: Apply gap slippage to open positions if SL/TP hit
        for pos in self.open_positions:
            if pos.symbol == candle.symbol:
                # If open price is beyond SL/TP, exit at open
                hit_tp = (pos.size > 0 and candle.open >= pos.take_profit) or (pos.size < 0 and candle.open <= pos.take_profit)
                hit_sl = (pos.size > 0 and candle.open <= pos.stop_loss) or (pos.size < 0 and candle.open >= pos.stop_loss)
                if hit_tp or hit_sl:
                    self._close_position(pos, candle.open, candle.timestamp, "GAP")

    def _apply_daily_costs(self, symbol: str, ts: datetime):
        spec = self.contract_manager.get_spec(symbol)
        for pos in self.open_positions:
            if pos.symbol == symbol:
                # Swap
                swap = abs(pos.size) * (spec.swap_long if pos.size > 0 else spec.swap_short)
                self.pnl_stats["financing_costs"] += swap
                self.equity_curve.append(self.equity_curve[-1] - swap)
                
                # Dividend (Phase 9.3)
                if spec.asset_class == AssetClass.STOCK:
                    div = (spec.dividend_yield / 365) * abs(pos.size) * spec.contract_size
                    self.pnl_stats["dividend_gains"] += div
                    self.equity_curve.append(self.equity_curve[-1] + div)

    def _finalize(self):
        # Close any remaining positions at last price
        last_ts = self.last_ts or datetime.now()
        for pos in list(self.open_positions):
            self._close_position(pos, pos.entry_price, last_ts, "END_OF_DATA")
        self.open_positions = []
        
        print(f"Backtest complete. Final Equity: {self.equity_curve[-1]:.2f}")
        print(f"PnL Decomposition: {self.pnl_stats}")
        
        # Phase 10 Attribution
        if self.trades_history:
            factor_engine = FactorEngine(self.trades_history)
            factor_engine.print_all_attributions()
        else:
            print("No trades executed. Attribution not available.")

    def _df_to_candles(self, df: pd.DataFrame, symbol: str) -> List[Candle]:
        candles = []
        for _, row in df.iterrows():
            candles.append(Candle(
                timestamp=row['timestamp'],
                open=row['open'],
                high=row['high'],
                low=row['low'],
                close=row['close'],
                volume=row.get('volume', 0),
                symbol=symbol,
                timeframe=self.primary_tf
            ))
        return candles
