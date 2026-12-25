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
