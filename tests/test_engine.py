import csv
from datetime import date, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from config import Method, METHODOLOGY
from main import run
from src.data_loader import Bar, demo_csv, load_csv, FIELDS
from src.indicators import add_indicators, rsi_simple
from src.ranking import build_ranking
from src.strategy import analyze_stock

AS_OF = date(2025,12,31)


def make_bars(prices):
    return [Bar(AS_OF-timedelta(days=len(prices)-i-1), p,p,p,p,1)
            for i,p in enumerate(prices)]


class TestMethod(unittest.TestCase):
    def test_min_obs(self):
        self.assertEqual(Method().min_obs, 30)
    def test_window_validation(self):
        with self.assertRaises(ValueError):
            Method(short_window=31)
    def test_weights(self):
        for weights in [(0.4, 0.4, 0.1), (float("nan"),0.5,0.5), (-1.,1.,1.)]:
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                Method(trend_weight=weights[0], momentum_weight=weights[1], rsi_weight=weights[2])


class TestIndicators(unittest.TestCase):
    def test_constant(self):
        m=Method()
        bars=make_bars([10]*30)
        ind=add_indicators(bars,m)
        self.assertEqual(ind,{"sma_short":10,"sma_long":10,"rsi":50.0,
                              "momentum":0.0,"volatility_daily":0.0})
        self.assertEqual(analyze_stock("X",bars,ind,m)["score"],50)
    def test_linear_prices(self):
        m=Method()
        bars=make_bars(list(range(1,31)))
        ind=add_indicators(bars,m)
        self.assertEqual(ind["sma_short"],25.5)
        self.assertEqual(ind["sma_long"],15.5)
        self.assertEqual(ind["rsi"],100)
        self.assertEqual(ind["momentum"],2)
        self.assertEqual(analyze_stock("X",bars,ind,m)["score"],100)
    def test_simple_rsi(self):
        self.assertAlmostEqual(rsi_simple([10,12,11,14,12],4),62.5)
        self.assertEqual(rsi_simple([10,9,8],2),0)
    def test_short(self):
        with self.assertRaisesRegex(ValueError,"histórico insuficiente"):
            add_indicators(make_bars([10]*10),Method())


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.raw=demo_csv(AS_OF)
    def execute(self,raw=None,top=5):
        return run(self.raw if raw is None else raw, AS_OF, "SINTÉTICO", Method(), top)
    def test_determinism_and_hash(self):
        a, meta=self.execute()
        b, meta2=self.execute()
        self.assertEqual((a,meta),(b,meta2))
        self.assertEqual(meta["input_sha256"],sha256(self.raw).hexdigest())
        self.assertEqual(meta["status"],"complete")
        self.assertEqual(meta["analyzed"],5)
        self.assertEqual(len(a),5)
        self.assertTrue(all(row["methodology"]==METHODOLOGY for row in a))
    def test_no_lookahead(self):
        future=b"DEMO-A,2026-01-01,999,999,999,999,1\n"
        a,_=self.execute()
        b,m=self.execute(self.raw+future)
        self.assertEqual(a,b)
        self.assertEqual(m["future_rows_ignored"],1)
    def test_input_order(self):
        lines=self.raw.splitlines()
        reversed_raw=b"\n".join([lines[0],*reversed(lines[1:])])+b"\n"
        a,_=self.execute()
        b,_=self.execute(reversed_raw)
        self.assertEqual(a,b)
    def test_duplicate_rejection(self):
        rows,m=self.execute(self.raw+self.raw.splitlines()[1]+b"\n")
        self.assertEqual(m["status"],"partial")
        self.assertIn("DEMO-A",m["excluded"])
        self.assertEqual(len(rows),4)
    def test_missing_cutoff(self):
        lines=self.raw.decode().splitlines()
        raw=("\n".join(s for s in lines if not s.startswith("DEMO-A,2025-12-31,"))+"\n").encode()
        rows,m=self.execute(raw)
        self.assertEqual(len(rows),4)
        self.assertIn("sem observação",m["excluded"]["DEMO-A"][0])
    def test_all_rejected(self):
        rows,m=self.execute(b"ticker,date,open,high,low,close,volume\nX,2025-12-31,1,1,1,1,0\n")
        self.assertEqual(rows,[])
        self.assertEqual(m["status"],"failed")
    def test_invalid_prices(self):
        rows,m=self.execute(self.raw+b"BAD,2025-12-31,1,2,1,nan,1\n")
        self.assertEqual(len(rows),5)
        self.assertEqual(m["status"],"partial")
        self.assertIn("BAD",m["excluded"])
    def test_bad_header(self):
        with self.assertRaises(ValueError):
            load_csv(b"ticker,date,close\n",AS_OF)
    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            self.execute(self.raw+b"X,invalid,1,1,1,1,1\n")
    def test_ties_and_top(self):
        rows=build_ranking([{"ticker":"Z","score":40},{"ticker":"A","score":40},
                            {"ticker":"Y","score":30}],2)
        self.assertEqual([(r["rank"],r["ticker"]) for r in rows],[(1,"A"),(2,"Z")])
        with self.assertRaises(ValueError):
            build_ranking([],0)


class TestCLI(unittest.TestCase):
    def test_export_and_no_overwrite(self):
        from openpyxl import load_workbook
        with TemporaryDirectory() as temp:
            p=Path(temp)
            cmd=[sys.executable,"main.py","--demo","--as-of",AS_OF.isoformat(),
                 "--top-n","3","--output-dir",str(p)]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual({x.name for x in p.iterdir()},
                             {"ranking.csv","ranking.xlsx","ranking.png","metadata.json"})
            with (p/"ranking.csv").open(encoding="utf-8") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),3)
            self.assertTrue(all("SINTÉTICO" in r["source"] for r in rows))
            wb=load_workbook(p/"ranking.xlsx",read_only=True)
            self.assertEqual(wb["Ranking"].max_row,4)
            wb.close()
            self.assertEqual((p/"ranking.png").read_bytes()[:8],b"\x89PNG\r\n\x1a\n")
            self.assertEqual(json.loads((p/"metadata.json").read_text())["status"],"complete")
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertNotEqual(proc.returncode,0)
    def test_failure_exit(self):
        with TemporaryDirectory() as temp:
            p=Path(temp)
            inp=p/"one.csv"; inp.write_text("ticker,date,open,high,low,close,volume\nX,2025-12-31,1,1,1,1,0\n")
            out=p/"output"
            proc=subprocess.run([sys.executable,"main.py","--csv",str(inp),"--as-of",AS_OF.isoformat(),
                                 "--output-dir",str(out)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,2,proc.stderr)
            self.assertFalse((out/"ranking.csv").exists())
            self.assertEqual(json.loads((out/"metadata.json").read_text())["status"],"failed")
if __name__ == "__main__":
    unittest.main()
