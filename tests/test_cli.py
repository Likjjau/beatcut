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
