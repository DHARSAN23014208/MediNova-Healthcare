"""
MediNova Healthcare AI Decision-Support System
Phase 1: P0 Clinical Safety & Critical Fixes Comprehensive Regression Test Suite
================================================================================
Validates all 6 P0 fixes with rigorous automated test cases:
- P0-1: Malaria CNN Output Label Inversion in model_registry.json & inference
- P0-2: Cardiovascular Feature Encoding Mismatch (1-based Cleveland schema)
- P0-3: Supabase Authentication Token Verification Crash (current_app handling)
- P0-4: Multimodal Report Scanner Fallback Crash (Gemini/OpenAI None handling)
- P0-5: Gunicorn SSE Concurrency & Worker Starvation Protection
- P0-6: Insecure Default Secrets & Staging/Production Fail-Closed Enforcement
"""

import os
import sys
import json
import unittest
import threading
import time
from unittest.mock import patch, MagicMock

# Configure test environment prior to importing application
os.environ["TESTING"] = "true"
os.environ["FLASK_TESTING"] = "true"
os.environ["SECRET_KEY"] = "test-secret-key-for-local-testing-only-32chars"
os.environ["DEV_ACCESS_KEY"] = "test_dev_access_key_16chars"
os.environ["REPORT_SIGNING_SECRET"] = "test-report-seal-secret-for-testing-only-32chars"

from app import app, _chat_stream_semaphore, MAX_CONCURRENT_CHAT_STREAMS
from utils.diagnostic_predictor import predict_heart
from utils.report_scanner import (
    process_universal_report,
    MODULE_SCHEMAS,
    call_vision_api_gemini,
    call_vision_api_openai
)
from utils.report_verifier import (
    get_signing_secret,
    is_production_environment,
    BLOCKED_SECRETS
)
import joblib


class TestP01MalariaLabelRegistry(unittest.TestCase):
    """P0-1: Malaria Vision CNN Output Label Mapping & Registry Verification."""

    def setUp(self):
        self.registry_path = os.path.join(os.path.dirname(__file__), "..", "models", "model_registry.json")
        with open(self.registry_path, "r", encoding="utf-8") as f:
            self.registry = json.load(f)

    def test_malaria_registry_labels_aligned_with_training(self):
        """Verifies that index 0 is Uninfected (Healthy) and index 1 is Parasitized (Infected)."""
        malaria_meta = self.registry["models"]["malaria"]
        labels = malaria_meta["output_labels"]
        self.assertIn("0", labels)
        self.assertIn("1", labels)
        self.assertIn("Uninfected", labels["0"])
        self.assertIn("Parasitized", labels["1"])
        self.assertNotIn("Parasitized", labels["0"])
        self.assertNotIn("Uninfected", labels["1"])

    def test_malaria_sample_slide_inference_semantics(self):
        """Verifies that sample slides predict the correct class label semantics."""
        from app import get_malaria_model, LazyKerasImage
        import numpy as np

        model = get_malaria_model()
        if model is None:
            self.skipTest("Malaria HDF5 model artifact unavailable in this runtime environment.")

        samples_dir = os.path.join(os.path.dirname(__file__), "..", "static", "samples")
        infected_sample = os.path.join(samples_dir, "malaria_infected.png")
        uninfected_sample = os.path.join(samples_dir, "malaria_uninfected.png")

        if os.path.exists(infected_sample):
            img = LazyKerasImage.load_img(infected_sample, target_size=(50, 50))
            arr = np.expand_dims(np.array(img, dtype=np.float32) / 255.0, axis=0)
            pred = model.predict(arr, verbose=0)
            pred_class = int(np.argmax(pred[0]))
            # 1 = Parasitized in training
            self.assertEqual(pred_class, 1, f"Expected infected slide to yield class 1, got {pred_class}")
            labels = self.registry["models"]["malaria"]["output_labels"]
            self.assertIn("Parasitized", labels[str(pred_class)])

        if os.path.exists(uninfected_sample):
            img = LazyKerasImage.load_img(uninfected_sample, target_size=(50, 50))
            arr = np.expand_dims(np.array(img, dtype=np.float32) / 255.0, axis=0)
            pred = model.predict(arr, verbose=0)
            pred_class = int(np.argmax(pred[0]))
            # 0 = Uninfected in training
            self.assertEqual(pred_class, 0, f"Expected uninfected slide to yield class 0, got {pred_class}")
            labels = self.registry["models"]["malaria"]["output_labels"]
            self.assertIn("Uninfected", labels[str(pred_class)])


