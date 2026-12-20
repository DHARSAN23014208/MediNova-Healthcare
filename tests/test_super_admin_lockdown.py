"""
MediNova Super Admin & Privacy Lockdown Security Test Suite
===========================================================
Verifies single-identity authorization (dharshankumarkumar3@gmail.com ONLY),
@require_developer enforcement across all admin & telemetry routes, attack
resistance, ML model IP protection, and HTTP security headers.
"""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TESTING"] = "true"

from app import app, get_authorized_dev_emails, get_super_admin_email

SUPER_ADMIN = "dharshankumarkumar3@gmail.com"
PATIENT = "other.user@example.com"


class TestSuperAdminLockdown(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["ENFORCE_TESTING_AUTH"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()

    # --- Identity A: Anonymous ---
    def test_01_anonymous_blocked_from_admin_and_telemetry(self):
        home_html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("Developer &amp; Admin Portal", home_html)
        self.assertNotIn("System Telemetry", home_html)
        self.assertEqual(self.client.get("/api/monitoring").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/appointments").status_code, 403)
        self.assertEqual(self.client.post("/api/admin/appointments/update-status", json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/admin/errors/scan-now").status_code, 403)
        self.assertEqual(self.client.post("/api/admin/errors/resolve-all").status_code, 403)
        self.assertEqual(self.client.post("/api/admin/errors/execute-fix", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/screening-records").status_code, 401)

    # --- Identity B: Regular Patient ---
    def test_02_regular_patient_blocked_from_admin_and_telemetry(self):
        with self.client.session_transaction() as s:
            s["user"] = {"uid": "11111111-1111-1111-1111-111111111111", "google_id": "11111111-1111-1111-1111-111111111111", "email": PATIENT, "email_verified": True, "name": "Patient"}
        home_html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("Developer &amp; Admin Portal", home_html)
        self.assertNotIn("System Telemetry", home_html)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
        self.assertEqual(self.client.get("/api/monitoring").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/appointments").status_code, 403)
        self.assertEqual(self.client.post("/api/admin/errors/scan-now", json={"email": SUPER_ADMIN}).status_code, 403)

    # --- Identity C: Authorized Super Admin ---
    def test_03_super_admin_verified_has_access(self):
        with self.client.session_transaction() as s:
            s["user"] = {"uid": "22222222-2222-2222-2222-222222222222", "email": SUPER_ADMIN, "email_verified": True, "name": "Dharsan"}
        home_html = self.client.get("/").get_data(as_text=True)
        self.assertIn("Developer &amp; Admin Portal", home_html)
        self.assertIn("System Telemetry", home_html)
        self.assertEqual(self.client.get("/api/monitoring").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/appointments").status_code, 200)

    # --- Attack Tests ---
    def test_04_empty_dev_email_session_fails_closed(self):
        with self.client.session_transaction() as s:
            s["dev_authenticated"] = True
            s["dev_email"] = ""
        self.assertEqual(self.client.get("/api/monitoring").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/appointments").status_code, 403)

    def test_05_unverified_google_email_denied_even_for_super_admin(self):
        with self.client.session_transaction() as s:
            s["user"] = {"uid": "22222222-2222-2222-2222-222222222222", "email": SUPER_ADMIN, "email_verified": False, "name": "Unverified"}
        self.assertEqual(self.client.get("/api/monitoring").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/appointments").status_code, 403)

    def test_06_single_super_admin_rejects_wildcards_and_extra_admins(self):
        with patch.dict(os.environ, {"ADMIN_EMAILS": "attacker@evil.com", "MEDINOVA_SUPER_ADMIN_EMAIL": "*@gmail.com"}):
            self.assertEqual(get_super_admin_email(), SUPER_ADMIN)
            self.assertEqual(get_authorized_dev_emails(), {SUPER_ADMIN})
        with patch.dict(os.environ, {"MEDINOVA_SUPER_ADMIN_EMAIL": "a@b.com,c@d.com"}):
            self.assertEqual(get_super_admin_email(), SUPER_ADMIN)
            self.assertEqual(get_authorized_dev_emails(), {SUPER_ADMIN})

    def test_07_model_files_not_exposed_in_static_or_traversal(self):
        static_dir = Path("static")
        exposed = list(static_dir.rglob("*.pkl")) + list(static_dir.rglob("*.h5")) + list(static_dir.rglob("*.db"))
        self.assertEqual(exposed, [])
        resp = self.client.get("/static/../models/malaria_cnn_model_fast.h5")
        self.assertIn(resp.status_code, (400, 403, 404))

    def test_08_security_headers_present(self):
        resp = self.client.get("/")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("frame-ancestors 'none'", resp.headers.get("Content-Security-Policy", ""))
        self.assertIsNotNone(resp.headers.get("Referrer-Policy"))


if __name__ == "__main__":
    unittest.main()
