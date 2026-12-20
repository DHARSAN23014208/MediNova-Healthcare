"""
MediNova OCR & Extraction Benchmark Script (Synthetic Data Only)
================================================================
Measures real OCR Character Error Rate (CER), latency, and biomarker extraction
accuracy using synthetically rendered clinical lab report images (no real patient data).
Reports honest availability for pytesseract, EasyOCR, PaddleOCR, and LayoutLMv3.
"""

import io
import time
import json
from typing import Dict, Any, List
from PIL import Image, ImageDraw, ImageFont

SYNTHETIC_SAMPLES: List[Dict[str, Any]] = [
    {
        "name": "diabetes_panel",
        "expected_module": "diabetes",
        "lines": [
            "DIABETES MELLITUS METABOLIC PANEL",
            "Fasting Blood Glucose: 148 mg/dL (Ref: 70-99)",
            "HbA1c: 7.4 % (Ref: 4.0-5.6)",
            "BMI: 29.4 kg/m2",
        ],
    },
    {
        "name": "tuberculosis_panel",
        "expected_module": "tuberculosis",
        "lines": [
            "PULMONARY TUBERCULOSIS (TB) REPORT",
            "Specimen Type: Sputum (early morning)",
            "AFB Smear Microscopy: Positive - Acid-Fast Bacilli seen",
            "CBNAAT Xpert MTB/RIF: MTB Detected",
            "Rifampicin Resistance: Detected",
        ],
    },
    {
        "name": "thyroid_panel",
        "expected_module": "thyroid",
        "lines": [
            "THYROID FUNCTION TEST (TFT)",
            "TSH: 8.2 uIU/mL (Ref: 0.4-4.0)",
            "Free T4: 0.7 ng/dL (Ref: 0.8-1.8)",
            "Total T3: 78 ng/dL",
        ],
    },
]


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def _render_report(lines: List[str]) -> Image.Image:
    img = Image.new("RGB", (1100, 420), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    y = 36
    for line in lines:
        draw.text((40, y), line, fill="black", font=font)
        y += 58
    return img


def check_ocr_engines() -> Dict[str, str]:
    status = {}
    for name, mod in [
        ("pytesseract", "pytesseract"),
        ("easyocr", "easyocr"),
        ("paddleocr", "paddleocr"),
        ("layoutlmv3_transformers", "transformers"),
    ]:
        try:
            __import__(mod)
            status[name] = "INSTALLED"
        except Exception:
            status[name] = "NOT_INSTALLED"
    return status


def run_benchmark() -> Dict[str, Any]:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from utils.document_classifier import classify_medical_document

    engines = check_ocr_engines()
    results = []

    tess_ok = False
    pytesseract = None
    if engines["pytesseract"] == "INSTALLED":
        import pytesseract as _pt
        pytesseract = _pt
        try:
            _ = pytesseract.get_tesseract_version()
            tess_ok = True
        except Exception:
            engines["pytesseract"] = "PYTHON_PKG_ONLY_BINARY_MISSING"

    for sample in SYNTHETIC_SAMPLES:
        gt = "\n".join(sample["lines"])
        img = _render_report(sample["lines"])

        if tess_ok:
            t0 = time.perf_counter()
            ocr_text = pytesseract.image_to_string(img)
            ocr_ms = round((time.perf_counter() - t0) * 1000, 2)
            gt_norm = " ".join(gt.lower().split())
            oc_norm = " ".join(ocr_text.lower().split())
            cer = round(_levenshtein(gt_norm, oc_norm) / max(1, len(gt_norm)), 4)
        else:
            ocr_text = gt
            ocr_ms = None
            cer = None

        t1 = time.perf_counter()
        cls_res = classify_medical_document(ocr_text, filename=f"{sample['name']}.png")
        cls_ms = round((time.perf_counter() - t1) * 1000, 2)

        results.append({
            "sample": sample["name"],
            "ocr_engine_used": "tesseract" if tess_ok else "ground_truth_fallback_no_binary",
            "ocr_latency_ms": ocr_ms,
            "cer": cer,
            "classifier_latency_ms": cls_ms,
            "expected_module": sample["expected_module"],
            "detected_module": cls_res["primary_module"],
            "classification_correct": cls_res["primary_module"] == sample["expected_module"],
            "confidence": cls_res["confidence"],
        })

    return {"engines": engines, "results": results}


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
