# beatcut

**Beat-synced video cutter** — detect the beats in a song and cut video
exactly on them. Python + ffmpeg, no heavyweight audio dependencies
(numpy only).

**卡点剪辑工具** — 检测音乐节拍，按拍切视频。Python + ffmpeg，
只依赖 numpy，不用装 librosa 那一整套。

Built for beat edits / 卡点混剪: phonk, funk, anime edits, game
montages — anywhere the cut has to land on the drop.

## How it works / 原理

1. **Onset envelope** — positive spectral flux over an STFT
   （频谱通量提取起音包络）
2. **Tempo** — autocorrelation of the envelope, 60–200 BPM, with a
   mild prior around 120 BPM to avoid half/double-tempo errors
   （自相关估 BPM，带先验避免翻倍/减半）
3. **Beat grid** — phase search maximising onset energy on a steady
   grid （相位搜索对齐节拍网格）
4. **Render** — ffmpeg trims/loops each clip to its beat span,
   normalises to a common canvas, concatenates, and lays the music
   underneath starting at the first cut so cuts stay on-beat
   （ffmpeg 按拍裁剪拼接，音乐对齐第一刀）

Designed for steady-tempo music. It is not a rubato/live-recording
beat tracker — if detection is off, `--bpm` overrides the tempo.

## Install / 安装

Requires Python ≥ 3.10 and `ffmpeg`/`ffprobe` on PATH.

```bash
git clone <this-repo>
cd beatcut
pip install -e .
```

## Usage / 用法

```bash
# Detect BPM and beat timestamps / 检测 BPM 和每拍时间
beatcut analyze --audio song.mp3
beatcut analyze --audio song.mp3 --json

# Cut timestamps as JSON (every 4 beats = every bar) / 输出切点
beatcut plan --audio song.mp3 --every 4 --max-duration 35

# Montage: each clip gets N beats, clips cycle if needed / 卡点混剪
beatcut montage --audio song.mp3 --beats-per-clip 2 --max-duration 35 \
    -o edit.mp4 clip1.mp4 clip2.mp4 clip3.mp4

# Start on the drop (16.9s) for a 35s edit / 从 drop 处开始切 35 秒
# (--max-duration is an absolute music timestamp: 16.9 + 35 = 51.9)
beatcut montage --audio song.mp3 --beats-per-clip 2 \
    --start 16.9 --max-duration 51.9 -o edit.mp4 clip1.mp4 clip2.mp4

# Split one long video at beat timestamps / 按拍切分单个视频
beatcut split --audio song.mp3 --every 4 --out-dir segments/ long.mp4
```

Options: `--bpm` overrides detected tempo (e.g. `--bpm 187` for a
track detected at half tempo), `--width/--height` set the output
canvas (default: first clip's size, odd sizes rounded down to even),
`--start` begins at the first cut at/after that time in the music
(available on `plan`/`montage`/`split`), `--max-duration` is the
absolute music timestamp to stop at.

## Library use / 作为库

```python
from beatcut.audio import decode_audio
from beatcut import track_beats, plan_montage, render_montage

samples, sr = decode_audio("song.mp3")
grid = track_beats(samples, sr)
print(grid.bpm, grid.beats[:8])
segments = plan_montage(["a.mp4", "b.mp4"], grid, beats_per_clip=2,
                        max_duration=35)
render_montage(segments, "song.mp3", "edit.mp4")
```

## Demo / 演示

No sample media needed — synthesises a click track + colour clips:

```bash
python examples/make_demo.py demo/
```

## Tests / 测试

```bash
pip install -e ".[dev]"
pytest
```

## Limitations / 已知限制

- Steady tempo only; tempo changes / rubato will drift.
- Half/double-tempo detection can still happen on sparse tracks —
  use `--bpm`.
- Montage uses hard cuts only (by design: beat edits want hard cuts).

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
