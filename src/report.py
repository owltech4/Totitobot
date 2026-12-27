"""Export reports marked by data origin; avoid interpretation as advice."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def export_reports(rows, metadata, output_dir):
    from openpyxl import Workbook
    from src.report_graphics import png_chart

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    names = ("ranking.csv", "ranking.xlsx", "ranking.png", "metadata.json")
    # Generate in a temporary directory; publish metadata last as completion marker.
    with TemporaryDirectory(dir=output_dir) as temp:
        root = Path(temp)
        with (root/names[0]).open("w", newline="", encoding="utf-8") as out:
            w = csv.DictWriter(out, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        wb = Workbook()
        ws = wb.active
        ws.title = "Ranking"
        ws.append(list(rows[0]))
        for row in rows:
            ws.append(list(row.values()))
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        info = wb.create_sheet("Metadata")
        info.append(["field", "value"])
        for key, value in metadata.items():
            info.append([key, json.dumps(value, ensure_ascii=False, sort_keys=True)])
        wb.save(root/names[1])
        png_chart(rows, metadata, root/names[2])
        (root/names[3]).write_text(json.dumps(metadata, indent=2, sort_keys=True,
                                              ensure_ascii=False)+"\n", encoding="utf-8")
        for name in names:
            (root/name).replace(output_dir/name)


def research_reports(rows, metadata, bt, root):
    """Produce self-contained HTML and paginated tabular PDF from the same rows."""
    from src.report_graphics import pdf_table

    payload = json.dumps(dict(rows=rows, meta=metadata, bt=bt), ensure_ascii=True,
                         allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    (root/"index.html").write_text(template.replace("__DATA__", payload), encoding="utf-8")
    if bt:
        (root/"backtest.json").write_text(json.dumps(bt, allow_nan=False, indent=2), encoding="utf-8")
    pdf_table(rows, metadata, root/"ranking.pdf")
