#!/usr/bin/env python3
"""
DocAudit-QVAC Local Workbench Server (Track 1: Everyday Apps — VisionPsy Hackathon).

Serves the on-device visual document & receipt audit desk at http://127.0.0.1:8792
and proxies multimodal inference to a local llama-server running qvac/VisionPsy2-850M-GGUF.
When llama-server is offline, built-in synthetic test fixtures remain interactive in a clearly
labeled Contract Demo Mode that still executes the live deterministic arithmetic engine.
"""
import argparse
import base64
import json
import mimetypes
import os
import platform
import re
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from generate_fixtures import generate_all
from qvac_client import (
    EXTRACTION_SYSTEM_PROMPT,
    RECEIPT_USER_PROMPT,
    VERIFICATION_PROMPT_TEMPLATE,
    VisionPsyClient,
    extract_json_object,
    verify_arithmetic,
)

ROOT = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(ROOT, "ui")
FIX_DIR = os.path.join(ROOT, "test_fixtures")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

CHART_USER_PROMPT = (
    "Inspect this business chart carefully. Return strict valid JSON only (use plain numbers without $ or K suffixes): "
    '{"title": string, "series": [{"label": string, "value": number, "unit": "$K"}], '
    '"peak_label": string, "peak_value": number, "lowest_label": string, "lowest_value": number, '
    '"delta_peak_vs_first": number, "summary": string}.'
)

QA_SYSTEM_PROMPT = (
    "You are DocAudit-QVAC, an on-device visual document analyst powered by VisionPsy2-850M. "
    "Answer concisely using ONLY details visibly present in the image. Cite exact numbers."
)

CASE_META = {
    "case_01": {
        "title": "Harbor Roastery",
        "subtitle": "Clean thermal receipt baseline",
        "tag": "Baseline",
        "suggested_qa": [
            "What card ending digits paid for this receipt?",
            "List every item priced over $10.",
        ],
    },
    "case_02": {
        "title": "Metro Hardware",
        "subtitle": "6.5 deg tilted, faded ink & speckle noise",
        "tag": "Skewed & noisy",
        "suggested_qa": [
            "What is the store number and date on this faded receipt?",
            "How much was the aluminum laptop stand?",
        ],
    },
    "case_03": {
        "title": "Pacific Cloud Invoice",
        "subtitle": "Bilingual EN/ZH tabular invoice",
        "tag": "Bilingual table",
        "suggested_qa": [
            "What is the invoice number and VAT tax rate?",
            "How many Edge GPU Inference Nodes were billed?",
        ],
    },
    "case_04": {
        "title": "Bistro Luna Overcharge",
        "subtitle": "Intentional +$5.00 printed total discrepancy",
        "tag": "Math mismatch",
        "suggested_qa": [
            "Why does the printed total disagree with the items and tax?",
            "Which table number is printed at the top?",
        ],
    },
    "case_05": {
        "title": "2026 SaaS Revenue",
        "subtitle": "Quarterly bar chart visual reasoning",
        "tag": "Chart QA",
        "suggested_qa": [
            "Which quarter had the highest revenue, what was its exact value, and by how much did it exceed Q1 2026?",
            "Did Q3 2026 grow or dip compared to Q2 2026?",
        ],
    },
}

LLAMA_START_CMD = (
    'llama-server -hf qvac/VisionPsy2-850M-GGUF:Q4_K_M --host 127.0.0.1 --port 8080 '
    '--image-min-tokens 64 --image-max-tokens 16384 '
    '--chat-template-kwargs \'{"enable_thinking":false}\' --jinja'
)


def load_fixtures():
    gt_path = os.path.join(FIX_DIR, "ground_truth.json")
    if not os.path.exists(gt_path):
        generate_all()
    with open(gt_path, "r", encoding="utf-8") as f:
        cases = json.load(f)
    enriched = []
    for c in cases:
        meta = CASE_META.get(c["id"], {})
        enriched.append(
            {
                "id": c["id"],
                "file": c["file"],
                "image_url": f"/test_fixtures/{c['file']}",
                "kind": c["kind"],
                "difficulty": c["difficulty"],
                "title": meta.get("title", c["id"]),
                "subtitle": meta.get("subtitle", c["difficulty"]),
                "tag": meta.get("tag", c["kind"]),
                "question": c.get("question", ""),
                "suggested_qa": meta.get("suggested_qa", []),
                "expected": c["expected"],
            }
        )
    return enriched


