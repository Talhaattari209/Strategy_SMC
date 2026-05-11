import unittest
from datetime import datetime, timedelta
from src.data.contracts import Candle, Timeframe, ZoneType
from src.market_model.engine import MarketModel
from src.zones.engine import ZoneEngine
from src.scenarios.engine import ScenarioEngine

class TestSMCSystems(unittest.TestCase):
    def setUp(self):
        self.symbol = "BTCUSDT"
        self.tf = Timeframe.H1
        self.mm = MarketModel(self.symbol, self.tf)
        self.ze = ZoneEngine()
        self.se = ScenarioEngine()

    def test_liquidity_sweep_no_reversal(self):
        """Edge Case 1: Price sweeps liquidity but doesn't reverse (no setup)."""
        # 1. Create a structural high
        candles = [
            Candle(timestamp=datetime.now(), open=100, high=110, low=90, close=105, volume=10, symbol=self.symbol, timeframe=self.tf)
        ]
        self.mm.update(candles[0])
        self.mm._add_structure_point(candles[0].timestamp, 110.0, "SH")
        
        # 2. Price sweeps high and continues up
        sweep_candle = Candle(timestamp=datetime.now() + timedelta(hours=1), open=105, high=115, low=100, close=112, volume=10, symbol=self.symbol, timeframe=self.tf)
        self.mm.update(sweep_candle)
        
        candidates = self.se.evaluate(self.mm.candles, list(self.ze.active_zones.values()), None, self.mm.structure_points)
        
        # Should not have a 'liquidity_sweep_reversal' candidate because close is > sweep level
        sweep_candidates = [c for c in candidates if c.scenario_type == "liquidity_sweep_reversal"]
        self.assertEqual(len(sweep_candidates), 0)

    def test_overlapping_htf_ltf_zones(self):
        """Edge Case 4: HTF and LTF zones overlap; ensure priority."""
        self.ze.create_zone(
            symbol=self.symbol, timeframe=Timeframe.D1, zone_type=ZoneType.ORDER_BLOCK,
            origin_type="pivot", direction=1, upper_bound=100, lower_bound=90, midpoint=95,
            created_at=datetime.now(), created_index=0, strength=2.0
        )
        self.ze.create_zone(
            symbol=self.symbol, timeframe=Timeframe.H1, zone_type=ZoneType.ORDER_BLOCK,
            origin_type="pivot", direction=1, upper_bound=98, lower_bound=92, midpoint=95,
            created_at=datetime.now(), created_index=10, strength=1.0
        )
        
        best_zones = self.ze.get_best_zones(95, 1)
        self.assertEqual(best_zones[0].timeframe, Timeframe.D1) # HTF should be first

    def test_missing_bars_gaps(self):
        """Edge Case 9: Missing bars/gaps in data."""
        t1 = datetime.now()
        t2 = t1 + timedelta(hours=5) # 4 hours gap
        
        c1 = Candle(timestamp=t1, open=100, high=105, low=95, close=100, volume=10, symbol=self.symbol, timeframe=self.tf)
        c2 = Candle(timestamp=t2, open=150, high=160, low=140, close=155, volume=10, symbol=self.symbol, timeframe=self.tf) # Gap up
        
        self.mm.update(c1)
        self.mm.update(c2)
        
        # Structure detection should not crash despite the massive timestamp gap
        self.assertEqual(len(self.mm.candles), 2)
        self.assertEqual(self.mm.candles[-1].close, 155)

    def test_duplicate_candidate_suppression(self):
        """Edge Case 10: Duplicate candidate suppression."""
        # This tests the risk manager / backtest engine logic
        from src.risk.manager import RiskManager
        from src.data.contracts import TradeCandidate
        
        rm = RiskManager()
        c1 = TradeCandidate(
            candidate_id="cand_1", symbol=self.symbol, side=1, scenario_type="reversal",
            entry_time=datetime.now(), entry_price=100, stop_loss=90, take_profit=130,
            rr_target=3.0, zone_id="z1", structure_context={}, session_context={}, volatility_context={},
            score_breakdown={"base": 1.0}, decision_reason="test", reasoning_chain=[], rejected_alternatives=[]
        )
        
        # First time should pass
        valid, _ = rm.validate_candidate(c1, 10, 1000)
        self.assertTrue(valid)
        rm.record_trade(c1, 10)
        
        # Second candidate at same time/price should fail (duplicate)
        c2 = c1.model_copy(update={"candidate_id": "cand_2"})
        valid2, reason = rm.validate_candidate(c2, 10, 1000)
        self.assertFalse(valid2)
        self.assertIn("cooldown", reason.lower())

if __name__ == "__main__":
    unittest.main()
