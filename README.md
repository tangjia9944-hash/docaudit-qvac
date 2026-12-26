# DocAudit-QVAC

**Zero-cloud, two-pass visual document, receipt & chart auditor powered by Tether QVAC `VisionPsy2-850M-GGUF`.**

Built for the **Tether QVAC VisionPsy Hackathon — Track 1: Everyday Apps**.

![DocAudit-QVAC Live On-Device Workbench](./preview/docaudit-qvac-live-showcase.png)

---

## Verified On-Device Benchmark Results (CPU-Only, No GPU Required)

Evaluated live on **Windows 11 · Intel Core i5-12450H (8C/12T CPU, 16 GB RAM)** using `llama-server b13718` + `qvac/VisionPsy2-850M-GGUF` (`VisionPsy2-850M-q4_k_m-imat.gguf` 442.3 MB + `mmproj-VisionPsy2-850M-q8.gguf` 108.3 MB = **550.6 MB total**), greedy decoding (`temperature=0`, `enable_thinking=false`).

Full raw model JSON outputs and Pass 2 verification traces are archived in [`benchmark_trace.json`](./benchmark_trace.json) and [`RESULTS.md`](./RESULTS.md).

| Case | Scenario | Result | Extracted | Expected | 2-Pass Triggered | Live CPU Latency | Audit Outcome |
|---|---|---|---:|---:|---|---:|---|
| `case_01` | Clean cafe receipt (`Harbor Roastery`) | **PASS** | `39.06` | `39.06` | `False` | `3.00s` | Arithmetic verified cleanly |
| `case_02` | 6.5° tilted, blurred & speckled thermal receipt (`Metro Hardware`) | **PASS** | `76.45` | `76.45` | `False` | `2.53s` | All 3 items & tax read accurately despite degradation |
| `case_03` | Bilingual EN/ZH commercial invoice (`Pacific Cloud Labs`) | **PASS** | `212.0` | `212.0` | `False` | `2.91s` | Preserved Chinese item labels & aligned tabular prices |
| `case_04` | Intentional `+$5.00` overcharged dinner bill (`Bistro Luna`) | **PASS** | `48.5` | `48.5` | **`True`** | `11.60s` | Caught `+$5.00` discrepancy; Pass 2 confirmed `recheck_confirmed_overcharge: true` (`corrected_total: 43.5`) |
| `case_05` | 2026 Quarterly SaaS revenue bar chart | **PASS** | `Q4=$86K (+$52K)` | `Q4=$86K (+$52K)` | `False` | `5.10s` | Strict JSON `{"peak_quarter":"Q4 2026","peak_value_k":86,"delta_over_q1_k":52}` + live Q&A in `4.88s` |

- **Overall Pass Rate**: **5 / 5 (100%)**
- **Total Wall-Clock Time (all 5 images, including Pass 2 recheck)**: **`25.13s` on laptop CPU**

---

## Why DocAudit-QVAC?

People photograph sensitive financial receipts, bilingual commercial invoices, and internal revenue charts every day—yet uploading them to cloud VLM APIs leaks private spend data, while plain text OCR collapses on tilted faded thermal paper, cross-column tables, and bar charts.

**DocAudit-QVAC** pairs Tether's compact **550.6 MB `VisionPsy2-850M-GGUF`** multimodal model with a **deterministic Python arithmetic verification loop**:

1. **Pass 1 — Greedy Visual Extraction (`temperature=0`, `enable_thinking=false`)**: Reads vendor, date, currency, line items, subtotal, tax, and printed total directly from the image without hallucinating silent corrections.
2. **Deterministic Arithmetic Kernel (`verify_arithmetic`)**: Sums every extracted line item, adds tax, and checks whether `items_sum == subtotal` and `subtotal + tax == printed_total` within `$0.02`.
3. **Pass 2 — Automatic Visual Recheck (Triggered Only on Mismatch)**: When a discrepancy is caught (e.g., an intentional `+$5.00` billing overcharge on a restaurant bill), DocAudit-QVAC automatically sends a targeted digit-by-digit verification prompt back to VisionPsy2-850M to distinguish an OCR misread from a genuine merchant overcharge.
4. **Grounded Visual Q&A**: Supports interactive questions over receipts, bilingual tables, and business charts where plain OCR fails to align bar heights to quarter labels.

---

## Architecture & Tool Roles

