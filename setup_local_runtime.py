#!/usr/bin/env python3
"""
One-command local runtime setup for DocAudit-QVAC (Windows x64 CPU).
Downloads with automatic retry and HTTP Range resume (via curl.exe when available):
  1) Latest official ggml-org/llama.cpp Windows x64 CPU release into ./bin/
  2) Official qvac/VisionPsy2-850M-GGUF weights into ./models/:
       - VisionPsy2-850M-q4_k_m-imat.gguf
       - mmproj-VisionPsy2-850M-q8.gguf
"""
import argparse
import json
import os
import shutil
import subprocess
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
BIN_DIR = os.path.join(ROOT, "bin")
MODEL_DIR = os.path.join(ROOT, "models")

HF_REPO = "qvac/VisionPsy2-850M-GGUF"
GGUF_FILES = [
    "VisionPsy2-850M-q4_k_m-imat.gguf",
    "mmproj-VisionPsy2-850M-q8.gguf",
]


def fetch_json(url: str, retries: int = 4):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "DocAudit-QVAC/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last_err = e
            print(f"[retry {attempt}/{retries}] {url}: {e}", flush=True)
            time.sleep(1.5 * attempt)
    raise last_err


def find_latest_win_llama_asset():
    rels = fetch_json("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10")
    for rel in rels:
        assets = rel.get("assets", [])
        for pattern in ("win-cpu-x64.zip", "win-avx2-x64.zip", "win-x64.zip"):
            for a in assets:
                name = a.get("name", "")
                if name.lower().endswith(pattern) and "llama-" in name.lower():
                    return rel["tag_name"], name, a["size"], a["browser_download_url"]
        for a in assets:
            name = a.get("name", "").lower()
            if name.endswith(".zip") and "win" in name and "x64" in name and "cudart" not in name:
                return rel["tag_name"], a["name"], a["size"], a["browser_download_url"]
    raise RuntimeError("No Windows x64 llama.cpp release asset found.")


def get_hf_file_sizes():
    tree = fetch_json(f"https://huggingface.co/api/models/{HF_REPO}/tree/main")
    out = {}
    for item in tree:
        path = item.get("path")
        if path in GGUF_FILES:
            out[path] = item.get("size", 0)
    return out


def download_file(url: str, dest: str, expected_size: int = 0):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest) and expected_size > 0 and os.path.getsize(dest) == expected_size:
        print(f"[skip] Already complete: {os.path.basename(dest)} ({expected_size / 1048576:.1f} MB)", flush=True)
        return

    tmp = dest + ".part"
    curl = shutil.which("curl.exe") or shutil.which("curl")
    print(f"[download] {os.path.basename(dest)} ({expected_size / 1048576:.1f} MB) <- {url}", flush=True)
    if curl:
        cmd = [
            curl, "-fL", "-C", "-",
            "--retry", "6", "--retry-delay", "2", "--retry-all-errors",
            "--connect-timeout", "20", "--silent", "--show-error",
            "-o", tmp, url,
        ]
        res = subprocess.run(cmd)
        if res.returncode != 0:
            raise RuntimeError(f"curl failed ({res.returncode}) downloading {url}")
    else:
        for attempt in range(1, 5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "DocAudit-QVAC/1.0"})
                with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
                    shutil.copyfileobj(resp, f, length=1024 * 1024)
                break
            except Exception as e:
                print(f"[retry {attempt}/4] {e}", flush=True)
                time.sleep(2 * attempt)
        else:
            raise RuntimeError(f"Failed downloading {url}")

    actual = os.path.getsize(tmp)
    if expected_size > 0 and actual != expected_size:
        raise RuntimeError(f"Size mismatch for {os.path.basename(dest)}: got {actual}, expected {expected_size}")
    os.replace(tmp, dest)
    print(f"[ok] Saved {os.path.basename(dest)} ({actual / 1048576:.1f} MB)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    tag, asset_name, asset_size, asset_url = find_latest_win_llama_asset()
    hf_sizes = get_hf_file_sizes()
    print(f"LLAMA_RELEASE: {tag} | {asset_name} ({asset_size / 1048576:.1f} MB)", flush=True)
    for fn in GGUF_FILES:
        sz = hf_sizes.get(fn, 0)
        print(f"HF_WEIGHT: {fn} ({sz / 1048576:.1f} MB)", flush=True)

    if args.check_only:
        return

    os.makedirs(BIN_DIR, exist_ok=True)
    os.makedirs(MODEL_DIR, exist_ok=True)

    llama_exe = os.path.join(BIN_DIR, "llama-server.exe")
    if not os.path.isfile(llama_exe):
        zip_path = os.path.join(BIN_DIR, asset_name)
        download_file(asset_url, zip_path, expected_size=asset_size)
        print(f"[extract] Extracting {asset_name} into {BIN_DIR}", flush=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(BIN_DIR)
        os.remove(zip_path)
        if not os.path.isfile(llama_exe):
            for root_dir, _, files in os.walk(BIN_DIR):
                if "llama-server.exe" in files and root_dir != BIN_DIR:
                    for fn in files:
                        shutil.move(os.path.join(root_dir, fn), os.path.join(BIN_DIR, fn))
                    break
    else:
        print("[skip] llama-server.exe already exists in ./bin/", flush=True)

    for fn in GGUF_FILES:
        url = f"https://huggingface.co/{HF_REPO}/resolve/main/{fn}"
        download_file(url, os.path.join(MODEL_DIR, fn), expected_size=hf_sizes.get(fn, 0))

    print("SETUP_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
