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


def decode_audio(path: str | Path, sr: int = SR) -> tuple[np.ndarray, int]:
    """Decode any ffmpeg-readable audio/video file to mono float64 samples."""
    require_ffmpeg()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path),
             "-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16",
             str(tmp_path)],
            check=True, capture_output=True, text=True)
        with wave.open(str(tmp_path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768.0
        return samples, rate
    finally:
        tmp_path.unlink(missing_ok=True)


def probe_duration(path: str | Path) -> float:
    require_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True)
    return float(out.stdout.strip())


def probe_video_size(path: str | Path) -> tuple[int, int]:
    require_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True)
    w, h = out.stdout.strip().split(",")[:2]
    return int(w), int(h)
