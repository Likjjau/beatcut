"""Cut planning + ffmpeg rendering of beat-synced edits."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .audio import probe_duration, probe_video_size, require_ffmpeg
from .beats import BeatGrid


@dataclass
class Segment:
    source: str
    start: float        # seconds into source
    duration: float
    timeline_start: float  # seconds into the output / music


def plan_montage(clips: list[str], grid: BeatGrid, beats_per_clip: int = 2,
                 max_duration: float | None = None,
                 clip_starts: list[float] | None = None) -> list[Segment]:
    """Assign each clip a span of `beats_per_clip` beats on the grid.

    Clips cycle if there are more beat spans than clips. A clip shorter
    than its span is used whole (its span shrinks to the clip length is
    NOT done silently: rendering loops the clip to fill the span).
    """
    cuts = grid.every(beats_per_clip)
    if len(cuts) < 2:
        raise ValueError("not enough beats to plan a montage")
    segments: list[Segment] = []
    for i in range(len(cuts) - 1):
        start_t, end_t = cuts[i], cuts[i + 1]
        if max_duration is not None and start_t >= max_duration:
            break
        if max_duration is not None:
            end_t = min(end_t, max_duration)
        src = clips[i % len(clips)]
        src_start = clip_starts[i % len(clips)] if clip_starts else 0.0
        segments.append(Segment(src, src_start, round(end_t - start_t, 4),
                                round(start_t, 4)))
    return segments


def plan_cuts(grid: BeatGrid, every: int = 4,
              max_duration: float | None = None) -> list[float]:
    """Cut timestamps (every N beats), optionally capped."""
    cuts = grid.every(every)
    if max_duration is not None:
        cuts = [c for c in cuts if c <= max_duration]
    return cuts


def render_montage(segments: list[Segment], music: str, output: str,
                   width: int | None = None, height: int | None = None,
                   fps: int = 30) -> Path:
    """Render segments back-to-back with `music` as the soundtrack.

    Each segment is scaled/padded to a common canvas (default: first
    clip's size) and looped if shorter than its beat span. The music is
    trimmed to the total segment duration, starting at the first
    segment's timeline position so cuts stay on the beat.
    """
    require_ffmpeg()
    if not segments:
        raise ValueError("no segments to render")
    if width is None or height is None:
        width, height = probe_video_size(segments[0].source)
    total = sum(s.duration for s in segments)
    music_start = segments[0].timeline_start

    inputs: list[str] = []
    filters: list[str] = []
    for i, seg in enumerate(segments):
        inputs += ["-stream_loop", "-1", "-ss", str(seg.start),
                   "-t", str(seg.duration), "-i", seg.source]
        filters.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},"
            f"setsar=1,format=yuv420p[v{i}]")
    inputs += ["-ss", str(music_start), "-t", str(total), "-i", music]
    concat_in = "".join(f"[v{i}]" for i in range(len(segments)))
    filters.append(f"{concat_in}concat=n={len(segments)}:v=1:a=0[vout]")

    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-map", f"{len(segments)}:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-c:a", "aac", "-b:a", "192k", "-shortest", output]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return Path(output)


def split_on_beats(video: str, cuts: list[float], out_dir: str) -> list[Path]:
    """Split one video into segment files at the given timestamps."""
    require_ffmpeg()
    duration = probe_duration(video)
    bounds = [0.0] + [c for c in cuts if 0 < c < duration] + [duration]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for i in range(len(bounds) - 1):
        p = out / f"segment_{i:03d}.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", str(bounds[i]),
             "-t", str(bounds[i + 1] - bounds[i]), "-i", video,
             "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-c:a", "aac", str(p)],
            check=True, capture_output=True, text=True)
        paths.append(p)
    return paths
