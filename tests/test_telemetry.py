"""Optional SDK integration with a local OTLP/HTTP receiver."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import os
from threading import Thread
from unittest import TestCase, skipUnless
from unittest.mock import patch
from urllib.request import urlopen, Request

from serve import tracing, handler

try:
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
except ImportError:
    ExportTraceServiceRequest = None


@skipUnless(ExportTraceServiceRequest, "instalar requirements-otel.txt para o teste OTLP")
class Telemetry(TestCase):
    def test_parent_propagates_to_collector(self):
        payloads = []
        class Collector(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                payloads.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
        collector = ThreadingHTTPServer(("127.0.0.1",0),Collector)
        Thread(target=collector.serve_forever,daemon=True).start()
        self.addCleanup(collector.server_close)
        self.addCleanup(collector.shutdown)
        endpoint = f"http://127.0.0.1:{collector.server_port}/v1/traces"
        with patch.dict(os.environ,{"OTEL_EXPORTER_OTLP_TRACES_ENDPOINT":endpoint}):
            tracer, provider = tracing()
            self.addCleanup(provider.shutdown)
            app = ThreadingHTTPServer(("127.0.0.1",0),handler({},tracer))
            app.daemon_threads = False
            Thread(target=app.serve_forever,daemon=True).start()
            self.addCleanup(app.server_close)
            self.addCleanup(app.shutdown)
            req = Request(f"http://127.0.0.1:{app.server_port}/healthz",
                          headers={"traceparent":"00-"+"ab"*16+"-"+"cd"*8+"-01"})
            with urlopen(req) as response:
                self.assertEqual(response.status,200)
            # Reading the response can finish before its server span ends.
            app.shutdown()
            app.server_close()  # Join the request handler before flushing spans.
            self.assertTrue(provider.force_flush(timeout_millis=5000))
            span = ExportTraceServiceRequest.FromString(payloads[0]).resource_spans[0].scope_spans[0].spans[0]
            self.assertEqual(span.trace_id.hex(),"ab"*16)
            self.assertEqual(span.parent_span_id.hex(),"cd"*8)
