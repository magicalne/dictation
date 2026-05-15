from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class AudioDevice:
    index: int | None
    name: str
    default_samplerate: float | None = None
    max_input_channels: int | None = None


def list_input_devices() -> list[AudioDevice]:
    try:
        import sounddevice as sd  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on optional native package
        raise RuntimeError("sounddevice is not installed; run `uv sync --extra audio`") from exc

    devices: list[AudioDevice] = []
    for idx, info in enumerate(sd.query_devices()):
        max_inputs = int(info.get("max_input_channels", 0))
        if max_inputs > 0:
            devices.append(
                AudioDevice(
                    index=idx,
                    name=str(info.get("name", idx)),
                    default_samplerate=float(info.get("default_samplerate", 0)) or None,
                    max_input_channels=max_inputs,
                )
            )
    return devices