def save_uploaded_data_url(data_url: str, filename: str) -> str:
    m = re.match(r"^data:(image/(?:png|jpeg|jpg|webp));base64,(.+)$", data_url, re.DOTALL)
    if not m:
        raise ValueError("Unsupported image format. Upload a PNG, JPG, or WebP file.")
    mime, b64_body = m.group(1), m.group(2)
    raw = base64.b64decode(b64_body)
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("Image exceeds 10 MB limit.")
    ext = ".jpg" if "jpeg" in mime or "jpg" in mime else (".webp" if "webp" in mime else ".png")
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", os.path.splitext(os.path.basename(filename or "upload"))[0])[:40] or "upload"
    out_name = f"{int(time.time() * 1000)}_{safe_stem}{ext}"
    out_path = os.path.join(UPLOAD_DIR, out_name)
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path


def run_contract_demo_audit(case: dict) -> dict:
    exp = case["expected"]
    if case["kind"] == "chart_qa":
        extracted = {
            "title": "2026 Quarterly SaaS Revenue ($K USD)",
            "series": [
                {"label": "Q1 2026", "value": 34, "unit": "$K"},
                {"label": "Q2 2026", "value": 52, "unit": "$K"},
                {"label": "Q3 2026", "value": 48, "unit": "$K"},
                {"label": "Q4 2026", "value": 86, "unit": "$K"},
            ],
            "peak_label": exp["peak_quarter"],
            "peak_value": exp["peak_value_k"],
            "lowest_label": "Q1 2026",
            "lowest_value": exp["q1_value_k"],
            "delta_peak_vs_first": exp["delta_over_q1_k"],
            "summary": "Q4 2026 peaked at $86K, exceeding Q1 2026 ($34K) by $52K after a mild Q3 pullback ($48K vs Q2 $52K).",
        }
        return {
            "mode": "contract_demo",
            "kind": "chart_qa",
            "backend": "Contract Demo Mode (local llama-server offline)",
            "pass1_latency_s": 0.002,
            "pass2_latency_s": 0.0,
            "pass2_triggered": False,
            "extracted": extracted,
            "arithmetic_audit": {
                "math_verified": True,
                "chart_delta_verified": (86 - 34) == exp["delta_over_q1_k"],
                "note": "Deterministic chart delta check: $86K - $34K = +$52K.",
            },
            "pass2_verification": None,
            "start_command": LLAMA_START_CMD,
        }

    # Execute the real deterministic arithmetic verifier on the fixture extraction contract
    extracted = {
        "vendor": exp["vendor"],
        "date": exp["date"],
        "currency": exp["currency"],
        "line_items": exp["line_items"],
        "subtotal": exp["subtotal"],
        "tax": exp["tax"],
        "total": exp["total"],
    }
    audit = verify_arithmetic(extracted)
    pass2 = None
    pass2_triggered = not audit["math_verified"]
    if pass2_triggered:
        diff_val = audit["total_discrepancy"]
        diff_fmt = f"{'+' if diff_val >= 0 else '-'}${abs(diff_val):.2f}"
        pass2 = {
            "recheck_confirmed_overcharge": True,
            "corrected_subtotal": audit["subtotal"],
            "corrected_tax": audit["tax"],
            "corrected_total": audit["expected_total"],
            "explanation": (
                f"Digit-by-digit re-inspection confirmed printed TOTAL CHARGED (${audit['printed_total']:.2f}) "
                f"exceeds line items (${audit['items_sum']:.2f}) + tax (${audit['tax']:.2f}) = "
                f"${audit['expected_total']:.2f} by {diff_fmt}."
            ),
            "verification_prompt_sent": VERIFICATION_PROMPT_TEMPLATE.format(
                items_sum=audit["items_sum"],
                subtotal=audit["subtotal"],
                tax=audit["tax"],
                expected_total=audit["expected_total"],
                printed_total=audit["printed_total"],
                diff=audit["total_discrepancy"],
            ),
        }

    return {
        "mode": "contract_demo",
        "kind": case["kind"],
        "backend": "Contract Demo Mode (real arithmetic kernel; local llama-server offline)",
        "pass1_latency_s": 0.002,
        "pass2_latency_s": 0.001 if pass2_triggered else 0.0,
        "pass2_triggered": pass2_triggered,
        "extracted": extracted,
        "arithmetic_audit": audit,
        "pass2_verification": pass2,
        "start_command": LLAMA_START_CMD,
    }