class TestP02CardiovascularEncoding(unittest.TestCase):
    """P0-2: Cardiovascular Feature Encoding Mismatch (Cleveland 1-based schema)."""

    def setUp(self):
        self.model_path = os.path.join(os.path.dirname(__file__), "..", "models", "heart_disease_model.pkl")
        self.model = joblib.load(self.model_path)
        self.insights = {
            'heart_disease': {
                'positive': {'title': 'Elevated CAD Risk', 'color': '#D41514'},
                'negative': {'title': 'Low CAD Risk', 'color': '#164CFF'}
            }
        }

    def test_heart_template_has_1_based_options(self):
        """Verifies templates/heart.html options are 1-based for cp and slope."""
        template_path = os.path.join(os.path.dirname(__file__), "..", "templates", "heart.html")
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()

        # cp options
        self.assertIn('<option value="1">Typical Angina', content)
        self.assertIn('<option value="2">Atypical Angina', content)
        self.assertIn('<option value="3">Non-anginal Pain', content)
        self.assertIn('<option value="4">Asymptomatic', content)
        self.assertNotIn('<option value="0">Typical Angina', content)

        # slope options
        self.assertIn('<option value="1">Upsloping', content)
        self.assertIn('<option value="2">Flat', content)
        self.assertIn('<option value="3">Downsloping', content)
        self.assertNotIn('<option value="0">Upsloping', content)

    def test_report_scanner_heart_schema_is_1_based(self):
        """Verifies report_scanner.py MODULE_SCHEMAS for heart is 1-based."""
        heart_fields = MODULE_SCHEMAS["heart"]["fields"]
        cp_opts = heart_fields["cp"]["options"]
        self.assertEqual(cp_opts["typical angina"], 1)
        self.assertEqual(cp_opts["atypical angina"], 2)
        self.assertEqual(cp_opts["non-anginal"], 3)
        self.assertEqual(cp_opts["asymptomatic"], 4)
        self.assertEqual(heart_fields["cp"]["range"], (1, 4))

        slope_opts = heart_fields["slope"]["options"]
        self.assertEqual(slope_opts["upsloping"], 1)
        self.assertEqual(slope_opts["flat"], 2)
        self.assertEqual(slope_opts["downsloping"], 3)
        self.assertEqual(heart_fields["slope"]["range"], (1, 3))

    def test_predict_heart_all_categorical_options(self):
        """Verifies all 4 chest pain types and all 3 slope types execute without error."""
        cp_labels = ['Typical Angina', 'Atypical Angina', 'Non-Anginal', 'Asymptomatic']
        slope_labels = ['Upsloping', 'Flat', 'Downsloping']

        for cp_val in [1, 2, 3, 4]:
            for slope_val in [1, 2, 3]:
                data = {
                    'age': 58,
                    'sex': 1,
                    'cp': cp_val,
                    'bp': 135,
                    'chol': 240,
                    'fbs': 0,
                    'ekg': 1,
                    'max_hr': 140,
                    'exang': 1,
                    'oldpeak': 1.5,
                    'slope': slope_val,
                    'ca': 1,
                    'thal': 7
                }
                res = predict_heart(data, self.model, self.insights)
                self.assertIn('prediction', res)
                self.assertIn('patient_summary', res)

                # Check patient summary label matching
                summary_dict = {item['label']: item['value'] for item in res['patient_summary']}
                expected_cp_label = cp_labels[cp_val - 1]
                expected_slope_label = slope_labels[slope_val - 1]
                self.assertEqual(summary_dict['Chest Pain Type'], expected_cp_label)
                self.assertEqual(summary_dict['ST Slope'], expected_slope_label)

    def test_predict_heart_legacy_0_based_fallback(self):
        """Verifies legacy 0-based inputs (cp=0, slope=0) map safely to 1 without crashing."""
        data = {
            'age': 55, 'sex': 1, 'cp': 0, 'bp': 120, 'chol': 200, 'fbs': 0,
            'ekg': 0, 'max_hr': 150, 'exang': 0, 'oldpeak': 0.0, 'slope': 0,
            'ca': 0, 'thal': 3
        }
        res = predict_heart(data, self.model, self.insights)
        self.assertIn('prediction', res)
        summary_dict = {item['label']: item['value'] for item in res['patient_summary']}
        self.assertEqual(summary_dict['Chest Pain Type'], 'Typical Angina')
        self.assertEqual(summary_dict['ST Slope'], 'Upsloping')


