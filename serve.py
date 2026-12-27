"""Read-only local dashboard. Serve only named report artifacts."""
import argparse
from base64 import b64encode
from contextlib import nullcontext
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter, sleep

from main import main as rank
from portfolio_risk import main as portfolio_risk

ROUTES = {"/": ("index.html", "text/html; charset=utf-8"),
          "/ranking.csv": ("ranking.csv", "text/csv; charset=utf-8"),
          "/ranking.xlsx": ("ranking.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
          "/ranking.pdf": ("ranking.pdf", "application/pdf"), "/metadata.json": ("metadata.json", "application/json"),
          "/backtest.json": ("backtest.json", "application/json"),
          "/risk.html": ("risk.html", "text/html; charset=utf-8"),
          "/risk.json": ("risk.json", "application/json"),
          "/risk_positions.csv": ("risk_positions.csv", "text/csv; charset=utf-8"),
          "/risk_backtest.csv": ("risk_backtest.csv", "text/csv; charset=utf-8")}


def snapshot(root):
    root = root.resolve(strict=True)

    def read_artifact(name):
        path = root / name
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("artefato precisa ser arquivo regular da pasta de relatórios")
        return path.read_bytes()

    if not (root/"metadata.json").exists():
        risk = json.loads(read_artifact("risk.json"))
        if risk.get("schema_version") != "portfolio-risk-v1":
            raise ValueError("relatório de risco inválido")
        result = {}
        for route, (name, mime) in ROUTES.items():
            if not name.startswith("risk"):
                continue
            if name == "risk_backtest.csv" and not risk.get("backtest"):
                continue
            body = read_artifact(name)
            result[route] = (mime, body, '"' + sha256(body).hexdigest() + '"')
        result["/"] = result["/risk.html"]
        return result
    metadata_bytes = read_artifact("metadata.json")
    meta = json.loads(metadata_bytes)
    if meta.get("status") not in {"complete","partial"} or meta.get("ranked") == 0:
        raise ValueError("resultado indisponível")
    result = {}
    for route, (name, mime) in ROUTES.items():
        if name == "backtest.json" and not meta.get("backtest"):
            continue
        if name.startswith("risk") and not (root/name).exists():
            continue
        body = metadata_bytes if name == 'metadata.json' else read_artifact(name)
        result[route] = (mime, body, '"' + sha256(body).hexdigest() + '"')
    return result


def tracing():
    if not os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        return None, None
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    provider = TracerProvider(resource=Resource.create({"service.name":"totitobot"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=2)))
    trace.set_tracer_provider(provider)
    return provider.get_tracer("totitobot.http"), provider


def allowed_authority(authorities, hosts):
    if len(authorities) != 1:
        return False
    match = re.fullmatch(r"(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+)(?::([0-9]{1,5}))?", authorities[0])
    return bool(match and match[1].lower() in hosts and
                (match[2] is None or 0 < int(match[2]) <= 65535))


def dashboard_policy():
    hashes = []
    for name in ("dashboard.html", "risk_dashboard.html"):
        template = (Path(__file__).parent/"src"/name).read_text(encoding="utf-8")
        script = template.split("<script>", 1)[1].split("</script>", 1)[0]
        digest = b64encode(sha256(script.encode()).digest()).decode("ascii")
        hashes.append(f"'sha256-{digest}'")
    return (f"default-src 'none'; script-src {' '.join(hashes)}; style-src 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def handler(assets, tracer=None):
    hosts = {"127.0.0.1", "localhost", "[::1]"}
    hosts.update(host.strip().lower() for host in os.getenv("TOTITO_ALLOWED_HOSTS", "").split(",") if host.strip())
    policy = dashboard_policy()
    lock = Lock()
    counters = dict(requests_total=0, errors_total=0, request_seconds_sum=0.,
                    paid_api_calls_total=0, up=1)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if not allowed_authority(self.headers.get_all("Host", []), hosts):
                self.send_error(421, "Misdirected Request")
                return
            start = perf_counter()
            path = self.path.partition("?")[0]
            status, body, mime, etag = 404, b"Not found", "text/plain", None
            route = path if path in assets or path in {"/healthz","/metrics"} else "unknown"
            span = nullcontext()
            if tracer:
                from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
                context = TraceContextTextMapPropagator().extract({"traceparent":self.headers.get("traceparent","")})
                from opentelemetry.trace import SpanKind
                span = tracer.start_as_current_span("GET " + route, context=context, kind=SpanKind.SERVER)
            with span as current:
                if path in assets:
                    mime, body, etag = assets[path]
                    status = 200
                    if self.headers.get("If-None-Match") == etag:
                        status, body = 304, b""
                elif path == "/healthz":
                    status, mime, body = 200, "application/json", b'{"status":"ok"}'
                elif path == "/metrics":
                    with lock:
                        body = "".join(f"totitobot_{k} {v}\n" for k,v in counters.items()).encode()
                    status, mime = 200, "text/plain; version=0.0.4"
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", mime)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Cache-Control","private, no-cache")
                    self.send_header("Referrer-Policy","no-referrer")
                    self.send_header("Content-Security-Policy", policy)
                    if etag:
                        self.send_header("ETag", etag)
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    status = 499
                finally:
                    elapsed = perf_counter()-start
                    with lock:
                        counters["requests_total"] += 1
                        counters["errors_total"] += int(status >= 400)
                        counters["request_seconds_sum"] += elapsed
                    if current:
                        current.set_attribute("http.response.status_code", status)
                    logging.info(json.dumps(dict(event="http",route=route,status=status,ms=round(1000*elapsed,2))))
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports",type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with TemporaryDirectory() as scratch:
        root = args.reports or Path(scratch)
        if not args.reports and rank(["--demo","--research","--backtest","--top-n","3","--as-of","2025-12-31","--output-dir",str(root)]):
            return 2
        if not args.reports and portfolio_risk(["--demo","--backtest","--as-of","2025-12-31",
                                               "--output-dir",str(root)]):
            return 2
        for attempt in range(3):
            try:
                assets = snapshot(root)
                break
            except FileNotFoundError:
                if attempt == 2:
                    raise
                sleep(.25 * 2**attempt)
        tracer, provider = tracing()
        try:
            address = (os.getenv("TOTITO_HOST","127.0.0.1"), int(os.getenv("TOTITO_PORT","8080")))
            with ThreadingHTTPServer(address, handler(assets,tracer)) as server:
                server.serve_forever()
        finally:
            if provider:
                provider.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
