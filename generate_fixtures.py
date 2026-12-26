#!/usr/bin/env python3
"""
Generates 5 deterministic, PII-free synthetic visual document & chart test fixtures
for DocAudit-QVAC (Track 1: Everyday Apps — VisionPsy Hackathon), including tricky
rotated/noisy thermal receipts, bilingual tables, intentional billing overcharges,
and a quarterly revenue bar chart where plain text OCR fails.
"""
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(ROOT, "test_fixtures")
os.makedirs(OUT_DIR, exist_ok=True)

F_MONO = r"C:\Windows\Fonts\consola.ttf"
F_MONO_B = r"C:\Windows\Fonts\consolab.ttf"
F_SANS = r"C:\Windows\Fonts\segoeui.ttf"
F_SANS_B = r"C:\Windows\Fonts\segoeuib.ttf"
F_ZH = r"C:\Windows\Fonts\msyh.ttc"
F_ZH_B = r"C:\Windows\Fonts\msyhbd.ttc"


def fnt(p, sz):
    return ImageFont.truetype(p, sz)


def make_clean_receipt(path):
    W, H = 640, 880
    img = Image.new("RGB", (W, H), (252, 251, 248))
    d = ImageDraw.Draw(img)
    d.text((145, 42), "HARBOR ROASTERY CAFE", fill=(20, 20, 20), font=fnt(F_MONO_B, 28))
    d.text((165, 82), "412 Pier Way · Receipt #HR-9042", fill=(70, 70, 70), font=fnt(F_MONO, 17))
    d.text((195, 110), "Date: 2026-12-19  09:42", fill=(70, 70, 70), font=fnt(F_MONO, 17))
    d.line((44, 152, W - 44, 152), fill=(60, 60, 60), width=2)

    items = [
        ("2x Flat White (Oat)", "$11.00"),
        ("1x Almond Croissant", "$5.50"),
        ("1x Avocado Toast", "$13.50"),
        ("1x Cold Brew Bottle", "$6.00"),
    ]
    y = 184
    for name, price in items:
        d.text((54, y), name, fill=(20, 20, 20), font=fnt(F_MONO, 22))
        pw = d.textlength(price, font=fnt(F_MONO, 22))
        d.text((W - 54 - pw, y), price, fill=(20, 20, 20), font=fnt(F_MONO, 22))
        y += 52

    d.line((44, y + 16, W - 44, y + 16), fill=(60, 60, 60), width=2)
    y += 42
    for lbl, val, bold in [("Subtotal", "$36.00", False), ("Sales Tax (8.5%)", "$3.06", False), ("TOTAL DUE", "$39.06", True)]:
        ff = fnt(F_MONO_B if bold else F_MONO, 26 if bold else 22)
        d.text((54, y), lbl, fill=(15, 15, 15), font=ff)
        vw = d.textlength(val, font=ff)
        d.text((W - 54 - vw, y), val, fill=(15, 15, 15), font=ff)
        y += 48

    d.text((140, H - 80), "Thank you · Paid via Card ****4821", fill=(90, 90, 90), font=fnt(F_MONO, 17))
    img.save(path)


