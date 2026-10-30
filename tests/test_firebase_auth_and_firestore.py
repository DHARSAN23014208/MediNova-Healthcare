"""
Unit & Integration Tests for MediNova Firebase Authentication & Cloud Firestore System.
Verifies:
1. Firebase client configuration loader and environment parsing.
2. Endpoint /auth/firebase/verify-token token validation, session establishment,
   and user persistence in Cloud Firestore and SQLite audit database.
3. Error handling on invalid/missing Firebase ID tokens.
4. Rendering of Firebase SDK in templates/login.html.
5. Rendering of Firebase setup guide in templates/dev_access.html.
"""

import os
import json
import unittest
from unittest.mock import patch, MagicMock
from app import app
from utils.firebase_service import (
    get_firebase_config,
    is_firebase_configured,
    get_firebase_status,
    store_user_in_firestore
)
from utils.auth_audit import list_user_accounts, list_login_history


class TestFirebaseAuthAndFirestore(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()

        self.mock_firebase_claims = {
            'uid': 'fb-user-123456789',
            'sub': 'fb-user-123456789',
            'email': 'patient.firebase@example.com',
            'name': 'Dr. Elena Firebase',
            'picture': 'https://lh3.googleusercontent.com/a/firebase-avatar',
            'email_verified': True
        }

    def test_01_firebase_config_loader(self):
        """Verifies environment variables populate get_firebase_config correctly."""
        with patch.dict(os.environ, {
            'FIREBASE_API_KEY': 'AIzaSyFakeApiKeyForTesting12345',
            'FIREBASE_PROJECT_ID': 'medinova-health-test'
        }):
            cfg = get_firebase_config()
            self.assertEqual(cfg['apiKey'], 'AIzaSyFakeApiKeyForTesting12345')
            self.assertEqual(cfg['projectId'], 'medinova-health-test')
            self.assertEqual(cfg['authDomain'], 'medinova-health-test.firebaseapp.com')
            self.assertTrue(is_firebase_configured())

    def test_02_firebase_verify_token_empty_payload(self):
        """Empty request to /auth/firebase/verify-token must return 400 Bad Request."""
        resp = self.client.post('/auth/firebase/verify-token', json={})
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data.get('success'))
        self.assertIn("Firebase ID token is missing", data.get('error', ''))

    @patch('utils.firebase_service.verify_firebase_id_token')
    @patch('utils.firebase_service.store_user_in_firestore', return_value=True)
    def test_03_firebase_verify_token_success(self, mock_firestore_store, mock_verify):
        """Valid Firebase ID token establishes authenticated session and synchronizes to Firestore and SQLite."""
        mock_verify.return_value = (self.mock_firebase_claims, None)

        with self.client as client:
            resp = client.post('/auth/firebase/verify-token', json={
                'credential': 'valid.firebase.jwt.token',
                'user': {
                    'uid': 'fb-user-123456789',
                    'email': 'patient.firebase@example.com',
                    'displayName': 'Dr. Elena Firebase'
                },
                'next': '/dashboard'
            })
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data.get('success'))
            self.assertEqual(data.get('redirect_url'), '/dashboard')

            # Verify session has authenticated user profile
            with client.session_transaction() as sess:
                user = sess.get('user')
                self.assertIsNotNone(user)
                self.assertEqual(user.get('email'), 'patient.firebase@example.com')
                self.assertEqual(user.get('provider'), 'firebase')

            # Verify Firestore store was called
            mock_firestore_store.assert_called_once()

            # Verify SQLite audit log recorded the user
            users = list_user_accounts(limit=10)
            emails = [u['email'] for u in users]
            self.assertIn('patient.firebase@example.com', emails)

    def test_04_login_page_renders_firebase_sdk(self):
        """Login page must include Firebase App, Auth, and Firestore SDKs."""
        resp = self.client.get('/login')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')
        self.assertIn('firebase-app-compat.js', html)
        self.assertIn('firebase-auth-compat.js', html)
        self.assertIn('firebase-firestore-compat.js', html)
        self.assertIn('firebaseConfig', html)

    def test_05_admin_portal_renders_firebase_section(self):
        """Admin portal Tab 2 must display the Firebase Authentication & Firestore Guide."""
        from app import AUTHORIZED_DEV_EMAIL
        with self.client as client:
            with client.session_transaction() as sess:
                sess['dev_authenticated'] = True
                sess['dev_email'] = AUTHORIZED_DEV_EMAIL

            resp = client.get('/admin')
            self.assertEqual(resp.status_code, 200)
            html = resp.data.decode('utf-8')
            self.assertIn("Firebase Authentication &amp; Cloud Firestore", html)
            self.assertIn("FIREBASE_API_KEY=", html)
            self.assertIn("FIREBASE_PROJECT_ID=", html)
            self.assertIn("Firestore Database", html)


if __name__ == '__main__':
    unittest.main()
