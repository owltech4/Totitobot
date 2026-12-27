"""Stage an entire run before publishing its completion marker."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


@contextmanager
def transaction(destination, names):
    destination.mkdir(parents=True, exist_ok=True)
    lock = destination / ".totitobot.lock"
    try:
        handle = lock.open("x")
    except FileExistsError:
        raise ValueError("pasta ocupada por outra execução")
    published = []
    try:
        with handle, TemporaryDirectory(dir=destination) as tmp:
            stage = Path(tmp)
            if any((destination / name).exists() for name in names):
                raise ValueError("diretório já contém resultados; escolha uma nova pasta")
            yield stage
            artifacts = sorted(stage.iterdir(), key=lambda p: p.name in {"metadata.json", "risk.json"})
            for artifact in artifacts:
                target = destination / artifact.name
                artifact.replace(target)
                published.append(target)
    except BaseException:
        for path in published:
            path.unlink(missing_ok=True)
        raise
    finally:
        lock.unlink(missing_ok=True)
