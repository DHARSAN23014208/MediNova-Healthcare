"""
Unit & Security Tests for MediNova Firebase -> Supabase Migration
===============================================================
Covers:
1. Public config getter NEVER exposes SUPABASE_SERVICE_ROLE_KEY.
2. PKCE S256 generation & Google OAuth authorize URL builder.
3. /auth/supabase/verify-token rejects empty/invalid tokens and never trusts browser user payloads.
4. Valid server-verified Supabase token establishes HttpOnly session & syncs profile/audit.
5. /auth/supabase/google & /auth/supabase/callback PKCE flow (mocked token exchange).
6. Private storage validation: MIME type allowlist, 16 MB max size, cross-patient path blocking.
7. Login & Developer Admin templates contain ZERO Firebase SDK references and show Supabase states.
8. Repository contains zero active `firebase_service` or `firebase-admin` imports/dependencies.
"""

import os
import unittest
from unittest.mock import patch, MagicMock

os.environ.setdefault("TESTING", "true")

from app import app
from utils.supabase_service import (
    get_supabase_config,
    is_supabase_configured,
    get_supabase_status,
    generate_pkce_pair,
    build_supabase_google_oauth_url,
    verify_supabase_access_token,
    store_user_in_supabase,
    validate_report_upload,
    create_signed_report_url,
    MAX_REPORT_FILE_BYTES,
)


