import json
import subprocess
from pathlib import Path


class PipelineError(RuntimeError):
    pass


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(args, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise PipelineError(f"Executable not found: {args[0]}") from exc
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip() or "unknown error"
        raise PipelineError(f"{args[0]} failed: {message}")
    return result


def probe(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise PipelineError(f"Video not found: {path}")
    result = _run([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path),
    ])
    return json.loads(result.stdout)


def _paths(input_path: str | Path, output_path: str | Path) -> tuple[Path, Path]:
    source = Path(input_path)
    output = Path(output_path)
    if not source.is_file():
        raise PipelineError(f"Video not found: {source}")
    if source.resolve() == output.resolve():
        raise PipelineError("Input and output must be different files")
    if output.exists():
        raise PipelineError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    return source, output


def prepare_video(input_path: str | Path, output_path: str | Path,
                  fps: int = 60, crf: int = 16) -> None:
    source, output = _paths(input_path, output_path)
    video_filter = (
        "scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
        f"fps={fps},setsar=1,format=yuv420p"
    )
    _run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-n",
        "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", video_filter, "-c:v", "libx264", "-preset", "slow",
        "-crf", str(crf), "-maxrate", "20M", "-bufsize", "40M",
        "-profile:v", "high", "-level:v", "4.2",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(output),
    ])


def patch_video(method: str, input_path: str | Path, output_path: str | Path,
                multiplier: int = 10) -> None:
    source, output = _paths(input_path, output_path)
    common = ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy"]
    if method == "editing-news":
        args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-n",
                "-i", str(source), *common, "-movflags", "-faststart", str(output)]
    elif method == "fps":
        args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-n",
                "-itsscale", "2", "-i", str(source), *common,
                "-movflags", "+faststart", str(output)]
    elif method == "ghost":
        if not 2 <= multiplier <= 20:
            raise PipelineError("Ghost multiplier must be between 2 and 20")
        try:
            from tiktok_quality import transform
        except ImportError as exc:
            raise PipelineError("Install the project dependencies to use the ghost method") from exc
        try:
            transform(str(source), str(output), multiplier=multiplier, verbose=False)
        except SystemExit as exc:
            output.unlink(missing_ok=True)
            raise PipelineError("Ghost patch rejected this MP4; use a standard H.264 file") from exc
        except Exception as exc:
            output.unlink(missing_ok=True)
            raise PipelineError(f"Ghost patch failed: {exc}") from exc
        return
    else:
        raise PipelineError(f"Unknown patch method: {method}")
    _run(args)
