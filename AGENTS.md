# Agent Notes

This repository implements a macOS dictation service. Keep the project local-first and CLI-friendly.

## Development

- Python package lives under `src/dictation`.
- User config is stored at `~/.config/dictation/config.toml` and must not be committed.
- Core modules should degrade gracefully when optional macOS/audio/ASR dependencies are missing.
- Unit tests should avoid requiring microphone, accessibility permissions, network, or mlx-whisper model downloads.

## Verification

Useful commands:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
uv run dictation doctor
uv run dictation generate-sample /tmp/fake.wav
uv run dictation transcribe /tmp/fake.wav --mock
```