def make_skewed_noisy_receipt(path):
    W, H = 640, 880
    img = Image.new("RGB", (W, H), (234, 232, 226))
    d = ImageDraw.Draw(img)
    ink = (68, 68, 72)  # Faded thermal printer ink
    d.text((130, 48), "METRO EXPRESS HARDWARE", fill=ink, font=fnt(F_MONO_B, 27))
    d.text((150, 88), "Store #088 · Date: 2026-12-21", fill=(95, 95, 100), font=fnt(F_MONO, 18))
    d.line((48, 134, W - 48, 134), fill=(110, 110, 110), width=2)

    items = [
        ("USB-C 100W Braided Cable", "$18.00"),
        ("Aluminum Laptop Stand", "$42.00"),
        ("AA Alkaline 8-Pack", "$9.50"),
    ]
    y = 168
    for name, price in items:
        d.text((52, y), name, fill=ink, font=fnt(F_MONO, 21))
        pw = d.textlength(price, font=fnt(F_MONO, 21))
        d.text((W - 52 - pw, y), price, fill=ink, font=fnt(F_MONO, 21))
        y += 58

    d.line((48, y + 18, W - 48, y + 18), fill=(110, 110, 110), width=2)
    y += 48
    for lbl, val, bold in [("SUBTOTAL", "$69.50", False), ("TAX (10.0%)", "$6.95", False), ("TOTAL", "$76.45", True)]:
        ff = fnt(F_MONO_B if bold else F_MONO, 26 if bold else 22)
        d.text((52, y), lbl, fill=ink, font=ff)
        vw = d.textlength(val, font=ff)
        d.text((W - 52 - vw, y), val, fill=ink, font=ff)
        y += 52

    # Simulate real phone-photo degradation: slight blur + thermal paper speckle + 6.5 deg rotation
    arr = np.asarray(img, dtype=np.float32)
    rng = np.random.default_rng(77)
    noise = rng.normal(0, 9.5, arr.shape)
    noisy = Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))
    noisy = noisy.filter(ImageFilter.GaussianBlur(radius=0.6))
    rotated = noisy.rotate(6.5, expand=True, fillcolor=(45, 48, 54), resample=Image.Resampling.BICUBIC)
    rotated.save(path)


def make_bilingual_invoice(path):
    W, H = 960, 680
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((30, 30, W - 30, H - 30), outline=(30, 64, 175), width=3)
    d.text((56, 52), "COMMERCIAL SERVICE INVOICE / 服务电子发票", fill=(30, 64, 175), font=fnt(F_ZH_B, 28))
    d.text((56, 98), "Vendor 销售方: Pacific Cloud Labs Ltd. (太平洋云端科技)", fill=(25, 25, 25), font=fnt(F_ZH, 19))
    d.text((56, 130), "Invoice No: INV-2026-8841   |   Date 开票日期: 2026-12-22", fill=(70, 70, 70), font=fnt(F_ZH, 18))

    # Table header
    d.rectangle((54, 182, W - 54, 224), fill=(239, 246, 255), outline=(147, 197, 253), width=1)
    d.text((68, 192), "Description 项目名称", fill=(30, 58, 138), font=fnt(F_ZH_B, 18))
    d.text((560, 192), "Qty", fill=(30, 58, 138), font=fnt(F_ZH_B, 18))
    d.text((710, 192), "Amount (USD)", fill=(30, 58, 138), font=fnt(F_ZH_B, 18))

    rows = [
        ("Edge GPU Inference Node (边缘推理节点)", "2", "$120.00"),
        ("Dedicated SSD Storage 2TB (高速存储)", "1", "$45.00"),
        ("Priority Technical Support (技术支持)", "1", "$35.00"),
    ]
    y = 246
    for desc, qty, amt in rows:
        d.text((68, y), desc, fill=(20, 20, 20), font=fnt(F_ZH, 19))
        d.text((568, y), qty, fill=(20, 20, 20), font=fnt(F_ZH, 19))
        d.text((730, y), amt, fill=(20, 20, 20), font=fnt(F_ZH, 19))
        d.line((54, y + 38, W - 54, y + 38), fill=(226, 232, 240), width=1)
        y += 58

    y += 16
    d.text((520, y), "Subtotal 小计: $200.00", fill=(50, 50, 50), font=fnt(F_ZH, 20))
    d.text((520, y + 38), "VAT Tax 税额 (6%): $12.00", fill=(50, 50, 50), font=fnt(F_ZH, 20))
    d.text((520, y + 82), "Grand Total 价税合计: $212.00", fill=(30, 64, 175), font=fnt(F_ZH_B, 24))
    img.save(path)


