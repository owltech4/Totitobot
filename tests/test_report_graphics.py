import binascii
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

from src.report_graphics import png_chart, pdf_table


def fixture(count=26):
    rows = [dict(rank=i+1,ticker=f"LONG-TICKER-{i:02d}",score=100-i,
                 momentum=.015,volatility_daily=.02) for i in range(count)]
    metadata = dict(source="SINTÉTICO — DEMONSTRAÇÃO",as_of="2025-12-31",
                    notice="Score experimental. Não representa recomendação.")
    return rows,metadata


class ReportGraphics(unittest.TestCase):
    def test_png_decodes_and_preserves_labels_scores_and_unicode_provenance(self):
        rows,meta = fixture()
        with TemporaryDirectory() as temp:
            path = Path(temp)/"ranking.png"
            png_chart(rows,meta,path)
            raw = path.read_bytes()
            self.assertEqual(raw[:8],b"\x89PNG\r\n\x1a\n")
            offset,compressed,provenance = 8,b"",None
            while offset < len(raw):
                size = struct.unpack(">I",raw[offset:offset+4])[0]
                kind = raw[offset+4:offset+8]
                data = raw[offset+8:offset+8+size]
                crc = struct.unpack(">I",raw[offset+8+size:offset+12+size])[0]
                self.assertEqual(crc,binascii.crc32(kind+data)&0xffffffff)
                if kind == b"IHDR":
                    width,height,depth,color,compression,filtering,interlace = struct.unpack(">IIBBBBB",data)
                    self.assertEqual((depth,color,compression,filtering,interlace),(8,2,0,0,0))
                if kind == b"IDAT":
                    compressed += data
                if kind == b"iTXt":
                    provenance = json.loads(data.split(b"\x00",5)[5])
                offset += size+12
            self.assertEqual(provenance,meta)
            decoded = zlib.decompress(compressed)
            self.assertEqual(len(decoded),height*(width*3+1))
            def pixel(x,y):
                self.assertEqual(decoded[y*(width*3+1)],0)
                start = y*(width*3+1)+1+x*3
                return tuple(decoded[start:start+3])
            # The first two bars have scores 100 and 99 on a 700-pixel axis.
            self.assertEqual(pixel(1118,130),(54,101,140))
            self.assertEqual(pixel(1118,166),(255,255,255))
            self.assertEqual(pixel(1100,166),(54,101,140))
            # A 26th row does not add another bar (the historical limit is 25).
            other = Path(temp)/"first25.png"
            png_chart(rows[:25],meta,other)
            self.assertEqual(raw,other.read_bytes())

    def test_pdf_cross_references_pages_unicode_and_escaping(self):
        rows,meta = fixture(49)
        meta["source"] += " (arquivo) \\ local"
        with TemporaryDirectory() as temp:
            path = Path(temp)/"ranking.pdf"
            pdf_table(rows,meta,path)
            raw = path.read_bytes()
            xref = int(re.search(rb"startxref\n(\d+)\n",raw)[1])
            self.assertEqual(raw[xref:xref+4],b"xref")
            lines = raw[xref:].splitlines()
            object_count = int(lines[1].split()[1])
            for number,line in enumerate(lines[3:3+object_count-1],1):
                position = int(line.split()[0])
                self.assertTrue(raw[position:].startswith(f"{number} 0 obj".encode()))
            self.assertIn(b"/Count 3",raw)
            self.assertEqual(raw.count(b"/Type /Page "),3)
            text = " ".join(bytes.fromhex(item.decode()).decode("cp1252")
                            for item in re.findall(rb"<([0-9a-f]+)> Tj",raw))
            self.assertIn(meta["source"],text)
            self.assertIn(meta["notice"],text)
            self.assertIn("LONG-TICKER-48",text)
            self.assertIn("3/3",text)
            for length,stream in re.findall(rb"/Length (\d+) >>\nstream\n(.*?)\nendstream",raw,re.S):
                self.assertEqual(int(length),len(stream))

    def test_exports_work_without_optional_image_libraries(self):
        # A fresh interpreter rejects those imports even when installed on the host.
        code = """
import importlib.abc
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
class RejectImages(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'PIL','matplotlib'}:
            raise ModuleNotFoundError('image packages unavailable')
sys.meta_path.insert(0,RejectImages())
from config import Method
from datetime import date
from main import run
from src.data_loader import demo_csv
from src.report import export_reports,research_reports
day=date(2025,12,31)
rows,meta=run(demo_csv(day),day,'SINTÉTICO',Method(),5)
with TemporaryDirectory() as temp:
    root=Path(temp)
    export_reports(rows,meta,root)
    research_reports(rows,meta,None,root)
    assert (root/'ranking.png').stat().st_size>0
    assert (root/'ranking.pdf').stat().st_size>0
assert not any(name.split('.')[0] in {'PIL','matplotlib'} for name in sys.modules)
"""
        proc = subprocess.run([sys.executable,"-c",code],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
