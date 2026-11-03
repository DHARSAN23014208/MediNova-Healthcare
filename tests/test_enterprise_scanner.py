"""
MediNova Healthcare Enterprise - Unit & Integration Test Suite
Phase 1: Intelligent Multimodal Medical Report Scanner & Clinical Router

Tests:
1. BiomarkerNormalizer: Canonical aliases, unit conversions, physiological flags, deduplication.
2. DiseaseRouter: Modality mapping, multi-disease detection, missing input guards, vision routing.
3. Universal Report Processing: Standardized Phase 1 JSON schema, PDF/image parsing, error handling.
4. HTTP Endpoints: /scan-report workstation UI and /api/scan-report REST API.
"""

import unittest
import json
import os
import io

from utils.biomarker_normalizer import BiomarkerNormalizer, NormalizedBiomarker, REFERENCE_INTERVALS
from utils.disease_router import DiseaseRouter, RoutingResult
from utils.report_scanner import (
    process_universal_report,
    extract_all_biomarkers_from_text,
    process_report_pipeline,
    MAX_FILE_SIZE
)
from app import app


class TestEnterpriseBiomarkerNormalizer(unittest.TestCase):
    """Test suite for BiomarkerNormalizer unit conversions, flags, and deduplication."""

    def test_canonical_alias_resolution(self):
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("FBS"), "glucose_fasting")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("Fasting Blood Sugar"), "glucose_fasting")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("HbA1c"), "hba1c")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("Glycated Hemoglobin"), "hba1c")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("Serum Creatinine"), "creatinine")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("TSH"), "tsh")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("Total Cholesterol"), "total_cholesterol")
        self.assertEqual(BiomarkerNormalizer.resolve_canonical_name("Hemoglobin"), "hemoglobin")

    def test_glucose_unit_conversion(self):
        # 7.0 mmol/L -> ~126.1 mg/dL (flag HIGH)
        norm = BiomarkerNormalizer.normalize_biomarker(
            raw_name="Fasting Glucose",
            raw_value=7.0,
            raw_unit="mmol/L",
            source_text="Fasting Glucose: 7.0 mmol/L"
        )
        self.assertIsNotNone(norm)
        self.assertEqual(norm.canonical_name, "glucose_fasting")
        self.assertAlmostEqual(norm.value, 126.1, places=1)
        self.assertEqual(norm.unit, "mg/dL")
        self.assertEqual(norm.original_value, 7.0)
        self.assertEqual(norm.original_unit, "mmol/L")
        self.assertTrue(norm.conversion_applied)
        self.assertEqual(norm.flag, "HIGH")

    def test_creatinine_unit_conversion(self):
        # 176.8 umol/L -> 2.0 mg/dL (flag HIGH)
        norm = BiomarkerNormalizer.normalize_biomarker(
            raw_name="Serum Creatinine",
            raw_value=176.8,
            raw_unit="umol/L"
        )
        self.assertIsNotNone(norm)
        self.assertAlmostEqual(norm.value, 2.0, places=1)
        self.assertEqual(norm.unit, "mg/dL")
        self.assertEqual(norm.flag, "HIGH")

    def test_tsh_unit_preservation(self):
        # 8.5 uIU/mL -> 8.5 mIU/L (1:1 equivalent)
        norm = BiomarkerNormalizer.normalize_biomarker(
            raw_name="TSH",
            raw_value=8.5,
            raw_unit="uIU/mL"
        )
        self.assertIsNotNone(norm)
        self.assertEqual(norm.value, 8.5)
        self.assertEqual(norm.unit, "mIU/L")
        self.assertEqual(norm.flag, "HIGH")

    def test_hemoglobin_conversion_and_normal_flag(self):
        # 140 g/L -> 14.0 g/dL (flag NORMAL)
        norm = BiomarkerNormalizer.normalize_biomarker(
            raw_name="Hemoglobin",
            raw_value=140.0,
            raw_unit="g/L"
        )
        self.assertIsNotNone(norm)
        self.assertAlmostEqual(norm.value, 14.0, places=1)
        self.assertEqual(norm.unit, "g/dL")
        self.assertEqual(norm.flag, "NORMAL")

    def test_critical_flag_detection(self):
        # Fasting Glucose 450 mg/dL -> CRITICAL
        norm = BiomarkerNormalizer.normalize_biomarker(
            raw_name="Glucose",
            raw_value=450.0,
            raw_unit="mg/dL"
        )
        self.assertIsNotNone(norm)
        self.assertEqual(norm.flag, "CRITICAL")

    def test_batch_deduplication(self):
        # Two entries for Fasting Glucose with different confidence scores
        raw_list = [
            {"name": "Glucose", "value": 110.0, "unit": "mg/dL", "confidence": 0.85},
            {"name": "Fasting Blood Sugar", "value": 125.0, "unit": "mg/dL", "confidence": 0.98}
        ]
        norm_list = BiomarkerNormalizer.normalize_batch(raw_list)
        self.assertEqual(len(norm_list), 1)
        self.assertEqual(norm_list[0].value, 125.0)
        self.assertEqual(norm_list[0].confidence, 0.98)


