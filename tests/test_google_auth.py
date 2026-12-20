"""
Unit and integration tests for MediNova Google Authentication & Interactive Hero Typography.
Tests:
  1. Login gateway rendering and Google branding standards.
  2. Protected dashboard route access control (unauthenticated redirect).
  3. Authenticated session access to clinical dashboard.
  4. Authentication status API endpoint (/api/auth/status).
  5. Google OAuth 2.0 authorization redirect and state CSRF generation.
  6. OAuth callback state mismatch defense.
  7. OAuth user cancellation handling.
  8. Google ID token verification endpoint (/auth/google/verify-token).
  9. Logout functionality and session invalidation.
 10. Clinical diagnosis gating when REQUIRE_AUTH_FOR_DIAGNOSIS is enabled.
 11. Interactive hero typography per-character structure on homepage.
"""

import os
import json
import unittest
from unittest.mock import patch, MagicMock
from app import app
from utils.google_auth_service import sanitize_user_profile, login_user

class TestGoogleAuthAndHeroTypography(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()

        self.mock_google_user = {
            'sub': '109876543210987654321',
            'email': 'dr.alex.clinical@example.com',
            'email_verified': True,
            'name': 'Dr. Alex Mercer',
            'given_name': 'Alex',
            'family_name': 'Mercer',
            'picture': 'https://lh3.googleusercontent.com/a/mock-alex-avatar'
        }

    def test_01_login_page_renders_with_google_branding(self):
        """Verifies /login renders with official Google Identity button and instructions."""
        resp = self.client.get('/login')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')
        self.assertIn('Continue with Google', html)
        self.assertIn('google-g-icon', html)
        self.assertIn('AUTHENTICATION GATEWAY', html)

    def test_02_unauthenticated_dashboard_redirects_to_login(self):
        """Unauthenticated access to /dashboard must redirect to /login?next=/dashboard."""
        app.config['ENFORCE_TESTING_AUTH'] = True
        try:
            resp = self.client.get('/dashboard')
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/login', resp.headers.get('Location', ''))
            location = resp.headers.get('Location', '')
            self.assertTrue('next=/dashboard' in location or 'next=%2Fdashboard' in location)
        finally:
            app.config.pop('ENFORCE_TESTING_AUTH', None)

    def test_03_authenticated_user_accesses_dashboard(self):
        """Authenticated session accesses /dashboard and renders profile details."""
        with self.client as client:
            with client.session_transaction() as sess:
                sess['user'] = sanitize_user_profile(self.mock_google_user)

            resp = client.get('/dashboard')
            self.assertEqual(resp.status_code, 200)
            html = resp.data.decode('utf-8')
            self.assertIn('Dr. Alex Mercer', html)
            self.assertIn('dr.alex.clinical@example.com', html)
            self.assertIn('GOOGLE VERIFIED IDENTITY', html)
            self.assertIn('Sign Out', html)

    def test_04_auth_status_api(self):
        """Tests /api/auth/status for both unauthenticated and authenticated states."""
        # Unauthenticated
        resp1 = self.client.get('/api/auth/status')
        self.assertEqual(resp1.status_code, 200)
        data1 = json.loads(resp1.data.decode('utf-8'))
        self.assertFalse(data1['authenticated'])
        self.assertIsNone(data1['user'])

        # Authenticated
        with self.client as client:
            with client.session_transaction() as sess:
                sess['user'] = sanitize_user_profile(self.mock_google_user)

            resp2 = client.get('/api/auth/status')
            self.assertEqual(resp2.status_code, 200)
            data2 = json.loads(resp2.data.decode('utf-8'))
            self.assertTrue(data2['authenticated'])
            self.assertEqual(data2['user']['email'], 'dr.alex.clinical@example.com')
            self.assertEqual(data2['user']['given_name'], 'Alex')

    @patch('utils.supabase_service.is_supabase_configured', return_value=False)
    @patch('utils.google_auth_service.is_google_oauth_configured', return_value=True)
    @patch('utils.google_auth_service.get_google_client_id', return_value='mock-client-id.apps.googleusercontent.com')
    def test_05_auth_google_redirect(self, mock_cid, mock_cfg, mock_sb_cfg):
        """Tests /auth/google falls back to direct Google OAuth endpoint with CSRF state when Supabase is unconfigured."""
        resp = self.client.get('/auth/google?next=/heart')
        self.assertEqual(resp.status_code, 302)
        location = resp.headers.get('Location', '')
        self.assertIn('https://accounts.google.com/o/oauth2/v2/auth', location)
        self.assertIn('client_id=mock-client-id.apps.googleusercontent.com', location)
        self.assertIn('scope=openid+email+profile', location)
        self.assertIn('state=', location)

    @patch('utils.supabase_service.is_supabase_configured', return_value=True)
    def test_05b_auth_google_prefers_supabase_when_configured(self, mock_sb_cfg):
        """Tests /auth/google redirects to /auth/supabase/google?next=/heart when Supabase is configured."""
        resp = self.client.get('/auth/google?next=/heart')
        self.assertEqual(resp.status_code, 302)
        location = resp.headers.get('Location', '')
        self.assertEqual(location, '/auth/supabase/google?next=/heart')

    def test_06_oauth_callback_state_mismatch(self):
        """OAuth callback with invalid or mismatched state must be rejected."""
        with self.client as client:
            with client.session_transaction() as sess:
                sess['_oauth_state'] = 'correct-crypto-state'

            resp = client.get('/auth/google/callback?state=wrong-state&code=test-code')
            self.assertEqual(resp.status_code, 302)
            self.assertIn('error=state_mismatch', resp.headers.get('Location', ''))

    def test_07_oauth_callback_cancellation(self):
        """When user cancels Google login dialog, server redirects safely with error=cancelled."""
        resp = self.client.get('/auth/google/callback?error=access_denied')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('error=cancelled', resp.headers.get('Location', ''))

    @patch('utils.google_auth_service.verify_google_id_token')
    def test_08_verify_token_endpoint(self, mock_verify):
        """Tests POST /auth/google/verify-token for GIS One Tap / button verification."""
        # Empty payload
        resp_empty = self.client.post('/auth/google/verify-token', json={})
        self.assertEqual(resp_empty.status_code, 400)

        # Invalid token
        mock_verify.return_value = (None, "Signature verification failed")
        resp_invalid = self.client.post('/auth/google/verify-token', json={'credential': 'invalid.jwt.token'})
        self.assertEqual(resp_invalid.status_code, 401)

        # Valid token
        mock_verify.return_value = (self.mock_google_user, None)
        with self.client as client:
            resp_valid = client.post('/auth/google/verify-token', json={
                'credential': 'valid.google.jwt',
                'next': '/appointments'
            })
            self.assertEqual(resp_valid.status_code, 200)
            data = json.loads(resp_valid.data.decode('utf-8'))
            self.assertTrue(data['success'])
            self.assertEqual(data['redirect_url'], '/appointments')
            self.assertEqual(data['user']['name'], 'Dr. Alex Mercer')

            # Verify session was updated
            with client.session_transaction() as sess:
                self.assertIsNotNone(sess.get('user'))
                self.assertEqual(sess['user']['email'], 'dr.alex.clinical@example.com')

    def test_09_logout_functionality(self):
        """Tests /logout safely clears authenticated user state."""
        with self.client as client:
            with client.session_transaction() as sess:
                sess['user'] = sanitize_user_profile(self.mock_google_user)

            resp = client.get('/logout')
            self.assertEqual(resp.status_code, 302)
            self.assertIn('logged_out=1', resp.headers.get('Location', ''))

            # Verify session is cleared
            with client.session_transaction() as sess:
                self.assertIsNone(sess.get('user'))

    def test_10_diagnosis_gate_when_required(self):
        """Verifies clinical diagnosis routes gate unauthenticated users when REQUIRE_AUTH_FOR_DIAGNOSIS is enabled."""
        app.config['ENFORCE_TESTING_AUTH'] = True
        with patch('utils.google_auth_service.is_diagnosis_auth_required', return_value=True):
            try:
                # Unauthenticated -> redirected to login
                resp = self.client.get('/heart')
                self.assertEqual(resp.status_code, 302)
                self.assertIn('/login', resp.headers.get('Location', ''))
                self.assertIn('error=unauthorized', resp.headers.get('Location', ''))

                # Authenticated -> access allowed
                with self.client as client:
                    with client.session_transaction() as sess:
                        sess['user'] = sanitize_user_profile(self.mock_google_user)

                    resp_auth = client.get('/heart')
                    self.assertEqual(resp_auth.status_code, 200)
            finally:
                app.config.pop('ENFORCE_TESTING_AUTH', None)

    def test_11_homepage_hero_characters_render(self):
        """Verifies individual-character spans (.forma-hero-char) are rendered in MEDINOVA and CLINICAL headings."""
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')

        # Check MEDINOVA letters
        for letter in ['M', 'E', 'D', 'I', 'N', 'O', 'V', 'A']:
            expected_tag = f'<span class="forma-hero-char" data-char="{letter}">{letter}</span>'
            self.assertIn(expected_tag, html, f"Letter {letter} missing in MEDINOVA hero heading")

        # Check CLINICAL letters
        for letter in ['C', 'L', 'I', 'N', 'I', 'C', 'A', 'L']:
            expected_tag = f'<span class="forma-hero-char" data-char="{letter}">{letter}</span>'
            self.assertIn(expected_tag, html, f"Letter {letter} missing in CLINICAL hero heading")

if __name__ == '__main__':
    unittest.main()
