import csv
from dataclasses import replace
from datetime import date, timedelta
import io
import json
import math
from pathlib import Path
from statistics import NormalDist, stdev
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from portfolio_risk import build_report, export_risk, main
from src.portfolio import demo, positions_csv, prepare
from src.risk import RiskMethod, empirical, estimate, stress
from src.var_backtest import backtest_var, coverage
from serve import handler, snapshot, ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen

DAY = date(2025,12,31)
METHOD = RiskMethod(confidence=.95,window=20,simulations=10000,seed=41)


class RiskCalculations(unittest.TestCase):
    def test_empirical_inverse_cdf_and_fractional_tail_by_hand(self):
        # Four equally probable loss observations, 62.5% quantile is the third.
        result = empirical(np.array([[1.,0.],[2.,0.],[3.,0.],[4.,0.]]),.625)
        self.assertEqual(result["var"],3)
        self.assertAlmostEqual(result["expected_shortfall"],(4+.5*3)/1.5)
        self.assertEqual(result["components"],[3,0])

    def test_quantile_ties_average_position_components(self):
        result = empirical(np.array([[2.,0.],[0.,2.]]),.95)
        self.assertEqual(result["var"],2)
        self.assertEqual(result["components"],[1,1])

    def test_single_asset_normal_against_independent_scalar_formula(self):
        series = [(-1)**i * (.001+i*.0001) for i in range(20)]
        result = estimate(np.array(series)[:,None],[1000.],METHOD)
        expected = 1000*(-sum(series)/20+NormalDist().inv_cdf(.95)*stdev(series))
        self.assertAlmostEqual(result["parametric"]["var"],expected,places=12)
        self.assertAlmostEqual(result["parametric"]["components"][0],expected,places=12)
        self.assertAlmostEqual(result["monte_carlo"]["var"],expected,delta=expected*.04)
        self.assertGreaterEqual(result["parametric"]["expected_shortfall"],expected)

    def test_hedging_singular_covariance_zero_risk(self):
        values = np.linspace(-.03,.03,20)
        results = estimate(np.column_stack([values,-values]),[500,500],METHOD)
        for model in results.values():
            self.assertAlmostEqual(model["var"],0,places=10)
            self.assertAlmostEqual(sum(model["components"]),0,places=10)

    def test_correlated_monte_carlo_and_additive_attribution(self):
        rng = np.random.default_rng(61)
        market = rng.normal(0,.02,20)
        returns = np.column_stack([market,market*.8+rng.normal(0,.003,20)])
        result = estimate(returns,[1000,2000],replace(METHOD,simulations=100000))
        self.assertAlmostEqual(result["monte_carlo"]["var"],result["parametric"]["var"],
                               delta=result["parametric"]["var"]*.025)
        for model in result.values():
            self.assertAlmostEqual(sum(model["components"]),model["var"],places=10)
            self.assertGreaterEqual(model["expected_shortfall"]+1e-10,model["var"])

    def test_scale_seed_and_confidence(self):
        data = np.random.default_rng(1).normal(0,.01,(20,2))
        first = estimate(data,[30,70],METHOD)
        self.assertEqual(first,estimate(data,[30,70],METHOD))
        scaled = estimate(data,[60,140],METHOD)
        higher = estimate(data,[30,70],replace(METHOD,confidence=.99))
        for name in first:
            self.assertAlmostEqual(scaled[name]["var"],2*first[name]["var"])
            self.assertGreaterEqual(higher[name]["var"],first[name]["var"])

    def test_constant_gain_is_floored_and_tail_extreme(self):
        for model in estimate(np.full((20,1),.01),[100],METHOD).values():
            self.assertEqual((model["var"],model["expected_shortfall"],model["components"]),(0,0,[0]))
        loss = empirical(np.arange(20,dtype=float)[:,None],.999)
        self.assertAlmostEqual(loss["expected_shortfall"],19)

    def test_validation_and_simulation_memory_budget(self):
        for options in [dict(window=2),dict(confidence=float("nan")),dict(seed=-1),dict(simulations=999)]:
            with self.assertRaises(ValueError):
                RiskMethod(**options)
        for data,exposures in [(np.zeros((20,1)),[0]),(np.full((20,1),np.inf),[1]),
                               (np.full((20,1),-2),[1]),(np.zeros((20,2)),[1])]:
            with self.assertRaises(ValueError):
                estimate(data,exposures,METHOD)
        with self.assertRaises(ValueError):
            estimate(np.zeros((20,30)),np.ones(30),replace(METHOD,simulations=100000))

    def test_stress_by_position_including_total_loss(self):
        result = stress([100,200],["A","B"],[
            dict(name="Crise hipotética",shocks=dict(A=-.2,B=-.4)),
            dict(name="Perda integral",shocks=dict(A=-1,B=-1))])
        self.assertEqual(result[0]["position_losses"],[20,80])
        self.assertEqual(result[0]["loss"],100)
        self.assertEqual(result[1]["loss"],300)
        for shocks in [dict(A=-.2),dict(A=-1.1,B=0),dict(A=True,B=0)]:
            with self.assertRaises(ValueError):
                stress([100,200],["A","B"],[dict(name="invalid",shocks=shocks)])


