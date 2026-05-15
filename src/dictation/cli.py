from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dictation.app import run_app
from dictation.asr.mlx_whisper import MockTranscriber
from dictation.audio.formats import generate_sine_wave_wav
from dictation.audio.noop import NoopAudioPreprocessor
from dictation.audio.recorder import SoundDeviceRecorder
from dictation.config import Config, default_config_path, load_config, to_toml, write_default_config
from dictation.context.noop import NoopContextCollector
from dictation.correction.llm_client import create_corrector
from dictation.correction.noop import NoopCorrector
from dictation.logging import configure_logging
from dictation.macos.accessibility import is_accessibility_trusted
from dictation.macos.permissions import run_permission_checks
from dictation.server.app import run_server
from dictation.service.pipeline import DictationPipeline


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        args = parser.parse_args(["run"] + (argv or []))
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        return 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dictation", description="Local-first macOS dictation")
    parser.add_argument("--config", type=Path, default=None, help="config path (default ~/.config/dictation/config.toml)")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="run hotkey listener and local service")
    run.add_argument("--no-server", action="store_true", help="disable HTTP server for this run")
    run.add_argument("--no-hotkey", action="store_true", help="disable hotkey listener for this run")
    run.set_defaults(func=cmd_run)

    serve = sub.add_parser("serve", help="run only local HTTP service")
    serve.set_defaults(func=cmd_serve)

    transcribe = sub.add_parser("transcribe", help="transcribe audio file")
    transcribe.add_argument("file", type=Path)
    transcribe.add_argument("--insert", action="store_true", help="insert corrected result")
    transcribe.add_argument("--json", action="store_true", help="print JSON result")
    transcribe.add_argument("--mock", action="store_true", help="use deterministic mock ASR")
    transcribe.set_defaults(func=cmd_transcribe)

    correct = sub.add_parser("correct", help="correct raw text through configured corrector")
    correct.add_argument("text", nargs="+", help="text to correct")
    correct.add_argument("--insert", action="store_true", help="insert corrected text")
    correct.add_argument("--json", action="store_true", help="print JSON result")
    correct.set_defaults(func=cmd_correct)

    once = sub.add_parser("once", help="record once, transcribe, correct, and paste")
    once.add_argument("--seconds", type=float, default=5.0, help="recording duration in seconds")
    once.add_argument("--no-insert", action="store_true", help="do not paste result")
    once.add_argument("--json", action="store_true", help="print JSON result")
    once.set_defaults(func=cmd_once)

    gen = sub.add_parser("generate-sample", help="generate a fake WAV file for smoke tests")
    gen.add_argument("path", type=Path)
    gen.add_argument("--seconds", type=float, default=1.0)
    gen.set_defaults(func=cmd_generate_sample)

    doctor = sub.add_parser("doctor", help="check dependencies and macOS permissions")
    doctor.add_argument("--prompt-accessibility", action="store_true", help="ask macOS to show the Accessibility permission prompt")
    doctor.set_defaults(func=cmd_doctor)

    config = sub.add_parser("config", help="config commands")
    config_sub = config.add_subparsers(dest="config_command", required=True)
    init = config_sub.add_parser("init", help="create default config")
    init.add_argument("--overwrite", action="store_true")
    init.set_defaults(func=cmd_config_init)
    path = config_sub.add_parser("path", help="print config path")
    path.set_defaults(func=cmd_config_path)
    show = config_sub.add_parser("show", help="print loaded config")
    show.set_defaults(func=cmd_config_show)
    use_asr = config_sub.add_parser("use-asr", help="switch ASR provider in the config file")
    use_asr.add_argument("provider", choices=["mlx-whisper", "mlx-qwen3-asr", "qwen3-asr", "qwen3", "mock"])
    use_asr.add_argument("--model", default=None, help="model id/path for the selected provider")
    use_asr.set_defaults(func=cmd_config_use_asr)

    return parser


def _load(args: argparse.Namespace) -> Config:
    cfg = load_config(args.config)
    configure_logging(cfg.app.log_level)
    return cfg


def cmd_run(args: argparse.Namespace) -> int:
    cfg = _load(args)
    run_app(cfg, enable_server=not args.no_server, enable_hotkey=not args.no_hotkey)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    cfg = _load(args)
    run_server(cfg)
    return 0


def cmd_transcribe(args: argparse.Namespace) -> int:
    cfg = _load(args)
    audio_path = args.file.expanduser()
    if not audio_path.exists():
        raise FileNotFoundError(audio_path)
    pipeline = build_transcribe_pipeline(cfg, use_mock=args.mock)
    pipeline.warm_up()
    result = pipeline.process_audio(audio_path, insert=args.insert)
    _print_result(result.to_dict(), json_output=args.json, text_key="corrected_text")
    return 0


