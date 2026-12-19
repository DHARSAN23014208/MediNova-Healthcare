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

    def test_ocr_digit_typo_cleanup_preserves_raw_and_lowers_confidence(self):
        from utils.biomarker_normalizer import BiomarkerNormalizer, clean_ocr_numeric

        val, corr, _ = clean_ocr_numeric("6 , 2")
        self.assertEqual(val, 6.2)
        self.assertTrue(corr)
        val2, corr2, _ = clean_ocr_numeric("l 1 8")
        self.assertEqual(val2, 118.0)
        self.assertTrue(corr2)
        val3, corr3, _ = clean_ocr_numeric("O.95")
        self.assertEqual(val3, 0.95)
        self.assertTrue(corr3)
        # Thousands comma must NOT become a decimal
        val4, _, _ = clean_ocr_numeric("8,500")
        self.assertEqual(val4, 8500.0)
        # Plain non-numeric words must NOT be converted
        val_none, _, _ = clean_ocr_numeric("Oil")
        self.assertIsNone(val_none)

        bm = BiomarkerNormalizer.normalize_biomarker("HbA1c", "6 , 2", "%", confidence=0.95)
        self.assertIsNotNone(bm)
        self.assertEqual(bm.value, 6.2)
        self.assertTrue(bm.ocr_corrected)
        self.assertEqual(bm.original_value_raw, "6 , 2")
        self.assertLessEqual(bm.confidence, 0.78)

        doc = extract_medical_document("HbA1c: 6 , 2 %\nFBS: 1 1 8 mg/dL\nSCr: O.95 mg/dL\nHemoglobin: l2.5 g/dL", ocr_confidence=0.95)
        by_c = {b["canonical_name"]: b for b in doc["biomarkers"]}
        self.assertEqual(by_c["hba1c"]["value"], 6.2)
        self.assertEqual(by_c["glucose_fasting"]["value"], 118.0)
        self.assertEqual(by_c["creatinine"]["value"], 0.95)
        self.assertEqual(by_c["hemoglobin"]["value"], 12.5)
        self.assertEqual(by_c["hba1c"]["verification_status"], "needs_review")

    def test_verified_unit_conversions(self):
        from utils.biomarker_normalizer import BiomarkerNormalizer

        # Glucose mmol/L -> mg/dL (x18.0182)
        glu = BiomarkerNormalizer.normalize_biomarker("FBS", 7.0, "mmol/L")
        self.assertEqual(glu.unit, "mg/dL")
        self.assertAlmostEqual(glu.value, 126.1, places=1)
        self.assertTrue(glu.conversion_applied)

        # Total Cholesterol mmol/L -> mg/dL (x38.67)
        chol = BiomarkerNormalizer.normalize_biomarker("TC", 5.5, "mmol/L")
        self.assertEqual(chol.canonical_name, "total_cholesterol")
        self.assertAlmostEqual(chol.value, 212.7, places=1)

        # Triglycerides mmol/L -> mg/dL (x88.57)
        tg = BiomarkerNormalizer.normalize_biomarker("TG", 2.0, "mmol/L")
        self.assertAlmostEqual(tg.value, 177.1, places=1)

        # Creatinine umol/L -> mg/dL (/88.42)
        cr = BiomarkerNormalizer.normalize_biomarker("SCr", 106.1, "µmol/L")
        self.assertEqual(cr.unit, "mg/dL")
        self.assertAlmostEqual(cr.value, 1.2, places=2)

        # HbA1c mmol/mol IFCC -> % DCCT: (val / 10.929) + 2.15
        a1c = BiomarkerNormalizer.normalize_biomarker("Glycated Hemoglobin", 53.0, "mmol/mol")
        self.assertEqual(a1c.unit, "%")
        self.assertAlmostEqual(a1c.value, 7.0, places=2)

    def test_multiline_colonless_pipe_and_bp_extraction(self):
        text = "\n".join([
            "HealthLab Comprehensive Panel",
            "Serum Creatinine | 106.1 | µmol/L | 62-106",
            "Total Cholesterol   218 mg/dL",
            "Blood Pressure: 138/86 mmHg",
            "TSH",
            "5.6",
            "mIU/L",
            "Ref: 0.4-4.0",
            "RBS: 165 mg/dL",
            "Total T4: 95 nmol/L",
        ])
        doc = extract_medical_document(text)
        by_c = {b["canonical_name"]: b for b in doc["biomarkers"]}
        self.assertAlmostEqual(by_c["creatinine"]["value"], 1.2, places=2)
        self.assertEqual(by_c["total_cholesterol"]["value"], 218.0)
        self.assertEqual(by_c["systolic_bp"]["value"], 138.0)
        self.assertEqual(by_c["diastolic_bp"]["value"], 86.0)
        self.assertEqual(by_c["tsh"]["value"], 5.6)
        self.assertEqual(by_c["glucose_random"]["value"], 165.0)
        self.assertEqual(by_c["total_t4"]["value"], 95.0)

    def test_disease_compatibility_alias_and_gender_encoding(self):
        # Thyroid TT4/T3 must match total_t4/total_t3 (NOT free_t4/free_t3)
        ext_thy = extract_medical_document("TSH: 6.2 mIU/L\nFree T4: 1.1 ng/dL\nFree T3: 3.0 pg/mL")
        comp_thy = evaluate_13_disease_compatibility(ext_thy)
        thy_entry = next(m for m in comp_thy["all_13_models"] if m["disease_id"] == "thyroid")
        self.assertIn("TSH", thy_entry["matched_features"])
        self.assertNotIn("TT4", thy_entry["matched_features"])
        self.assertNotIn("T3", thy_entry["matched_features"])

        ext_thy_total = extract_medical_document("TSH: 6.2 mIU/L\nTotal T4: 82 nmol/L\nTotal T3: 1.8 nmol/L")
        comp_thy2 = evaluate_13_disease_compatibility(ext_thy_total)
        thy_entry2 = next(m for m in comp_thy2["all_13_models"] if m["disease_id"] == "thyroid")
        self.assertEqual(thy_entry2["matched_features"]["TT4"]["value"], 82.0)
        self.assertEqual(thy_entry2["matched_features"]["T3"]["value"], 1.8)

        # Liver encodes Male=1, Female=0; Anemia encodes Female=1, Male=0
        ext_male = extract_medical_document("Age: 45\nSex: Male\nTotal Bilirubin: 2.1 mg/dL\nALT: 78 U/L\nHemoglobin: 13.0 g/dL")
        comp_m = evaluate_13_disease_compatibility(ext_male)
        liver_m = next(m for m in comp_m["all_13_models"] if m["disease_id"] == "liver_disease")
        anemia_m = next(m for m in comp_m["all_13_models"] if m["disease_id"] == "anemia")
        self.assertEqual(liver_m["matched_features"]["Gender"]["value"], 1)
        self.assertEqual(anemia_m["matched_features"]["Gender"]["value"], 0)

    def test_patient_friendly_fields_and_summary_on_universal_api(self):
        pdf_bytes = _make_pdf_bytes([
            [
                "Diabetes Screening Lab",
                "HbA1c: 7.4 % (4.0-5.6)",
                "FBS: 118 mg/dL (70-99)",
                "Total Cholesterol: 182 mg/dL (125-200)",
            ]
        ])
        resp = self.client.post(
            "/api/scan-report",
            data={"report_file": (io.BytesIO(pdf_bytes), "diabetes_patient.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["success"])
        self.assertIn("patient_summary", body)
        ps = body["patient_summary"]
        for key in ("headline", "tone", "total_found", "within_target_count", "flagged_count", "key_takeaways", "next_steps", "disclaimer"):
            self.assertIn(key, ps)
        self.assertEqual(ps["total_found"], 3)
        self.assertEqual(ps["within_target_count"], 1)
        self.assertEqual(ps["flagged_count"], 2)
        self.assertEqual(ps["tone"], "attention")
        self.assertGreaterEqual(len(ps["key_takeaways"]), 2)
        self.assertIn("7.4", " ".join(ps["key_takeaways"]))

        by_c = {b["canonical_name"]: b for b in body["biomarkers"]}
        for b in by_c.values():
            for key in ("plain_name", "plain_explanation", "status_label", "patient_tip"):
                self.assertIn(key, b)
                self.assertTrue(b[key])
        self.assertEqual(by_c["hba1c"]["status_label"], "Elevated")
        self.assertEqual(by_c["glucose_fasting"]["status_label"], "Borderline")
        self.assertEqual(by_c["total_cholesterol"]["status_label"], "Within Target")


if __name__ == "__main__":
    unittest.main()