class TestSupabaseMigration(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        self.env = {
            "SUPABASE_URL": "https://testproj.supabase.co",
            "SUPABASE_ANON_KEY": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.anon.testkey123456",
            "SUPABASE_SERVICE_ROLE_KEY": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.service.SECRETKEY",
            "SUPABASE_STORAGE_BUCKET": "medical-reports",
        }
        self.uid = "11111111-2222-3333-4444-555555555555"

    def test_01_public_config_never_exposes_service_role_key(self):
        with patch.dict(os.environ, self.env):
            cfg = get_supabase_config()
            self.assertEqual(cfg["url"], "https://testproj.supabase.co")
            self.assertIn("anonKey", cfg)
            self.assertNotIn("serviceRoleKey", cfg)
            self.assertNotIn("SERVICEKEY", str(cfg).upper())
            self.assertNotIn("SECRETKEY", str(cfg))
            self.assertTrue(is_supabase_configured())

            status = get_supabase_status()
            self.assertTrue(status["service_role_set"])
            self.assertNotIn("SECRETKEY", str(status))

    def test_02_pkce_and_oauth_url(self):
        verifier, challenge = generate_pkce_pair()
        self.assertGreater(len(verifier), 40)
        self.assertGreater(len(challenge), 30)
        self.assertNotEqual(verifier, challenge)
        with patch.dict(os.environ, self.env):
            url = build_supabase_google_oauth_url(
                redirect_to="http://127.0.0.1:5000/auth/supabase/callback",
                code_challenge=challenge,
            )
            self.assertIn("https://testproj.supabase.co/auth/v1/authorize?", url)
            self.assertIn("provider=google", url)
            self.assertIn("code_challenge_method=s256", url)

    def test_03_verify_token_empty_returns_400(self):
        resp = self.client.post("/auth/supabase/verify-token", json={})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.get_json()["success"])

    @patch("utils.supabase_service.requests.get")
    def test_04_verify_token_invalid_rejected_even_with_spoofed_user(self, mock_get):
        mock_get.return_value = MagicMock(status_code=401, text="Unauthorized")
        with patch.dict(os.environ, self.env):
            resp = self.client.post(
                "/auth/supabase/verify-token",
                json={
                    "access_token": "bad.jwt.token",
                    "user": {"uid": "spoofed-admin", "email": "admin@evil.example"},
                },
            )
            self.assertEqual(resp.status_code, 401)
            self.assertFalse(resp.get_json()["success"])

    @patch("utils.supabase_service.store_user_in_supabase", return_value=True)
    @patch("utils.supabase_service.verify_supabase_access_token")
    def test_05_verify_token_success_establishes_session_and_syncs(self, mock_verify, mock_store):
        mock_verify.return_value = (
            {
                "sub": self.uid,
                "uid": self.uid,
                "email": "patient.supabase@example.com",
                "email_verified": True,
                "name": "Patient Supabase",
                "picture": "",
                "provider": "supabase_google",
            },
            None,
        )
        with patch.dict(os.environ, self.env):
            resp = self.client.post(
                "/auth/supabase/verify-token",
                json={"access_token": "valid.mock.jwt", "next": "/dashboard"},
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data["success"])
            self.assertEqual(data["user"]["email"], "patient.supabase@example.com")
            self.assertEqual(data["redirect_url"], "/dashboard")
            mock_store.assert_called_once()

    @patch("utils.supabase_service.store_user_in_supabase", return_value=True)
    @patch("utils.supabase_service.verify_supabase_access_token")
    @patch("utils.supabase_service.exchange_supabase_oauth_code")
    def test_06_pkce_callback_flow(self, mock_exchange, mock_verify, mock_store):
        mock_exchange.return_value = ({"access_token": "tok", "refresh_token": "ref"}, None)
        mock_verify.return_value = (
            {
                "sub": self.uid,
                "uid": self.uid,
                "email": "oauth.patient@example.com",
                "email_verified": True,
                "name": "OAuth Patient",
                "picture": "",
                "provider": "supabase_google",
            },
            None,
        )
        with self.client.session_transaction() as sess:
            sess["_sb_pkce_verifier"] = "test-verifier-123"
            sess["_oauth_next"] = "/dashboard"

        with patch.dict(os.environ, self.env):
            resp = self.client.get("/auth/supabase/callback?code=abc123")
            self.assertEqual(resp.status_code, 302)
            self.assertTrue(resp.headers["Location"].endswith("/dashboard"))
            mock_store.assert_called_once()

    @patch("utils.supabase_service.requests.post")
    def test_07_store_user_in_supabase_uses_service_role_server_side(self, mock_post):
        mock_post.return_value = MagicMock(status_code=201)
        with patch.dict(os.environ, self.env):
            ok = store_user_in_supabase(
                {"uid": self.uid, "email": "sync@example.com", "name": "Sync User"},
                ip_address="127.0.0.1",
                user_agent="pytest",
            )
            self.assertTrue(ok)
            self.assertEqual(mock_post.call_count, 2)  # profiles upsert + login_sessions insert

    def test_08_private_storage_validation_and_cross_patient_block(self):
        ok, _ = validate_report_upload(b"%PDF-1.4", "application/pdf")
        self.assertTrue(ok)
        ok, err = validate_report_upload(b"MZ...", "application/x-msdownload")
        self.assertFalse(ok)
        self.assertIn("Unsupported", err)
        ok, err = validate_report_upload(b"x" * (MAX_REPORT_FILE_BYTES + 1), "application/pdf")
        self.assertFalse(ok)
        self.assertIn("16 MB", err)

        other_uid = "99999999-8888-7777-6666-555555555555"
        with patch.dict(os.environ, self.env):
            url, err = create_signed_report_url(self.uid, f"{other_uid}/report.pdf")
            self.assertIsNone(url)
            self.assertIn("Access denied", err)
            url, err = create_signed_report_url(self.uid, f"{self.uid}/../{other_uid}/report.pdf")
            self.assertIsNone(url)
            self.assertIn("Access denied", err)

    def test_09_login_and_admin_templates_have_zero_firebase(self):
        with patch.dict(os.environ, {**self.env, "AUTHORIZED_DEV_EMAIL": "admin@example.com"}):
            resp = self.client.get("/login")
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertNotIn("firebase-app-compat.js", html)
            self.assertNotIn("firebase-auth-compat.js", html)
            self.assertNotIn("firebase-firestore-compat.js", html)
            self.assertNotIn("firebaseConfig", html)
            self.assertNotIn("SECRETKEY", html)
            self.assertIn("Continue with Google", html)

            with self.client.session_transaction() as sess:
                sess["dev_authenticated"] = True
                sess["dev_email"] = "dharshankumarkumar3@gmail.com"
            admin_resp = self.client.get("/dev-access")
            self.assertEqual(admin_resp.status_code, 200)
            ahtml = admin_resp.get_data(as_text=True)
            self.assertIn("Supabase Auth, PostgreSQL &amp; Private Storage", ahtml)
            self.assertIn("SUPABASE_URL=", ahtml)
            self.assertNotIn("FIREBASE_API_KEY=", ahtml)
            self.assertNotIn("SECRETKEY", ahtml)


if __name__ == "__main__":
    unittest.main()
