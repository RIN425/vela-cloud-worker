#!/usr/bin/env python3
"""Example Vela batch job. Writes a small result bundle to output/."""
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone

label = sys.argv[1] if len(sys.argv) > 1 else "test"
out_dir = "output"
os.makedirs(out_dir, exist_ok=True)


def run(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.STDOUT).strip()
    except Exception as exc:
        return f"error: {exc}"


info = {
    "label": label,
    "ran_at": datetime.now(timezone.utc).isoformat(),
    "python": platform.python_version(),
    "system": platform.system(),
    "release": platform.release(),
    "machine": platform.machine(),
    "cpu_count": os.cpu_count(),
    "disk_free_mb": run("df -m . | tail -1 | awk '{print $4}'"),
    "ffmpeg": run("ffmpeg -version 2>/dev/null | head -1"),
    "git": run("git --version"),
}

# A real piece of work: compute a checksum-style digest of the environment.
payload = json.dumps(info, sort_keys=True).encode()
import hashlib
info["digest"] = hashlib.sha256(payload).hexdigest()

with open(os.path.join(out_dir, "result.json"), "w") as fh:
    json.dump(info, fh, indent=2)

print("Worker finished")
print(json.dumps(info, indent=2))
