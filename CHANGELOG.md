# Changelog

## 0.2.0

- **`--start` / `start=`**: begin a montage, plan or split at the first
  cut at or after a given time in the music — e.g. start on the drop
  instead of the intro. Bar alignment is preserved (cuts still come
  from the full beat grid) and the rendered music stays aligned with
  the cuts. `--max-duration` remains an absolute music timestamp, so a
  35s edit from a 16.9s drop is `--start 16.9 --max-duration 51.9`.
  从 drop 处开始切：`--start 16.9 --max-duration 51.9` 即 35 秒成片。
- Odd canvas dimensions are rounded down to even instead of failing in
  libx264/yuv420p (a 721px-wide clip, or `--width 721`, now renders).
- `split` accepts unsorted/duplicate cut timestamps and videos with no
  audio stream.
- Friendly errors instead of tracebacks: missing input files, files
  with no audio/video stream, and ffmpeg failures now print
  `error: ...` with ffmpeg's own reason and exit 1.
- Input validation: non-positive `--bpm`, empty clip list, mismatched
  `clip_starts`, `--max-duration` not after `--start`, and similar
  mistakes raise clear `ValueError`s instead of `ZeroDivisionError` or
  silently empty plans.

## 0.1.0

- Initial release: spectral-flux onset envelope, autocorrelation tempo
  (60–200 BPM) with octave correction, phase-searched beat grid, and
  `analyze` / `plan` / `montage` / `split` CLI commands rendering via
  ffmpeg. numpy is the only dependency.
