import csv
import io
import json
import os
from datetime import date, timedelta
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen, Request
from zipfile import ZipFile

from config import Method
from main import run, main
from serve import handler, ThreadingHTTPServer, snapshot
from src.data_loader import Bar, demo_csv, load_csv
from src.publication import transaction
from src.research import backtest, block_interval, fundamentals, enrich

DAY = date(2025,12,31)
METHOD = Method(short_window=2,long_window=3,rsi_window=2,momentum_window=2,volatility_window=2)


def bars(pairs):
    return [Bar(DAY+timedelta(days=i),op,max(op,cl),min(op,cl),cl,1) for i,(op,cl) in enumerate(pairs)]


class Research(unittest.TestCase):
    def test_extreme_finite_prices_exclude_only_affected_asset(self):
        fixture = demo_csv(DAY)
        prices = ["1e-300","1e300"]*15
        days = [r.split(",")[1] for r in fixture.decode().splitlines() if r.startswith("DEMO-A,")][-30:]
        extra = "".join(f"EXTREME,{d},{p},{p},{p},{p},1\n" for d,p in zip(days,prices))
        rows, meta = run(fixture+extra.encode(),DAY,"teste",Method(),5)
        self.assertEqual(len(rows),5)
        self.assertEqual(meta["status"],"partial")
        self.assertIn("EXTREME",meta["excluded"])

    def test_execution_and_costs(self):
        data = {"A":bars([(1,1),(2,2),(3,3),(100,110)]),
                "B":bars([(3,3),(2,2),(1,1),(4,2)])}
        bt = backtest(data,METHOD,1,25)
        fee_factor = .9975/1.0025
        self.assertEqual(bt["periods"][0]["selected"],["A"])
        self.assertAlmostEqual(bt["net_return"],1.1*fee_factor-1)
        self.assertAlmostEqual(bt["benchmark_return"],.8*fee_factor-1)
        self.assertIsNone(bt["bootstrap_95"])

    def test_missing_exit_fails_instead_of_dropping_delisted(self):
        data = {"A":bars([(1,1)]*4),"B":bars([(2,2)]*3)}
        with self.assertRaisesRegex(ValueError,"deslistagem"):
            backtest(data,METHOD,1,0)

    def test_later_ipo_and_price_shock(self):
        data = {"A":bars([(1,1)]*8)}
        earlier = backtest(data,METHOD,1,0)
        data["B"] = bars([(1,1)]*7+[(1,800)])[4:]
        after = backtest(data,METHOD,1,0)
        self.assertEqual(earlier["periods"][:-1],after["periods"][:-1])
        self.assertEqual(after["periods"][-1]["eligible"],2)

    def test_block_interval_and_cost_domain(self):
        self.assertEqual(block_interval([.01]*23),[.01,.01])
        for fee in [-1,10000,float("nan")]:
            with self.assertRaises(ValueError):
                backtest({},METHOD,1,fee)

    def test_fundamental_cutoff_signed_eps_and_drawdown(self):
        raw = b"ticker,available_on,eps_ttm,book_per_share\nA,2025-12-30,-1,0\nA,2026-01-01,70,3"
        snap = fundamentals(raw,DAY)
        rows = [dict(ticker="A")]
        enrich(rows,snap,{"A":bars([(4,4),(2,2)])})
        self.assertEqual(rows[0]["earnings_yield"],-.5)
        self.assertIsNone(rows[0]["price_book"])
        self.assertEqual(rows[0]["max_drawdown"],-.5)
        with self.assertRaises(ValueError):
            fundamentals(raw+b"\nA,2025-12-30,1,1",DAY)

    def test_lock_and_rollback(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                with transaction(root,("metadata.json",)) as staging:
                    (staging/"metadata.json").write_text("{}")
                    with self.assertRaisesRegex(ValueError,"ocupada"):
                        with transaction(root,("metadata.json",)):
                            pass
                    raise RuntimeError()
            self.assertEqual(list(root.iterdir()),[])

    def test_offline_api_unavailable_and_bounded_input(self):
        with TemporaryDirectory() as tmp, patch.object(socket,"create_connection",side_effect=ConnectionError):
            root = Path(tmp)
            with patch.dict(os.environ,{"TOTITO_TOP_N":"2"}):
                self.assertEqual(main(["--demo","--research","--as-of",str(DAY),"--output-dir",str(root)]),0)
            meta = json.loads((root/"metadata.json").read_bytes())
            self.assertEqual(meta["ranked"],2)
            csvpath = root/"input.csv"
            csvpath.write_bytes(demo_csv(DAY))
            with patch.dict(os.environ,{"TOTITO_MAX_BYTES":"8"}):
                self.assertEqual(main(["--csv",str(csvpath),"--as-of",str(DAY)]),2)

    def test_input_contract_historical_universe(self):
        with TemporaryDirectory() as tmp:
            inp = Path(tmp)/"prices.csv"
            inp.write_bytes(demo_csv(DAY))
            self.assertEqual(main(["--csv",str(inp),"--as-of",str(DAY),"--backtest"]),2)

    def test_marketplace_parity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root/"skill.zip"
            subprocess.run([sys.executable,"packaging/build.py",str(package)],check=True)
            with ZipFile(package) as z:
                z.extract("scripts/rank.py",root)
            out = subprocess.check_output([sys.executable,"-I",str(root/"scripts/rank.py"),"--demo","--as-of",str(DAY)])
            result = json.loads(out)
            control, meta = run(demo_csv(DAY),DAY,"SINTÉTICO",Method(),5)
            self.assertEqual(result,dict(rows=control,metadata=meta))

    def test_performance(self):
        rows = demo_csv(DAY).decode().splitlines()
        series = [r for r in rows if r.startswith("DEMO-A,")]
        data = "\n".join([rows[0]]+[r.replace("DEMO-A",f"T{i}") for i in range(200) for r in series]).encode()
        start = perf_counter()
        ranking,meta = run(data,DAY,"teste",Method(),10)
        elapsed = perf_counter()-start
        print(f"BENCH rows=18000 assets=200 elapsed_s={elapsed:.3f}")
        self.assertEqual((len(ranking),meta["analyzed"]),(10,200))
        self.assertLess(elapsed,30)


class HTTPIntegration(unittest.TestCase):
    def test_cli_to_http_exports_cache_and_metrics(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run([sys.executable,"main.py","--demo","--research","--backtest","--as-of",str(DAY),
                            "--output-dir",str(root)],check=True)
            server = ThreadingHTTPServer(("127.0.0.1",0),handler(snapshot(root)))
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                for path in ("/","/healthz","/ranking.xlsx","/ranking.csv","/ranking.pdf","/backtest.json"):
                    with urlopen(base+path,timeout=5) as resp:
                        self.assertEqual(resp.status,200)
                        if path == "/ranking.pdf":
                            self.assertEqual(resp.read(5),b"%PDF-")
                        if path == "/":
                            tag = resp.headers["ETag"]
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(Request(base+"/",headers={"If-None-Match":tag}))
                self.assertEqual(ctx.exception.code,304)
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(base+"/main.py")
                self.assertEqual(ctx.exception.code,404)
                with urlopen(base+"/metrics") as resp:
                    self.assertIn(b"totitobot_errors_total 1",resp.read())
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