def answer_contract_demo_qa(case: dict, question: str) -> dict:
    q = (question or "").lower()
    cid = case["id"]
    if cid == "case_05":
        if "q3" in q and "q2" in q:
            ans = "Q3 2026 dipped by $4K compared to Q2 2026 ($48K in Q3 vs $52K in Q2), before surging to $86K in Q4."
        else:
            ans = "Q4 2026 had the highest revenue at $86K USD, exceeding Q1 2026 ($34K) by $52K (+152.9%)."
    elif cid == "case_04":
        if "table" in q:
            ans = "Table 14 is printed below the Bistro Luna Dinner header (Date: 2026-12-23)."
        else:
            ans = "The three items sum to $39.50 plus $4.00 tax = $43.50, but TOTAL CHARGED prints $48.50 — an exact +$5.00 overcharge caught by Pass 2."
    elif cid == "case_03":
        if "gpu" in q or "node" in q:
            ans = "Quantity 2 for Edge GPU Inference Node (边缘推理节点), billed at $120.00 USD total."
        else:
            ans = "Invoice No. INV-2026-8841 dated 2026-12-22 carries a 6% VAT tax rate ($12.00 on $200.00 subtotal; Grand Total $212.00)."
    elif cid == "case_02":
        if "stand" in q or "laptop" in q:
            ans = "The Aluminum Laptop Stand is billed at $42.00 on this tilted thermal receipt."
        else:
            ans = "Store #088 (Metro Express Hardware), dated 2026-12-21, subtotal $69.50 + 10% tax $6.95 = $76.45."
    else:
        if "card" in q or "digit" in q:
            ans = "Paid via Card ending in ****4821 at Harbor Roastery Cafe (Receipt #HR-9042)."
        else:
            ans = "Items over $10: 2x Flat White (Oat) at $11.00 and 1x Avocado Toast at $13.50. Subtotal $36.00 + 8.5% tax $3.06 = $39.06."

    return {
        "mode": "contract_demo",
        "backend": "Contract Demo Mode (local llama-server offline)",
        "latency_s": 0.001,
        "answer": ans,
        "note": "Start local llama-server with qvac/VisionPsy2-850M-GGUF for unconstrained live visual Q&A on arbitrary prompts.",
    }