def make_math_mismatch_receipt(path):
    """Tricky case: intentional $5.00 overcharge on printed total ($48.50 vs true $43.50)."""
    W, H = 640, 860
    img = Image.new("RGB", (W, H), (253, 252, 249))
    d = ImageDraw.Draw(img)
    d.text((135, 44), "BISTRO LUNA DINNER", fill=(20, 20, 20), font=fnt(F_MONO_B, 28))
    d.text((170, 86), "Table 14 · Date: 2026-12-23", fill=(80, 80, 80), font=fnt(F_MONO, 18))
    d.line((44, 132, W - 44, 132), fill=(60, 60, 60), width=2)

    items = [
        ("1x Grilled Salmon", "$24.00"),
        ("1x Caesar Salad", "$11.50"),
        ("1x Sparkling Water", "$4.00"),
    ]
    y = 166
    for name, price in items:
        d.text((54, y), name, fill=(20, 20, 20), font=fnt(F_MONO, 22))
        pw = d.textlength(price, font=fnt(F_MONO, 22))
        d.text((W - 54 - pw, y), price, fill=(20, 20, 20), font=fnt(F_MONO, 22))
        y += 54

    d.line((44, y + 14, W - 44, y + 14), fill=(60, 60, 60), width=2)
    y += 42
    # True subtotal = 39.50, tax = 4.00 -> True Total = 43.50, but printed TOTAL erroneously says $48.50!
    for lbl, val, bold in [("Subtotal", "$39.50", False), ("Tax", "$4.00", False), ("TOTAL CHARGED", "$48.50", True)]:
        ff = fnt(F_MONO_B if bold else F_MONO, 26 if bold else 22)
        d.text((54, y), lbl, fill=(180, 25, 25) if bold else (20, 20, 20), font=ff)
        vw = d.textlength(val, font=ff)
        d.text((W - 54 - vw, y), val, fill=(180, 25, 25) if bold else (20, 20, 20), font=ff)
        y += 52

    d.text((92, H - 84), "Note: Check arithmetic before signing!", fill=(110, 110, 110), font=fnt(F_MONO, 17))
    img.save(path)


def make_revenue_bar_chart(path):
    """Visual reasoning test case where plain OCR cannot align bars to quarters cleanly."""
    W, H = 960, 620
    img = Image.new("RGB", (W, H), (248, 250, 252))
    d = ImageDraw.Draw(img)
    d.text((56, 36), "2026 Quarterly SaaS Revenue ($K USD)", fill=(15, 23, 42), font=fnt(F_SANS_B, 30))
    d.text((56, 78), "Internal Product Studio Telemetry — Q1 to Q4 Comparison", fill=(100, 116, 139), font=fnt(F_SANS, 18))

    # Axes
    x0, y0, x1, y1 = 110, 500, 890, 145
    d.line((x0, y0, x1, y0), fill=(51, 65, 85), width=2)
    d.line((x0, y0, x0, y1), fill=(51, 65, 85), width=2)

    for v in (0, 25, 50, 75, 100):
        yy = y0 - int((v / 100.0) * (y0 - y1))
        d.line((x0, yy, x1, yy), fill=(226, 232, 240), width=1)
        d.text((54, yy - 10), f"${v}K", fill=(100, 116, 139), font=fnt(F_MONO, 16))

    bars = [("Q1 2026", 34, (59, 130, 246)), ("Q2 2026", 52, (59, 130, 246)), ("Q3 2026", 48, (99, 102, 241)), ("Q4 2026", 86, (16, 185, 129))]
    slot = (x1 - x0) // len(bars)
    for idx, (lbl, val, col) in enumerate(bars):
        bx = x0 + idx * slot + 48
        bw = 96
        bh = int((val / 100.0) * (y0 - y1))
        d.rounded_rectangle((bx, y0 - bh, bx + bw, y0), radius=8, fill=col)
        d.text((bx + 20, y0 - bh - 30), f"${val}K", fill=(15, 23, 42), font=fnt(F_MONO_B, 20))
        d.text((bx + 10, y0 + 16), lbl, fill=(30, 41, 59), font=fnt(F_SANS_B, 18))

    img.save(path)


