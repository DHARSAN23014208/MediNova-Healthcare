import unittest
import os
import json
from unittest.mock import patch, MagicMock

import app
from utils.error_audit import (
    init_error_audit_db,
    record_system_error,
    list_system_errors,
    get_error_summary_stats,
    resolve_system_error,
    resolve_all_active_errors,
    execute_admin_approved_fix,
    run_live_system_diagnostic_scan
)


class TestErrorTelemetry(unittest.TestCase):
    def setUp(self):
        init_error_audit_db()
        app.app.config['TESTING'] = True
        app.app.config['ENFORCE_TESTING_CSRF'] = False
        self.client = app.app.test_client()

    def test_01_record_and_list_system_error(self):
        """record_system_error stores error and list_system_errors retrieves it."""
        err_id = record_system_error(
            severity="ERROR",
            category="DIAGNOSTIC",
            route="/predict/heart",
            error_message="Test model boundary exception",
            technical_details="Traceback line 42 ValueError",
            user_email="patient@example.com",
            ip_address="192.168.1.10"
        )
        self.assertTrue(err_id.startswith("ERR-"))

        errors = list_system_errors(limit=20)
        found = any(e["error_id"] == err_id for e in errors)
        self.assertTrue(found)

        stats = get_error_summary_stats()
        self.assertGreater(stats["total_errors"], 0)

    def test_02_resolve_system_error(self):
        """resolve_system_error transitions error to RESOLVED."""
        err_id = record_system_error(
            severity="WARNING",
            category="TEST",
            route="/test",
            error_message="Resolvable test error"
        )
        success = resolve_system_error(err_id, admin_notes="Resolved in unit test")
        self.assertTrue(success)

        errors = list_system_errors(limit=50)
        resolved_err = next((e for e in errors if e["error_id"] == err_id), None)
        self.assertIsNotNone(resolved_err)
        self.assertEqual(resolved_err["status"], "RESOLVED")

    def test_03_api_telemetry_report_error(self):
        """POST /api/telemetry/report-error records client error and returns error_id."""
        payload = {
            "severity": "USER_REPORTED",
            "category": "USER_FEEDBACK",
            "route": "/features",
            "message": "User reported difficulty uploading PDF report",
            "details": "Browser Safari 17.2",
            "user_email": "feedback.user@example.com"
        }
        resp = self.client.post(
            "/api/telemetry/report-error",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertTrue(data.get("error_id", "").startswith("ERR-"))

    def test_04_admin_simulate_test_error_permission(self):
        """Non-admin is blocked with 403, authenticated admin can simulate test incident."""
        # 1. Unauthenticated request -> 403
        resp_unauth = self.client.post("/api/admin/errors/simulate-test")
        self.assertEqual(resp_unauth.status_code, 403)

        # 2. Authenticated as developer -> 200
        with self.client.session_transaction() as sess:
            sess["dev_authenticated"] = True
            sess["dev_email"] = "dharshankumarkumar3@gmail.com"

        resp_auth = self.client.post(
            "/api/admin/errors/simulate-test",
            data=json.dumps({"severity": "WARNING", "message": "Admin verification ping"}),
            content_type="application/json"
        )
        self.assertEqual(resp_auth.status_code, 200)
        data = resp_auth.get_json()
        self.assertTrue(data.get("success"))

    def test_05_admin_resolve_all_errors(self):
        """POST /api/admin/errors/resolve-all resolves all active errors."""
        with self.client.session_transaction() as sess:
            sess["dev_authenticated"] = True
            sess["dev_email"] = "dharshankumarkumar3@gmail.com"

        resp = self.client.post("/api/admin/errors/resolve-all")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))

        stats = get_error_summary_stats()
        self.assertEqual(stats["active_errors"], 0)

    def test_06_non_breaking_error_auto_healed(self):
        """Non-breaking errors (e.g. Sheets logger outbox) auto-heal with zero user disruption."""
        err_id = record_system_error(
            severity="WARNING",
            category="GOOGLE_SHEETS_LOG_SKIP",
            route="/predict/thyroid",
            error_message="Logging skipped: GOOGLE_SHEETS_SPREADSHEET_ID not set. Offline SQLite outbox active."
        )
        errors = list_system_errors(limit=20)
        err = next((e for e in errors if e["error_id"] == err_id), None)
        self.assertIsNotNone(err)
        self.assertEqual(err["affects_page"], 0)
        self.assertEqual(err["auto_healed"], 1)
        self.assertEqual(err["status"], "AUTO_RESOLVED")
        self.assertTrue("Auto-healed" in err["healing_action_taken"])

    def test_07_page_breaking_error_requires_admin_permission(self):
        """Critical model/database errors on core routes require admin permission."""
        err_id = record_system_error(
            severity="CRITICAL",
            category="MODEL_FAULT",
            route="/predict/diabetes",
            error_message="Checksum mismatch for diabetes model weights"
        )
        errors = list_system_errors(limit=20)
        err = next((e for e in errors if e["error_id"] == err_id), None)
        self.assertIsNotNone(err)
        self.assertEqual(err["affects_page"], 1)
        self.assertEqual(err["auto_healed"], 0)
        self.assertEqual(err["requires_permission"], 1)
        self.assertEqual(err["status"], "REQUIRES_ADMIN_PERMISSION")
        self.assertTrue(len(err["suggested_action"]) > 0)

    def test_08_admin_execute_approved_fix(self):
        """Admin can approve and execute a suggested fix via /api/admin/errors/execute-fix."""
        err_id = record_system_error(
            severity="CRITICAL",
            category="SIMULATED_CRITICAL",
            route="/predict/heart",
            error_message="Simulated tensor memory overflow"
        )
        with self.client.session_transaction() as sess:
            sess["dev_authenticated"] = True
            sess["dev_email"] = "dharshankumarkumar3@gmail.com"

        resp = self.client.post(
            "/api/admin/errors/execute-fix",
            data=json.dumps({"error_id": err_id, "action_type": "model_tensor"}),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertIn("Reloaded model registry", data.get("action_executed", ""))

        # Verify incident is marked RESOLVED
        errors = list_system_errors(limit=20)
        err = next((e for e in errors if e["error_id"] == err_id), None)
        self.assertEqual(err["status"], "RESOLVED")

    def test_09_admin_live_error_scan_and_simulators(self):
        """Admin can trigger live scan and test both auto-heal and critical simulators."""
        with self.client.session_transaction() as sess:
            sess["dev_authenticated"] = True
            sess["dev_email"] = "dharshankumarkumar3@gmail.com"

        # 1. Live scan
        resp_scan = self.client.post("/api/admin/errors/scan-now")
        self.assertEqual(resp_scan.status_code, 200)
        self.assertIn("subsystems", resp_scan.get_json().get("scan", {}))

        # 2. Simulate auto-heal
        resp_auto = self.client.post("/api/admin/errors/simulate-auto-heal")
        self.assertEqual(resp_auto.status_code, 200)
        self.assertTrue(resp_auto.get_json().get("auto_healed"))

        # 3. Simulate critical
        resp_crit = self.client.post("/api/admin/errors/simulate-critical")
        self.assertEqual(resp_crit.status_code, 200)
        self.assertTrue(resp_crit.get_json().get("requires_permission"))


if __name__ == "__main__":
    unittest.main()
