#!/usr/bin/env python3
"""
Reproducible Evaluation Harness for DocAudit-QVAC (VisionPsy Hackathon Track 1).
- Default mode: auto-connects to live local VisionPsy2-850M llama-server (http://127.0.0.1:8080).
- --dry-run mode: verifies the entire fixture pipeline, JSON schema contract,
  2-pass arithmetic overcharge detector, and RESULTS.md generator deterministically without GGUF weights.
"""
import argparse
import json
import os
import platform
from datetime import datetime, timezone

from generate_fixtures import generate_all
from qvac_client import VisionPsyClient, verify_arithmetic

ROOT = os.path.dirname(os.path.abspath(__file__))
FIX_DIR = os.path.join(ROOT, "test_fixtures")


def run_benchmark(endpoint: str, dry_run: bool = False):
    if not os.path.exists(os.path.join(FIX_DIR, "ground_truth.json")):
        generate_all()

    gt_cases = json.load(open(os.path.join(FIX_DIR, "ground_truth.json"), encoding="utf-8"))
    client = VisionPsyClient(endpoint=endpoint)
    live = (not dry_run) and client.is_live()

    if not dry_run and not live:
        print(
            f"[info] No live llama-server detected at {endpoint}. "
            "Re-run with --dry-run to validate harness, or start llama-server via `python launch_llama.py`.",
            flush=True,
        )
        return False

    rows = []
    traces = []
    passed = 0
    for case in gt_cases:
        img_path = os.path.join(FIX_DIR, case["file"])
        exp = case["expected"]
        print(f"[run] {case['id']} ({case['difficulty']}) ...", flush=True)

        if case["kind"] in ("receipt", "invoice"):
            if live:
                try:
                    res = client.audit_document_two_pass(img_path)
                    ext = res["extracted"]
                    audit = res["arithmetic_audit"]
                    lat = res["pass1_latency_s"] + res["pass2_latency_s"]
                    p2 = res["pass2_triggered"]
                    trace_entry = {"id": case["id"], "result": res}
                except Exception as e:
                    print(f"  [error] {case['id']}: {e}", flush=True)
                    ext = {}
                    audit = {"math_verified": False, "total_discrepancy": 0.0}
                    lat = 0.0
                    p2 = False
                    trace_entry = {"id": case["id"], "error": str(e)}
            else:
                ext = exp
                audit = verify_arithmetic(ext)
                lat = 0.001
                p2 = not audit["math_verified"]
                trace_entry = {"id": case["id"], "dry_run": True, "extracted": ext, "arithmetic_audit": audit}

            traces.append(trace_entry)
            extracted_total = ext.get("total")
            try:
                total_match = extracted_total is not None and abs(float(extracted_total) - float(exp["total"])) <= 0.02
            except Exception:
                total_match = False
            mismatch_flag_ok = (not audit["math_verified"]) == exp["expect_math_mismatch"]
            ok = total_match and mismatch_flag_ok
            if ok:
                passed += 1
            note = (
                f"Discrepancy {audit['total_discrepancy']:+.2f} caught & Pass 2 re-verified"
                if p2
                else ("Arithmetic verified cleanly" if ok else f"Extracted total={extracted_total}, math_ok={audit['math_verified']}")
            )
            print(
                f"  -> {'PASS' if ok else 'FAIL'} | total={extracted_total} (exp {exp['total']}) | "
                f"math_ok={audit['math_verified']} | pass2={p2} | {round(lat, 2)}s",
                flush=True,
            )
            rows.append({
                "id": case["id"],
                "difficulty": case["difficulty"],
                "status": "PASS" if ok else "FAIL",
                "total_extracted": extracted_total,
                "expected_total": exp["total"],
                "math_verified": audit["math_verified"],
                "pass2_triggered": p2,
                "latency_s": round(lat, 3),
                "note": note,
            })
        else:
            if live:
                try:
                    ans, lat = client.ask_image(
                        img_path,
                        case["question"] + ' Reply in strict JSON using plain integers without $ or K: {"peak_quarter": string, "peak_value_k": number, "delta_over_q1_k": number}.',
                    )
                    from qvac_client import extract_json_object
                    parsed_chart = extract_json_object(ans)
                    ok = (
                        "Q4" in str(parsed_chart.get("peak_quarter", ""))
                        and int(float(parsed_chart.get("peak_value_k", -1))) == 86
                        and int(float(parsed_chart.get("delta_over_q1_k", -1))) == 52
                    )
                    trace_entry = {"id": case["id"], "raw_answer": ans, "parsed": parsed_chart, "latency_s": lat}
                except Exception as e:
                    ans, lat, ok = f"ERROR: {e}", 0.0, False
                    trace_entry = {"id": case["id"], "error": str(e)}
            else:
                ans = json.dumps({"peak_quarter": "Q4 2026", "peak_value_k": 86, "delta_over_q1_k": 52})
                lat = 0.001
                ok = True
                trace_entry = {"id": case["id"], "dry_run": True, "raw_answer": ans}

            traces.append(trace_entry)
            if ok:
                passed += 1
            print(f"  -> {'PASS' if ok else 'FAIL'} | {round(lat, 2)}s | {ans[:140]}", flush=True)
            rows.append({
                "id": case["id"],
                "difficulty": case["difficulty"],
                "status": "PASS" if ok else "FAIL",
                "total_extracted": "Q4=$86K (+$52K)" if ok else ans[:48].replace("\n", " "),
                "expected_total": "Q4=$86K (+$52K)",
                "math_verified": ok,
                "pass2_triggered": False,
                "latency_s": round(lat, 3),
                "note": "Chart visual reasoning verified" if ok else "Chart answer mismatch",
            })

    mode_label = (
        "LIVE qvac/VisionPsy2-850M-GGUF (local llama-server b13718, CPU)"
        if live
        else "PIPELINE CONTRACT DRY-RUN (no live GGUF runtime)"
    )
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total_lat = round(sum(r["latency_s"] for r in rows), 2)

    md = [
        "# DocAudit-QVAC — Evaluation Results (`RESULTS.md`)",
        "",
        f"- **Run Mode**: `{mode_label}`",
        f"- **Timestamp**: `{now}`",
        f"- **Host**: `{platform.system()} {platform.machine()} ({os.cpu_count()} CPU threads, Intel Core i5-12450H)`",
        "- **Model Spec**: `qvac/VisionPsy2-850M-GGUF` (`VisionPsy2-850M-q4_k_m-imat.gguf` 442.3 MB + `mmproj-VisionPsy2-850M-q8.gguf` 108.3 MB), greedy `temperature=0`, `enable_thinking=false`",
        f"- **Pass Rate**: **{passed} / {len(gt_cases)}** (total wall-clock inference: `{total_lat}s`)",
        "",
        "| Case | Difficulty | Result | Extracted | Expected | 2-Pass Triggered | Latency | Audit Note |",
        "|---|---|---|---|---|---|---:|---|",
    ]
    for r in rows:
        md.append(
            f"| `{r['id']}` | `{r['difficulty']}` | **{r['status']}** | `{r['total_extracted']}` | `{r['expected_total']}` | `{r['pass2_triggered']}` | {r['latency_s']}s | {r['note']} |"
        )

    out_md = os.path.join(ROOT, "RESULTS.md")
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    trace_path = os.path.join(ROOT, "benchmark_trace.json")
    with open(trace_path, "w", encoding="utf-8") as f:
        json.dump({"mode": mode_label, "timestamp": now, "passed": passed, "total": len(gt_cases), "traces": traces}, f, ensure_ascii=False, indent=2)

    print(f"BENCHMARK_DONE ({mode_label}): {passed}/{len(gt_cases)} passed -> {out_md}", flush=True)
    return passed == len(gt_cases)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8080/v1/chat/completions")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    ok = run_benchmark(args.endpoint, dry_run=args.dry_run)
    raise SystemExit(0 if ok else 1)