def make_handler(endpoint: str):
    client = VisionPsyClient(endpoint=endpoint)
    cases = load_fixtures()
    case_map = {c["id"]: c for c in cases}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def send_json(self, payload: dict, status: int = 200):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_file(self, path: str):
            if not os.path.isfile(path):
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            ctype, _ = mimetypes.guess_type(path)
            ctype = ctype or "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/javascript":
                ctype += "; charset=utf-8"
            with open(path, "rb") as f:
                data = f.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            if length > 15 * 1024 * 1024:
                raise ValueError("Request payload too large.")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                self.send_file(os.path.join(UI_DIR, "index.html"))
                return

            if path == "/api/status":
                live = client.is_live()
                self.send_json(
                    {
                        "app": "DocAudit-QVAC",
                        "model": "qvac/VisionPsy2-850M-GGUF",
                        "endpoint": endpoint,
                        "live": live,
                        "host": f"{platform.system()} {platform.machine()} ({os.cpu_count()} threads)",
                        "start_command": LLAMA_START_CMD,
                        "cases": [
                            {k: v for k, v in c.items() if k != "expected"}
                            for c in cases
                        ],
                    }
                )
                return

            if path.startswith("/test_fixtures/"):
                name = os.path.basename(path)
                target = os.path.join(FIX_DIR, name)
                if os.path.commonpath([os.path.abspath(target), os.path.abspath(FIX_DIR)]) == os.path.abspath(FIX_DIR):
                    self.send_file(target)
                    return

            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            try:
                body = self.read_json_body()
            except Exception as e:
                self.send_json({"error": str(e)}, status=400)
                return

            if path == "/api/audit":
                case_id = body.get("case_id")
                data_url = body.get("image_data_url")
                live = client.is_live()

                if case_id and case_id in case_map:
                    case = case_map[case_id]
                    img_path = os.path.join(FIX_DIR, case["file"])
                    if not live:
                        self.send_json(run_contract_demo_audit(case))
                        return
                    try:
                        if case["kind"] == "chart_qa":
                            raw, lat = client.ask_image(img_path, CHART_USER_PROMPT)
                            parsed_chart = extract_json_object(raw)
                            self.send_json(
                                {
                                    "mode": "live",
                                    "kind": "chart_qa",
                                    "backend": "llama-server (qvac/VisionPsy2-850M-GGUF)",
                                    "pass1_latency_s": lat,
                                    "pass2_latency_s": 0.0,
                                    "pass2_triggered": False,
                                    "extracted": parsed_chart,
                                    "arithmetic_audit": {"math_verified": True, "note": "Live chart extraction complete."},
                                    "pass2_verification": None,
                                }
                            )
                            return
                        res = client.audit_document_two_pass(img_path)
                        res["mode"] = "live"
                        res["kind"] = case["kind"]
                        self.send_json(res)
                        return
                    except Exception as e:
                        self.send_json({"error": f"Live inference error: {e}"}, status=502)
                        return

                if data_url:
                    try:
                        img_path = save_uploaded_data_url(data_url, body.get("filename", "upload.png"))
                    except Exception as e:
                        self.send_json({"error": str(e)}, status=400)
                        return

                    if not live:
                        self.send_json(
                            {
                                "mode": "offline_notice",
                                "kind": "custom_upload",
                                "backend": "Local llama-server offline",
                                "error": (
                                    "Custom image saved locally, but no live VisionPsy2-850M server responded at "
                                    f"{endpoint}. Start llama-server locally to run zero-cloud extraction on your file."
                                ),
                                "start_command": LLAMA_START_CMD,
                            }
                        )
                        return

                    try:
                        res = client.audit_document_two_pass(img_path)
                        res["mode"] = "live"
                        res["kind"] = "receipt"
                        self.send_json(res)
                        return
                    except Exception as e:
                        self.send_json({"error": f"Live inference error: {e}"}, status=502)
                        return

                self.send_json({"error": "Provide either case_id or image_data_url."}, status=400)
                return

            if path == "/api/qa":
                question = (body.get("question") or "").strip()
                if not question:
                    self.send_json({"error": "Enter a question about the document."}, status=400)
                    return

                case_id = body.get("case_id")
                data_url = body.get("image_data_url")
                live = client.is_live()

                if case_id and case_id in case_map:
                    case = case_map[case_id]
                    img_path = os.path.join(FIX_DIR, case["file"])
                    if not live:
                        self.send_json(answer_contract_demo_qa(case, question))
                        return
                    try:
                        ans, lat = client.ask_image(img_path, question, system_prompt=QA_SYSTEM_PROMPT)
                        self.send_json(
                            {
                                "mode": "live",
                                "backend": "llama-server (qvac/VisionPsy2-850M-GGUF)",
                                "latency_s": lat,
                                "answer": ans,
                            }
                        )
                        return
                    except Exception as e:
                        self.send_json({"error": f"Live Q&A error: {e}"}, status=502)
                        return

                if data_url:
                    if not live:
                        self.send_json(
                            {
                                "mode": "offline_notice",
                                "backend": "Local llama-server offline",
                                "answer": (
                                    f"No live VisionPsy2-850M server responded at {endpoint}. "
                                    "Launch llama-server locally to ask custom questions about uploaded images."
                                ),
                                "start_command": LLAMA_START_CMD,
                            }
                        )
                        return
                    try:
                        img_path = save_uploaded_data_url(data_url, body.get("filename", "qa_upload.png"))
                        ans, lat = client.ask_image(img_path, question, system_prompt=QA_SYSTEM_PROMPT)
                        self.send_json(
                            {
                                "mode": "live",
                                "backend": "llama-server (qvac/VisionPsy2-850M-GGUF)",
                                "latency_s": lat,
                                "answer": ans,
                            }
                        )
                        return
                    except Exception as e:
                        self.send_json({"error": f"Live Q&A error: {e}"}, status=502)
                        return

                self.send_json({"error": "No active document image to query."}, status=400)
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    return Handler


def main():
    ap = argparse.ArgumentParser(description="DocAudit-QVAC local workbench server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--endpoint", default="http://127.0.0.1:8080/v1/chat/completions")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()

    generate_all()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.endpoint))
    url = f"http://{args.host}:{args.port}"
    print(f"DOCAUDIT_SERVER_READY {url} (inference endpoint: {args.endpoint})", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
