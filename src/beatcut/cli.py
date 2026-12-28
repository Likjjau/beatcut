"""beatcut command line interface."""
from __future__ import annotations

import argparse
import json
import sys

from .audio import decode_audio
from .beats import track_beats
from .cutter import plan_cuts, plan_montage, render_montage, split_on_beats


def _grid(args):
    samples, sr = decode_audio(args.audio)
    return track_beats(samples, sr, bpm=args.bpm)


def cmd_analyze(args) -> int:
    grid = _grid(args)
    data = {"bpm": grid.bpm, "confidence": grid.confidence,
            "beat_count": len(grid.beats), "beats": grid.beats}
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print(f"BPM: {grid.bpm}  beats: {len(grid.beats)}  "
              f"confidence: {grid.confidence}")
        print("first beats:", ", ".join(f"{b:.2f}s" for b in grid.beats[:8]))
    return 0


def cmd_plan(args) -> int:
    grid = _grid(args)
    cuts = plan_cuts(grid, every=args.every, max_duration=args.max_duration,
                     start=args.start)
    print(json.dumps({"bpm": grid.bpm, "every": args.every,
                      "cuts": cuts}, indent=2))
    return 0


def cmd_montage(args) -> int:
    grid = _grid(args)
    segments = plan_montage(args.clips, grid,
                            beats_per_clip=args.beats_per_clip,
                            max_duration=args.max_duration,
                            start=args.start)
    print(f"BPM {grid.bpm}: {len(segments)} segments, "
          f"{sum(s.duration for s in segments):.2f}s total")
    render_montage(segments, args.audio, args.output,
                   width=args.width, height=args.height)
    print(f"wrote {args.output}")
    return 0


def cmd_split(args) -> int:
    grid = _grid(args)
    cuts = plan_cuts(grid, every=args.every, max_duration=args.max_duration,
                     start=args.start)
    paths = split_on_beats(args.video, cuts, args.out_dir)
    print(f"BPM {grid.bpm}: wrote {len(paths)} segments to {args.out_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="beatcut",
        description="Beat-synced video cutter: detect beats, cut on them.")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--audio", required=True, help="music file (any ffmpeg format)")
        sp.add_argument("--bpm", type=float, default=None,
                        help="override detected BPM")

    sp = sub.add_parser("analyze", help="detect BPM and beat timestamps")
    common(sp); sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_analyze)

    def window(sp):
        sp.add_argument("--start", type=float, default=0.0,
                        help="only cut at/after this time in the music "
                             "(seconds, e.g. the drop)")
        sp.add_argument("--max-duration", type=float, default=None,
                        help="absolute music timestamp to stop at "
                             "(seconds; with --start 16.9 use 51.9 "
                             "for a 35s edit)")

    sp = sub.add_parser("plan", help="print cut timestamps as JSON")
    common(sp); window(sp)
    sp.add_argument("--every", type=int, default=4, help="cut every N beats")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("montage", help="cut clips to the beat over the music")
    common(sp)
    sp.add_argument("clips", nargs="+", help="input video clips (cycled if needed)")
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--beats-per-clip", type=int, default=2)
    window(sp)
    sp.add_argument("--width", type=int, default=None)
    sp.add_argument("--height", type=int, default=None)
    sp.set_defaults(func=cmd_montage)

    sp = sub.add_parser("split", help="split one video at beat timestamps")
    common(sp)
    sp.add_argument("video")
    sp.add_argument("--out-dir", required=True)
    sp.add_argument("--every", type=int, default=4)
    window(sp)
    sp.set_defaults(func=cmd_split)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
