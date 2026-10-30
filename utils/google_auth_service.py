"""
MediNova Google Authentication & OpenID Connect Service
Handles Google OAuth 2.0 authorization code flow, ID token verification via google-auth,
session security, and user profile management.
"""

import os
import json
import secrets
import logging
import urllib.parse
from datetime import datetime, timezone
from functools import wraps
from typing import Optional, Dict, Any, Tuple
from flask import session, request, redirect, url_for, jsonify, current_app

logger = logging.getLogger('medinova.google_auth')

# Google OAuth2 Endpoints
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

def get_google_client_id() -> str:
    """Retrieve Google Client ID from environment variables."""
    return os.environ.get('GOOGLE_CLIENT_ID', '').strip()

def get_google_client_secret() -> str:
    """Retrieve Google Client Secret from environment variables."""
    return os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()

def get_google_redirect_uri() -> str:
    """
    Retrieve or compute the OAuth redirect URI.
    Defaults to {request_root}/auth/google/callback if not explicitly set.
    Ensures HTTPS scheme and removes any trailing slashes to prevent redirect_uri_mismatch.
    """
    custom_uri = os.environ.get('GOOGLE_OAUTH_REDIRECT_URI', '').strip().rstrip('/')
    if custom_uri:
        if ('onrender.com' in custom_uri or 'https' in os.environ.get('PUBLIC_BASE_URL', '')) and custom_uri.startswith('http://'):
            custom_uri = 'https://' + custom_uri[7:]
        return custom_uri
    try:
        uri = url_for('auth_google_callback', _external=True).rstrip('/')
        if (request.headers.get('X-Forwarded-Proto') == 'https' or 'onrender.com' in uri) and uri.startswith('http://'):
            uri = 'https://' + uri[7:]
        return uri
    except Exception:
        return "http://localhost:5000/auth/google/callback"

def is_google_oauth_configured() -> bool:
    """Check if Google OAuth credentials are configured in the environment."""
    cid = get_google_client_id()
    secret = get_google_client_secret()
    # Check that client ID and secret are present and not placeholder values
    return bool(cid and secret and not cid.startswith('your_') and not secret.startswith('your_'))

def is_diagnosis_auth_required() -> bool:
    """Check whether clinical diagnosis routes require an authenticated user."""
    return os.environ.get('REQUIRE_AUTH_FOR_DIAGNOSIS', 'false').strip().lower() in ('true', '1', 'yes')

def generate_oauth_state() -> str:
    """Generate a cryptographically secure state parameter for CSRF mitigation."""
    return secrets.token_urlsafe(32)

def build_google_auth_url(state: str, redirect_uri: Optional[str] = None) -> str:
    """
    Constructs the Google OAuth 2.0 authorization URL requesting OpenID Connect scopes.
    """
    client_id = get_google_client_id()
    if not client_id:
        raise ValueError("GOOGLE_CLIENT_ID is not configured in environment.")

    r_uri = redirect_uri or get_google_redirect_uri()

    params = {
        "client_id": client_id,
        "redirect_uri": r_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account"
    }
    return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"

