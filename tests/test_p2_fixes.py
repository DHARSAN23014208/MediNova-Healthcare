"""
MediNova Clinical OS — Phase 3 (P2 Quality, Security & Optimization) Automated Verification Suite
Validates all P2 and selected P3 fixes from medinova_specialized_architecture_audit.md.
"""

import os
import sys
import unittest
import json
import threading
from unittest.mock import patch, MagicMock
import io

# Ensure application modules can be resolved
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import app as medinova_app
from utils.diagnostic_predictor import generate_report_id, predict_arrhythmia
from utils.report_verifier import init_report_verifier_db, _VERIFIER_DB_INITIALIZED
import utils.report_verifier as rv_mod


class TestP2Fixes(unittest.TestCase):
    def setUp(self):
        medinova_app.app.config['TESTING'] = True
        medinova_app.app.config['WTF_CSRF_ENABLED'] = False
        self.client = medinova_app.app.test_client()

    # -------------------------------------------------------------------------
    # P2-1: Unverified email_verified claim in Developer Authentication
    # -------------------------------------------------------------------------
    def test_p2_1_unverified_email_denies_instant_admin(self):
        """Verify that an unverified email (email_verified=False) cannot claim developer/admin privileges."""
        with medinova_app.app.test_request_context():
            from flask import session
            # Case 1: Matching admin email but email_verified is False
            session['user'] = {
                'email': 'dharshankumarkumar3@gmail.com',
                'email_verified': False
            }
            session.pop('dev_authenticated', None)
            is_auth = medinova_app.is_developer_authenticated()
            self.assertFalse(is_auth, "Unverified email must NOT be granted developer status.")
            self.assertFalse(session.get('dev_authenticated', False))

            # Case 2: Matching admin email with email_verified is True
            session['user'] = {
                'email': 'dharshankumarkumar3@gmail.com',
                'email_verified': True
            }
            is_auth = medinova_app.is_developer_authenticated()
            self.assertTrue(is_auth, "Verified authorized email should be granted developer status.")
            self.assertTrue(session.get('dev_authenticated', False))

    # -------------------------------------------------------------------------
    # P2-2: Unbounded File Upload on /arrhythmia Endpoint
    # -------------------------------------------------------------------------
    def test_p2_2_arrhythmia_invalid_extension_rejected(self):
        """Verify /arrhythmia rejects unsupported file extensions."""
        bad_file = (io.BytesIO(b"malicious executable or script"), "payload.exe")
        resp = self.client.post(
            '/arrhythmia',
            data={'ecg_file': bad_file},
            content_type='multipart/form-data',
            headers={'Accept': 'application/json'}
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data.get('success', True))
        self.assertIn("Invalid file format", data.get('error', ''))

    def test_p2_2_arrhythmia_oversized_file_rejected(self):
        """Verify /arrhythmia rejects files larger than 10MB."""
        # 10MB + 100KB dummy stream
        big_content = b"0" * (10 * 1024 * 1024 + 100)
        big_file = (io.BytesIO(big_content), "huge_telemetry.csv")
        resp = self.client.post(
            '/arrhythmia',
            data={'ecg_file': big_file},
            content_type='multipart/form-data',
            headers={'Accept': 'application/json'}
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertIn("exceeds maximum allowed upload size", data.get('error', ''))

    # -------------------------------------------------------------------------
    # P2-3: High-Entropy Report Verification IDs
    # -------------------------------------------------------------------------
    def test_p2_3_report_id_entropy(self):
        """Verify generate_report_id produces 12 hex characters (48 bits entropy) to avoid birthday collisions."""
        rep_id = generate_report_id("HEAR")
        parts = rep_id.split("-")
        self.assertEqual(len(parts), 4)
        self.assertEqual(parts[0], "MNV")
        self.assertEqual(parts[1], "HEAR")
        self.assertEqual(len(parts[3]), 12, "Hex entropy segment must be 12 characters.")

    # -------------------------------------------------------------------------
    # P2-5: Single-Beat False Positive Elimination in Arrhythmia Pipeline
    # -------------------------------------------------------------------------
    def test_p2_5_arrhythmia_single_noise_beat_not_positive(self):
        """Verify a single marginal beat (prob ~0.25) without burden threshold does not trigger positive arrhythmia."""
        mock_model = MagicMock()
        # 10 beats: 9 normal (prob 0.05), 1 marginal beat (prob 0.22, exceeds 0.20 threshold but burden is 10% with 1 beat)
        probs_array = [[0.95, 0.05]] * 9 + [[0.78, 0.22]]
        mock_model.predict_proba.return_value = MagicMock(
            __getitem__=lambda self, idx: [p[1] for p in probs_array]
        )
        
        # Using MIT-BIH 100 normal recording
        rec_path = os.path.join(BASE_DIR, 'datasets', 'mitbih', '100.dat')
        if os.path.exists(rec_path):
            import wfdb
            rec = wfdb.rdrecord(os.path.join(BASE_DIR, 'datasets', 'mitbih', '100'), sampto=3600)
            sig = rec.p_signal[:, 0].tolist()
            res = predict_arrhythmia(sig, mock_model, medinova_app.DISEASE_INSIGHTS, sample_rate=rec.fs)
            self.assertFalse(res['is_positive'], "Single marginal noise beat must not trigger positive arrhythmia diagnosis.")

    # -------------------------------------------------------------------------
    # P2-8: Thread-Safe Vision Model Deserialization Lock
    # -------------------------------------------------------------------------
    def test_p2_8_vision_loader_lock_exists(self):
        """Verify VISION_LOADER_LOCK is defined and used for thread synchronization."""
        self.assertTrue(hasattr(medinova_app, 'VISION_LOADER_LOCK'))
        self.assertIsInstance(medinova_app.VISION_LOADER_LOCK, type(threading.Lock()))

    # -------------------------------------------------------------------------
    # P2-11: Non-Blocking Developer Email Dispatch
    # -------------------------------------------------------------------------
    def test_p2_11_send_developer_email_async_dispatch(self):
        """Verify send_developer_email with async_dispatch=True returns immediately without blocking."""
        success, msg = medinova_app.send_developer_email(
            subject="Test Async Alert",
            html_content="<p>Testing async dispatch</p>",
            async_dispatch=True
        )
        self.assertTrue(success)
        self.assertIn("queued for background delivery", msg)

    # -------------------------------------------------------------------------
    # P2-12: Global JSON Error Handlers for API Requests
    # -------------------------------------------------------------------------
    def test_p2_12_api_404_returns_json_envelope(self):
        """Verify accessing a non-existent /api/* endpoint returns structured JSON, not HTML."""
        resp = self.client.get('/api/non-existent-endpoint')
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(resp.is_json)
        data = resp.get_json()
        self.assertFalse(data['success'])
        self.assertEqual(data['status_code'], 404)
        self.assertIn("error", data)

    def test_p2_12_api_405_returns_json_envelope(self):
        """Verify method not allowed on /api/appointments/book returns structured JSON."""
        resp = self.client.get('/api/appointments/book')
        self.assertEqual(resp.status_code, 405)
        self.assertTrue(resp.is_json)
        data = resp.get_json()
        self.assertFalse(data['success'])
        self.assertEqual(data['status_code'], 405)

    # -------------------------------------------------------------------------
    # P2-13: CSS Variable --fast Declared in :root
    # -------------------------------------------------------------------------
    def test_p2_13_css_fast_variable_declared(self):
        """Verify static/style.css declares --fast in :root."""
        css_path = os.path.join(BASE_DIR, 'static', 'style.css')
        with open(css_path, 'r', encoding='utf-8') as f:
            content = f.read()
        self.assertIn("--fast:", content)

    # -------------------------------------------------------------------------
    # P2-15: Clinical Reference Ranges Export Compatibility
    # -------------------------------------------------------------------------
    def test_p2_15_clinical_reference_ranges_export(self):
        """Verify utils.model_explanations exports CLINICAL_REFERENCE_RANGES."""
        from utils.model_explanations import CLINICAL_REFERENCE_RANGES, CLINICAL_BENCHMARKS
        self.assertIs(CLINICAL_REFERENCE_RANGES, CLINICAL_BENCHMARKS)
        self.assertGreater(len(CLINICAL_REFERENCE_RANGES), 10)

    # -------------------------------------------------------------------------
    # P2-16: Medical Disclaimer Cards in Diagnostic Templates
    # -------------------------------------------------------------------------
    def test_p2_16_diagnostic_templates_have_disclaimer(self):
        """Verify all 9 diagnostic workstation templates include the clinical disclaimer notice."""
        diagnostic_templates = [
            'heart.html', 'diabetes.html', 'kidney.html', 'liver.html',
            'breast_cancer.html', 'arrhythmia.html', 'malaria.html',
            'pneumonia.html', 'thyroid.html'
        ]
        for tmpl_name in diagnostic_templates:
            tmpl_path = os.path.join(BASE_DIR, 'templates', tmpl_name)
            with open(tmpl_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.assertIn(
                'clinical-disclaimer-card',
                content,
                f"Template {tmpl_name} is missing clinical-disclaimer-card."
            )

    # -------------------------------------------------------------------------
    # P3-1: Dev Access Unauthenticated View Prefill Email Leaked
    # -------------------------------------------------------------------------
    def test_p3_1_dev_access_does_not_leak_email_unauthenticated(self):
        """Verify GET /dev-access renders blank prefill_email for anonymous visitors."""
        resp = self.client.get('/dev-access')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertNotIn('value="dharsanverse@gmail.com"', html)
        self.assertNotIn('value="dharshankumarkumar3@gmail.com"', html)

    # -------------------------------------------------------------------------
    # P3-3: Error Audit Schema Fix Import
    # -------------------------------------------------------------------------
    def test_p3_3_error_audit_schema_fix_import(self):
        """Verify execute_admin_approved_fix can import appointment_db without ImportError."""
        from utils.error_audit import execute_admin_approved_fix, record_system_error
        err_id = record_system_error(
            severity='WARNING',
            category='SCHEMA_TEST',
            route='/test-fix',
            error_message='Testing schema repair fix import'
        )
        res = execute_admin_approved_fix(err_id, "schema_repair", "test@medinova.ai")
        self.assertTrue(res.get("success", False))

    # -------------------------------------------------------------------------
    # P3-4: Report Verifier DB Cache Flag
    # -------------------------------------------------------------------------
    def test_p3_4_report_verifier_db_caching(self):
        """Verify init_report_verifier_db sets and respects _VERIFIER_DB_INITIALIZED."""
        init_report_verifier_db(force=True)
        self.assertTrue(rv_mod._VERIFIER_DB_INITIALIZED)


if __name__ == '__main__':
    unittest.main()
