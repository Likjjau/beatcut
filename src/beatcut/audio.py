"""Audio decoding via ffmpeg -> mono float samples (no audio deps)."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 22050


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"{tool} not found on PATH; install ffmpeg first")


def require_input(path: str | Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"input file not found: {path}")
    return p


def run_ffmpeg(cmd: list[str], what: str) -> subprocess.CompletedProcess:
    """Run ffmpeg/ffprobe, turning failures into a readable RuntimeError.

    The last line of stderr is included (that is where ffmpeg puts the
    actual reason, e.g. "Invalid data found when processing input")
    instead of leaking a CalledProcessError traceback to CLI users.
    """
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or "").strip().splitlines()
        reason = detail[-1] if detail else f"exit code {e.returncode}"
        raise RuntimeError(f"{what} failed: {reason}") from None


def decode_audio(path: str | Path, sr: int = SR) -> tuple[np.ndarray, int]:
    """Decode any ffmpeg-readable audio/video file to mono float64 samples."""
    require_ffmpeg()
    require_input(path)
    if sr <= 0:
        raise ValueError("sr must be > 0")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        run_ffmpeg(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path),
             "-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16",
             str(tmp_path)],
            f"decoding audio from {path}")
        with wave.open(str(tmp_path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768.0
        if len(samples) == 0:
            raise ValueError(f"no audio stream found in {path}")
        return samples, rate
    finally:
        tmp_path.unlink(missing_ok=True)


def _probe(path: str | Path, entries: str, stream: str | None = None) -> str:
    require_ffmpeg()
    require_input(path)
    cmd = ["ffprobe", "-v", "error"]
    if stream is not None:
        cmd += ["-select_streams", stream]
    cmd += ["-show_entries", entries, "-of", "csv=p=0", str(path)]
    return run_ffmpeg(cmd, f"probing {path}").stdout.strip()


def probe_duration(path: str | Path) -> float:
    out = _probe(path, "format=duration")
    try:
        return float(out)
    except ValueError:
        raise RuntimeError(f"could not read duration of {path}") from None


def probe_video_size(path: str | Path) -> tuple[int, int]:
    out = _probe(path, "stream=width,height", stream="v:0")
    try:
        w, h = out.split(",")[:2]
        return int(w), int(h)
    except ValueError:
        raise RuntimeError(f"no video stream found in {path}") from None


def probe_has_audio(path: str | Path) -> bool:
    """True if the file has at least one audio stream."""
    return bool(_probe(path, "stream=index", stream="a:0"))