def exchange_code_for_tokens(code: str, redirect_uri: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Exchanges authorization code for tokens at Google's token endpoint.
    Returns (token_data_dict, error_message).
    """
    import requests

    client_id = get_google_client_id()
    client_secret = get_google_client_secret()
    if not client_id or not client_secret:
        return None, "Google OAuth credentials are not configured on this server."

    r_uri = redirect_uri or get_google_redirect_uri()

    data = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": r_uri,
        "grant_type": "authorization_code"
    }

    try:
        resp = requests.post(GOOGLE_TOKEN_URL, data=data, timeout=12)
        if resp.status_code != 200:
            logger.warning(f"Google token exchange failed ({resp.status_code}): {resp.text}")
            try:
                err_json = resp.json()
                return None, err_json.get("error_description", err_json.get("error", "Failed to exchange token with Google."))
            except Exception:
                return None, f"Token exchange failed with HTTP {resp.status_code}."

        token_data = resp.json()
        return token_data, None
    except Exception as e:
        logger.error(f"Network error during Google token exchange: {e}", exc_info=True)
        return None, f"Network error communicating with Google Identity Services: {str(e)}"

def verify_google_id_token(id_token_jwt: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Verifies a Google ID token (JWT) using Google's public keys via google-auth library.
    Validates signature, expiration, issuer (accounts.google.com), and audience (client_id).
    Returns (verified_payload, error_message).
    """
    from google.oauth2 import id_token
    from google.auth.transport import requests as google_requests

    client_id = get_google_client_id()
    if not client_id:
        return None, "GOOGLE_CLIENT_ID is not configured on this server."

    try:
        request_adapter = google_requests.Request()
        id_info = id_token.verify_oauth2_token(
            id_token_jwt,
            request_adapter,
            audience=client_id,
            clock_skew_in_seconds=10
        )

        # Verify issuer is Google
        issuer = id_info.get('iss')
        if issuer not in ['accounts.google.com', 'https://accounts.google.com']:
            return None, f"Untrusted token issuer: {issuer}"

        return id_info, None
    except ValueError as ve:
        logger.warning(f"Invalid Google ID token: {ve}")
        return None, f"Google ID token verification failed: {str(ve)}"
    except Exception as e:
        logger.error(f"Unexpected error verifying Google ID token: {e}", exc_info=True)
        return None, "An unexpected error occurred while validating Google credentials."

def sanitize_user_profile(raw_profile: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitizes raw OpenID Connect / ID token claims into a secure MediNova user session object.
    Never stores access tokens or unnecessary private claims in session.
    """
    email = raw_profile.get('email', '').strip().lower()
    full_name = raw_profile.get('name') or raw_profile.get('displayName') or 'MediNova Member'
    given_name = raw_profile.get('given_name') or full_name.split(' ')[0]
    picture = raw_profile.get('picture', '')

    return {
        'google_id': raw_profile.get('sub') or raw_profile.get('id'),
        'email': email,
        'email_verified': bool(raw_profile.get('email_verified', False)),
        'name': full_name,
        'given_name': given_name,
        'family_name': raw_profile.get('family_name', ''),
        'picture': picture,
        'provider': 'google',
        'authenticated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
        'session_ref': secrets.token_hex(8)
    }

def get_current_user() -> Optional[Dict[str, Any]]:
    """Retrieve currently authenticated user from Flask session."""
    user = session.get('user')
    if user and isinstance(user, dict) and user.get('google_id'):
        return user
    return None

def is_user_authenticated() -> bool:
    """Check if an authenticated user session exists."""
    return get_current_user() is not None

def login_user(user_profile: Dict[str, Any]) -> None:
    """Establishes an authenticated session for the given user profile."""
    session['user'] = user_profile
    # Set permanent session so timeout obeys PERMANENT_SESSION_LIFETIME
    session.permanent = True
    session.modified = True

def logout_user() -> None:
    """Clears authenticated user state from session."""
    session.pop('user', None)
    session.pop('_oauth_state', None)
    session.pop('_oauth_next', None)
    session.modified = True

def sanitize_redirect_url(target_url: Optional[str], default: str = '/dashboard') -> str:
    """
    Protects against open-redirect vulnerabilities.
    Ensures target URL is local and relative to this domain.
    """
    if not target_url or not isinstance(target_url, str):
        return default
    target_url = target_url.strip()
    # Must start with a single slash, not double slash (//evil.com) or backslash (\evil.com)
    if target_url.startswith('/') and not target_url.startswith('//') and not target_url.startswith('/\\'):
        # Disallow carriage returns or newlines
        if '\r' not in target_url and '\n' not in target_url:
            return target_url
    return default

def login_required(f):
    """
    Decorator for endpoints requiring an authenticated user.
    Redirects unauthenticated users to /login?next={current_path}.
    In test mode (TESTING=True), allows bypass unless ENFORCE_TESTING_AUTH is True.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Allow testing bypass for existing test suites
        if current_app.config.get('TESTING') and not current_app.config.get('ENFORCE_TESTING_AUTH'):
            return f(*args, **kwargs)

        if not is_user_authenticated():
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({
                    'success': False,
                    'error': '401 Unauthorized: Authentication required to access this resource.',
                    'login_url': url_for('auth_login', next=request.path)
                }), 401
            
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for('auth_login', next=next_url))
        return f(*args, **kwargs)
    return decorated_function
