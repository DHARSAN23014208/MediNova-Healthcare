"""
Unit & Integration Tests for MediNova Firebase Authentication & Cloud Firestore System.
Verifies:
1. Firebase client configuration loader and environment parsing.
2. Endpoint /auth/firebase/verify-token token validation, session establishment,
   and user persistence in Cloud Firestore and SQLite audit database.
3. Error handling on invalid/missing Firebase ID tokens.
4. Rendering of Firebase SDK in templates/login.html.
5. Rendering of Firebase setup guide in templates/dev_access.html.
6. Google One Tap GIS verify-token synchronization to Cloud Firestore.
7. Firestore REST API fallback document and session formatting.
8. Firebase Authentication Users registration via Identity Toolkit signInWithIdp.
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
    store_user_in_firestore,
    _store_user_via_firestore_rest,
    sync_user_to_firebase_auth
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
            'FIREBASE_PROJECT_ID': 'medinova-health-test',
            'FIREBASE_AUTH_DOMAIN': ''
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

    @patch('utils.google_auth_service.verify_google_id_token')
    @patch('utils.firebase_service.store_user_in_firestore', return_value=True)
    def test_06_google_gis_verify_token_syncs_firestore(self, mock_firestore_store, mock_gis_verify):
        """Google GIS One Tap authentication must synchronize user to Cloud Firestore."""
        mock_gis_verify.return_value = ({
            'sub': 'google-uid-998877',
            'email': 'gis.patient@example.com',
            'name': 'GIS Patient',
            'picture': 'https://example.com/gis.jpg',
            'email_verified': True
        }, None)

        resp = self.client.post('/auth/google/verify-token', json={
            'credential': 'fake-gis-google-token',
            'next': '/dashboard'
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get('success'))
        mock_firestore_store.assert_called_once()
        args, kwargs = mock_firestore_store.call_args
        self.assertEqual(args[0]['email'], 'gis.patient@example.com')
        self.assertIn('Google Identity Services', kwargs.get('login_method', ''))

    @patch('requests.patch')
    @patch('requests.post')
    def test_07_firestore_rest_fallback(self, mock_post, mock_patch):
        """Firestore REST API fallback stores user profile and session via HTTP."""
        mock_patch.return_value.status_code = 200
        mock_post.return_value.status_code = 200

        user_profile = {
            'google_id': 'rest-uid-12345',
            'email': 'rest.user@example.com',
            'name': 'REST User',
            'picture': 'https://example.com/pic.png',
            'role': 'patient',
            'provider': 'google'
        }

        success = _store_user_via_firestore_rest(
            project_id='medinova-2ddc1',
            api_key='AIzaSyFakeKey',
            uid='rest-uid-12345',
            user_profile=user_profile,
            ip_address='192.168.1.5',
            user_agent='TestBrowser/1.0',
            login_method='Google Sign-In'
        )
        self.assertTrue(success)
        mock_patch.assert_called_once()
        mock_post.assert_called_once()
        patch_url = mock_patch.call_args[0][0]
        self.assertIn('medinova-2ddc1', patch_url)
        self.assertIn('rest-uid-12345', patch_url)
        self.assertIn('key=AIzaSyFakeKey', patch_url)

    @patch('requests.post')
    def test_08_sync_user_to_firebase_auth(self, mock_post):
        """sync_user_to_firebase_auth calls signInWithIdp and returns user claims."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'localId': 'fb-uid-12345',
            'email': 'dharsanverse@gmail.com'
        }
        mock_post.return_value = mock_resp

        with patch.dict(os.environ, {'FIREBASE_API_KEY': 'AIzaFakeKey'}):
            res = sync_user_to_firebase_auth('fake.google.id.token')
            self.assertIsNotNone(res)
            self.assertEqual(res.get('email'), 'dharsanverse@gmail.com')
            mock_post.assert_called_once()
            call_url = mock_post.call_args[0][0]
            self.assertIn('signInWithIdp', call_url)



    @patch('requests.get')
    def test_09_fetch_firestore_audit_data(self, mock_get):
        """fetch_firestore_audit_data returns synchronized users and login sessions with correct roles."""
        from utils.firebase_service import fetch_firestore_audit_data, fetch_firestore_users, fetch_firestore_login_history

        mock_user_resp = MagicMock()
        mock_user_resp.status_code = 200
        mock_user_resp.json.return_value = {
            'documents': [
                {
                    'name': 'projects/test-proj/databases/(default)/documents/users/uid-dharsan',
                    'fields': {
                        'email': {'stringValue': 'dharsanverse@gmail.com'},
                        'displayName': {'stringValue': 'Dharsankumar'},
                        'photoURL': {'stringValue': 'https://example.com/avatar.png'},
                        'uid': {'stringValue': 'uid-dharsan'},
                        'role': {'stringValue': 'patient'},
                        'lastLoginFormatted': {'stringValue': '2026-10-30 08:30:00 UTC'},
                        'lastIp': {'stringValue': '14.98.52.4'}
                    }
                },
                {
                    'name': 'projects/test-proj/databases/(default)/documents/users/uid-owner',
                    'fields': {
                        'email': {'stringValue': 'dharshankumarkumar3@gmail.com'},
                        'displayName': {'stringValue': 'Owner Developer'},
                        'photoURL': {'stringValue': 'https://example.com/owner.png'},
                        'uid': {'stringValue': 'uid-owner'},
                        'role': {'stringValue': 'patient'},
                        'lastLoginFormatted': {'stringValue': '2026-10-30 08:35:00 UTC'},
                        'lastIp': {'stringValue': '127.0.0.1'}
                    }
                }
            ]
        }

        mock_session_resp = MagicMock()
        mock_session_resp.status_code = 200
        mock_session_resp.json.return_value = {
            'documents': [
                {
                    'fields': {
                        'formattedTime': {'stringValue': '2026-10-30 08:30:00 UTC'},
                        'ipAddress': {'stringValue': '14.98.52.4'}
                    }
                }
            ]
        }

        mock_get.side_effect = [
            mock_user_resp, mock_session_resp, mock_session_resp,
            mock_user_resp, mock_session_resp, mock_session_resp
        ]

        with patch.dict(os.environ, {'FIREBASE_PROJECT_ID': 'test-proj', 'FIREBASE_API_KEY': 'test-key'}):
            users, logins = fetch_firestore_audit_data()
            self.assertEqual(len(users), 2)
            users_map = {u['email']: u for u in users}
            # dharsanverse is now a normal patient user
            self.assertEqual(users_map['dharsanverse@gmail.com']['role'], 'patient')
            # dharshankumarkumar3 is the authorized developer / admin
            self.assertEqual(users_map['dharshankumarkumar3@gmail.com']['role'], 'developer')

    def test_10_seamless_admin_access_for_owner_and_patient_restriction(self):
        """dharshankumarkumar3 gets admin access while dharsanverse is restricted to normal user."""
        with app.test_client() as client:
            # 1. Normal patient user (dharsanverse@gmail.com): should NOT be granted admin
            with client.session_transaction() as sess:
                sess['user'] = {
                    'email': 'dharsanverse@gmail.com',
                    'name': 'Dharsankumar',
                    'picture': 'https://example.com/d.jpg'
                }
            resp_patient = client.get('/admin')
            self.assertEqual(resp_patient.status_code, 200)
            # Patient sees developer access gate (is_authenticated=False), NOT admin records
            self.assertNotIn(b'Registered User Directory', resp_patient.data)
            with client.session_transaction() as sess:
                self.assertFalse(sess.get('dev_authenticated', False))

            # Verify /dashboard does NOT render Admin Panel button for normal user
            dash_resp = client.get('/dashboard')
            self.assertEqual(dash_resp.status_code, 200)
            self.assertNotIn(b'dashboardAdminBtn', dash_resp.data)

            # 2. Authorized developer (dharshankumarkumar3@gmail.com): gets seamless admin access
            with client.session_transaction() as sess:
                sess['user'] = {
                    'email': 'dharshankumarkumar3@gmail.com',
                    'name': 'dharshankumar Kumar',
                    'picture': 'https://example.com/owner.jpg'
                }
            resp_admin = client.get('/admin')
            self.assertEqual(resp_admin.status_code, 200)
            self.assertIn(b'Registered User Directory', resp_admin.data)
            self.assertIn(b'Recent Login Activity Log', resp_admin.data)
            with client.session_transaction() as sess:
                self.assertTrue(sess.get('dev_authenticated'))
                self.assertEqual(sess.get('dev_email'), 'dharshankumarkumar3@gmail.com')



    def test_11_developer_logout_redirects_to_homepage(self):
        """Developer logout clears sessions and redirects to home page."""
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess['dev_authenticated'] = True
                sess['dev_email'] = 'dharshankumarkumar3@gmail.com'
                sess['user'] = {'email': 'dharshankumarkumar3@gmail.com'}

            resp = client.get('/developer/logout')
            self.assertEqual(resp.status_code, 302)
            self.assertTrue(resp.headers.get('Location', '').endswith('/?logged_out=1') or resp.headers.get('Location', '') == '/')
            with client.session_transaction() as sess:
                self.assertFalse(sess.get('dev_authenticated', False))
                self.assertIsNone(sess.get('user'))


if __name__ == '__main__':
    unittest.main()
