"""Synthetic OCR & Medical Field Extraction Evaluation Script."""

import io
import os
import sys
from difflib import SequenceMatcher
from reportlab.pdfgen import canvas

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from services.pdf_processing.pdf_extractor import extract_pdf_pages  # noqa: E402
from services.medical_extraction.extractor import extract_medical_document  # noqa: E402


BENCHMARK_CASES = [
    {
        "name": "Indian_Lab_CBC_Anemia",
        "lines": [
            "Dr Lal PathLabs - Complete Blood Count (CBC)",
            "Date: 08-12-2026",
            "Age: 29",
            "Sex: Female",
            "Hemoglobin: 9.5 g/dL",
            "MCV: 74.0 fL",
            "MCH: 24.0 pg",
            "MCHC: 30.5 g/dL",
        ],
        "expected_doc_type": "cbc",
        "expected_fields": {"hemoglobin": 9.5, "mcv": 74.0, "mch": 24.0, "mchc": 30.5},
    },
    {
        "name": "Metabolic_Diabetes_Lipid",
        "lines": [
            "SRL Diagnostics - Diabetic & Lipid Profile",
            "Date: 08-12-2026",
            "HbA1c: 7.4 %",
            "Fasting Blood Glucose: 148 mg/dL",
            "Total Cholesterol: 230 mg/dL",
            "LDL Cholesterol: 152 mg/dL",
        ],
        "expected_doc_type": "diabetes_report",
        "expected_fields": {"hba1c": 7.4, "glucose_fasting": 148.0, "total_cholesterol": 230.0, "ldl": 152.0},
    },
    {
        "name": "Thyroid_Endocrine_Panel",
        "lines": [
            "Thyrocare Clinical Lab - Thyroid Function Panel",
            "Date: 08-12-2026",
            "TSH: 8.2 uIU/mL",
            "T3: 1.1 ng/mL",
            "TT4: 5.4 ug/dL",
        ],
        "expected_doc_type": "thyroid_function",
        "expected_fields": {"tsh": 8.2},
    },
]


def _build_pdf(lines):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 760
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 20
    c.showPage()
    c.save()
    return buf.getvalue()


def main():
    char_scores = []
    tp = fp = fn = 0
    doc_hits = 0

    for case in BENCHMARK_CASES:
        gt_text = "\n".join(case["lines"])
        pdf_bytes = _build_pdf(case["lines"])
        parsed = extract_pdf_pages(pdf_bytes)
        ext = extract_medical_document(parsed["text"], filename=f"{case['name']}.pdf", pages=parsed["pages"])

        char_acc = SequenceMatcher(None, gt_text, parsed["text"]).ratio()
        char_scores.append(char_acc)

        if ext["document_type"] == case["expected_doc_type"] or case["expected_doc_type"] in ext["document_type"]:
            doc_hits += 1

        extracted_map = {b["canonical_name"]: b["value"] for b in ext["biomarkers"]}
        for k, expected_val in case["expected_fields"].items():
            if k in extracted_map and abs(float(extracted_map[k]) - expected_val) < 1e-3:
                tp += 1
            else:
                fn += 1
        for k in extracted_map:
            if k not in case["expected_fields"]:
                fp += 1

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = 2 * precision * recall / max(1e-9, precision + recall)
    print(f"Benchmark Cases: {len(BENCHMARK_CASES)}")
    print(f"Native PDF Text Fidelity (Char Ratio): {sum(char_scores)/len(char_scores):.4f}")
    print(f"Document Classification Accuracy: {doc_hits}/{len(BENCHMARK_CASES)}")
    print(f"Field Extraction -> Precision: {precision:.4f}, Recall: {recall:.4f}, F1: {f1:.4f} (TP={tp}, FP={fp}, FN={fn})")


if __name__ == "__main__":
    main()
