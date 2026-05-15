from __future__ import annotations

import os
import tomllib
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Mapping, TypeVar, get_type_hints

_SHORTCUT_TOKEN_ALIASES = {
    "cmd": "command",
    "command": "command",
    "⌘": "command",
    "control": "ctrl",
    "ctl": "ctrl",
    "option": "alt",
    "opt": "alt",
    "escape": "esc",
    "return": "enter",
}

_HOTKEY_MODES = {"toggle"}
_ASR_PROVIDER_ALIASES = {"qwen3": "mlx-qwen3-asr", "qwen3-asr": "mlx-qwen3-asr"}
_ASR_PROVIDERS = {"mlx-whisper", "mlx-qwen3-asr", "mock"}
_CORRECTION_PROVIDERS = {"openai-compatible", "noop", "none"}
_INSERTION_METHODS = {"clipboard_paste", "keystrokes"}
_PASTE_BACKENDS = {"applescript", "quartz"}

CONFIG_ENV = "DICTATION_CONFIG"
DEFAULT_CONFIG_PATH = Path("~/.config/dictation/config.toml").expanduser()


@dataclass(slots=True)
class AppConfig:
    log_level: str = "info"
    start_on_login: bool = False
    log_transcripts: bool = True


@dataclass(slots=True)
class HotkeyConfig:
    enabled: bool = True
    trigger: str = "left_command,left_command"
    max_interval_ms: int = 350
    mode: str = "toggle"


@dataclass(slots=True)
class AudioConfig:
    input_device: str = "default"
    sample_rate: int = 16000
    channels: int = 1
    format: str = "wav"
    max_record_seconds: int = 300
    silence_detection: bool = True
    silence_rms_threshold: float = 0.0001
    silence_peak_threshold: float = 0.001
    preprocess_with_ffmpeg: bool = True
    ffmpeg_path: str = "ffmpeg"
    ffmpeg_sample_rate: int = 16000
    ffmpeg_channels: int = 1
    ffmpeg_extra_args: str = ""


@dataclass(slots=True)
class ASRConfig:
    provider: str = "mlx-whisper"  # mlx-whisper, mlx-qwen3-asr, or mock
    model: str = "mlx-community/whisper-large-v3-turbo"
    preload_model: bool = True
    language: str = "en"
    task: str = "transcribe"
    dtype: str = "float16"
    temperature: str = "0.0"
    condition_on_previous_text: bool = False
    initial_prompt: str = ""
    manual_bias_terms: str = ""
    asr_context_mode: str = "provider_default"  # off, provider_default, glossary, legacy_sentence
    max_context_prompt_chars: int = 300
    max_bias_terms: int = 20
    include_selection_in_asr_context: bool = False
    include_clipboard_in_asr_context: bool = False
    word_timestamps: bool = False
    verbose: bool = False
    compression_ratio_threshold: float = 2.4
    logprob_threshold: float = -1.0
    no_speech_threshold: float = 0.6
    hallucination_silence_threshold: float = 0.0
    return_timestamps: bool = False
    return_chunks: bool = False
    max_new_tokens: int = 0
    draft_model: str = ""
    num_draft_tokens: int = 4


@dataclass(slots=True)
class CorrectionConfig:
    enabled: bool = True
    provider: str = "openai-compatible"
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-flash"
    api_key_env: str = "DICTATION_LLM_API_KEY"
    timeout_seconds: int = 15


@dataclass(slots=True)
class ContextConfig:
    enabled: bool = True
    include_focused_app: bool = True
    include_window_title: bool = True
    include_selected_text: bool = False
    include_clipboard: bool = False


@dataclass(slots=True)
class FeedbackConfig:
    enabled: bool = True
    start_sound: str = "/System/Library/Sounds/Glass.aiff"
    stop_sound: str = "/System/Library/Sounds/Pop.aiff"
    error_sound: str = "/System/Library/Sounds/Basso.aiff"
    volume: float = 0.5
    async_playback: bool = True


@dataclass(slots=True)
class InsertionConfig:
    method: str = "clipboard_paste"
    restore_clipboard: bool = True
    paste_shortcut: str = "cmd+v"
    paste_backend: str = "applescript"
    typing_interval_ms: int = 0
    pre_paste_delay_ms: int = 80
    restore_delay_ms: int = 1200
    verify_clipboard: bool = True
    prompt_for_accessibility: bool = True
    keep_clipboard_on_paste_failure: bool = True


