"""
Integration Tests for Supabase Full Backend Wiring
==================================================
Verifies:
1. /api/screening-records GET/POST/DELETE enforce strict 401 authentication.
2. /api/screening-records/migrate enforces strict 401 authentication & migrates legacy records.
3. Server always derives user_id from authenticated session (never trusts browser payload user_id).
4. Dual-write helpers handle unconfigured/offline Supabase gracefully without breaking core workflows.
5. Static report-scanner.js no longer writes patient screening records to localStorage/sessionStorage.
"""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("TESTING", "true")

from app import app
from utils.supabase_service import delete_screening_records_for_user, record_audit_log


class TestSupabaseFullIntegration(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        self.uid = "11111111-2222-3333-4444-555555555555"

    def _auth_session(self):
        with self.client.session_transaction() as sess:
            sess["user"] = {
                "uid": self.uid,
                "email": "patient.test@example.com",
                "name": "Test Patient",
                "provider": "supabase_google",
            }

    def test_01_screening_endpoints_require_auth(self):
        self.assertEqual(self.client.get("/api/screening-records").status_code, 401)
        self.assertEqual(self.client.post("/api/screening-records", json={"module": "heart"}).status_code, 401)
        self.assertEqual(self.client.delete("/api/screening-records").status_code, 401)
        self.assertEqual(self.client.post("/api/screening-records/migrate", json={"records": []}).status_code, 401)

    @patch("utils.supabase_service.list_screening_records_for_user")
    def test_02_get_screening_records_uses_session_uid(self, mock_list):
        mock_list.return_value = [{"id": "r1", "module_name": "diabetes", "is_positive": False}]
        self._auth_session()
        resp = self.client.get("/api/screening-records")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["records"]), 1)
        mock_list.assert_called_once_with(self.uid, limit=25)

    @patch("utils.supabase_service.save_screening_record")
    def test_03_post_screening_ignores_spoofed_user_id(self, mock_save):
        mock_save.return_value = {"id": "r2", "module_name": "heart"}
        self._auth_session()
        resp = self.client.post("/api/screening-records", json={
            "user_id": "99999999-9999-9999-9999-999999999999",
            "module_name": "heart",
            "condition_title": "Heart Disease",
            "prediction_text": "Low Risk",
            "is_positive": False,
        })
        self.assertEqual(resp.status_code, 201)
        kwargs = mock_save.call_args.kwargs
        self.assertEqual(kwargs["user_id"], self.uid)
        self.assertNotEqual(kwargs["user_id"], "99999999-9999-9999-9999-999999999999")

    @patch("utils.supabase_service.save_screening_record")
    def test_04_migrate_legacy_records_uses_session_uid(self, mock_save):
        mock_save.return_value = {"id": "m1"}
        self._auth_session()
        resp = self.client.post("/api/screening-records/migrate", json={
            "records": [
                {"module": "diabetes", "prediction": "Low Risk", "is_positive": False},
                {"module": "thyroid", "prediction": "Normal", "is_positive": False},
            ]
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["migrated"], 2)
        self.assertEqual(mock_save.call_count, 2)
        for call in mock_save.call_args_list:
            self.assertEqual(call.kwargs["user_id"], self.uid)

    @patch("utils.supabase_service.delete_screening_records_for_user", return_value=True)
    def test_05_delete_screening_records_scoped_to_session_uid(self, mock_del):
        self._auth_session()
        resp = self.client.delete("/api/screening-records")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["success"])
        mock_del.assert_called_once_with(self.uid)

    def test_06_helpers_fail_safely_when_unconfigured(self):
        with patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_ANON_KEY": "", "SUPABASE_SERVICE_ROLE_KEY": ""}):
            self.assertFalse(delete_screening_records_for_user(self.uid))
            self.assertFalse(record_audit_log("TEST_EVENT"))

    def test_07_report_scanner_js_has_no_localstorage_writes(self):
        js = Path("static/js/report-scanner.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage.setItem('medinova_health_passport'", js)
        self.assertNotIn('localStorage.setItem("medinova_health_passport"', js)
        self.assertNotIn("sessionStorage.setItem", js)


if __name__ == "__main__":
    unittest.main()