class TestP03SupabaseAuthCrash(unittest.TestCase):
    """P0-3: Supabase Authentication Token Verification (replaces legacy Firebase endpoint)."""

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_missing_id_token_returns_400(self):
        """Missing access token must return HTTP 400 with structured JSON error."""
        resp = self.client.post('/auth/supabase/verify-token', json={})
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data['success'])
        self.assertIn("missing", data['error'].lower())

    def test_invalid_token_returns_401_no_name_error(self):
        """Invalid access token must return HTTP 401 without raising NameError."""
        with patch('utils.supabase_service.verify_supabase_access_token', return_value=(None, "Signature expired or token invalid.")):
            resp = self.client.post('/auth/supabase/verify-token', json={'access_token': 'invalid.fake.jwt.token'})
            self.assertEqual(resp.status_code, 401)
            data = resp.get_json()
            self.assertFalse(data['success'])
            self.assertIn("invalid", data['error'].lower())

    def test_valid_token_returns_200_and_logs_in(self):
        """Valid verified token establishes user session and returns 200."""
        mock_claims = {
            'sub': '11111111-2222-3333-4444-555555555555',
            'uid': '11111111-2222-3333-4444-555555555555',
            'email': 'doctor.tester@medinova.ai',
            'email_verified': True,
            'name': 'Dr. Test Physician',
            'picture': 'https://medinova.ai/avatar.png'
        }
        with patch('utils.supabase_service.verify_supabase_access_token', return_value=(mock_claims, None)):
            with patch('utils.supabase_service.store_user_in_supabase', return_value=True):
                resp = self.client.post('/auth/supabase/verify-token', json={'access_token': 'valid.test.jwt'})
                self.assertEqual(resp.status_code, 200)
                data = resp.get_json()
                self.assertTrue(data['success'])
                self.assertEqual(data['user']['email'], 'doctor.tester@medinova.ai')


class TestP04ReportScannerFallback(unittest.TestCase):
    """P0-4: Multimodal Report Scanner Fallback Crash Handling."""

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_universal_report_handles_none_gemini_fallback(self):
        """Universal scanner gracefully handles Gemini API returning None without AttributeError."""
        dummy_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_gemini_key", "OPENAI_API_KEY": ""}):
            with patch("utils.report_scanner.call_vision_api_gemini", return_value=None):
                result = process_universal_report(
                    file_bytes=dummy_png,
                    filename="sparse_scan.png",
                    mime_type="image/png"
                )
                self.assertIsInstance(result, dict)
                self.assertIn("success", result)

    def test_universal_report_handles_malformed_gemini_dict(self):
        """Universal scanner handles unexpected Gemini dictionary formats without crashing."""
        dummy_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_gemini_key", "OPENAI_API_KEY": ""}):
            with patch("utils.report_scanner.call_vision_api_gemini", return_value={"unexpected_key": [1, 2, 3]}):
                result = process_universal_report(
                    file_bytes=dummy_png,
                    filename="sparse_scan.png",
                    mime_type="image/png"
                )
                self.assertIsInstance(result, dict)
                self.assertIn("success", result)

    def test_universal_report_handles_none_openai_fallback(self):
        """Universal scanner gracefully handles OpenAI API returning None without AttributeError."""
        dummy_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"

        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "OPENAI_API_KEY": "fake_openai_key"}):
            with patch("utils.report_scanner.call_vision_api_openai", return_value=None):
                result = process_universal_report(
                    file_bytes=dummy_png,
                    filename="sparse_scan.png",
                    mime_type="image/png"
                )
                self.assertIsInstance(result, dict)
                self.assertIn("success", result)

    def test_api_universal_scan_route_wrapper_prevents_500_crash(self):
        """Route /api/scan-report/universal catches unexpected processing errors cleanly."""
        dummy_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        from io import BytesIO

        with patch("app.process_universal_report", side_effect=RuntimeError("Simulated OCR worker failure")):
            data = {'report_file': (BytesIO(dummy_png), 'test.png')}
            resp = self.client.post('/api/scan-report', data=data, content_type='multipart/form-data')
            self.assertEqual(resp.status_code, 500)
            res_data = resp.get_json()
            self.assertFalse(res_data['success'])
            self.assertIn("Simulated OCR worker failure", res_data['error'])


