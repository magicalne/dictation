# Dictation for macOS — Current Project Notes

This repository implements a local-first macOS dictation service for Apple Silicon Macs.

## Current capabilities

- Global left-Command double-tap toggles dictation.
- Microphone audio is recorded to WAV when `sounddevice` is installed.
- Audio is normalized through `ffmpeg` before ASR by default.
- ASR providers: `mlx-whisper`, `mlx-qwen3-asr`, or `mock`.
- Optional OpenAI-compatible correction is supported for transcript cleanup.
- macOS context can include focused app, window title, selected text, and clipboard text.
- Final text can be inserted with clipboard paste or keystrokes.
- A local HTTP service exposes recording, transcription, correction, and insertion endpoints.

## Design constraints

- Keep the project CLI-friendly and local-first.
- Store user config outside the repo at `~/.config/dictation/config.toml`.
- Degrade gracefully when optional macOS, audio, or ASR dependencies are missing.
- Keep tests independent from microphones, permission prompts, network calls, or model downloads.

## Repository structure

```text
src/dictation/
├── app.py                # long-running app entrypoint
├── cli.py                # CLI commands
├── config.py             # config schema, validation, TOML rendering
├── audio/                # recording, ffmpeg normalization, silence checks
├── asr/                  # mlx-whisper / mlx-qwen3-asr wrappers and guards
├── context/              # focused-app/window/selection/clipboard context
├── correction/           # OpenAI-compatible correction client and prompts
├── feedback/             # sound feedback
├── hotkeys/              # global hotkey parsing and listener
├── insertion/            # clipboard and keystroke insertion backends
├── macos/                # pasteboard, accessibility, permission helpers
├── server/               # local HTTP server
└── service/              # pipeline and session orchestration
```

## Runtime flow

```text
Hotkey or HTTP trigger
  -> start recorder
  -> stop recorder
  -> preprocess audio with ffmpeg
  -> ASR transcription
  -> optional correction
  -> optional insertion
  -> return result + update session state
```

## Important implementation notes

- Hotkey-triggered dictation routes toggle and recorder auto-stop events back onto the app main thread.
- Recorder-created, uploaded, and ffmpeg-generated temporary audio files are cleaned up automatically after processing.
- `dictation transcribe --mock` is intentionally offline-friendly: mock ASR, noop correction, and empty context.
- The example config in `examples/config.example.toml` is kept in sync with `Config()` defaults.

## Verification commands

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
uv run dictation doctor
uv run dictation generate-sample /tmp/fake.wav
uv run dictation transcribe /tmp/fake.wav --mock
```

## Ongoing maintenance ideas

- Add more HTTP integration tests around end-to-end server behavior.
- Consider a lightweight UI or menu-bar wrapper later without changing the CLI-first core.
- Keep macOS permission/error handling explicit and easy to diagnose.
