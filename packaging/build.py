"""Build a single stdlib-only script from the canonical ranking sources."""
import argparse
import ast
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
ENTRY = '''
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--csv", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--top-n", type=int, default=5)
    args = parser.parse_args()
    try:
        raw = demo_csv(args.as_of) if args.demo else bounded_read(args.csv, 33554432)
        rows, metadata = run(raw, args.as_of, "SINTÉTICO" if args.demo else "CSV próprio", Method(), args.top_n)
        print(json.dumps(dict(rows=rows, metadata=metadata), allow_nan=False))
        sys.exit(0 if rows else 2)
    except (ValueError, ArithmeticError, OSError, csv.Error):
        sys.exit("Falha ao validar a entrada local")
'''


def build(target):
    pieces = []
    for filename in ("config.py", "src/data_loader.py", "src/indicators.py", "src/strategy.py",
                     "src/ranking.py", "main.py"):
        module = ast.parse((ROOT/filename).read_text(encoding="utf-8"))
        for node in module.body:
            if isinstance(node, ast.ImportFrom) and node.module.startswith(("src.", "config")):
                continue
            if filename == "main.py" and not isinstance(node, (ast.Import, ast.ImportFrom)):
                if not isinstance(node, ast.FunctionDef) or node.name not in {"run","rank_loaded","bounded_read"}:
                    continue
            pieces.append(ast.unparse(node))
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(ROOT/"packaging/agensi/SKILL.md","SKILL.md")
        archive.writestr("scripts/rank.py","\n\n".join(pieces) + "\n" + ENTRY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", type=Path)
    build(parser.parse_args().target)
