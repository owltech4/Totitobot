from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from config import ResearchError
from main import main
from serve import allowed_authority
from src.data_loader import demo_csv
from src.research import backtest
from test_research import DAY, METHOD, bars


class WalkForwardReview(unittest.TestCase):
    def test_zero_volume_in_benchmark_stops_simulation(self):
        leaders = bars([(1,1),(2,2),(3,3),(3,4)])
        others = bars([(3,3),(2,2),(1,1),(1,2)])
        others[-1] = replace(others[-1], volume=0)
        with self.assertRaises(ResearchError) as failure:
            backtest({"A":leaders,"B":others}, METHOD, 1, 5)
        self.assertEqual(failure.exception.code, "zero_execution_volume")

    def test_compounding_uses_factors_through_deep_loss_and_recovery(self):
        data = bars([(1,1)]*3 + [(1e20,1),(1,1e20)])
        bt = backtest({"A":data}, METHOD, 1, 25)
        fee = Decimal("0.0025")
        expected = ((1-fee)/(1+fee))**2
        self.assertAlmostEqual(bt["net_return"], float(expected-1), places=14)
        self.assertEqual(bt["net_return"], bt["benchmark_return"])
        self.assertGreater(bt["periods"][0]["equity"], 0)

    def test_general_pause_expires_signal_then_rewarms(self):
        data = bars([(1,1)]*8)
        data[4:] = [replace(b, date=b.date+timedelta(days=6)) for b in data[4:]]
        bt = backtest({"A":data}, METHOD, 1, 10)
        events = bt["periods"]
        self.assertEqual([p["eligible"] for p in events], [1,1,0,0,1])
        self.assertEqual(events[1]["selected"], ["A"])
        self.assertEqual(events[1]["executed"], [])
        self.assertTrue(events[1]["signal_expired"])
        for p in events[1:4]:
            self.assertEqual((p["net"],p["benchmark"]), (0,0))
        self.assertEqual(events[-1]["executed"], ["A"])

    def test_window_requires_consecutive_observed_sessions(self):
        market = bars([(2,2)]*7)
        joined = [bar for i,bar in enumerate(market) if i != 1]
        bt = backtest({"A":market,"B":joined}, METHOD, 2, 0)
        self.assertEqual([p["eligible"] for p in bt["periods"]], [1,1,2,2])

    def test_execution_prices_do_not_change_signal(self):
        data = bars([(1,1),(2,2),(3,3),(1,1)] + [(2,2)]*4)
        other = bars([(2,2)]*8)
        first = backtest({"A":data[:4],"B":other[:4]}, METHOD, 1, 0)
        changed = data.copy()
        changed[3] = replace(changed[3], close=25, high=25)
        later = backtest({"A":changed,"B":other}, METHOD, 1, 0)
        self.assertEqual(first["periods"][0]["selected"], later["periods"][0]["selected"])
        self.assertNotEqual(first["periods"][0]["net"], later["periods"][0]["net"])

    def test_backtest_independent_of_final_snapshot(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            prices = root/"prices.csv"
            prices.write_bytes(demo_csv(DAY))
            self.assertEqual(main(["--csv",str(prices),"--as-of",str(DAY+timedelta(days=1)),
                                   "--historical-universe","--backtest","--output-dir",str(root)]),0)
            meta = json.loads((root/"metadata.json").read_bytes())
            bt = json.loads((root/"backtest.json").read_bytes())
            self.assertEqual((meta["status"],meta["ranking_status"]), ("partial","failed"))
            self.assertEqual(bt["last_session"], DAY.isoformat())
            self.assertEqual(bt["input_sha256"],meta["input_sha256"])
            self.assertFalse((root/"ranking.csv").exists())

    def test_diagnostic_is_actionable_without_file_contents(self):
        with self.assertLogs("totitobot", level="ERROR") as logs:
            self.assertEqual(main(["--csv","prices.csv","--as-of",str(DAY),"--backtest"]),2)
        self.assertIn("historical_universe_required",logs.output[0])
        self.assertNotIn("prices.csv",logs.output[0])


class DashboardReview(unittest.TestCase):
    def test_authority_requires_one_configured_host(self):
        allowed = {"localhost","[::1]"}
        self.assertTrue(allowed_authority(["LOCALHOST:8080"], allowed))
        self.assertTrue(allowed_authority(["[::1]:8001"], allowed))
        for headers in ([],["localhost","localhost"],["reports.example"],["localhost:70000"]):
            self.assertFalse(allowed_authority(headers,allowed))
