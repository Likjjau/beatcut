import json
import shutil
import subprocess

import pytest

from beatcut.cli import main


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg required")
def test_analyze_cli(tmp_path, capsys):
    # 120 BPM click track rendered by ffmpeg: short beeps every 0.5s
    music = tmp_path / "clicks.wav"
    expr = "sin(2*PI*880*t)*exp(-40*mod(t\\,0.5))"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", f"aevalsrc='{expr}':s=22050:d=10", str(music)],
                   check=True)
    assert main(["analyze", "--audio", str(music), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["bpm"] == pytest.approx(120, abs=4)
    assert data["beat_count"] >= 15


def test_missing_audio_is_clean_error(capsys):
    assert main(["analyze", "--audio", "/nonexistent/song.mp3"]) == 1
    assert "not found" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg required")
def test_invalid_bpm_is_clean_error(tmp_path, capsys):
    # bpm validation happens after decode, so use a real (silent) file:
    # either way it must exit 1 with an error, not a traceback
    music = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=2", str(music)],
                   check=True)
    assert main(["analyze", "--audio", str(music), "--bpm", "0"]) == 1
    assert "bpm" in capsys.readouterr().err
