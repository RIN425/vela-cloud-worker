#!/usr/bin/env python3
"""Run a local LLM (llama.cpp, GGUF, CPU-only) on a GitHub-hosted runner and measure speed."""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

LABEL = os.environ.get("LABEL", "llm-test")
MODELS = [m.strip().lower() for m in os.environ.get("MODELS", "1.5b,7b").split(",") if m.strip()]
PROMPT = os.environ.get(
    "PROMPT",
    "Write three short lines of motion graphics direction for a luxury product launch.",
)
OUT = "output"
os.makedirs(OUT, exist_ok=True)

# HuggingFace GGUF repo ids (quantized, CPU friendly)
CATALOG = {
    "1.5b": ("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
    "3b": ("Qwen/Qwen2.5-3B-Instruct-GGUF", "qwen2.5-3b-instruct-q4_k_m.gguf"),
    "7b": ("Qwen/Qwen2.5-7B-Instruct-GGUF", "qwen2.5-7b-instruct-q4_k_m.gguf"),
    "14b": ("Qwen/Qwen2.5-14B-Instruct-GGUF", "qwen2.5-14b-instruct-q4_k_m.gguf"),
}

REPORT = {
    "label": LABEL,
    "started_at": datetime.now(timezone.utc).isoformat(),
    "cpu_count": os.cpu_count(),
    "prompt": PROMPT,
    "results": [],
}


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=False,
                          capture_output=True, text=True, **kw)


def download(repo_id, filename):
    """Download a single GGUF file via the HuggingFace resolve endpoint."""
    url = f"https://huggingface.co/{repo_id}/resolve/main/{filename}"
    dest = os.path.join("models", filename)
    os.makedirs("models", exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 10_000_000:
        return dest, os.path.getsize(dest)
    print(f"downloading {repo_id}/{filename}", flush=True)
    t0 = time.time()
    r = sh(["curl", "-L", "--fail", "--retry", "3", "-o", dest, url], timeout=3600)
    if r.returncode != 0:
        raise RuntimeError(f"download failed: {r.stderr[-400:]}")
    size = os.path.getsize(dest)
    print(f"downloaded {size/1e6:.1f} MB in {time.time()-t0:.1f}s", flush=True)
    return dest, size


def build_llama_cpp():
    if shutil.which("llama-cli"):
        return "llama-cli"
    print("building llama.cpp (CPU)...", flush=True)
    t0 = time.time()
    r = sh([
        "git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp.git", "llama.cpp"
    ], timeout=900)
    if r.returncode != 0:
        raise RuntimeError("clone failed")
    r = sh(["cmake", "-B", "llama.cpp/build", "-S", "llama.cpp", "-DCMAKE_BUILD_TYPE=Release",
            "-DLLAMA_CURL=OFF", "-DGGML_NATIVE=ON"], timeout=900)
    if r.returncode != 0:
        raise RuntimeError("cmake failed")
    r = sh(["cmake", "--build", "llama.cpp/build", "--config", "Release", "-j", "4",
            "--target", "llama-cli"], timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("build failed")
    print(f"built llama.cpp in {time.time()-t0:.1f}s", flush=True)
    return os.path.abspath("llama.cpp/build/bin/llama-cli")


def run_model(binary, model_path, n_predict=160, n_threads=None):
    threads = n_threads or max(1, (os.cpu_count() or 4))
    cmd = [binary, "-m", model_path, "-p", PROMPT, "-n", str(n_predict),
           "-t", str(threads), "-c", "1024", "--no-display-prompt"]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    elapsed = time.time() - t0
    out = (r.stdout or "").strip()
    if not out:
        out = (r.stderr or "")[-600:]
    return out, elapsed


try:
    binary = build_llama_cpp()
    REPORT["llama_cpp"] = binary
    for size in MODELS:
        entry = {"size": size}
        try:
            if size not in CATALOG:
                entry["error"] = "unknown size"
                REPORT["results"].append(entry)
                continue
            repo_id, fname = CATALOG[size]
            t0 = time.time()
            model_path, msize = download(repo_id, fname)
            entry["model"] = fname
            entry["model_mb"] = round(msize / 1e6, 1)
            entry["download_sec"] = round(time.time() - t0, 1)
            text, elapsed = run_model(binary, model_path)
            entry["run_sec"] = round(elapsed, 1)
            entry["tokens_per_sec"] = round(160 / elapsed, 2) if elapsed > 0 else None
            entry["output"] = text[:1200]
            print(f"[{size}] done in {elapsed:.1f}s", flush=True)
        except Exception as e:
            entry["error"] = str(e)[:500]
        REPORT["results"].append(entry)
except Exception as e:
    REPORT["fatal_error"] = str(e)[:800]

REPORT["finished_at"] = datetime.now(timezone.utc).isoformat()
with open(os.path.join(OUT, "llm_report.json"), "w") as f:
    json.dump(REPORT, f, indent=2)
print("WROTE", os.path.join(OUT, "llm_report.json"), flush=True)
