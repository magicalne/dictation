from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from dictation.config import HotkeyConfig
from dictation.logging import get_logger

from .state_machine import HotkeyStateMachine

log = get_logger(__name__)


@dataclass(slots=True)
class HotkeyListener:
    config: HotkeyConfig
    on_trigger: Callable[[], None]

    def run_forever(self) -> None:
        """Run a blocking macOS Quartz event tap listener."""

        try:
            import Quartz  # type: ignore
        except Exception as exc:  # pragma: no cover - optional macOS package
            raise RuntimeError("Quartz/PyObjC is not installed; run `uv sync --extra macos`") from exc

        sm = HotkeyStateMachine(self.config.trigger, self.config.max_interval_ms)
        left_cmd_down = False

        def callback(proxy, event_type, event, refcon):  # noqa: ANN001, ARG001
            nonlocal left_cmd_down
            if event_type == Quartz.kCGEventFlagsChanged:
                flags = Quartz.CGEventGetFlags(event)
                keycode = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
                # Apple keyboard left command keycode is 55, right command is 54.
                is_left_cmd_event = keycode == 55
                is_right_cmd_event = keycode == 54
                cmd_is_down = bool(flags & Quartz.kCGEventFlagMaskCommand)

                if is_left_cmd_event:
                    if cmd_is_down and not left_cmd_down:
                        left_cmd_down = True
                    elif not cmd_is_down and left_cmd_down:
                        left_cmd_down = False
                        if sm.feed_key("left_command"):
                            _safe_call(self.on_trigger)
                elif is_right_cmd_event and not cmd_is_down:
                    if sm.feed_key("right_command"):
                        _safe_call(self.on_trigger)
            return event

        mask = Quartz.CGEventMaskBit(Quartz.kCGEventFlagsChanged)
        tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionListenOnly,
            mask,
            callback,
            None,
        )
        if tap is None:
            raise RuntimeError(
                "could not create keyboard event tap; grant Accessibility/Input Monitoring permissions"
            )
        source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
        Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetCurrent(), source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(tap, True)
        log.info("hotkey listener running; trigger=%s", self.config.trigger)
        Quartz.CFRunLoopRun()

    def start_in_thread(self) -> threading.Thread:
        def target() -> None:
            try:
                self.run_forever()
            except Exception:
                log.exception("hotkey listener stopped")

        thread = threading.Thread(target=target, name="dictation-hotkey", daemon=True)
        thread.start()
        return thread


def _safe_call(callback: Callable[[], None]) -> None:
    try:
        callback()
    except Exception:
        log.exception("hotkey callback failed")