class TestP05GunicornConcurrency(unittest.TestCase):
    """P0-5: Gunicorn Concurrency Configuration & SSE Thread Starvation Protection."""

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_procfile_concurrency_configuration(self):
        """Verifies Procfile specifies 6 threads with gthread worker class and memory safety."""
        procfile_path = os.path.join(os.path.dirname(__file__), "..", "Procfile")
        with open(procfile_path, "r", encoding="utf-8") as f:
            procfile = f.read()

        self.assertIn("--threads 6", procfile)
        self.assertIn("--worker-class gthread", procfile)
        self.assertIn("--worker-tmp-dir /dev/shm", procfile)
        self.assertIn("--workers 1", procfile)

    def test_dockerfile_concurrency_configuration(self):
        """Verifies Dockerfile CMD specifies 6 threads matching Procfile."""
        dockerfile_path = os.path.join(os.path.dirname(__file__), "..", "Dockerfile")
        with open(dockerfile_path, "r", encoding="utf-8") as f:
            dockerfile = f.read()

        self.assertIn("--threads 6", dockerfile)
        self.assertIn("--worker-class gthread", dockerfile)
        self.assertIn("--worker-tmp-dir /dev/shm", dockerfile)

    def test_chat_stream_concurrency_semaphore_limits(self):
        """Verifies that exceeding MAX_CONCURRENT_CHAT_STREAMS immediately returns 429."""
        # Simulate maximum active streams acquired
        acquired_slots = []
        try:
            for _ in range(MAX_CONCURRENT_CHAT_STREAMS):
                acq = _chat_stream_semaphore.acquire(blocking=False)
                self.assertTrue(acq)
                acquired_slots.append(acq)

            # An additional request must receive 429 rather than hanging or consuming threads
            payload = {'message': 'Hello MediNova Copilot'}
            resp = self.client.post('/api/chat/stream', json=payload)
            self.assertEqual(resp.status_code, 429)
            data = resp.get_json()
            self.assertIn("maximum concurrent consultations", data['error'])
        finally:
            for _ in acquired_slots:
                _chat_stream_semaphore.release()

    def test_healthz_and_api_responsive_during_chat_streams(self):
        """Verifies health check and API endpoints remain immediately responsive when chat streams are active."""
        # Simulate 2 active chat streams
        acquired_slots = []
        try:
            for _ in range(MAX_CONCURRENT_CHAT_STREAMS):
                acq = _chat_stream_semaphore.acquire(blocking=False)
                self.assertTrue(acq)
                acquired_slots.append(acq)

            # /healthz must respond with 200
            health_resp = self.client.get('/healthz')
            self.assertEqual(health_resp.status_code, 200)

            # /api/chat/status must respond with 200
            status_resp = self.client.get('/api/chat/status')
            self.assertEqual(status_resp.status_code, 200)
        finally:
            for _ in acquired_slots:
                _chat_stream_semaphore.release()


class TestP06SecretManagement(unittest.TestCase):
    """P0-6: Secrets Management, Staging/Production Fail-Closed Enforcement."""

    def test_blocked_default_secrets_list(self):
        """Verifies blocked default secrets contain known legacy fallback keys."""
        from app import BLOCKED_PRODUCTION_SECRETS, BLOCKED_PRODUCTION_DEV_KEYS
        self.assertIn('medinova-clinical-secret-key-2026', BLOCKED_PRODUCTION_SECRETS)
        self.assertIn('medinova-clinical-report-seal-secret-2026', BLOCKED_PRODUCTION_SECRETS)
        self.assertIn('medinova_dev_2026_dharshan_secret', BLOCKED_PRODUCTION_DEV_KEYS)

    def test_report_verifier_fails_closed_in_production_without_secret(self):
        """Verifies report_verifier raises RuntimeError when secret is missing in production."""
        with patch.dict(os.environ, {"APP_ENV": "production", "REPORT_SIGNING_SECRET": "", "TESTING": "false", "FLASK_TESTING": "false"}):
            with self.assertRaises(RuntimeError) as ctx:
                get_signing_secret()
            self.assertIn("CRITICAL SECURITY ERROR", str(ctx.exception))

    def test_report_verifier_fails_closed_with_insecure_default_in_production(self):
        """Verifies report_verifier raises RuntimeError when known default secret is used in production."""
        with patch.dict(os.environ, {
            "APP_ENV": "production",
            "REPORT_SIGNING_SECRET": "medinova-clinical-report-seal-secret-2026",
            "TESTING": "false",
            "FLASK_TESTING": "false"
        }):
            with self.assertRaises(RuntimeError) as ctx:
                get_signing_secret()
            self.assertIn("Known default REPORT_SIGNING_SECRET cannot be used", str(ctx.exception))

    def test_report_verifier_fails_closed_with_too_short_secret_in_production(self):
        """Verifies report_verifier raises RuntimeError when secret is shorter than 32 chars in production."""
        with patch.dict(os.environ, {
            "APP_ENV": "production",
            "REPORT_SIGNING_SECRET": "short-secret-123",
            "TESTING": "false",
            "FLASK_TESTING": "false"
        }):
            with self.assertRaises(RuntimeError) as ctx:
                get_signing_secret()
            self.assertIn("at least 32 characters", str(ctx.exception))


if __name__ == '__main__':
    unittest.main()