class VaRBacktesting(unittest.TestCase):
    def test_rolling_forecast_excludes_observed_loss_and_future(self):
        rng = np.random.default_rng(7)
        data = rng.normal(0,.01,(26,2))
        days = [DAY+timedelta(days=i) for i in range(26)]
        first = backtest_var(data,days,[.4,.6],METHOD)
        changed = data.copy()
        changed[20:] = -.50
        second = backtest_var(changed,days,[.4,.6],METHOD)
        self.assertEqual(first["forecasts"][0]["var_fraction"],second["forecasts"][0]["var_fraction"])
        self.assertNotEqual(first["forecasts"][0]["realized_loss_fraction"],
                            second["forecasts"][0]["realized_loss_fraction"])
        self.assertEqual(second["forecasts"][0]["fit_through"],days[19].isoformat())
        self.assertEqual(second["forecasts"][0]["session"],days[20].isoformat())
        self.assertTrue(all(second["forecasts"][0]["exceptions"].values()))

    def test_backtest_prefix_is_unchanged_by_extension(self):
        data = np.random.default_rng(8).normal(0,.02,(30,1))
        days = [DAY+timedelta(days=i) for i in range(30)]
        prefix = backtest_var(data[:25],days[:25],[1.],METHOD)
        longer = backtest_var(data,days,[1.],METHOD)
        self.assertEqual(prefix["forecasts"],longer["forecasts"][:5])

    def test_kupiec_independent_formula_and_boundary_cases(self):
        flags = [False]*95+[True]*5
        matching = coverage(flags,.95)
        self.assertAlmostEqual(matching["kupiec_lr"],0,places=12)
        self.assertAlmostEqual(matching["kupiec_pvalue"],1,places=12)
        zero = coverage([False]*100,.95)
        expected = -2*100*math.log(.95)
        self.assertAlmostEqual(zero["kupiec_lr"],expected)
        self.assertAlmostEqual(zero["kupiec_pvalue"],math.erfc(math.sqrt(expected/2)))
        self.assertIsNone(zero["independence_pvalue"])
        all_fail = coverage([True]*30,.99)
        self.assertTrue(math.isfinite(all_fail["kupiec_lr"]))
        self.assertLess(all_fail["kupiec_pvalue"],1e-10)
        self.assertIsNone(coverage([False],.95)["independence_lr"])

    def test_independence_detects_clustered_exceptions(self):
        flags = [False]*50+[True]*10+[False]*40
        result = coverage(flags,.9)
        self.assertLess(result["independence_pvalue"],.001)
        self.assertEqual(result["transitions"],[[88,1],[1,9]])

    def test_zero_loss_ties_never_count_as_exceptions(self):
        data = np.zeros((24,1))
        days = [DAY+timedelta(days=i) for i in range(24)]
        report = backtest_var(data,days,[1],METHOD)
        for stat in report["statistics"].values():
            self.assertEqual(stat["exceptions"],0)

    def test_backtest_input_validation(self):
        days = [DAY]*22
        for weights in ([.5],[-1],[float("nan")]):
            with self.assertRaises(ValueError):
                backtest_var(np.zeros((22,1)),days,weights,METHOD)
        with self.assertRaises(ValueError):
            backtest_var(np.zeros((22,1)),days,[1],METHOD)
        with self.assertRaises(ValueError):
            backtest_var(np.zeros((20,1)),days[:20],[1],METHOD)


