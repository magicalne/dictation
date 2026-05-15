#!/usr/bin/env bash
set -euo pipefail
uv sync --extra test
printf '\nDevelopment environment ready. For full macOS runtime support, run:\n  uv sync --extra all\n'
