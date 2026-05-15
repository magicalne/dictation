# Dictation for macOS

Local-first macOS dictation for Apple Silicon Macs. It records speech, transcribes with `mlx-whisper` or `mlx-qwen3-asr`, optionally corrects the transcript through an OpenAI-compatible LLM endpoint, and inserts the final text into the focused app.

## Features

- Global left-Command double-tap toggle for start/stop recording.
- Microphone recording to WAV via `sounddevice` when installed.
- Explicit ffmpeg audio preprocessing before ASR.
- Switchable ASR providers: `mlx-whisper`, `mlx-qwen3-asr`, or `mock`.
- Startup model preloading plus configurable language, ASR bias glossary, timestamps/chunks, and decoding options.
- OpenAI-compatible correction client, configured for DeepSeek by default.
- macOS context collection: focused app, window title, optional clipboard/selection for LLM correction.
- Clipboard paste insertion with optional clipboard restore.
- Sound alerts when recording starts and stops.
- Local HTTP API for scripts, browser/mobile clients, and automation.
- CLI commands for config, transcription, correction, one-shot dictation, server, and diagnostics.

## Install

For full macOS functionality:

```bash
brew install ffmpeg
uv sync --extra all
uv run dictation config init
```

For test/development without optional native dependencies:

```bash
uv sync --extra test
uv run python -m unittest discover -s tests
# or, without uv: PYTHONPATH=src python3 -m unittest discover -s tests
```

You can also install the console app:

```bash
uv tool install . --extra all
```

## Configuration

The app stores user config at:

```text
~/.config/dictation/config.toml
```

Create it from defaults:

```bash
uv run dictation config init
uv run dictation config path
uv run dictation config show
uv run dictation config use-asr mlx-qwen3-asr --model Qwen/Qwen3-ASR-0.6B
```

DeepSeek/OpenAI-compatible correction is enabled by default. Set your key:

```bash
export DICTATION_LLM_API_KEY='...'
```

Use `uv run dictation config show` to see the effective config. ASR context is intentionally conservative: Whisper gets no app/window context by default, while Qwen3-ASR receives only short glossary-style terms.

Switch ASR providers at any time by editing config or using the CLI:

```bash
uv sync --extra qwen3-asr
uv run dictation config use-asr mlx-qwen3-asr --model Qwen/Qwen3-ASR-0.6B
uv run dictation config use-asr mlx-qwen3-asr --model Qwen/Qwen3-ASR-1.7B  # higher accuracy, slower/larger
uv run dictation config use-asr mlx-whisper --model mlx-community/whisper-large-v3-turbo
```

Key ASR/audio defaults force English, normalize audio through ffmpeg, skip obvious silence, and keep ASR prompting as a small bias glossary rather than rich app context:

```toml
[audio]
silence_detection = true
silence_rms_threshold = 0.0001
silence_peak_threshold = 0.001
preprocess_with_ffmpeg = true
ffmpeg_sample_rate = 16000
ffmpeg_channels = 1
ffmpeg_extra_args = ""

[asr]
provider = "mlx-qwen3-asr" # or "mlx-whisper"
model = "Qwen/Qwen3-ASR-0.6B"
preload_model = true
language = "en"
dtype = "float16"
condition_on_previous_text = false
initial_prompt = ""          # advanced manual ASR bias; avoid instructions
manual_bias_terms = ""       # e.g. "mlx-whisper Qwen3-ASR DeepSeek"
asr_context_mode = "provider_default" # off, provider_default, glossary, legacy_sentence
max_context_prompt_chars = 300
max_bias_terms = 20
include_selection_in_asr_context = false
include_clipboard_in_asr_context = false
return_timestamps = false
return_chunks = false
```

`initial_prompt` and `manual_bias_terms` are ASR-level hints, not LLM instructions. For `mlx-whisper`, `provider_default` does not add focused app/window context because Whisper can echo prompt text on silence. For `mlx-qwen3-asr`, `provider_default` passes concise app/window vocabulary terms through the model's supported `context` field. Rich focused-app, selection, and clipboard context is sent to the correction LLM instead.

Sound alerts are enabled by default for start/stop recording:

```toml
[feedback]
enabled = true
start_sound = "/System/Library/Sounds/Glass.aiff"
stop_sound = "/System/Library/Sounds/Pop.aiff"
volume = 0.5
async_playback = true
```

Clipboard insertion uses AppleScript by default and logs each step:

```toml
[insertion]
paste_shortcut = "cmd+v"
paste_backend = "applescript"
pre_paste_delay_ms = 80
restore_delay_ms = 1200
verify_clipboard = true
prompt_for_accessibility = true
keep_clipboard_on_paste_failure = true

[error_handling]
ignore_insertion_failure = true
```

If macOS blocks the paste shortcut, dictation will no longer crash the session; it reports `insertion_error`, leaves the dictated text on the clipboard for manual Cmd+V, and returns to idle.

If you want optional HTTP auth, set a token before starting the service. If no token is set, the local/LAN server accepts unauthenticated requests.

```bash
export DICTATION_SERVER_TOKEN='choose-a-long-random-token'
```

## Common Commands

```bash
uv run dictation doctor
uv run dictation run
uv run dictation serve
uv run dictation once --seconds 5
uv run dictation transcribe sample.wav
uv run dictation transcribe sample.wav --json
uv run dictation transcribe sample.wav --mock
uv run dictation correct "raw transcript text"
uv run dictation generate-sample /tmp/fake.wav
```

`dictation run` preloads the configured Whisper model first, then starts the local server when enabled, then starts the global hotkey listener when enabled. Hotkey events are queued back onto the app main thread so MLX uses the same thread that preloaded the model. Recorder auto-stop events from `audio.max_record_seconds` are also bounced back onto that same thread. Queued/stale events are dropped after each completed toggle so synthetic Cmd+V or extra taps do not immediately start another recording.

## HTTP API

Default endpoint: `http://127.0.0.1:47832`

Endpoints:

- `GET /health`
- `GET /state`
- `POST /record/start`
- `POST /record/stop`
- `POST /transcribe`
- `POST /correct`
- `POST /dictate/audio`
- `POST /dictate/text`
- `POST /insert`

Examples:

```bash
curl http://127.0.0.1:47832/health
curl -X POST http://127.0.0.1:47832/dictate/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello comma this is a test", "insert": false}'
```

For audio endpoints, either send JSON with a local file path:

```json
{"path":"/tmp/fake.wav", "insert":false}
```

or send raw audio bytes with `Content-Type: audio/wav`.

## macOS Permissions

Grant permissions in System Settings as needed:

- Microphone: for recording.
- Accessibility: for paste hotkey, selected text copy, and active window info.
- Input Monitoring: for global hotkey event taps if macOS asks.

Run:

```bash
uv run dictation doctor
uv run dictation doctor --prompt-accessibility
```

## Local Verification Without a Microphone or Model

```bash
uv run dictation generate-sample /tmp/fake.wav
uv run dictation transcribe /tmp/fake.wav --mock --json
uv run python -m unittest discover -s tests
```

`dictation transcribe --mock` is an offline smoke-test path: it uses mock ASR, no LLM correction, and empty context so you can verify the CLI/pipeline without models, network calls, or macOS context access. Real transcription uses `mlx-whisper` or `mlx-qwen3-asr`.