class PortfolioInputsAndCLI(unittest.TestCase):
    def test_duplicate_short_nonfinite_and_empty_positions(self):
        for raw in [b"ticker,quantity\nA,-1",b"ticker,quantity\nA,nan",
                    b"ticker,quantity\nA,1\na,2",b"ticker,quantity\n"]:
            with self.assertRaises(ValueError):
                positions_csv(raw)

    def test_missing_mark_and_future_isolation(self):
        prices,positions = demo(DAY)
        before = prepare(prices,positions,DAY,20)
        future = b"DEMO-A,2026-01-01,1,1,1,1,1\n"
        after = prepare(prices+future,positions,DAY,20)
        np.testing.assert_array_equal(before["returns"],after["returns"])
        lines = prices.decode().splitlines()
        missing = "\n".join(line for line in lines if not line.startswith("DEMO-A,2025-12-30,")).encode()
        with self.assertRaisesRegex(ValueError,"missing sessions"):
            prepare(missing,positions,DAY,20)

    def test_report_and_safe_html_no_overwrite(self):
        prices,positions = demo(DAY)
        scenario = [dict(name="</script><script>unexpected</script>",
                         shocks={t:-.3 for t in ("DEMO-A","DEMO-B","DEMO-C")})]
        report = build_report(prices,positions,DAY,METHOD,"BRL",scenario,True)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            export_risk(report,root)
            html = (root/"risk.html").read_text()
            self.assertNotIn(scenario[0]["name"],html)
            self.assertEqual(json.loads((root/"risk.json").read_bytes()),report)
            with (root/"risk_backtest.csv").open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))),300)
            with self.assertRaises(ValueError):
                export_risk(report,root)

    def test_cli_offline_success_and_failure(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            proc = subprocess.run([sys.executable,"portfolio_risk.py","--demo","--backtest",
                                   "--window","60","--simulations","1000","--as-of",str(DAY),
                                   "--output-dir",str(root)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(len(list(root.iterdir())),4)
            self.assertEqual(main(["--csv","missing.csv","--as-of",str(DAY)]),2)
            self.assertEqual(main(["--demo","--window","1","--as-of",str(DAY)]),2)

    def test_risk_only_snapshot_serves_dashboard_as_root(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(main(["--demo","--as-of",str(DAY),"--output-dir",str(root)]),0)
            assets = snapshot(root)
            self.assertEqual(assets["/"],assets["/risk.html"])
            self.assertNotIn("/risk_backtest.csv",assets)
            self.assertNotIn("/ranking.csv",assets)

    def test_legacy_snapshot_can_serve_optional_risk_files(self):
        from main import main as ranking
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(ranking(["--demo","--research","--as-of",str(DAY),
                                      "--output-dir",str(root)]),0)
            self.assertNotIn("/risk.html",snapshot(root))
            self.assertEqual(main(["--demo","--as-of",str(DAY),"--output-dir",str(root)]),0)
            server = ThreadingHTTPServer(("127.0.0.1",0),handler(snapshot(root)))
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/risk.html") as resp:
                    self.assertEqual(resp.status,200)
                    self.assertNotIn("'unsafe-inline'",resp.headers["Content-Security-Policy"].split("style-src")[0])
                with urlopen(f"http://127.0.0.1:{server.server_port}/risk.json") as resp:
                    self.assertEqual(json.loads(resp.read())["horizon_sessions"],1)
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
