#!/usr/bin/env python3
"""Benchmark rendering + encoding a vertical motion-graphics style clip on a GitHub runner."""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

W, H, FPS = 1080, 1920, 30
SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
LABEL = sys.argv[2] if len(sys.argv) > 2 else "bench"
FRAMES = FPS * SECONDS

OUT = "output"
os.makedirs(OUT, exist_ok=True)
report = {
    "label": LABEL,
    "started_at": datetime.now(timezone.utc).isoformat(),
    "cpu_count": os.cpu_count(),
    "width": W,
    "height": H,
    "fps": FPS,
    "seconds": SECONDS,
    "frames": FRAMES,
}


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return {"code": r.returncode, "out": r.stdout.strip(), "err": r.stderr.strip()[-800:]}


report["ffmpeg"] = sh("ffmpeg -version | head -1")["out"]
report["pillow"] = sh("python3 -c 'import PIL; print(PIL.__version__)'")["out"]

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
title_font = ImageFont.truetype(font_path, 110) if os.path.exists(font_path) else ImageFont.load_default()
small_font = ImageFont.truetype(font_path, 48) if os.path.exists(font_path) else ImageFont.load_default()

frames_dir = os.path.join(OUT, "frames")
os.makedirs(frames_dir, exist_ok=True)

# Render pass: draw every frame (simulates generated animation frames)
t0 = time.time()
for i in range(FRAMES):
    t = i / FPS
    img = Image.new("RGB", (W, H), (9, 11, 18))
    d = ImageDraw.Draw(img)
    for row in range(0, H, 80):
        f = row / H
        d.rectangle([0, row, W, row + 80], fill=(int(9 + 26 * f), int(11 + 14 * f), int(18 + 44 * f)))
    cx = int(W * 0.5 + 300 * (1 if (t % 4) < 2 else -1) * min(1.0, (t % 4) / 2.0))
    cy = int(H * 0.34 + 120 * (1 if (t % 3) < 1.5 else -1) * min(1.0, (t % 3) / 1.5))
    d.ellipse([cx - 190, cy - 190, cx + 190, cy + 190], fill=(214, 168, 96), outline=(240, 226, 196), width=6)
    d.text((110, 980), "VELA CLOUD WORKER", font=title_font, fill=(245, 245, 250))
    d.text((110, 1130), f"{LABEL} - frame {i + 1}/{FRAMES}  t={t:.2f}s", font=small_font, fill=(130, 205, 255))
    bar = int(700 * (i + 1) / FRAMES)
    d.rectangle([110, 1230, 810, 1246], fill=(40, 44, 60))
    d.rectangle([110, 1230, 110 + bar, 1246], fill=(214, 168, 96))
    img.save(os.path.join(frames_dir, f"f{i:04d}.png"))
render_sec = time.time() - t0
report["render_sec"] = round(render_sec, 2)
report["render_frames_per_sec"] = round(FRAMES / render_sec, 2)

# Encode pass A: medium preset
t1 = time.time()
enc = sh(f"ffmpeg -y -framerate {FPS} -i {frames_dir}/f%04d.png -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p {OUT}/bench_medium.mp4")
report["encode_medium_sec"] = round(time.time() - t1, 2)
report["encode_medium_code"] = enc["code"]

# Encode pass B: veryfast preset
t2 = time.time()
enc2 = sh(f"ffmpeg -y -framerate {FPS} -i {frames_dir}/f%04d.png -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p {OUT}/bench_fast.mp4")
report["encode_fast_sec"] = round(time.time() - t2, 2)
report["encode_fast_code"] = enc2["code"]

# Probe output
probe = sh(f"ffprobe -v error -show_entries format=duration,size,bit_rate -show_entries stream=width,height,nb_frames,r_frame_rate -of json {OUT}/bench_medium.mp4")
try:
    report["probe"] = json.loads(probe["out"])
except Exception:
    report["probe_raw"] = probe["out"] or probe["err"]

if os.path.exists(f"{OUT}/bench_medium.mp4"):
    report["size_mb"] = round(os.path.getsize(f"{OUT}/bench_medium.mp4") / 1048576, 2)

sh(f"ffmpeg -y -ss 3 -i {OUT}/bench_medium.mp4 -frames:v 1 {OUT}/thumb.png")
shutil.rmtree(frames_dir, ignore_errors=True)

report["finished_at"] = datetime.now(timezone.utc).isoformat()
with open(f"{OUT}/report.json", "w") as f:
    json.dump(report, f, indent=2)
print(json.dumps(report, indent=2))
