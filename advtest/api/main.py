"""Dependency-free HTTP API and local report-link server."""

from __future__ import annotations

import argparse
import html
import ipaddress
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from advtest.core.analyzer import analyze
from advtest.core.constraints import parse_problem
from advtest.core.fsm import StateMachine
from advtest.core.generator import generate_tests
from advtest.core.paths import build_dir
from advtest.core.report import load_report, save_report


MAX_REQUEST_BYTES = 3 * 1024 * 1024
WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def _is_loopback_host(value: str) -> bool:
    if value.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


class AdvTestHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, handler, engine, report_dir, owns_engine):
        self.engine = engine
        self._owns_engine = owns_engine
        self._engine_closed = False
        self.report_dir = Path(report_dir)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(address, handler)

    def server_close(self):
        super().server_close()
        if self._owns_engine and not self._engine_closed:
            self.engine.close()
            self._engine_closed = True


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    report_dir: str | Path | None = None,
    engine: StateMachine | None = None,
) -> AdvTestHTTPServer:
    """Create an HTTP server that refuses non-loopback bind addresses."""
    if not _is_loopback_host(host):
        raise ValueError("ADV-TEST API may bind only to a loopback address")
    if not (0 <= port <= 65535):
        raise ValueError("port must be between 0 and 65535")
    owns_engine = engine is None
    engine = engine or StateMachine()
    report_dir = Path(report_dir) if report_dir is not None else build_dir() / "reports"

    class Handler(BaseHTTPRequestHandler):
        server_version = "ADV-TEST/0.1"

        def _send(self, status: int, content: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if content_type.startswith("text/html"):
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
                )
            self.end_headers()
            self.wfile.write(content)

        def _json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _request_is_local(self) -> bool:
            host_header = self.headers.get("Host", "")
            parsed_host = urlsplit(f"//{host_header}").hostname or ""
            if not _is_loopback_host(parsed_host):
                return False
            origin = self.headers.get("Origin")
            if origin:
                origin_host = urlsplit(origin).hostname or ""
                if not _is_loopback_host(origin_host):
                    return False
            return True

        def do_GET(self):
            if not self._request_is_local():
                self._json(403, {"error": "loopback requests only"})
                return
            path = urlsplit(self.path).path
            if path == "/" or path == "/index.html":
                self._serve_asset("index.html", "text/html; charset=utf-8")
                return
            if path == "/app.js":
                self._serve_asset("app.js", "text/javascript; charset=utf-8")
                return
            if path == "/styles.css":
                self._serve_asset("styles.css", "text/css; charset=utf-8")
                return
            if path in {"/health", "/api/health"}:
                self._json(200, {
                    "status": "ok",
                    "offline": True,
                    "model": getattr(self.server.engine.model, "name", "unknown"),
                    "bind": str(self.server.server_address[0]),
                })
                return
            if path.startswith("/api/report/"):
                report_id = path.rsplit("/", 1)[-1]
                self._serve_report_json(report_id)
                return
            if path.startswith("/report/"):
                report_id = path.rsplit("/", 1)[-1]
                self._serve_report_page(report_id)
                return
            self._json(404, {"error": "not found"})

        def _serve_asset(self, filename: str, content_type: str) -> None:
            path = WEB_ROOT / filename
            try:
                self._send(200, path.read_bytes(), content_type)
            except OSError:
                self._json(404, {"error": "web asset not found", "asset": filename})

        def _serve_report_json(self, report_id: str) -> None:
            try:
                self._json(200, load_report(report_id, self.server.report_dir))
            except (OSError, ValueError, json.JSONDecodeError):
                self._json(404, {"error": "report not found"})

        def _serve_report_page(self, report_id: str) -> None:
            try:
                report = load_report(report_id, self.server.report_dir)
            except (OSError, ValueError, json.JSONDecodeError):
                self._json(404, {"error": "report not found"})
                return
            title = html.escape(str(report.get("title", "ADV-TEST report")))
            rendered = html.escape(json.dumps(report, indent=2, ensure_ascii=False))
            page = (
                "<!doctype html><html lang='en'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                f"<title>{title} — ADV-TEST report</title>"
                "<link rel='stylesheet' href='/styles.css'><main class='report-page'>"
                f"<a href='/'>← Back to ADV-TEST</a><h1>{title}</h1>"
                f"<pre>{rendered}</pre></main></html>"
            ).encode("utf-8")
            self._send(200, page, "text/html; charset=utf-8")

        def do_POST(self):
            if not self._request_is_local():
                self._json(403, {"error": "loopback requests only"})
                return
            if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                self._json(415, {"error": "Content-Type must be application/json"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._json(400, {"error": "invalid Content-Length"})
                return
            if size < 0 or size > MAX_REQUEST_BYTES:
                self._json(413, {"error": f"request body exceeds {MAX_REQUEST_BYTES} bytes"})
                return
            try:
                payload = json.loads(self.rfile.read(size).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("request body must be a JSON object")
                self._dispatch_post(urlsplit(self.path).path, payload)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                self._json(400, {"error": str(exc)})
            except (OSError, RuntimeError) as exc:
                self._json(500, {"error": str(exc)})

        def _dispatch_post(self, path: str, payload: dict[str, Any]) -> None:
            if path == "/api/analyze":
                problem = parse_problem(payload.get("problem", payload))
                self._json(200, analyze(problem, self.server.engine.store).to_dict())
                return
            if path == "/api/generate":
                problem = parse_problem(payload.get("problem", payload))
                analysis = analyze(problem, self.server.engine.store)
                tests = generate_tests(
                    problem,
                    analysis.misconceptions,
                    seed=int(payload.get("seed", 42)),
                    count=int(payload.get("count", 10)),
                    targeted=bool(payload.get("targeted", True)),
                    stress=bool(payload.get("stress", True)),
                )
                self._json(200, {
                    "analysis": analysis.to_dict(),
                    "seed": int(payload.get("seed", 42)),
                    "tests": [test.to_dict() for test in tests],
                })
                return
            if path == "/api/validate":
                problem_input = payload.get("problem", payload)
                result = self.server.engine.run_validation(
                    problem_input,
                    seed=int(payload.get("seed", 42)),
                    count=int(payload.get("count", 10)),
                    stress=bool(payload.get("stress", True)),
                    minimize=bool(payload.get("minimize", True)),
                    remember_solution=bool(payload.get("remember_solution", False)),
                )
                report = result.report
                save_report(report, self.server.report_dir)
                _, port = self.server.server_address[:2]
                report["report_url"] = f"http://127.0.0.1:{port}/report/{report['report_id']}"
                report["report_api_url"] = f"http://127.0.0.1:{port}/api/report/{report['report_id']}"
                # Persist the links on the same report ID returned to the caller.
                save_report(report, self.server.report_dir)
                self._json(200, report)
                return
            if path == "/api/problems/generate":
                topic = payload.get("topic")
                if not isinstance(topic, str) or not topic.strip():
                    raise ValueError("topic must be a non-empty string")
                self._json(200, self.server.engine.generate_problem(topic.strip(), int(payload.get("seed", 42))))
                return
            if path == "/api/explain":
                if "problem" not in payload:
                    raise ValueError("problem is required")
                self._json(200, self.server.engine.explain(payload["problem"], payload.get("report")))
                return
            self._json(404, {"error": "not found"})

        def log_message(self, format: str, *args: Any) -> None:
            # Keep the local demo quiet; errors are returned in structured responses.
            return

    try:
        return AdvTestHTTPServer((host, port), Handler, engine, report_dir, owns_engine)
    except Exception:
        if owns_engine:
            engine.close()
        raise


def serve(port: int = 8000, report_dir: str | Path | None = None) -> int:
    server = create_server(port=port, report_dir=report_dir)
    print(f"ADV-TEST local UI: http://127.0.0.1:{server.server_address[1]}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ADV-TEST.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="advtest-api", description="Run the loopback-only ADV-TEST web workbench")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--report-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        return serve(args.port, args.report_dir)
    except (OSError, ValueError) as exc:
        print(f"advtest-api: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
