from __future__ import annotations

import queue
import signal
import threading
import time

from dictation.config import Config
from dictation.hotkeys.listener import HotkeyListener
from dictation.logging import get_logger
from dictation.server.app import create_server
from dictation.service.pipeline import DictationPipeline
from dictation.service.session import DictationSession, SessionState

log = get_logger(__name__)


def run_app(config: Config, *, enable_server: bool | None = None, enable_hotkey: bool | None = None) -> None:
    pipeline = DictationPipeline(config)
    pipeline.warm_up()
    session = DictationSession(config, pipeline=pipeline)
    threads: list[threading.Thread] = []
    stop_event = threading.Event()
    session_events: queue.Queue[tuple[str, float]] = queue.Queue()
    _attach_recorder_auto_stop_callback(session, session_events)

    def handle_signal(signum, frame):  # noqa: ANN001, ARG001
        log.info("received signal %s; shutting down", signum)
        stop_event.set()

    try:
        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)
    except ValueError:
        pass

    server_on = config.server.enabled if enable_server is None else enable_server
    hotkey_on = config.hotkey.enabled if enable_hotkey is None else enable_hotkey

    http_server = None
    if server_on:
        http_server = create_server(config, session=session, pipeline=pipeline)
        thread = threading.Thread(target=http_server.serve_forever, name="dictation-http", daemon=True)
        thread.start()
        threads.append(thread)
        log.info("server running on http://%s:%s", config.server.host, config.server.port)

    if hotkey_on:
        try:
            listener = HotkeyListener(config.hotkey, lambda: session_events.put(("toggle", time.monotonic())))
            thread = listener.start_in_thread()
            time.sleep(0.1)
            if thread.is_alive():
                threads.append(thread)
        except Exception:
            log.exception("hotkey listener failed to start")

    if not threads:
        log.warning("nothing to run: server and hotkey are disabled or failed")
        return

    while not stop_event.is_set():
        try:
            event, event_time = session_events.get(timeout=0.25)
        except queue.Empty:
            continue

        if event == "toggle":
            age = time.monotonic() - event_time
            if age > 1.0:
                log.info("dropping stale hotkey toggle event: age=%.3fs", age)
                continue
            log.debug("processing hotkey toggle on app main thread")
            session.toggle()
        elif event == "auto_stop":
            if session.state != SessionState.RECORDING:
                log.debug("ignoring stale auto-stop event while state=%s", session.state.value)
                continue
            log.info("processing recorder auto-stop on app main thread")
            try:
                session.stop_recording(insert=True)
            except Exception as exc:
                log.error("auto-stop failed: %s", exc)
        else:
            log.warning("ignoring unknown session event: %s", event)
            continue

        dropped = _drain_hotkey_events(session_events)
        if dropped:
            log.info("dropped %s queued session event(s) after processing %s", dropped, event)

    if http_server is not None:
        http_server.shutdown()
        http_server.server_close()


def _attach_recorder_auto_stop_callback(session: DictationSession, events: "queue.Queue[tuple[str, float]]") -> None:
    recorder = getattr(session, "recorder", None)
    if recorder is None or not hasattr(recorder, "on_auto_stop"):
        return
    setattr(recorder, "on_auto_stop", lambda: events.put(("auto_stop", time.monotonic())))


def _drain_hotkey_events(events: "queue.Queue[tuple[str, float]]") -> int:
    dropped = 0
    while True:
        try:
            events.get_nowait()
        except queue.Empty:
            return dropped
        dropped += 1
