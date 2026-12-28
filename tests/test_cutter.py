import shutil
import subprocess

import pytest

from beatcut.beats import BeatGrid
from beatcut.cutter import plan_cuts, plan_montage, render_montage

GRID = BeatGrid(bpm=120, beats=[0.25 + 0.5 * i for i in range(20)])


def test_plan_cuts_every_bar():
    cuts = plan_cuts(GRID, every=4)
    assert cuts[:3] == [0.25, 2.25, 4.25]


def test_plan_cuts_max_duration():
    assert plan_cuts(GRID, every=2, max_duration=3.0) == [0.25, 1.25, 2.25]


def test_plan_montage_cycles_clips_and_caps():
    segs = plan_montage(["a.mp4", "b.mp4"], GRID, beats_per_clip=2,
                        max_duration=4.25)
    assert [s.source for s in segs] == ["a.mp4", "b.mp4", "a.mp4", "b.mp4"]
    assert [s.duration for s in segs] == [1.0, 1.0, 1.0, 1.0]
    assert segs[0].timeline_start == 0.25


def test_plan_montage_needs_beats():
    with pytest.raises(ValueError):
        plan_montage(["a.mp4"], BeatGrid(bpm=120, beats=[0.0]),
                     beats_per_clip=2)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg required")
def test_render_montage_integration(tmp_path):
    # two 2s colour clips + a 6s tone as "music"
    clips = []
    for name, color in [("red.mp4", "red"), ("blue.mp4", "blue")]:
        p = tmp_path / name
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", f"color={color}:s=320x240:r=30:d=2",
                        "-c:v", "libx264", str(p)], check=True)
        clips.append(str(p))
    music = tmp_path / "music.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=6", str(music)],
                   check=True)
    segs = plan_montage(clips, GRID, beats_per_clip=2, max_duration=4.25)
    out = render_montage(segs, str(music), str(tmp_path / "out.mp4"))
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(out)], check=True, capture_output=True,
        text=True)
    assert float(probe.stdout.strip()) == pytest.approx(4.0, abs=0.3)


def test_plan_cuts_start_at_drop():
    # GRID cuts every 4 beats: 0.25, 2.25, 4.25, ... bar alignment kept
    assert plan_cuts(GRID, every=4, start=2.25)[:2] == [2.25, 4.25]
    assert plan_cuts(GRID, every=4, start=3.0)[:2] == [4.25, 6.25]
    assert plan_cuts(GRID, every=4, start=2.25, max_duration=4.25) == [2.25, 4.25]


def test_plan_montage_start_keeps_music_timeline():
    segs = plan_montage(["a.mp4", "b.mp4"], GRID, beats_per_clip=2,
                        start=2.25, max_duration=6.25)
    assert [s.source for s in segs] == ["a.mp4", "b.mp4", "a.mp4", "b.mp4"]
    # timeline starts stay on the music timeline so render aligns music
    assert [s.timeline_start for s in segs] == [2.25, 3.25, 4.25, 5.25]
    assert [s.duration for s in segs] == [1.0, 1.0, 1.0, 1.0]


def test_plan_validation():
    with pytest.raises(ValueError):
        plan_montage([], GRID)
    with pytest.raises(ValueError):
        plan_montage(["a.mp4"], GRID, start=-1)
    with pytest.raises(ValueError):
        plan_montage(["a.mp4"], GRID, start=5.0, max_duration=5.0)
    with pytest.raises(ValueError):
        plan_montage(["a.mp4", "b.mp4"], GRID, clip_starts=[0.0])
    with pytest.raises(ValueError):
        plan_montage(["a.mp4"], GRID, start=999.0)  # past the last beat
    with pytest.raises(ValueError):
        plan_cuts(GRID, start=-0.5)


def test_even_canvas():
    from beatcut.cutter import _even
    assert _even(1280) == 1280
    assert _even(721) == 720
    assert _even(1) == 2


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg required")
def test_split_no_audio_unsorted_duplicate_cuts(tmp_path):
    video = tmp_path / "silent.mp4"  # colour clip, no audio stream
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=red:s=320x240:r=30:d=4",
                    "-c:v", "libx264", str(video)], check=True)
    from beatcut.cutter import split_on_beats
    paths = split_on_beats(str(video), [3.0, 1.0, 1.0, 99.0],
                           str(tmp_path / "segs"))
    assert [p.name for p in paths] == [
        "segment_000.mp4", "segment_001.mp4", "segment_002.mp4"]
    assert all(p.is_file() and p.stat().st_size > 0 for p in paths)
