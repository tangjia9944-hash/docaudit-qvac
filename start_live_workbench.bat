@echo off
setlocal
cd /d "%~dp0"

if not exist "bin\llama-server.exe" (
  echo [DocAudit-QVAC] Local runtime missing. Running setup_local_runtime.py...
  python setup_local_runtime.py
  if errorlevel 1 exit /b 1
)
if not exist "models\VisionPsy2-850M-q4_k_m-imat.gguf" (
  echo [DocAudit-QVAC] Model weights missing. Running setup_local_runtime.py...
  python setup_local_runtime.py
  if errorlevel 1 exit /b 1
)

echo [DocAudit-QVAC] Starting local VisionPsy2-850M llama-server on http://127.0.0.1:8080 ...
start "VisionPsy2-850M llama-server" /min python launch_llama.py --port 8080 --ctx 8192

echo [DocAudit-QVAC] Waiting 3s for model load, then opening Workbench on http://127.0.0.1:8792 ...
timeout /t 3 /nobreak >nul
python server.py --port 8792
