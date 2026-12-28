"""Cut planning + ffmpeg rendering of beat-synced edits."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from .audio import (probe_duration, probe_has_audio, probe_video_size,
                    require_ffmpeg, require_input, run_ffmpeg)
from .beats import BeatGrid

# A cut this close to `start` counts as being at `start`, so passing the
# exact drop timestamp does not skip the beat that lands on it.
_EPS = 1e-6


@dataclass
class Segment:
    source: str
    start: float        # seconds into source
    duration: float
    timeline_start: float  # seconds into the output / music


def _check_window(start: float, max_duration: float | None) -> None:
    if not (math.isfinite(start) and start >= 0):
        raise ValueError("start must be >= 0")
    if max_duration is not None and not (
            math.isfinite(max_duration) and max_duration > start):
        raise ValueError("max_duration must be greater than start")


def plan_montage(clips: list[str], grid: BeatGrid, beats_per_clip: int = 2,
                 max_duration: float | None = None, start: float = 0.0,
                 clip_starts: list[float] | None = None) -> list[Segment]:
    """Assign each clip a span of `beats_per_clip` beats on the grid.

    Clips cycle if there are more beat spans than clips. Rendering loops
    a clip that is shorter than its span to fill the span.

    `start` begins the montage at the first cut at or after that time in
    the music (e.g. the drop); bar alignment is preserved because cuts
    still come from the full grid. `max_duration` is an absolute music
    timestamp cap, so a 35s edit from a 16.9s drop is
    start=16.9, max_duration=51.9. Segment timeline_starts stay on the
    music timeline, which is how render_montage keeps the music aligned.
    """
    if not clips:
        raise ValueError("at least one clip is required")
    _check_window(start, max_duration)
    if clip_starts is not None:
        if len(clip_starts) != len(clips):
            raise ValueError("clip_starts must have one entry per clip")
        if any(not math.isfinite(s) or s < 0 for s in clip_starts):
            raise ValueError("clip_starts must all be >= 0")
    cuts = [c for c in grid.every(beats_per_clip) if c >= start - _EPS]
    if len(cuts) < 2:
        raise ValueError(
            "not enough beats at/after start to plan a montage")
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
    if not segments:
        raise ValueError("no beat spans inside [start, max_duration]")
    return segments


def plan_cuts(grid: BeatGrid, every: int = 4,
              max_duration: float | None = None,
              start: float = 0.0) -> list[float]:
    """Cut timestamps (every N beats) at/after `start`, optionally capped.

    `max_duration` is an absolute music timestamp, as in plan_montage.
    """
    _check_window(start, max_duration)
    cuts = [c for c in grid.every(every) if c >= start - _EPS]
    if max_duration is not None:
        cuts = [c for c in cuts if c <= max_duration]
    return cuts


def _even(n: int) -> int:
    """Largest even number <= n (min 2): yuv420p/x264 reject odd sizes."""
    return max(2, n - (n % 2))


def render_montage(segments: list[Segment], music: str, output: str,
                   width: int | None = None, height: int | None = None,
                   fps: int = 30) -> Path:
    """Render segments back-to-back with `music` as the soundtrack.

    Each segment is scaled/padded to a common canvas (default: first
    clip's size; odd dimensions are rounded down to even, which
    libx264/yuv420p requires) and looped if shorter than its beat span.
    The music is trimmed to the total segment duration, starting at the
    first segment's timeline position so cuts stay on the beat.
    """
    require_ffmpeg()
    if not segments:
        raise ValueError("no segments to render")
    if fps <= 0:
        raise ValueError("fps must be > 0")
    for seg in segments:
        require_input(seg.source)
        if seg.start < 0 or seg.duration <= 0:
            raise ValueError(
                f"segment for {seg.source} needs start >= 0 and duration > 0")
    require_input(music)
    if width is None or height is None:
        probed_w, probed_h = probe_video_size(segments[0].source)
        width = probed_w if width is None else width
        height = probed_h if height is None else height
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be > 0")
    width, height = _even(width), _even(height)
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
    run_ffmpeg(cmd, f"rendering {output}")
    return Path(output)


def split_on_beats(video: str, cuts: list[float], out_dir: str) -> list[Path]:
    """Split one video into segment files at the given timestamps.

    Cuts may be unsorted or contain duplicates; they are sorted and
    de-duplicated. Videos without an audio stream split fine (the
    segments simply have no audio track).
    """
    require_ffmpeg()
    duration = probe_duration(video)
    bounds = [0.0]
    for c in sorted(cuts):
        if 0 < c < duration and c - bounds[-1] > 1e-3:
            bounds.append(c)
    if duration - bounds[-1] > 1e-3:
        bounds.append(duration)
    has_audio = probe_has_audio(video)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for i in range(len(bounds) - 1):
        p = out / f"segment_{i:03d}.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(bounds[i]),
               "-t", str(bounds[i + 1] - bounds[i]), "-i", video,
               "-map", "0:v:0"]
        if has_audio:
            cmd += ["-map", "0:a:0"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
        cmd += ["-c:a", "aac"] if has_audio else ["-an"]
        cmd.append(str(p))
        run_ffmpeg(cmd, f"splitting {video} at {bounds[i]}s")
        paths.append(p)
    return paths
