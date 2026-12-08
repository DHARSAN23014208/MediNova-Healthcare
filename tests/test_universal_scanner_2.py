"""Comprehensive tests for MediNova Universal Medical Intelligence Scanner 2.0."""

import io
import os
import sys
import unittest
from PIL import Image
from reportlab.pdfgen import canvas

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import app  # noqa: E402
from services.ocr.preprocessor import preprocess_image_for_ocr  # noqa: E402
from services.medical_extraction.extractor import extract_medical_document  # noqa: E402
from utils.disease_compatibility import evaluate_13_disease_compatibility  # noqa: E402


def _make_pdf_bytes(pages_lines) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for page_lines in pages_lines:
        y = 760
        for ln in page_lines:
            c.drawString(50, y, ln)
            y -= 20
        c.showPage()
    c.save()
    return buf.getvalue()


class TestUniversalScanner2(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.testing = True

    def test_preprocessing_handles_noisy_lowres_image(self):
        img = Image.new("RGB", (400, 300), color=(240, 240, 240))
        out_img, meta = preprocess_image_for_ocr(img)
        self.assertEqual(out_img.mode, "RGB")
        self.assertTrue(meta["contrast_enhanced"])

    def test_cbc_compatible_path_a_and_anemia_ml_verification(self):
        pdf_bytes = _make_pdf_bytes([
            [
                "Apollo Diagnostics Laboratory Report",
                "Complete Blood Count (CBC)",
                "Date: 08-12-2026",
                "Age: 34",
                "Sex: Female",
                "Hemoglobin: 9.2 g/dL (12.0-15.5)",
                "MCV: 72.0 fL",
                "MCH: 23.5 pg",
                "MCHC: 30.1 g/dL",
            ]
        ])
        resp = self.client.post(
            "/scan-report",
            data={"report_files": (io.BytesIO(pdf_bytes), "cbc_anemia.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["compatibility"]["routing_path"], "PATH_A_COMPATIBLE")
        job_id = body["job_id"]

        # Verify & execute compatible ML models
        v_resp = self.client.post(
            "/scan-report/verify",
            json={"job_id": job_id, "biomarkers": body["extraction"]["biomarkers"]},
        )
        self.assertEqual(v_resp.status_code, 200)
        v_data = v_resp.get_json()
        self.assertTrue(v_data["verified"])
        self.assertGreaterEqual(len(v_data["ml_predictions"]), 1)
        self.assertEqual(v_data["ml_predictions"][0]["disease_id"], "anemia")

    def test_unsupported_radiology_report_uses_path_b_general_guidance(self):
        pdf_bytes = _make_pdf_bytes([
            [
                "City Radiology & Imaging Centre",
                "CT Scan Report - Chest",
                "Date: 08-12-2026",
                "Findings: Mild bilateral basal atelectasis noted. No pleural effusion.",
                "Impression: Normal mediastinal contour.",
                "Recommendations: Correlate clinically with pulmonologist.",
            ]
        ])
        resp = self.client.post(
            "/scan-report",
            data={"report_files": (io.BytesIO(pdf_bytes), "chest_ct_report.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["extraction"]["document_type"], "imaging_ct")
        self.assertEqual(body["compatibility"]["routing_path"], "PATH_B_GENERAL_GUIDANCE")
        self.assertEqual(body["ml_predictions"], [])
        self.assertIn("summary", body["recommendations"])

    def test_multi_page_and_duplicate_detection(self):
        pdf1 = _make_pdf_bytes([
            ["Page 1: Thyroid Function Panel", "TSH: 6.8 uIU/mL"],
            ["Page 2: Lipid Profile", "Total Cholesterol: 225 mg/dL", "LDL Cholesterol: 148 mg/dL"],
        ])
        resp = self.client.post(
            "/scan-report",
            data={"report_files": [(io.BytesIO(pdf1), "multi1.pdf"), (io.BytesIO(pdf1), "multi1_dup.pdf")]},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["page_count"], 2)
        self.assertEqual(body["duplicate_files"], ["multi1_dup.pdf"])
        self.assertEqual(len(body["compatibility"]["all_13_models"]), 13)

    def test_security_invalid_file_and_cross_patient_isolation(self):
        bad = self.client.post(
            "/scan-report",
            data={"report_files": (io.BytesIO(b"not-an-exe"), "malware.exe")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad.status_code, 400)

        pdf_bytes = _make_pdf_bytes([["General Health Checkup", "Glucose: 110 mg/dL"]])
        r1 = self.client.post(
            "/scan-report",
            data={"report_files": (io.BytesIO(pdf_bytes), "checkup.pdf")},
            content_type="multipart/form-data",
        )
        job_id = r1.get_json()["job_id"]

        other = app.test_client()
        cross = other.get(f"/scan-report/result/{job_id}")
        self.assertEqual(cross.status_code, 403)

    def test_workstation_html_has_no_local_storage_phi(self):
        path = os.path.join(ROOT, "templates", "scan_report_workstation.html")
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("localStorage", html)
        self.assertNotIn("sessionStorage", html)


if __name__ == "__main__":
    unittest.main()
