#!/usr/bin/env python3
"""
Cross-platform launcher for local qvac/VisionPsy2-850M-GGUF llama-server.
Avoids Windows PowerShell / CMD JSON quoting bugs for --chat-template-kwargs.
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--threads", type=int, default=max(4, min(8, os.cpu_count() or 4)))
    args = ap.parse_args()

    exe = os.path.join(ROOT, "bin", "llama-server.exe" if os.name == "nt" else "llama-server")
    if not os.path.isfile(exe):
        exe = shutil.which("llama-server")
    if not exe:
        print("ERROR: llama-server not found. Run `python setup_local_runtime.py` first.", file=sys.stderr)
        raise SystemExit(1)

    model = os.path.join(ROOT, "models", "VisionPsy2-850M-q4_k_m-imat.gguf")
    mmproj = os.path.join(ROOT, "models", "mmproj-VisionPsy2-850M-q8.gguf")
    for p in (model, mmproj):
        if not os.path.isfile(p):
            print(f"ERROR: Missing model file {p}. Run `python setup_local_runtime.py` first.", file=sys.stderr)
            raise SystemExit(1)

    cmd = [
        exe,
        "-m", model,
        "--mmproj", mmproj,
        "--host", args.host,
        "--port", str(args.port),
        "-c", str(args.ctx),
        "--threads", str(args.threads),
        "--image-min-tokens", "64",
        "--image-max-tokens", "16384",
        "--reasoning", "off",
        "--reasoning-budget", "0",
        "--chat-template-kwargs", '{"enable_thinking":false}',
        "--jinja",
    ]
    print("LAUNCHING:", " ".join(cmd), flush=True)
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
