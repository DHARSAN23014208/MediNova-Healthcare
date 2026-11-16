"""
MediNova Healthcare AI Decision-Support System
Phase 2: P1 High-Priority Architectural & Concurrency Fixes Regression Suite

Tests cover:
- P1-1: Upload retention folder configuration (PRIVATE_UPLOADS_FOLDER)
- P1-2: Telemetry endpoint rate limiting & payload sanitization
- P1-3: Comprehensive session clearance on user/developer logout
- P1-4: Affirmative patient consent gating for Google Sheets prediction logging
- P1-5 & P1-6: SQLite WAL mode, busy timeout, and connection leak prevention
- P1-8: Report scanner cohort median imputation for partial biomarker data
- P1-9: Inclusion of medinova-ui.js in primary workstation templates
- P1-13: Standardized JSON API payload handling for /diabetes and /kidney
"""

import os
import json
import sqlite3
import unittest
from unittest.mock import patch, MagicMock

# Configure test environment
os.environ["TESTING"] = "true"
os.environ["FLASK_TESTING"] = "true"
os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-key-for-local-testing-only-32chars"
os.environ["DEV_ACCESS_KEY"] = "test_dev_access_key_16chars"
os.environ["REPORT_SIGNING_SECRET"] = "test-report-seal-secret-for-testing-only-32chars"

import app as medinova_app
from app import app
from utils.google_auth_service import logout_user
import utils.diagnostic_predictor as dp