def generate_all():
    make_clean_receipt(os.path.join(OUT_DIR, "case_01_clean_receipt.png"))
    make_skewed_noisy_receipt(os.path.join(OUT_DIR, "case_02_skewed_noisy_receipt.png"))
    make_bilingual_invoice(os.path.join(OUT_DIR, "case_03_bilingual_invoice.png"))
    make_math_mismatch_receipt(os.path.join(OUT_DIR, "case_04_math_mismatch_receipt.png"))
    make_revenue_bar_chart(os.path.join(OUT_DIR, "case_05_revenue_bar_chart.png"))

    gt = [
        {
            "id": "case_01",
            "file": "case_01_clean_receipt.png",
            "kind": "receipt",
            "difficulty": "baseline",
            "expected": {
                "vendor": "HARBOR ROASTERY CAFE",
                "date": "2026-12-19",
                "currency": "USD",
                "subtotal": 36.00,
                "tax": 3.06,
                "total": 39.06,
                "line_items": [
                    {"name": "2x Flat White (Oat)", "amount": 11.00},
                    {"name": "1x Almond Croissant", "amount": 5.50},
                    {"name": "1x Avocado Toast", "amount": 13.50},
                    {"name": "1x Cold Brew Bottle", "amount": 6.00},
                ],
                "expect_math_mismatch": False,
            },
        },
        {
            "id": "case_02",
            "file": "case_02_skewed_noisy_receipt.png",
            "kind": "receipt",
            "difficulty": "tricky_rotated_noisy",
            "expected": {
                "vendor": "METRO EXPRESS HARDWARE",
                "date": "2026-12-21",
                "currency": "USD",
                "subtotal": 69.50,
                "tax": 6.95,
                "total": 76.45,
                "line_items": [
                    {"name": "USB-C 100W Braided Cable", "amount": 18.00},
                    {"name": "Aluminum Laptop Stand", "amount": 42.00},
                    {"name": "AA Alkaline 8-Pack", "amount": 9.50},
                ],
                "expect_math_mismatch": False,
            },
        },
        {
            "id": "case_03",
            "file": "case_03_bilingual_invoice.png",
            "kind": "invoice",
            "difficulty": "tricky_bilingual_table",
            "expected": {
                "vendor": "Pacific Cloud Labs Ltd.",
                "date": "2026-12-22",
                "currency": "USD",
                "subtotal": 200.00,
                "tax": 12.00,
                "total": 212.00,
                "line_items": [
                    {"name": "Edge GPU Inference Node", "amount": 120.00},
                    {"name": "Dedicated SSD Storage 2TB", "amount": 45.00},
                    {"name": "Priority Technical Support", "amount": 35.00},
                ],
                "expect_math_mismatch": False,
            },
        },
        {
            "id": "case_04",
            "file": "case_04_math_mismatch_receipt.png",
            "kind": "receipt",
            "difficulty": "tricky_overcharge_audit",
            "expected": {
                "vendor": "BISTRO LUNA DINNER",
                "date": "2026-12-23",
                "currency": "USD",
                "subtotal": 39.50,
                "tax": 4.00,
                "total": 48.50,
                "true_computed_total": 43.50,
                "line_items": [
                    {"name": "1x Grilled Salmon", "amount": 24.00},
                    {"name": "1x Caesar Salad", "amount": 11.50},
                    {"name": "1x Sparkling Water", "amount": 4.00},
                ],
                "expect_math_mismatch": True,
            },
        },
        {
            "id": "case_05",
            "file": "case_05_revenue_bar_chart.png",
            "kind": "chart_qa",
            "difficulty": "tricky_visual_chart",
            "question": "Which quarter had the highest revenue, what was its exact value, and by how much did it exceed Q1 2026?",
            "expected": {
                "peak_quarter": "Q4 2026",
                "peak_value_k": 86,
                "q1_value_k": 34,
                "delta_over_q1_k": 52,
            },
        },
    ]

    gt_path = os.path.join(OUT_DIR, "ground_truth.json")
    with open(gt_path, "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=2)
    print(f"FIXTURES_READY: 5 images + ground_truth.json in {OUT_DIR}")


if __name__ == "__main__":
    generate_all()
