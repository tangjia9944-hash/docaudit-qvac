# DocAudit-QVAC — Evaluation Results (`RESULTS.md`)

- **Run Mode**: `LIVE qvac/VisionPsy2-850M-GGUF (local llama-server b13718, CPU)`
- **Timestamp**: `2026-12-26 06:03 UTC`
- **Host**: `Windows AMD64 (12 CPU threads, Intel Core i5-12450H)`
- **Model Spec**: `qvac/VisionPsy2-850M-GGUF` (`VisionPsy2-850M-q4_k_m-imat.gguf` 442.3 MB + `mmproj-VisionPsy2-850M-q8.gguf` 108.3 MB), greedy `temperature=0`, `enable_thinking=false`
- **Pass Rate**: **5 / 5** (total wall-clock inference: `25.13s`)

| Case | Difficulty | Result | Extracted | Expected | 2-Pass Triggered | Latency | Audit Note |
|---|---|---|---|---|---|---:|---|
| `case_01` | `baseline` | **PASS** | `39.06` | `39.06` | `False` | 3.003s | Arithmetic verified cleanly |
| `case_02` | `tricky_rotated_noisy` | **PASS** | `76.45` | `76.45` | `False` | 2.53s | Arithmetic verified cleanly |
| `case_03` | `tricky_bilingual_table` | **PASS** | `212.0` | `212.0` | `False` | 2.906s | Arithmetic verified cleanly |
| `case_04` | `tricky_overcharge_audit` | **PASS** | `48.5` | `48.5` | `True` | 11.596s | Discrepancy +5.00 caught & Pass 2 re-verified |
| `case_05` | `tricky_visual_chart` | **PASS** | `Q4=$86K (+$52K)` | `Q4=$86K (+$52K)` | `False` | 5.095s | Chart visual reasoning verified |