| Component | File | Role |
|---|---|---|
| One-Command Runtime Installer | [`setup_local_runtime.py`](./setup_local_runtime.py) | Downloads official `ggml-org/llama.cpp` Windows x64 CPU build + `qvac/VisionPsy2-850M-GGUF` (550.6 MB) with retry & HTTP Range resume. |
| Cross-Platform VLM Launcher | [`launch_llama.py`](./launch_llama.py) | Starts `llama-server` with exact VisionPsy2 multimodal & non-thinking flags (`--image-min-tokens 64 --image-max-tokens 16384 --reasoning off --reasoning-budget 0 --chat-template-kwargs '{"enable_thinking":false}' --jinja`). |
| Local VLM Client & 2-Pass Loop | [`qvac_client.py`](./qvac_client.py) | Encodes images locally as base64 data URLs, enforces greedy `temperature=0`, repairs compact-VLM JSON quirks, runs `verify_arithmetic()`, and triggers Pass 2 re-inspection on mismatch. |
| Official `@qvac/sdk` Bridge | [`qvac_sdk_bridge.mjs`](./qvac_sdk_bridge.mjs) | Direct Node.js integration with Tether's `@qvac/sdk@0.24.0` using exact benchmark-parity config (`ctx_size=131072`, `image-min-tokens=64`, `image-max-tokens=16384`, `image_tile_mode="disabled"`, `temp=0`, `reasoning_budget=0`). |
| Local Split-Desk Workbench | [`server.py`](./server.py) + [`ui/index.html`](./ui/index.html) | Zero-dependency Python HTTP workbench (`http://127.0.0.1:8792`) with side-by-side image inspection, drag-and-drop upload, physical audit verdict stamp, accounting ledger diff, JSON report export, and visual Q&A. Refuses cloud fallbacks. |
| Synthetic Test Suite Generator | [`generate_fixtures.py`](./generate_fixtures.py) | Deterministically generates 5 PII-free benchmark images (`test_fixtures/*.png` + `ground_truth.json`). |
| Reproducible Benchmark Harness | [`run_benchmark.py`](./run_benchmark.py) | Runs all 5 cases against live local `llama-server` (or `--dry-run` for CI contract checks) and writes [`RESULTS.md`](./RESULTS.md) + [`benchmark_trace.json`](./benchmark_trace.json). |

---

## Quickstart & Exact Reproduction Steps

### Option A — Automated Local CPU Setup & Live Workbench (Recommended)

```bash
# 1. Download official llama-server + VisionPsy2-850M-GGUF weights (~550.6 MB)
python setup_local_runtime.py

# 2. Start the local multimodal inference server (Terminal 1)
python launch_llama.py --port 8080 --ctx 8192

# 3. Run the 5-case live reproducible benchmark (writes RESULTS.md & benchmark_trace.json)
python run_benchmark.py

# 4. Launch the interactive local workbench at http://127.0.0.1:8792 (Terminal 2)
python server.py
```

On Windows, you can also double-click [`start_live_workbench.bat`](./start_live_workbench.bat) to start both `llama-server` and the workbench automatically.

### Option B — Manual `llama-server` Command

```bash
llama-server -hf qvac/VisionPsy2-850M-GGUF:Q4_K_M \
  --host 127.0.0.1 --port 8080 -c 8192 \
  --image-min-tokens 64 --image-max-tokens 16384 \
  --reasoning off --reasoning-budget 0 \
  --chat-template-kwargs '{"enable_thinking":false}' \
  --jinja
```

### Option C — Official Tether `@qvac/sdk@0.24.0` Bridge

```bash
npm install @qvac/sdk@0.24.0
node qvac_sdk_bridge.mjs ./test_fixtures/case_04_math_mismatch_receipt.png \
  "Extract vendor, subtotal, tax, and printed total as strict JSON." --device=cpu
```

---

## Exact Prompts Used (Reproducibility & Transparency)

### System Prompt (`EXTRACTION_SYSTEM_PROMPT`)

```text
You are DocAudit-QVAC, a strict on-device document extraction assistant powered by VisionPsy2-850M. Read ONLY what is visibly printed in the image. Never invent numbers or fields. Respond with valid JSON only (no markdown fences).
```

### Pass 1 Extraction Prompt (`RECEIPT_USER_PROMPT`)

```text
Extract all visible fields from this receipt or invoice into strict JSON with keys: {"vendor": string, "date": "YYYY-MM-DD", "currency": "USD|CNY|EUR", "line_items": [{"name": string, "amount": number}], "subtotal": number, "tax": number, "total": number}. Copy the exact printed numbers even if they appear not to add up.
```

### Pass 2 Verification Prompt (`VERIFICATION_PROMPT_TEMPLATE`)

```text
ARITHMETIC AUDIT MISMATCH DETECTED.
Pass 1 read: line_items sum = {items_sum:.2f}, subtotal = {subtotal:.2f}, tax = {tax:.2f}, computed subtotal+tax = {expected_total:.2f}, printed total = {printed_total:.2f} (discrepancy = {diff:+.2f}).
Re-inspect the image digit by digit. Set recheck_confirmed_overcharge to true if the printed total on the receipt truly reads {printed_total:.2f} and exceeds subtotal+tax ({expected_total:.2f}); set it to false only if Pass 1 misread a printed digit.
Return strict JSON only: {"recheck_confirmed_overcharge": boolean, "corrected_subtotal": number, "corrected_tax": number, "corrected_total": number, "explanation": string}.
```

---

## License

MIT — see [`LICENSE`](./LICENSE).
