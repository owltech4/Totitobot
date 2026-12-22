"""Export reports marked by data origin; avoid interpretation as advice."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def export_reports(rows, metadata, output_dir):
    from openpyxl import Workbook
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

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
        fig, ax = plt.subplots(figsize=(9, max(3, min(14, len(rows)*.33+1))))
        shown = rows[:25][::-1]
        ax.barh([r["ticker"] for r in shown], [r["score"] for r in shown], color="#36658c")
        ax.set_xlim(0,100)
        ax.set_xlabel("Score descritivo (0–100)")
        ax.set_title(f"{metadata['source']} | {metadata['as_of']} | até 25 ativos")
        fig.tight_layout()
        fig.savefig(root/names[2], dpi=130)
        plt.close(fig)
        (root/names[3]).write_text(json.dumps(metadata, indent=2, sort_keys=True,
                                              ensure_ascii=False)+"\n", encoding="utf-8")
        for name in names:
            (root/name).replace(output_dir/name)


def research_reports(rows, metadata, bt, root):
    """Produce self-contained HTML and paginated tabular PDF from the same rows."""
    from matplotlib.backends.backend_pdf import PdfPages
    import matplotlib.pyplot as plt

    payload = json.dumps(dict(rows=rows, meta=metadata, bt=bt), ensure_ascii=True,
                         allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    (root/"index.html").write_text(template.replace("__DATA__", payload), encoding="utf-8")
    if bt:
        (root/"backtest.json").write_text(json.dumps(bt, allow_nan=False, indent=2), encoding="utf-8")
    with PdfPages(root/"ranking.pdf") as pdf:
        for offset in range(0, len(rows), 24):
            fig, ax = plt.subplots(figsize=(8.27, 11.69))
            try:
                ax.axis("off")
                fig.text(.08,.94,"Totitobot | Ranking técnico",size=22)
                fig.text(.08,.90,f"{metadata['as_of']}   •   {metadata['source']}",size=10)
                fig.text(.08,.86,"Pos.    Ativo                                    Score     Momentum      Vol. diária",size=10)
                for i, row in enumerate(rows[offset:offset+24]):
                    y = .83 - .029*i
                    for x, value in zip((.08,.15,.52,.65,.80),(row['rank'],row['ticker'],
                            f"{row['score']:.2f}", f"{row['momentum']:.2%}", f"{row['volatility_daily']:.2%}")):
                        fig.text(x,y,str(value),size=9)
                fig.text(.08,.07,metadata['notice'],size=9)
                pdf.savefig(fig)
            finally:
                plt.close(fig)
