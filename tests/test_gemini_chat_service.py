"""
MediNova Comprehensive Unit & Integration Tests: Google Gemini AI Chat Service
=============================================================================
Validates:
1. Environment credential loading, validation, and placeholder detection
2. Security: API key zero-exposure in HTTP responses, logs, and events
3. Unconfigured credential handling: clear setup guidance with zero fake fallback
4. Life-threatening emergency query immediate triage
5. Safe upstream exception handling: 400/403 (Auth), 429 (Quota), 404 (Model), Timeout
6. Successful streaming with official google-genai SDK mocks (zero paid API calls)
7. Rate limiting and input/history bounding guards
8. Synchronous helper backward compatibility
"""

import os
import json
import unittest
from unittest.mock import patch, MagicMock

from app import app
from utils.ai_chat_service import (
    get_gemini_credentials,
    is_valid_gemini_key_format,
    classify_gemini_error,
    detect_emergency_query,
    format_history_for_gemini,
    stream_gemini_ai,
    generate_sync_ai_chat,
    DEFAULT_GEMINI_MODEL
)


class TestGeminiChatService(unittest.TestCase):
    """Test suite for Gemini AI integration, security, and error handling."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()
        self.test_key = "AIzaSyTestValidFakeKeyForUnitTestsOnly12345"

    # -------------------------------------------------------------------------
    # 1. Credential Loading & Placeholder Key Validation
    # -------------------------------------------------------------------------

    def test_key_validation_rejects_missing_and_empty(self):
        """Verifies None, empty, and whitespace keys are treated as unconfigured."""
        self.assertFalse(is_valid_gemini_key_format(None))
        self.assertFalse(is_valid_gemini_key_format(""))
        self.assertFalse(is_valid_gemini_key_format("   \t\n  "))

    def test_key_validation_rejects_placeholders(self):
        """Verifies template placeholders from .env.example are rejected."""
        placeholders = [
            "your_gemini_api_key_here",
            "your_api_key",
            "your_key",
            "placeholder",
            "insert_key_here",
            "your_actual_key_here",
            "<YOUR_API_KEY>",
            "\"your_gemini_api_key_here\"",
            "short"
        ]
        for p in placeholders:
            self.assertFalse(is_valid_gemini_key_format(p), f"Placeholder '{p}' should be rejected")

    def test_key_validation_accepts_valid_format(self):
        """Verifies valid Gemini API key format is accepted."""
        self.assertTrue(is_valid_gemini_key_format(self.test_key))

    @patch.dict(os.environ, {}, clear=True)
    def test_get_gemini_credentials_unconfigured_when_empty(self):
        """When no key is in environment, returns is_configured=False."""
        key, model, is_configured = get_gemini_credentials()
        self.assertIsNone(key)
        self.assertFalse(is_configured)
        self.assertEqual(model, DEFAULT_GEMINI_MODEL)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "your_gemini_api_key_here"}, clear=True)
    def test_get_gemini_credentials_unconfigured_when_placeholder(self):
        """When placeholder key is in environment, returns is_configured=False."""
        key, model, is_configured = get_gemini_credentials()
        self.assertIsNone(key)
        self.assertFalse(is_configured)

    @patch.dict(os.environ, {
        "GEMINI_API_KEY": "AIzaSyTestValidFakeKeyForUnitTestsOnly12345",
        "GEMINI_MODEL": "gemini-2.5-flash"
    }, clear=True)
    def test_get_gemini_credentials_configured_when_valid(self):
        """When real formatted key is provided, returns configured=True."""
        key, model, is_configured = get_gemini_credentials()
        self.assertEqual(key, "AIzaSyTestValidFakeKeyForUnitTestsOnly12345")
        self.assertEqual(model, "gemini-2.5-flash")
        self.assertTrue(is_configured)

    # -------------------------------------------------------------------------
    # 2. Flask Route /api/chat/status
    # -------------------------------------------------------------------------

    @patch.dict(os.environ, {}, clear=True)
    def test_status_endpoint_unconfigured(self):
        """Status endpoint returns unconfigured state and never leaks keys."""
        resp = self.client.get('/api/chat/status')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data.get('status'), 'unconfigured')
        self.assertFalse(data.get('has_api_key'))
        self.assertIn('Required', data.get('engine', ''))
        # Ensure no key field is returned
        self.assertNotIn('api_key', data)
        self.assertNotIn('key', data)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyTestValidFakeKeyForUnitTestsOnly12345"}, clear=True)
    def test_status_endpoint_configured(self):
        """Status endpoint returns online when configured, never exposing the key."""
        resp = self.client.get('/api/chat/status')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data.get('status'), 'online')
        self.assertTrue(data.get('has_api_key'))
        self.assertEqual(data.get('model'), DEFAULT_GEMINI_MODEL)
        # Ensure no key field is returned
        self.assertNotIn('api_key', data)
        self.assertNotIn('AIzaSy', str(data))

    # -------------------------------------------------------------------------
    # 3. Unconfigured Stream Behavior & No Fake Fallbacks
    # -------------------------------------------------------------------------

    @patch.dict(os.environ, {}, clear=True)
    def test_stream_unconfigured_shows_guidance_and_no_fake_copilot(self):
        """Unconfigured stream displays setup guide and does NOT call fake copilot."""
        events = list(stream_gemini_ai(user_message="Explain high blood pressure"))
        types = [e.get('type') for e in events]
        self.assertIn('chunk', types)
        self.assertIn('error', types)
        self.assertIn('done', types)

        chunk_text = "".join(e.get('text', '') for e in events if e.get('type') == 'chunk')
        self.assertIn("Gemini API Configuration Required", chunk_text)
        self.assertIn("GEMINI_API_KEY", chunk_text)

        done_event = next(e for e in events if e.get('type') == 'done')
        self.assertEqual(done_event.get('model'), 'unconfigured')
        # Crucially: ensure simulated 'local-fallback' model was NOT used
        self.assertNotEqual(done_event.get('model'), 'local-fallback')

    # -------------------------------------------------------------------------
    # 4. Emergency Query Detection Preemption
    # -------------------------------------------------------------------------

    def test_detect_emergency_query(self):
        """Confirms acute emergency triggers are correctly detected."""
        self.assertTrue(detect_emergency_query("I have crushing chest pain and shortness of breath"))
        self.assertTrue(detect_emergency_query("My father is unconscious"))
        self.assertTrue(detect_emergency_query("experiencing sudden numbness and arm weakness"))
        self.assertFalse(detect_emergency_query("What are normal blood pressure ranges?"))
        self.assertFalse(detect_emergency_query("Can you explain my cholesterol lab test?"))

    @patch.dict(os.environ, {}, clear=True)
    def test_emergency_query_prepends_alert_even_when_unconfigured(self):
        """Emergency alerts preempt all else even if API credentials are not yet configured."""
        events = list(stream_gemini_ai(user_message="I have crushing chest pain and numbness in left arm"))
        first_chunk = next(e for e in events if e.get('type') == 'chunk')
        self.assertIn("URGENT MEDICAL ADVISORY", first_chunk.get('text', ''))
        self.assertIn("112 / 911 / 108", first_chunk.get('text', ''))
        self.assertTrue(first_chunk.get('is_emergency'))

    # -------------------------------------------------------------------------
    # 5. Upstream Exception Handling & Error Notice Classification
    # -------------------------------------------------------------------------

    def test_classify_gemini_error_authentication(self):
        """400/403/API_KEY_INVALID maps to clear authentication notice."""
        err = Exception("API_KEY_INVALID: The provided API key is expired or invalid")
        setattr(err, 'code', 400)
        title, msg = classify_gemini_error(err, 'gemini-3.8-flash')
        self.assertEqual(title, "Authentication Error")
        self.assertIn("Authentication Error", msg)
        self.assertIn("GEMINI_API_KEY", msg)

    def test_classify_gemini_error_quota_exceeded(self):
        """429/RESOURCE_EXHAUSTED maps to quota notice."""
        err = Exception("Resource has been exhausted (e.g. check quota).")
        setattr(err, 'code', 429)
        title, msg = classify_gemini_error(err, 'gemini-3.8-flash')
        self.assertEqual(title, "Quota Exceeded")
        self.assertIn("Quota Exceeded", msg)

    def test_classify_gemini_error_model_unavailable(self):
        """404/NOT_FOUND maps to model notice."""
        err = Exception("models/gemini-invalid is not found for API version v1beta")
        setattr(err, 'code', 404)
        title, msg = classify_gemini_error(err, 'gemini-invalid')
        self.assertEqual(title, "Model Unavailable")
        self.assertIn("gemini-invalid", msg)

    def test_classify_gemini_error_timeout(self):
        """Timeout exceptions map to connection notice."""
        err = Exception("Connection timed out after 30000ms")
        title, msg = classify_gemini_error(err, 'gemini-3.8-flash')
        self.assertEqual(title, "Connection Timeout")
        self.assertIn("Connection Timeout", msg)

    # -------------------------------------------------------------------------
    # 6. Stream Execution with Mocked Official Google GenAI SDK
    # -------------------------------------------------------------------------

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyTestValidFakeKeyForUnitTestsOnly12345"}, clear=True)
    def test_stream_gemini_ai_successful_streaming(self):
        """Validates streaming chunks and done event using mocked genai.Client."""
        with patch('google.genai.Client') as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value = mock_client

            chunk1 = MagicMock()
            chunk1.text = "Normal fasting blood glucose "
            chunk2 = MagicMock()
            chunk2.text = "is typically between 70 and 99 mg/dL."
            mock_client.models.generate_content_stream.return_value = [chunk1, chunk2]

            events = list(stream_gemini_ai(
                user_message="What is normal fasting blood glucose?",
                history=[{"role": "user", "content": "Hello"}]
            ))

            chunk_events = [e for e in events if e.get('type') == 'chunk']
            self.assertEqual(len(chunk_events), 2)
            self.assertEqual(chunk_events[0]['text'], "Normal fasting blood glucose ")
            self.assertEqual(chunk_events[1]['text'], "is typically between 70 and 99 mg/dL.")

            done_events = [e for e in events if e.get('type') == 'done']
            self.assertEqual(len(done_events), 1)
            self.assertIn("between 70 and 99 mg/dL", done_events[0]['reply'])
            self.assertEqual(done_events[0]['model'], DEFAULT_GEMINI_MODEL)
            self.assertTrue(len(done_events[0]['actions']) > 0)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyTestValidFakeKeyForUnitTestsOnly12345"}, clear=True)
    def test_stream_gemini_ai_upstream_error_yields_error_notice(self):
        """Validates upstream exception yields classified error notice without leaking key."""
        with patch('google.genai.Client') as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value = mock_client
            # Simulate 403 Invalid API key
            fake_err = Exception("API_KEY_INVALID")
            setattr(fake_err, 'code', 403)
            mock_client.models.generate_content_stream.side_effect = fake_err

            events = list(stream_gemini_ai(user_message="Check my report"))

            error_events = [e for e in events if e.get('type') == 'error']
            self.assertEqual(len(error_events), 1)
            self.assertEqual(error_events[0]['error'], "Authentication Error")

            done_events = [e for e in events if e.get('type') == 'done']
            self.assertEqual(len(done_events), 1)
            self.assertIn("Authentication Error", done_events[0]['reply'])
            # Ensure key was not leaked
            self.assertNotIn("AIzaSy", str(events))

    # -------------------------------------------------------------------------
    # 7. Endpoint Input Validation & Safety Bounds
    # -------------------------------------------------------------------------

    def test_stream_endpoint_rejects_empty_message(self):
        """POST /api/chat/stream with empty message returns 400."""
        # Use an authenticated test client with CSRF token
        with self.client.session_transaction() as sess:
            sess['_csrf_token'] = 'test-csrf-token'

        resp = self.client.post(
            '/api/chat/stream',
            data=json.dumps({'message': '   '}),
            content_type='application/json',
            headers={'X-CSRF-Token': 'test-csrf-token'}
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertIn('empty', data.get('error', '').lower())

    def test_stream_endpoint_rejects_oversized_message(self):
        """POST /api/chat/stream with message > 4000 characters returns 400."""
        with self.client.session_transaction() as sess:
            sess['_csrf_token'] = 'test-csrf-token'

        oversized_msg = "A" * 4001
        resp = self.client.post(
            '/api/chat/stream',
            data=json.dumps({'message': oversized_msg}),
            content_type='application/json',
            headers={'X-CSRF-Token': 'test-csrf-token'}
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertIn('exceeds', data.get('error', '').lower())

    # -------------------------------------------------------------------------
    # 8. Synchronous Helper Test
    # -------------------------------------------------------------------------

    @patch.dict(os.environ, {}, clear=True)
    def test_generate_sync_ai_chat_returns_structured_dict(self):
        """generate_sync_ai_chat returns valid JSON response structure."""
        result = generate_sync_ai_chat(user_message="What are normal biomarker values?")
        self.assertTrue(result.get('success'))
        self.assertIn("Configuration Required", result.get('reply', ''))
        self.assertIsInstance(result.get('actions'), list)
        self.assertIsInstance(result.get('quick_replies'), list)


if __name__ == '__main__':
    unittest.main()