def cmd_correct(args: argparse.Namespace) -> int:
    cfg = _load(args)
    text = " ".join(args.text)
    pipeline = DictationPipeline(cfg, transcriber=MockTranscriber(), corrector=create_corrector(cfg.correction))
    result = pipeline.process_text(text, insert=args.insert)
    _print_result(result.to_dict(), json_output=args.json, text_key="corrected_text")
    return 0


def cmd_once(args: argparse.Namespace) -> int:
    cfg = _load(args)
    pipeline = DictationPipeline(cfg)
    pipeline.warm_up()
    recorder = SoundDeviceRecorder(cfg.audio)
    audio_path = recorder.record_for_duration(args.seconds)
    result = pipeline.process_audio(audio_path, insert=not args.no_insert, delete_input_audio=True)
    _print_result(result.to_dict(), json_output=args.json, text_key="corrected_text")
    return 0


def cmd_generate_sample(args: argparse.Namespace) -> int:
    path = generate_sine_wave_wav(args.path, seconds=args.seconds)
    print(path)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if args.prompt_accessibility:
        prompted = is_accessibility_trusted(prompt=True)
        print(f"accessibility prompt requested; trusted={prompted}")
    print(f"config: {args.config or default_config_path()}")
    print(
        "audio: ffmpeg_preprocess="
        f"{cfg.audio.preprocess_with_ffmpeg} ffmpeg={cfg.audio.ffmpeg_path} "
        f"target={cfg.audio.ffmpeg_sample_rate}Hz/{cfg.audio.ffmpeg_channels}ch"
    )
    print(
        "asr: "
        f"provider={cfg.asr.provider} model={cfg.asr.model} preload={cfg.asr.preload_model} "
        f"language={cfg.asr.language} temperature={cfg.asr.temperature} "
        f"context_mode={cfg.asr.asr_context_mode} bias_terms={bool(cfg.asr.manual_bias_terms)}"
    )
    print(
        "feedback: "
        f"enabled={cfg.feedback.enabled} start={cfg.feedback.start_sound} stop={cfg.feedback.stop_sound} "
        f"volume={cfg.feedback.volume} async={cfg.feedback.async_playback}"
    )
    print(
        "insertion: "
        f"method={cfg.insertion.method} backend={cfg.insertion.paste_backend} "
        f"restore_delay_ms={cfg.insertion.restore_delay_ms} "
        f"keep_clipboard_on_failure={cfg.insertion.keep_clipboard_on_paste_failure}"
    )
    if cfg.server.host not in {"127.0.0.1", "localhost", "::1"}:
        print(f"server: LAN bind {cfg.server.host}:{cfg.server.port} allow_lan={cfg.server.allow_lan}")
    checks = run_permission_checks()
    failed = False
    for check in checks:
        if check.ok is True:
            mark = "OK"
        elif check.ok is False:
            mark = "FAIL"
            failed = True
        else:
            mark = "WARN"
        print(f"{mark:4} {check.name:16} {check.detail}")
    if cfg.correction.enabled:
        import os

        if os.environ.get(cfg.correction.api_key_env):
            print(f"OK   {cfg.correction.api_key_env:16} set")
        else:
            print(f"WARN {cfg.correction.api_key_env:16} not set; correction will fall back/fail")
    return 1 if failed else 0


def cmd_config_init(args: argparse.Namespace) -> int:
    path = write_default_config(args.config, overwrite=args.overwrite)
    print(path)
    return 0


def cmd_config_path(args: argparse.Namespace) -> int:
    print(args.config or default_config_path())
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    cfg = _load(args)
    sys.stdout.write(to_toml(cfg))
    return 0


def cmd_config_use_asr(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    provider = "mlx-qwen3-asr" if args.provider in {"qwen3", "qwen3-asr"} else args.provider
    cfg.asr.provider = provider
    if args.model:
        cfg.asr.model = args.model
    elif provider == "mlx-qwen3-asr" and cfg.asr.model.startswith("mlx-community/whisper"):
        cfg.asr.model = "Qwen/Qwen3-ASR-0.6B"
    elif provider == "mlx-whisper" and cfg.asr.model.startswith("Qwen/"):
        cfg.asr.model = "mlx-community/whisper-large-v3-turbo"
    cfg.validate()
    path = args.config or default_config_path()
    Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    Path(path).expanduser().write_text(to_toml(cfg), encoding="utf-8")
    print(f"ASR provider set: provider={cfg.asr.provider} model={cfg.asr.model}")
    print(path)
    return 0


def build_transcribe_pipeline(cfg: Config, *, use_mock: bool) -> DictationPipeline:
    if not use_mock:
        return DictationPipeline(cfg)
    return DictationPipeline(
        cfg,
        transcriber=MockTranscriber(),
        corrector=NoopCorrector(),
        context_collector=NoopContextCollector(),
        audio_preprocessor=NoopAudioPreprocessor(),
    )


def _print_result(data: dict[str, object], *, json_output: bool, text_key: str) -> None:
    if json_output:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(data.get(text_key, ""))


if __name__ == "__main__":
    raise SystemExit(main())