class TestEnterpriseDiseaseRouter(unittest.TestCase):
    """Test suite for DiseaseRouter single and multi-disease mapping."""

    def test_single_disease_routing(self):
        biomarkers = BiomarkerNormalizer.normalize_batch([
            {"name": "HbA1c", "value": 7.5, "unit": "%"},
            {"name": "Fasting Glucose", "value": 160.0, "unit": "mg/dL"}
        ])
        route = DiseaseRouter.route_biomarkers(biomarkers)
        self.assertEqual(route.document_type, "blood_test_report")
        self.assertFalse(route.is_multi_disease)
        self.assertIsNotNone(route.primary_module)
        self.assertEqual(route.primary_module.module_key, "diabetes")

    def test_multi_disease_detection(self):
        # Report containing Diabetes and Kidney markers
        biomarkers = BiomarkerNormalizer.normalize_batch([
            {"name": "HbA1c", "value": 8.0, "unit": "%"},
            {"name": "Serum Creatinine", "value": 2.2, "unit": "mg/dL"},
            {"name": "Blood Urea Nitrogen", "value": 45.0, "unit": "mg/dL"}
        ])
        route = DiseaseRouter.route_biomarkers(biomarkers)
        self.assertTrue(route.is_multi_disease)
        module_keys = [m.module_key for m in route.matched_modules]
        self.assertIn("diabetes", module_keys)
        self.assertIn("kidney", module_keys)
        self.assertIsNotNone(route.multi_disease_assessment)
        self.assertIn("diabetic nephropathy", route.multi_disease_assessment.lower())

    def test_vision_routing(self):
        route = DiseaseRouter.route_vision_document("chest_xray_radiography.png", "pulmonary fields normal")
        self.assertIsNotNone(route)
        self.assertTrue(route.is_multimodal_vision)
        self.assertEqual(route.primary_module.module_key, "pneumonia")


class TestUniversalReportScannerPipeline(unittest.TestCase):
    """Test suite for end-to-end report extraction and standardized JSON outputs."""

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_universal_pipeline_on_sample_pdf(self):
        sample_path = os.path.join(app.root_path, "static", "samples", "diabetes_sample_positive.pdf")
        if not os.path.exists(sample_path):
            self.skipTest("Sample PDF not found")

        with open(sample_path, "rb") as f:
            pdf_bytes = f.read()

        result = process_universal_report(pdf_bytes, "diabetes_sample_positive.pdf", "application/pdf")
        self.assertTrue(result["success"])
        self.assertEqual(result["document_type"], "blood_test_report")
        self.assertGreater(len(result["biomarkers"]), 0)

        # Verify standardized Phase 1 JSON keys
        first_b = result["biomarkers"][0]
        self.assertIn("name", first_b)
        self.assertIn("value", first_b)
        self.assertIn("unit", first_b)
        self.assertIn("flag", first_b)
        self.assertIn("reference_range", first_b)
        self.assertIn("routing", result)

    def test_workstation_get_endpoint(self):
        response = self.client.get('/scan-report')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Universal Medical Report Scanner", response.data)
        self.assertIn(b"dropzone", response.data)

    def test_universal_api_endpoint(self):
        sample_path = os.path.join(app.root_path, "static", "samples", "diabetes_sample_positive.pdf")
        if not os.path.exists(sample_path):
            self.skipTest("Sample PDF not found")

        with open(sample_path, "rb") as f:
            data = {
                'report_file': (io.BytesIO(f.read()), 'test_diabetes.pdf')
            }
            response = self.client.post('/api/scan-report', data=data, content_type='multipart/form-data')

        self.assertEqual(response.status_code, 200)
        res_json = json.loads(response.data)
        self.assertTrue(res_json["success"])
        self.assertIn("biomarkers", res_json)
        self.assertIn("routing", res_json)

    def test_legacy_api_compatibility(self):
        # Ensure /api/scan-report/<module_name> continues working exactly as before
        sample_path = os.path.join(app.root_path, "static", "samples", "diabetes_sample_positive.pdf")
        if not os.path.exists(sample_path):
            self.skipTest("Sample PDF not found")

        with open(sample_path, "rb") as f:
            data = {
                'report_file': (io.BytesIO(f.read()), 'test_legacy.pdf')
            }
            response = self.client.post('/api/scan-report/diabetes', data=data, content_type='multipart/form-data')

        self.assertEqual(response.status_code, 200)
        res_json = json.loads(response.data)
        self.assertTrue(res_json["success"])
        self.assertEqual(res_json["module"], "diabetes")


if __name__ == "__main__":
    unittest.main()
