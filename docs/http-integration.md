# Dictation HTTP Service Integration

This document describes how another local repo/process can integrate with the dictation service.

## Current running service

The service is started locally with:

```bash
uv run dictation serve
```

Current default URL:

```text
http://127.0.0.1:47832
```

Runtime log from the spawned service in this machine/session:

```text
/tmp/dictation-http-service.log
```

PID file:

```text
/tmp/dictation-http-service.pid
```

Check it:

```bash
curl http://127.0.0.1:47832/health
```

Expected:

```json
{"ok": true, "service": "dictation"}
```

## Configuration

User config lives at:

```text
~/.config/dictation/config.toml
```

Useful server fields:

```toml
[server]
enabled = true
host = "127.0.0.1"
port = 47832
allow_lan = false
auth_token_env = "DICTATION_SERVER_TOKEN"
```

If `DICTATION_SERVER_TOKEN` is not set, localhost and LAN integrations are unauthenticated.

For LAN integration:

1. Set `host = "0.0.0.0"` or the Mac LAN IP.
2. Set `allow_lan = true`.
3. Optionally export a token before starting the service if you want request auth:

```bash
export DICTATION_SERVER_TOKEN='replace-with-long-random-token'
uv run dictation serve
```

When a token is set, send either header:

```http
Authorization: Bearer replace-with-long-random-token
```

or:

```http
X-Dictation-Token: replace-with-long-random-token
```

## Endpoint summary

| Method | Path | Purpose | Inserts by default |
| --- | --- | --- | --- |
| `GET` | `/health` | Health check | No |
| `GET` | `/state` | Session state and last events | No |
| `POST` | `/transcribe` | Transcribe audio, correct text, return JSON | No |
| `POST` | `/dictate/audio` | Transcribe audio, correct text, optionally paste | Yes |
| `POST` | `/correct` | Correct submitted text only | No |
| `POST` | `/dictate/text` | Correct submitted text, optionally paste | No |
| `POST` | `/insert` | Insert submitted text into focused app | Yes |
| `POST` | `/record/start` | Start Mac microphone recording | No |
| `POST` | `/record/stop` | Stop Mac microphone recording and process | Yes unless `insert=false` |

## Response shape

Successful processing endpoints return:

```json
{
  "ok": true,
  "result": {
    "raw_text": "Hello from the HTTP dictation service test.",
    "corrected_text": "Hello from the HTTP dictation service test.",
    "inserted": false,
    "context": {
      "focused_app_name": "Cursor",
      "window_title": "README.md",
      "selected_text": null,
      "clipboard_text": null
    },
    "audio_path": "/tmp/input.wav",
    "language": "English",
    "segments": [],
    "correction_error": null,
    "insertion_error": null,
    "processed_audio_path": "/tmp/dictation-ffmpeg-xxxx.wav"
  }
}
```

Errors return:

```json
{
  "ok": false,
  "error": "message"
}
```

For raw uploads and recorder-created audio, app-owned temporary files are deleted after processing. `processed_audio_path` is therefore informational/debug output, not a durable artifact path.

## Audio integration options

### Option A: JSON body with a local file path

Use this when the other repo runs on the same Mac and can write a file that the dictation service can read.

```bash
curl -sS -X POST http://127.0.0.1:47832/transcribe \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tmp/input.wav","insert":false}'
```

### Option B: Raw audio upload

Use this when the caller has audio bytes in memory or is remote.

```bash
curl -sS -X POST 'http://127.0.0.1:47832/transcribe?insert=false' \
  -H 'Content-Type: audio/wav' \
  --data-binary '@/tmp/input.wav'
```

`/transcribe` defaults to `insert=false`.

`/dictate/audio` defaults to `insert=true`, so pass `?insert=false` if you only want text back:

```bash
curl -sS -X POST 'http://127.0.0.1:47832/dictate/audio?insert=false' \
  -H 'Content-Type: audio/wav' \
  --data-binary '@/tmp/input.wav'
```

## Text correction integration

Correct text without inserting:

