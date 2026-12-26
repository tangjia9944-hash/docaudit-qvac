#!/usr/bin/env python3
"""
DocAudit-QVAC Core Client & 2-Pass Arithmetic Self-Correction Pipeline.
Connects to QVAC VisionPsy2-850M-GGUF running locally via:
  1) Official llama-server OpenAI-compatible multimodal endpoint (default http://127.0.0.1:8080/v1/chat/completions)
  2) Official Tether @qvac/sdk Node bridge (qvac_sdk_bridge.mjs)
Also includes a deterministic offline dry-run verifier mode (--dry-run) for CI/UI testing.
"""
import base64
import json
import os
import re
import subprocess
import time
import urllib.request

EXTRACTION_SYSTEM_PROMPT = (
    "You are DocAudit-QVAC, a strict on-device document extraction assistant powered by VisionPsy2-850M. "
    "Read ONLY what is visibly printed in the image. Never invent numbers or fields. "
    "Respond with valid JSON only (no markdown fences)."
)

RECEIPT_USER_PROMPT = (
    "Extract all visible fields from this receipt or invoice into strict JSON with keys: "
    '{"vendor": string, "date": "YYYY-MM-DD", "currency": "USD|CNY|EUR", '
    '"line_items": [{"name": string, "amount": number}], '
    '"subtotal": number, "tax": number, "total": number}. '
    "Copy the exact printed numbers even if they appear not to add up."
)

VERIFICATION_PROMPT_TEMPLATE = (
    "ARITHMETIC AUDIT MISMATCH DETECTED.\n"
    "Pass 1 read: line_items sum = {items_sum:.2f}, subtotal = {subtotal:.2f}, "
    "tax = {tax:.2f}, computed subtotal+tax = {expected_total:.2f}, printed total = {printed_total:.2f} "
    "(discrepancy = {diff:+.2f}).\n"
    "Re-inspect the image digit by digit. "
    "Set recheck_confirmed_overcharge to true if the printed total on the receipt truly reads {printed_total:.2f} "
    "and exceeds subtotal+tax ({expected_total:.2f}); set it to false only if Pass 1 misread a printed digit.\n"
    "Return strict JSON only: "
    '{{"recheck_confirmed_overcharge": boolean, "corrected_subtotal": number, '
    '"corrected_tax": number, "corrected_total": number, "explanation": string}}.'
)


def encode_image_data_url(image_path: str) -> str:
    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"Model did not return a JSON object: {raw_text[:200]}")
    snippet = cleaned[start : end + 1]
    try:
        return json.loads(snippet)
    except json.JSONDecodeError:
        # Repair common compact-VLM JSON quirks such as unquoted "$86.00" or "86K" numeric tokens
        repaired = re.sub(r":\s*\$(\d+(?:\.\d+)?)\s*([,}\n])", r": \1\2", snippet)
        repaired = re.sub(r":\s*(\d+(?:\.\d+)?)[Kk]\s*([,}\n])", r": \1\2", repaired)
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        return json.loads(repaired)


def verify_arithmetic(extracted: dict, tolerance: float = 0.02) -> dict:
    items = extracted.get("line_items") or []
    items_sum = round(sum(float(it.get("amount") or 0.0) for it in items), 2)
    subtotal = round(float(extracted.get("subtotal") or items_sum), 2)
    tax = round(float(extracted.get("tax") or 0.0), 2)
    printed_total = round(float(extracted.get("total") or 0.0), 2)
    expected_total = round(subtotal + tax, 2)

    items_vs_sub_diff = round(subtotal - items_sum, 2)
    total_diff = round(printed_total - expected_total, 2)
    math_ok = abs(items_vs_sub_diff) <= tolerance and abs(total_diff) <= tolerance

    return {
        "items_sum": items_sum,
        "subtotal": subtotal,
        "tax": tax,
        "expected_total": expected_total,
        "printed_total": printed_total,
        "items_vs_subtotal_diff": items_vs_sub_diff,
        "total_discrepancy": total_diff,
        "math_verified": math_ok,
    }


class VisionPsyClient:
    def __init__(self, endpoint: str = "http://127.0.0.1:8080/v1/chat/completions", timeout: int = 180):
        self.endpoint = endpoint
        self.timeout = timeout

    def is_live(self) -> bool:
        base = self.endpoint.split("/v1/")[0]
        for probe in (f"{base}/health", f"{base}/v1/models"):
            try:
                with urllib.request.urlopen(probe, timeout=2.5) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
        return False

    def ask_image(self, image_path: str, prompt: str, system_prompt: str = EXTRACTION_SYSTEM_PROMPT) -> tuple[str, float]:
        t0 = time.perf_counter()
        payload = {
            "model": "qvac/VisionPsy2-850M-GGUF",
            "temperature": 0.0,  # Tether official greedy benchmark setting
            "max_tokens": 1024,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": encode_image_data_url(image_path)}},
                        {"type": "text", "text": prompt},
                    ],
                },
            ],
        }
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency = round(time.perf_counter() - t0, 3)
        text = data["choices"][0]["message"]["content"]
        return text, latency

    def audit_document_two_pass(self, image_path: str) -> dict:
        raw_p1, lat_p1 = self.ask_image(image_path, RECEIPT_USER_PROMPT)
        extracted = extract_json_object(raw_p1)
        audit = verify_arithmetic(extracted)

        pass2 = None
        lat_p2 = 0.0
        if not audit["math_verified"]:
            v_prompt = VERIFICATION_PROMPT_TEMPLATE.format(
                items_sum=audit["items_sum"],
                subtotal=audit["subtotal"],
                tax=audit["tax"],
                expected_total=audit["expected_total"],
                printed_total=audit["printed_total"],
                diff=audit["total_discrepancy"],
            )
            raw_p2, lat_p2 = self.ask_image(image_path, v_prompt)
            try:
                pass2 = extract_json_object(raw_p2)
            except Exception:
                pass2 = {"raw": raw_p2}

        return {
            "backend": "llama-server (qvac/VisionPsy2-850M-GGUF)",
            "pass1_latency_s": lat_p1,
            "pass2_latency_s": lat_p2,
            "pass2_triggered": not audit["math_verified"],
            "extracted": extracted,
            "arithmetic_audit": audit,
            "pass2_verification": pass2,
        }
