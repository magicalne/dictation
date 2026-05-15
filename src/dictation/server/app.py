from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from dictation.config import Config
from dictation.logging import get_logger
from dictation.service.pipeline import DictationPipeline
from dictation.service.session import DictationSession, SessionState

from .auth import Authenticator
from .routes import RouteError, Router

log = get_logger(__name__)


class DictationHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, *, router: Router, auth: Authenticator):
        super().__init__(server_address, RequestHandlerClass)
        self.router = router
        self.auth = auth


def make_handler():
    class Handler(BaseHTTPRequestHandler):
        server: DictationHTTPServer

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._cors_headers()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._handle("POST")

        def log_message(self, fmt: str, *args: Any) -> None:
            log.info("http " + fmt, *args)

        def _handle(self, method: str) -> None:
            headers = {k.lower(): v for k, v in self.headers.items()}
            if not self.server.auth.verify(headers):
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                if method == "GET":
                    status, payload = self.server.router.handle_get(self.path)
                elif method == "POST":
                    length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(length) if length else b""
                    status, payload = self.server.router.handle_post(self.path, body, headers)
                else:
                    raise RouteError(405, "method not allowed")
            except RouteError as exc:
                self._send_json(exc.status, {"ok": False, "error": exc.message})
                return
            except Exception as exc:
                log.exception("request failed")
                self._send_json(500, {"ok": False, "error": str(exc)})
                return
            self._send_json(status, payload)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _cors_headers(self) -> None:
            # Open for local/LAN tooling by default. If you set a token, requests must include it.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Authorization, X-Dictation-Token, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    return Handler


def create_server(config: Config, session: DictationSession | None = None, pipeline: DictationPipeline | None = None) -> DictationHTTPServer:
    if config.server.host not in {"127.0.0.1", "localhost", "::1"} and not config.server.allow_lan:
        raise RuntimeError("Refusing to bind outside localhost unless server.allow_lan=true")
    if pipeline is None:
        pipeline = DictationPipeline(config)
        pipeline.warm_up()
    session = session or DictationSession(config, pipeline=pipeline)
    _attach_server_auto_stop_callback(session)
    auth = Authenticator(config.server)
    return DictationHTTPServer(
        (config.server.host, config.server.port),
        make_handler(),
        router=Router(session, pipeline),
        auth=auth,
    )


def run_server(config: Config, session: DictationSession | None = None, pipeline: DictationPipeline | None = None) -> None:
    server = create_server(config, session=session, pipeline=pipeline)
    log.info("serving dictation API on http://%s:%s", config.server.host, config.server.port)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def _attach_server_auto_stop_callback(session: DictationSession) -> None:
    recorder = getattr(session, "recorder", None)
    if recorder is None or not hasattr(recorder, "on_auto_stop"):
        return
    if getattr(recorder, "on_auto_stop", None) is not None:
        return

    def callback() -> None:
        if session.state != SessionState.RECORDING:
            return
        try:
            session.stop_recording(insert=True)
        except Exception:
            log.exception("server-side auto-stop failed")

    setattr(recorder, "on_auto_stop", callback)