```bash
curl -sS -X POST http://127.0.0.1:47832/dictate/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello comma integration document test","insert":false}'
```

Example response from verification:

```json
{
  "ok": true,
  "result": {
    "raw_text": "hello comma integration document test",
    "corrected_text": "hello, integration document test",
    "inserted": false,
    "correction_error": null,
    "insertion_error": null
  }
}
```

Insert text directly into the focused Mac app:

```bash
curl -sS -X POST http://127.0.0.1:47832/insert \
  -H 'Content-Type: application/json' \
  -d '{"text":"Text to paste"}'
```

Insertion needs macOS Accessibility permission for the terminal/service host app.

## Microphone recording flow

Start recording from the Mac microphone:

```bash
curl -sS -X POST http://127.0.0.1:47832/record/start
```

Stop, transcribe, correct, and return text without insertion:

```bash
curl -sS -X POST http://127.0.0.1:47832/record/stop \
  -H 'Content-Type: application/json' \
  -d '{"insert":false}'
```

Stop and paste into focused app:

```bash
curl -sS -X POST http://127.0.0.1:47832/record/stop \
  -H 'Content-Type: application/json' \
  -d '{"insert":true}'
```

## Verified `say` CLI test

This is the exact style of smoke test to run from another repo on macOS.

```bash
say -o /tmp/dictation-http-say-test.aiff "hello from the HTTP dictation service test"
afconvert -f WAVE -d LEI16@16000 /tmp/dictation-http-say-test.aiff /tmp/dictation-http-say-test.wav

curl -sS -X POST http://127.0.0.1:47832/transcribe \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tmp/dictation-http-say-test.wav","insert":false}'
```

Verified response on this machine:

```json
{
  "ok": true,
  "result": {
    "raw_text": "Hello from the HTTP dictation service test.",
    "corrected_text": "Hello from the HTTP dictation service test.",
    "inserted": false,
    "language": "English",
    "correction_error": null,
    "insertion_error": null
  }
}
```

Raw upload version, also verified:

```bash
curl -sS -X POST 'http://127.0.0.1:47832/transcribe?insert=false' \
  -H 'Content-Type: audio/wav' \
  --data-binary '@/tmp/dictation-http-say-test.wav'
```

## Python client example

```python
import json
import urllib.request

BASE_URL = "http://127.0.0.1:47832"

payload = {
    "path": "/tmp/dictation-http-say-test.wav",
    "insert": False,
}
req = urllib.request.Request(
    f"{BASE_URL}/transcribe",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=180) as resp:
    data = json.loads(resp.read().decode("utf-8"))

if not data["ok"]:
    raise RuntimeError(data["error"])

print(data["result"]["corrected_text"])
```

With auth token:

```python
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer replace-with-long-random-token",
}
```

## JavaScript / Node client example

```js
const fs = require("node:fs");

const baseUrl = "http://127.0.0.1:47832";

async function transcribePath(path) {
  const response = await fetch(`${baseUrl}/transcribe`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path, insert: false }),
  });
  const data = await response.json();
  if (!data.ok) throw new Error(data.error);
  return data.result.corrected_text;
}

async function transcribeBytes(path) {
  const response = await fetch(`${baseUrl}/transcribe?insert=false`, {
    method: "POST",
    headers: { "Content-Type": "audio/wav" },
    body: fs.readFileSync(path),
  });
  const data = await response.json();
  if (!data.ok) throw new Error(data.error);
  return data.result.corrected_text;
}
```

## Operational notes

- Use `/transcribe` for text-only integration.
- Use `/dictate/audio` or `/record/stop` with `insert=true` only when you want the Mac service to paste into the focused app.
- Audio preprocessing is currently configured to use `ffmpeg` and normalize to 16 kHz mono WAV before ASR.
- Raw uploaded audio and intermediate ffmpeg-normalized files are cleaned up automatically after each request.
- The service logs transcripts because `app.log_transcripts = true`.
- Long ASR requests can take several seconds depending on model and hardware; use HTTP client timeouts of at least 120–180 seconds.
- Check live state with:

```bash
curl -sS http://127.0.0.1:47832/state
```
