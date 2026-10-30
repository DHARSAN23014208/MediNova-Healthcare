"""
Unit & Integration Tests for MediNova Administrator Portal and Auth Audit System.
Verifies:
1. Public /login page contains zero developer setup notice or raw .env instructions.
2. /admin and /admin/dashboard routes correctly route to Developer & Admin gate.
3. Unauthenticated requests are blocked from viewing admin dashboard tabs.
4. Authenticated admin session successfully renders:
   - User Accounts Directory
   - Real-time Login Audit History
   - Google OAuth 2.0 Configuration Guide
   - System Environment Health Matrix
   - Specialist Consultations & Google Sheets tabs
5. Successful login events (Google OAuth, Google GIS, Developer Gate) are securely cataloged in SQLite.
"""

import os
import json
import unittest
from unittest.mock import patch, MagicMock
from app import app, AUTHORIZED_DEV_EMAIL, DEV_ACCESS_KEY
from utils.auth_audit import (
    record_user_login,
    list_user_accounts,
    list_login_history,
    get_auth_summary_stats
)


class TestAdminPortalAndAuthAudit(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()

    def test_01_public_login_has_no_developer_setup_notice(self):
        """Public /login page MUST NEVER expose the developer setup guide or .env variables."""
        resp = self.client.get('/login')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')

        # Critical: Developer setup guide and variable codes must be absent from public view
        self.assertNotIn("mn-setup-notice", html)
        self.assertNotIn("Developer Configuration Guide", html)
        self.assertNotIn("GOOGLE_CLIENT_ID=your_client_id", html)
        self.assertNotIn("GOOGLE_CLIENT_SECRET=GOCSPX-your_client_secret", html)

        # Standard patient UI elements must remain present
        self.assertIn("Continue with Google", html)
        self.assertIn("AUTHENTICATION GATEWAY", html)

    def test_02_admin_routes_exist_and_require_auth(self):
        """/admin, /admin/dashboard, /dev-access must gate unauthenticated users."""
        for path in ['/admin', '/admin/dashboard', '/dev-access', '/developer/patient-records']:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"Route {path} should be accessible")
            self.assertIn(b"Developer Authentication Gate", resp.data)
            self.assertNotIn(b"AUTHENTICATED ADMINISTRATOR PORTAL", resp.data)

    def test_03_auth_audit_service_crud_and_stats(self):
        """Tests record_user_login, list_user_accounts, list_login_history, and get_auth_summary_stats."""
        test_email = "patient.test.audit@example.com"
        success = record_user_login(
            email=test_email,
            name="Jane Patient",
            role="patient",
            provider="google",
            login_method="Google OAuth 2.0 (OpenID Connect)",
            google_id="1234567890",
            ip_address="192.168.1.100",
            user_agent="Mozilla/5.0 Test Suite",
            status="SUCCESS"
        )
        self.assertTrue(success, "record_user_login must return True on success")

        users = list_user_accounts(limit=10)
        emails = [u['email'] for u in users]
        self.assertIn(test_email, emails)

        logs = list_login_history(limit=10)
        self.assertTrue(len(logs) > 0)
        self.assertEqual(logs[0]['email'], test_email)

        stats = get_auth_summary_stats()
        self.assertGreaterEqual(stats['total_users'], 1)
        self.assertGreaterEqual(stats['total_logins'], 1)

    def test_04_authenticated_admin_dashboard_rendering(self):
        """Authenticated developer session accessing /admin renders all 4 tabs and setup guide."""
        with self.client as client:
            with client.session_transaction() as sess:
                sess['dev_authenticated'] = True
                sess['dev_email'] = AUTHORIZED_DEV_EMAIL

            resp = client.get('/admin')
            self.assertEqual(resp.status_code, 200)
            html = resp.data.decode('utf-8')

            # Admin & Developer headers
            self.assertIn("MediNova Admin &amp; Developer Core", html)
            self.assertIn(AUTHORIZED_DEV_EMAIL, html)

            # Check tabs
            self.assertIn("User Accounts &amp; Logins", html)
            self.assertIn("Google OAuth &amp; Setup Guide", html)
            self.assertIn("Specialist Appointments", html)
            self.assertIn("Cloud Sheets Diagnostics", html)

            # Check Developer Setup Guide on Admin page
            self.assertIn("Google OAuth 2.0 &amp; Production Configuration Guide", html)
            self.assertIn("Developer Configuration Guide (Environment Keys)", html)
            self.assertIn("GOOGLE_CLIENT_ID=", html)
            self.assertIn("GOOGLE_CLIENT_SECRET=", html)
            self.assertIn("System Environment Health Matrix", html)

    def test_05_developer_login_records_in_audit_log(self):
        """Submitting valid DEV_ACCESS_KEY must authenticate and record in login_audit_log."""
        resp = self.client.post('/admin', data={
            'email': AUTHORIZED_DEV_EMAIL,
            'auth_method': 'key',
            'access_key': DEV_ACCESS_KEY
        })
        self.assertEqual(resp.status_code, 302)

        # Verify developer login is logged in audit log
        logs = list_login_history(limit=5)
        dev_logs = [l for l in logs if l['email'] == AUTHORIZED_DEV_EMAIL]
        self.assertTrue(len(dev_logs) > 0, "Developer login must be recorded in audit log")
        self.assertEqual(dev_logs[0]['role'], 'developer')


if __name__ == '__main__':
    unittest.main()