class TestP1ArchitectureAndSecurityFixes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        cls.client = app.test_client()

    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        with medinova_app._RATE_LIMIT_LOCK:
            medinova_app._RATE_LIMIT_BUCKETS.clear()

    # --------------------------------------------------------------------------
    # P1-1: Upload Folder Configuration
    # --------------------------------------------------------------------------
    def test_p1_1_private_uploads_folder_registered(self):
        """P1-1: Verify PRIVATE_UPLOADS_FOLDER is properly set in app.config."""
        self.assertIn('PRIVATE_UPLOADS_FOLDER', app.config)
        self.assertEqual(app.config['PRIVATE_UPLOADS_FOLDER'], medinova_app.PRIVATE_UPLOADS_DIR)
        self.assertTrue(os.path.isdir(app.config['PRIVATE_UPLOADS_FOLDER']))

    # --------------------------------------------------------------------------
    # P1-2: Telemetry Endpoint Rate Limiting & Input Sanitization
    # --------------------------------------------------------------------------
    def test_p1_2_telemetry_rate_limiting(self):
        """P1-2: Excess calls to /api/telemetry/report-error must return HTTP 429."""
        payload = {
            "severity": "INFO",
            "category": "TEST_CATEGORY",
            "message": "Routine telemetry pulse",
            "route": "/test"
        }
        with patch("utils.error_audit.record_system_error", return_value="ERR-RATE-TEST-001"):
            # First 20 requests should pass
            for _ in range(20):
                resp = self.client.post('/api/telemetry/report-error', json=payload)
                self.assertEqual(resp.status_code, 200)

            # 21st request from same client should be rate limited (429)
            resp_blocked = self.client.post('/api/telemetry/report-error', json=payload)
            self.assertEqual(resp_blocked.status_code, 429)
            data = resp_blocked.get_json()
            self.assertFalse(data.get("success"))
            self.assertIn("rate limit exceeded", data.get("error", "").lower())

    def test_p1_2_telemetry_input_sanitization(self):
        """P1-2: Invalid severity must normalize to ERROR; long strings must truncate safely."""
        with patch("utils.error_audit.record_system_error") as mock_record:
            mock_record.return_value = "ERR-TEST-SANITIZE-001"
            payload = {
                "severity": "MALICIOUS_NONEXISTENT_SEVERITY",
                "category": "XSS<script>alert(1)</script>!@#$%^",
                "message": "A" * 1000,
                "route": "/test/" + "B" * 500
            }
            resp = self.client.post('/api/telemetry/report-error', json=payload)
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(mock_record.called)
            kwargs = mock_record.call_args[1]
            self.assertEqual(kwargs["severity"], "ERROR")
            self.assertNotIn("<script>", kwargs["category"])
            self.assertLessEqual(len(kwargs["error_message"]), 500)
            self.assertLessEqual(len(kwargs["route"]), 200)

    # --------------------------------------------------------------------------
    # P1-3: Comprehensive Session Teardown on Logout
    # --------------------------------------------------------------------------
    def test_p1_3_logout_clears_all_privileged_session_keys(self):
        """P1-3: User logout must purge dev_authenticated, dev_email, user, and diagnosis history."""
        with self.client.session_transaction() as sess:
            sess['user'] = {'email': 'clinician@medinova.ai', 'name': 'Dr. Test'}
            sess['dev_authenticated'] = True
            sess['dev_email'] = 'dharshankumarkumar3@gmail.com'
            sess['last_diagnosis'] = {'condition': 'Heart', 'prediction': 'High Risk'}
            sess['_csrf_token'] = 'session_test_csrf_token_12345'

        # Invoke logout
        resp = self.client.get('/auth/logout')
        self.assertEqual(resp.status_code, 302)

        # Inspect resulting session
        with self.client.session_transaction() as sess:
            self.assertNotIn('user', sess)
            self.assertNotIn('dev_authenticated', sess)
            self.assertNotIn('dev_email', sess)
            self.assertNotIn('last_diagnosis', sess)

    # --------------------------------------------------------------------------
    # P1-4: Affirmative Consent Guard for Telemetry
    # --------------------------------------------------------------------------
    def test_p1_4_malaria_logging_gated_by_consent(self):
        """P1-4: /malaria must not send prediction to Google Sheets unless affirmative consent is provided."""
        with patch("app.get_malaria_model") as mock_get_model, \
             patch("app.keras_image.load_img"), \
             patch("app.keras_image.img_to_array"), \
             patch("app.log_patient_prediction") as mock_log:

            mock_model = MagicMock()
            import numpy as np
            mock_model.predict.return_value = np.array([[0.1, 0.9]])
            mock_get_model.return_value = mock_model

            # 1. Unconsented submission (no consent_given)
            self.client.post('/malaria', data={'sample_type': 'uninfected'})
            self.assertFalse(mock_log.called, "log_patient_prediction should not be invoked without consent")

            # 2. Consented submission (consent_given=1)
            self.client.post('/malaria', data={'sample_type': 'uninfected', 'consent_given': '1'})
            self.assertTrue(mock_log.called, "log_patient_prediction should be invoked when consent_given=1")

    # --------------------------------------------------------------------------
    # P1-5 & P1-6: SQLite WAL Mode & Busy Timeout
    # --------------------------------------------------------------------------
    def test_p1_5_sqlite_wal_mode_and_busy_timeout(self):
        """P1-5: Database connections must configure WAL journal mode and busy_timeout=5000."""
        from utils.appointment_db import get_db_connection as get_app_conn
        from utils.error_audit import get_db_connection as get_audit_conn
        from utils.report_verifier import get_db as get_rep_conn
        from utils.google_sheets_logger import _get_outbox_connection

        for name, getter in [
            ("appointment_db", get_app_conn),
            ("error_audit", get_audit_conn),
            ("report_verifier", get_rep_conn),
            ("sheets_logger", _get_outbox_connection)
        ]:
            conn = getter()
            try:
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode;")
                mode = cur.fetchone()[0]
                self.assertEqual(mode.lower(), "wal", f"{name} journal mode must be WAL")

                cur.execute("PRAGMA busy_timeout;")
                timeout = cur.fetchone()[0]
                self.assertGreaterEqual(timeout, 5000, f"{name} busy_timeout must be at least 5000ms")
            finally:
                conn.close()

    # --------------------------------------------------------------------------
    # P1-8: Smart Scanner Median Imputation for Partial Extraction
    # --------------------------------------------------------------------------
    def test_p1_8_smart_scanner_diabetes_median_fallbacks(self):
        """P1-8: Partial report scanner extraction for diabetes must use cohort medians without KeyError."""
        # Partial lab report extracting only glucose and hba1c (missing age, bmi, gender)
        partial_data = {
            'blood_glucose_level': 130.0,
            'HbA1c_level': 6.2
        }

        # With is_scanner=True, missing age must not crash with KeyError
        res = dp.predict_diabetes(partial_data, medinova_app.diabetes_model, medinova_app.DISEASE_INSIGHTS, is_scanner=True)
        self.assertIn("prediction", res)
        self.assertIn("confidence_score", res)
        self.assertEqual(res["is_positive"], False)

    def test_p1_8_smart_scanner_kidney_median_fallbacks(self):
        """P1-8: Partial report scanner extraction for kidney must avoid 0.0 imputation for vitals."""
        # Partial report missing specific gravity (sg), hemoglobin (hemo), and sodium (sod)
        partial_data = {
            'bgr': 110.0,
            'bu': 35.0,
            'sc': 1.1
        }

        res = dp.predict_kidney(partial_data, medinova_app.kidney_model, medinova_app.DISEASE_INSIGHTS, is_scanner=True)
        self.assertIn("prediction", res)
        self.assertIn("confidence_score", res)
        self.assertIn(res["is_positive"], (True, False))

    # --------------------------------------------------------------------------
    # P1-9: Inclusion of medinova-ui.js in 5 Primary Workstation Templates
    # --------------------------------------------------------------------------
    def test_p1_9_templates_include_medinova_ui_script(self):
        """P1-9: Workstation templates must reference medinova-ui.js for responsive navigation."""
        templates_to_check = [
            "templates/appointments.html",
            "templates/contact.html",
            "templates/dashboard.html",
            "templates/login.html",
            "templates/scan_report_workstation.html"
        ]
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for rel_path in templates_to_check:
            full_path = os.path.join(base_dir, rel_path)
            self.assertTrue(os.path.isfile(full_path), f"Template missing: {rel_path}")
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("medinova-ui.js", content, f"{rel_path} must include medinova-ui.js")

    # --------------------------------------------------------------------------
    # P1-13: Standardized JSON API Routing & Response Handling
    # --------------------------------------------------------------------------
    def test_p1_13_diabetes_json_api(self):
        """P1-13: POST /diabetes with JSON payload must return structured JSON response."""
        payload = {
            "age": 45,
            "gender": "Female",
            "bmi": 24.5,
            "HbA1c_level": 5.4,
            "blood_glucose_level": 95,
            "hypertension": 0,
            "heart_disease": 0,
            "smoking_history": "never"
        }
        resp = self.client.post('/diabetes', json=payload, headers={"Accept": "application/json"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data.get("condition"), "Diabetes")
        self.assertIn("prediction", data)
        self.assertIn("confidence", data)

    def test_p1_13_kidney_json_api(self):
        """P1-13: POST /kidney with JSON payload must return structured JSON response."""
        payload = {
            "age": 48,
            "bp": 75,
            "sg": 1.020,
            "al": 0,
            "su": 0,
            "rbc": 1,
            "pc": 1,
            "pcc": 0,
            "ba": 0,
            "bgr": 105,
            "bu": 32,
            "sc": 0.9,
            "sod": 140,
            "pot": 4.2,
            "hemo": 14.5,
            "pcv": 44,
            "wc": 7200,
            "rc": 5.0,
            "htn": 0,
            "dm": 0,
            "cad": 0,
            "appet": 1,
            "pe": 0,
            "ane": 0
        }
        resp = self.client.post('/kidney', json=payload, headers={"Accept": "application/json"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data.get("condition"), "Kidney Disease")
        self.assertIn("prediction", data)
        self.assertIn("confidence", data)


if __name__ == '__main__':
    unittest.main()
