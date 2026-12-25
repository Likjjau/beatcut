# Examples

`make_demo.py` synthesises a 128 BPM click track and three colour clips
with ffmpeg, then cuts them on the beat — no sample media to download:

```bash
pip install -e .
python examples/make_demo.py demo/
# -> demo/beatcut_demo.mp4
```

Real-world usage with your own footage and music:

```bash
# 1. check the detected tempo / beat times
beatcut analyze --audio song.mp3

# 2. montage: each clip gets 2 beats, cap the edit at 35 seconds
beatcut montage --audio song.mp3 --beats-per-clip 2 --max-duration 35 \
    -o edit.mp4 clip1.mp4 clip2.mp4 clip3.mp4

# 3. or just get cut timestamps for your editor (JSON)
beatcut plan --audio song.mp3 --every 4
```