@dataclass(slots=True)
class ServerConfig:
    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 47832
    allow_lan: bool = False
    auth_token_env: str = "DICTATION_SERVER_TOKEN"


@dataclass(slots=True)
class ErrorHandlingConfig:
    insert_raw_on_correction_failure: bool = True
    ignore_insertion_failure: bool = True
    notify_on_error: bool = True


@dataclass(slots=True)
class Config:
    app: AppConfig = field(default_factory=AppConfig)
    hotkey: HotkeyConfig = field(default_factory=HotkeyConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    asr: ASRConfig = field(default_factory=ASRConfig)
    correction: CorrectionConfig = field(default_factory=CorrectionConfig)
    context: ContextConfig = field(default_factory=ContextConfig)
    feedback: FeedbackConfig = field(default_factory=FeedbackConfig)
    insertion: InsertionConfig = field(default_factory=InsertionConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    error_handling: ErrorHandlingConfig = field(default_factory=ErrorHandlingConfig)

    def validate(self) -> None:
        self.hotkey.mode = self.hotkey.mode.strip().lower().replace("-", "_")
        if self.hotkey.mode not in _HOTKEY_MODES:
            raise ValueError(f"hotkey.mode must be one of {sorted(_HOTKEY_MODES)}")
        if self.hotkey.max_interval_ms <= 0:
            raise ValueError("hotkey.max_interval_ms must be positive")
        if self.audio.sample_rate <= 0:
            raise ValueError("audio.sample_rate must be positive")
        if self.audio.channels <= 0:
            raise ValueError("audio.channels must be positive")
        if self.audio.max_record_seconds <= 0:
            raise ValueError("audio.max_record_seconds must be positive")
        if self.audio.ffmpeg_sample_rate <= 0:
            raise ValueError("audio.ffmpeg_sample_rate must be positive")
        if self.audio.ffmpeg_channels <= 0:
            raise ValueError("audio.ffmpeg_channels must be positive")
        if self.audio.silence_rms_threshold < 0 or self.audio.silence_peak_threshold < 0:
            raise ValueError("audio silence thresholds must be non-negative")
        provider = self.asr.provider.strip().lower()
        self.asr.provider = _ASR_PROVIDER_ALIASES.get(provider, provider)
        if self.asr.provider not in _ASR_PROVIDERS:
            raise ValueError(f"Unsupported asr.provider: {self.asr.provider}")
        if self.asr.max_context_prompt_chars < 0:
            raise ValueError("asr.max_context_prompt_chars must be non-negative")
        if self.asr.max_bias_terms < 0:
            raise ValueError("asr.max_bias_terms must be non-negative")
        self.asr.asr_context_mode = self.asr.asr_context_mode.strip().lower().replace("-", "_")
        if self.asr.asr_context_mode not in {"off", "provider_default", "glossary", "legacy_sentence"}:
            raise ValueError("asr.asr_context_mode must be off, provider_default, glossary, or legacy_sentence")
        if self.feedback.volume < 0:
            raise ValueError("feedback.volume must be non-negative")
        self.correction.provider = self.correction.provider.strip().lower()
        if self.correction.provider not in _CORRECTION_PROVIDERS:
            raise ValueError(f"Unsupported correction.provider: {self.correction.provider}")
        self.insertion.method = self.insertion.method.strip().lower()
        if self.insertion.method not in _INSERTION_METHODS:
            raise ValueError(f"Unsupported insertion.method: {self.insertion.method}")
        self.insertion.paste_backend = self.insertion.paste_backend.strip().lower()
        if self.insertion.paste_backend not in _PASTE_BACKENDS:
            raise ValueError("insertion.paste_backend must be applescript or quartz")
        _validate_shortcut(self.insertion.paste_shortcut)
        if self.insertion.pre_paste_delay_ms < 0 or self.insertion.restore_delay_ms < 0:
            raise ValueError("insertion paste delays must be non-negative")
        if self.correction.timeout_seconds <= 0:
            raise ValueError("correction.timeout_seconds must be positive")
        if not (1 <= int(self.server.port) <= 65535):
            raise ValueError("server.port must be between 1 and 65535")
        if self.server.allow_lan and self.server.host in {"127.0.0.1", "localhost", "::1"}:
            # This is safe and allowed; LAN simply will not be reachable.
            return
        if not self.server.allow_lan and self.server.host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("server.allow_lan must be true when binding outside localhost")


T = TypeVar("T")


def default_config_path() -> Path:
    override = os.environ.get(CONFIG_ENV)
    return Path(override).expanduser() if override else DEFAULT_CONFIG_PATH


def load_config(path: Path | str | None = None, *, create: bool = True) -> Config:
    config_path = Path(path).expanduser() if path else default_config_path()
    if not config_path.exists():
        if create:
            write_default_config(config_path)
        else:
            cfg = Config()
            cfg.validate()
            return cfg

    with config_path.open("rb") as fh:
        data = tomllib.load(fh)
    _migrate_legacy_config_data(data)

    cfg = _dataclass_from_mapping(Config, data)
    cfg.validate()
    return cfg


def write_default_config(path: Path | str | None = None, *, overwrite: bool = False) -> Path:
    config_path = Path(path).expanduser() if path else default_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if config_path.exists() and not overwrite:
        return config_path
    config_path.write_text(to_toml(Config()), encoding="utf-8")
    return config_path


def to_toml(config: Config) -> str:
    data = asdict(config)
    lines: list[str] = []
    for section, values in data.items():
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{key} = {_toml_value(value)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if value is None:
        return '""'
    raise TypeError(f"Unsupported TOML value: {value!r}")


def _validate_shortcut(shortcut: str) -> tuple[set[str], str]:
    parts = [_normalize_shortcut_token(part) for part in shortcut.split("+") if part.strip()]
    if not parts:
        raise ValueError("insertion.paste_shortcut must not be empty")
    key = parts[-1]
    modifiers = set(parts[:-1])
    supported_modifiers = {"command", "ctrl", "alt", "shift"}
    unsupported_modifiers = modifiers - supported_modifiers
    if unsupported_modifiers:
        raise ValueError(f"Unsupported insertion.paste_shortcut modifier(s): {sorted(unsupported_modifiers)}")
    if len(key) > 1 and key not in {"enter", "tab", "space", "delete", "esc", "left", "right", "down", "up"}:
        raise ValueError(f"Unsupported insertion.paste_shortcut key: {key}")
    return modifiers, key


def _normalize_shortcut_token(token: str) -> str:
    normalized = token.strip().lower().replace("-", "_").replace(" ", "_")
    if not normalized:
        raise ValueError("empty shortcut token")
    return _SHORTCUT_TOKEN_ALIASES.get(normalized, normalized)


def _migrate_legacy_config_data(data: dict[str, Any]) -> None:
    """Apply safe default migrations for pre-tuning config files.

    Existing config files generated before whisper/paste tuning contained
    `language = "auto"` and a very short clipboard restore delay. Treat those
    old defaults as defaults, not as user intent, when the new tuning keys are
    absent.
    """

    asr = data.get("asr")
    if isinstance(asr, dict):
        old_instruction_prompt = "The speaker is dictating in English. Transcribe as natural English text. Do not translate to Chinese."
        if asr.get("initial_prompt") == old_instruction_prompt:
            asr["initial_prompt"] = ""
        if asr.get("language", "auto") == "auto":
            asr["language"] = "en"
    insertion = data.get("insertion")
    if isinstance(insertion, dict):
        if "paste_backend" not in insertion and insertion.get("restore_delay_ms") == 250:
            insertion["restore_delay_ms"] = 1200


def _dataclass_from_mapping(cls: type[T], data: Mapping[str, Any]) -> T:
    if not is_dataclass(cls):
        raise TypeError(f"{cls} is not a dataclass")
    hints = get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    for f in fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        field_type = hints.get(f.name, f.type)
        if is_dataclass(field_type) and isinstance(value, Mapping):
            kwargs[f.name] = _dataclass_from_mapping(field_type, value)
        else:
            kwargs[f.name] = value
    return cls(**kwargs)  # type: ignore[arg-type]
