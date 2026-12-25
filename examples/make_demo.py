"""Generate a tiny synthetic demo (click track + colour clips) and cut it.

Usage:  python examples/make_demo.py [out_dir]
No copyrighted media needed; everything is synthesised with ffmpeg.
"""
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1] if len(sys.argv) > 1 else "demo")
out.mkdir(parents=True, exist_ok=True)

# 128 BPM click track, 16 seconds
expr = "sin(2*PI*660*t)*exp(-30*mod(t\\,0.46875))"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                "-i", f"aevalsrc='{expr}':s=44100:d=16",
                str(out / "music.wav")], check=True)

clips = []
for name, color in [("a.mp4", "0xE63946"), ("b.mp4", "0x1D3557"),
                    ("c.mp4", "0xF1FA8C")]:
    p = out / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", f"color={color}:s=1280x720:r=30:d=4",
                    "-c:v", "libx264", str(p)], check=True)
    clips.append(str(p))

subprocess.run([sys.executable, "-m", "beatcut.cli", "montage",
                "--audio", str(out / "music.wav"),
                "--beats-per-clip", "2", "--max-duration", "15",
                "-o", str(out / "beatcut_demo.mp4"), *clips], check=True)
print(f"demo written to {out / 'beatcut_demo.mp4'}")
