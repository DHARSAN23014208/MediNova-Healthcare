"""
MediNova Firebase Authentication & Cloud Firestore Integration Service
======================================================================
Handles Firebase Authentication token verification, Firebase Admin SDK lifecycle,
and user profile & login persistence in Cloud Firestore.
"""

import os
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("medinova.firebase")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Global Firebase Admin initialization state
_FIREBASE_APP_INITIALIZED = False
_FIRESTORE_CLIENT = None


def get_firebase_config() -> Dict[str, str]:
    """
    Retrieve Firebase Web Client configuration from environment variables.
    These are public-facing keys used by the browser Firebase Web SDK.
    """
    api_key = os.environ.get("FIREBASE_API_KEY", "").strip()
    auth_domain = os.environ.get("FIREBASE_AUTH_DOMAIN", "").strip()
    project_id = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
    storage_bucket = os.environ.get("FIREBASE_STORAGE_BUCKET", "").strip()
    messaging_sender_id = os.environ.get("FIREBASE_MESSAGING_SENDER_ID", "").strip()
    app_id = os.environ.get("FIREBASE_APP_ID", "").strip()

    # If authDomain or storageBucket is empty but projectId is set, auto-construct defaults
    if project_id and not auth_domain:
        auth_domain = f"{project_id}.firebaseapp.com"
    if project_id and not storage_bucket:
        storage_bucket = f"{project_id}.appspot.com"

    return {
        "apiKey": api_key,
        "authDomain": auth_domain,
        "projectId": project_id,
        "storageBucket": storage_bucket,
        "messagingSenderId": messaging_sender_id,
        "appId": app_id,
    }


def is_firebase_configured() -> bool:
    """Check if Firebase Web API Key and Project ID are set and not placeholder values."""
    cfg = get_firebase_config()
    api_key = cfg.get("apiKey", "")
    project_id = cfg.get("projectId", "")
    return bool(
        api_key
        and project_id
        and not api_key.startswith("your_")
        and not project_id.startswith("your_")
    )


def init_firebase_admin():
    """
    Initializes the Firebase Admin Python SDK if not already initialized.
    Attempts multiple credential sources:
    1. FIREBASE_SERVICE_ACCOUNT_KEY (file path or raw JSON string)
    2. GOOGLE_APPLICATION_CREDENTIALS / Service Account JSON
    3. Project ID default initialization
    """
    global _FIREBASE_APP_INITIALIZED, _FIRESTORE_CLIENT

    if _FIREBASE_APP_INITIALIZED:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        # Check if already initialized in this process
        if len(firebase_admin._apps) > 0:
            _FIREBASE_APP_INITIALIZED = True
            try:
                _FIRESTORE_CLIENT = firestore.client()
            except Exception:
                pass
            return True

        # Option A: Explicit Firebase Service Account Key
        service_key = os.environ.get("FIREBASE_SERVICE_ACCOUNT_KEY", "").strip()
        service_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
        google_creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        project_id = os.environ.get("FIREBASE_PROJECT_ID", "").strip()

        cred = None
        if service_json and service_json.startswith("{"):
            try:
                key_dict = json.loads(service_json)
                cred = credentials.Certificate(key_dict)
            except Exception as e:
                logger.warning(f"Failed to parse FIREBASE_SERVICE_ACCOUNT_JSON: {e}")

        elif service_key and os.path.exists(service_key):
            cred = credentials.Certificate(service_key)

        elif google_creds and os.path.exists(google_creds):
            cred = credentials.Certificate(google_creds)

        if cred:
            firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
        elif project_id:
            # Initialize with project ID (relies on Google Application Default Credentials or Cloud Metadata)
            firebase_admin.initialize_app(options={"projectId": project_id})
        else:
            logger.info("[FIREBASE NOTICE] Firebase Admin credentials not specified. Client-side SDK active.")
            return False

        _FIREBASE_APP_INITIALIZED = True
        try:
            _FIRESTORE_CLIENT = firestore.client()
            logger.info("[FIREBASE ADMIN] Firebase Admin SDK and Cloud Firestore successfully connected.")
        except Exception as e:
            logger.info(f"[FIREBASE NOTICE] Cloud Firestore client deferred: {e}")

        return True
    except Exception as e:
        logger.warning(f"[FIREBASE INIT] Firebase Admin SDK initialization skipped: {e}")
        return False


def get_firestore_client():
    """Retrieve active Firestore client if available."""
    global _FIRESTORE_CLIENT
    if _FIRESTORE_CLIENT:
        return _FIRESTORE_CLIENT
    if init_firebase_admin():
        try:
            from firebase_admin import firestore
            _FIRESTORE_CLIENT = firestore.client()
            return _FIRESTORE_CLIENT
        except Exception as e:
            logger.warning(f"Could not retrieve Firestore client: {e}")
    return None


def verify_firebase_id_token(id_token_jwt: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Verifies a Firebase ID token (JWT) using the Firebase Admin SDK or Google OAuth2 certificates.
    Returns (decoded_claims_dict, error_message).
    """
    if not id_token_jwt or not isinstance(id_token_jwt, str):
        return None, "Firebase ID token is missing or invalid."

    # Method 1: Try Firebase Admin SDK verification
    if init_firebase_admin():
        try:
            from firebase_admin import auth
            decoded_token = auth.verify_id_token(id_token_jwt, check_revoked=False)
            return decoded_token, None
        except Exception as e:
            logger.warning(f"Firebase Admin verify_id_token failed: {e}")

    # Method 2: Fallback to google.oauth2.id_token verification (which works for Google-authenticated Firebase tokens)
    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        request_adapter = google_requests.Request()
        cfg = get_firebase_config()
        project_id = cfg.get("projectId")

        # When project_id is available, audience check can be performed against project_id
        decoded_info = id_token.verify_firebase_token(
            id_token_jwt,
            request_adapter,
            audience=project_id if project_id else None,
            clock_skew_in_seconds=10
        )
        return decoded_info, None
    except Exception as e:
        logger.warning(f"Google ID token verify_firebase_token fallback failed: {e}")

    return None, "Unable to cryptographically verify Firebase ID token."


def sync_user_to_firebase_auth(id_token: str, request_uri: str = "https://medinova-healthcare.onrender.com") -> Optional[Dict[str, Any]]:
    """
    Registers or synchronizes a Google user into Firebase Authentication Users table
    using Google Identity Toolkit API (signInWithIdp).
    This ensures that the user appears in Firebase Console -> Authentication -> Users table.
    """
    cfg = get_firebase_config()
    api_key = cfg.get("apiKey")
    if not api_key or not id_token:
        return None

    try:
        import requests
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key={api_key}"
        payload = {
            "postBody": f"id_token={id_token}&providerId=google.com",
            "requestUri": request_uri,
            "returnSecureToken": True
        }
        resp = requests.post(url, json=payload, timeout=7)
        if resp.status_code == 200:
            fb_user = resp.json()
            email = fb_user.get("email") or fb_user.get("federatedId")
            local_id = fb_user.get("localId")
            logger.info(f"[FIREBASE AUTH SYNC] User '{email}' (UID: {local_id}) successfully registered in Firebase Authentication Users.")
            return fb_user
        else:
            logger.warning(f"[FIREBASE AUTH SYNC] signInWithIdp returned {resp.status_code}: {resp.text[:120]}")
    except Exception as e:
        logger.warning(f"[FIREBASE AUTH SYNC ERROR] {e}")
    return None


def _store_user_via_firestore_rest(
    project_id: str,
    api_key: str,
    uid: str,
    user_profile: Dict[str, Any],
    ip_address: str = "",
    user_agent: str = "",
    login_method: str = "Google Sign-In"
) -> bool:
    """
    Stores or updates user profile in Cloud Firestore via Google Firestore REST API v1.
    Allows saving user login records even when service account credentials are not mounted.
    Endpoint: https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/users/{uid}
    """
    try:
        import requests
        now_utc = datetime.now(timezone.utc)
        now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

        # 1. Update/set user document
        url_suffix = f"?key={api_key}" if api_key and not api_key.startswith("your_") else ""
        doc_url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/users/{uid}{url_suffix}"

        email = user_profile.get("email", "").strip().lower()
        display_name = user_profile.get("name") or user_profile.get("displayName", "MediNova Patient")
        photo_url = user_profile.get("picture") or user_profile.get("photoURL", "")
        role = user_profile.get("role", "patient")
        provider = user_profile.get("provider", "google")

        doc_body = {
            "fields": {
                "uid": {"stringValue": str(uid)},
                "email": {"stringValue": email},
                "displayName": {"stringValue": str(display_name)},
                "photoURL": {"stringValue": str(photo_url)},
                "role": {"stringValue": str(role)},
                "provider": {"stringValue": str(provider)},
                "lastLoginFormatted": {"stringValue": now_str},
                "lastIp": {"stringValue": str(ip_address)},
                "lastUserAgent": {"stringValue": str(user_agent)[:255]}
            }
        }

        resp = requests.patch(doc_url, json=doc_body, timeout=6)
        if resp.status_code not in (200, 201):
            logger.warning(f"[FIRESTORE REST] User doc update returned status {resp.status_code}: {resp.text[:120]}")
            return False

        # 2. Append login session to subcollection users/{uid}/login_sessions
        session_url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/users/{uid}/login_sessions{url_suffix}"
        session_body = {
            "fields": {
                "formattedTime": {"stringValue": now_str},
                "loginMethod": {"stringValue": str(login_method)},
                "ipAddress": {"stringValue": str(ip_address)},
                "userAgent": {"stringValue": str(user_agent)[:255]},
                "status": {"stringValue": "SUCCESS"}
            }
        }
        requests.post(session_url, json=session_body, timeout=6)
        logger.info(f"[FIRESTORE REST] User '{email}' synchronized to Cloud Firestore collection 'users' (Doc ID: {uid}).")
        return True
    except Exception as e:
        logger.warning(f"[FIRESTORE REST] Error synchronizing user to Cloud Firestore: {e}")
        return False


def store_user_in_firestore(
    user_profile: Dict[str, Any],
    ip_address: str = "",
    user_agent: str = "",
    login_method: str = "Firebase Authentication"
) -> bool:
    """
    Stores or updates the user document in Cloud Firestore ('users' collection)
    and records an audit event in 'users/{uid}/login_sessions'.
    """
    uid = user_profile.get("google_id") or user_profile.get("uid") or user_profile.get("email")
    if not uid:
        logger.warning("Cannot store user in Firestore: missing UID/email.")
        return False

    client = get_firestore_client()
    if not client:
        # Fallback to direct Firestore REST API if Project ID is set
        cfg = get_firebase_config()
        project_id = cfg.get("projectId")
        api_key = cfg.get("apiKey")
        if project_id and not project_id.startswith("your_"):
            return _store_user_via_firestore_rest(
                project_id=project_id,
                api_key=api_key,
                uid=str(uid),
                user_profile=user_profile,
                ip_address=ip_address,
                user_agent=user_agent,
                login_method=login_method
            )
        logger.info(f"[FIRESTORE SYNC] Firestore client not active. Profile for {user_profile.get('email')} logged locally.")
        return False

    try:
        from firebase_admin import firestore

        now_utc = datetime.now(timezone.utc)
        now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

        user_ref = client.collection("users").document(str(uid))

        # 1. Update or create user profile
        user_data = {
            "uid": str(uid),
            "email": user_profile.get("email", "").strip().lower(),
            "displayName": user_profile.get("name") or user_profile.get("displayName", "MediNova Patient"),
            "photoURL": user_profile.get("picture") or user_profile.get("photoURL", ""),
            "role": user_profile.get("role", "patient"),
            "provider": user_profile.get("provider", "firebase_google"),
            "lastLoginAt": firestore.SERVER_TIMESTAMP,
            "lastLoginFormatted": now_str,
            "lastIp": ip_address,
            "lastUserAgent": user_agent,
            "loginCount": firestore.Increment(1)
        }

        user_ref.set(user_data, merge=True)

        # 2. Append login session record in subcollection
        session_ref = user_ref.collection("login_sessions").document()
        session_ref.set({
            "timestamp": firestore.SERVER_TIMESTAMP,
            "formattedTime": now_str,
            "loginMethod": login_method,
            "ipAddress": ip_address,
            "userAgent": user_agent,
            "status": "SUCCESS"
        })

        logger.info(f"[FIRESTORE SYNC] User '{user_profile.get('email')}' successfully synchronized to Cloud Firestore (Doc ID: {uid}).")
        return True
    except Exception as e:
        logger.error(f"[FIRESTORE ERROR] Failed to store user profile in Cloud Firestore: {e}", exc_info=True)
        return False


def get_firebase_status() -> Dict[str, Any]:
    """Retrieve summary status for Admin Dashboard."""
    cfg = get_firebase_config()
    is_ready = is_firebase_configured()
    admin_ready = init_firebase_admin()

    return {
        "is_configured": is_ready,
        "api_key_set": bool(cfg.get("apiKey")),
        "api_key_preview": f"{cfg['apiKey'][:8]}...{cfg['apiKey'][-6:]}" if len(cfg.get("apiKey", "")) > 14 else (cfg.get("apiKey") or "Not Configured"),
        "project_id": cfg.get("projectId") or "Not Configured",
        "auth_domain": cfg.get("authDomain") or "Not Configured",
        "storage_bucket": cfg.get("storageBucket") or "Not Configured",
        "admin_sdk_connected": admin_ready,
        "firestore_active": _FIRESTORE_CLIENT is not None or is_ready
    }


def fetch_firestore_audit_data():
    """
    Fetches all synchronized user profiles and login sessions from Cloud Firestore.
    Returns (user_accounts_list, login_history_list).
    Ensures Admin Panel displays live user data even across deployments and ephemeral environments.
    """
    cfg = get_firebase_config()
    project_id = cfg.get("projectId")
    api_key = cfg.get("apiKey")
    if not project_id:
        return [], []

    auth_emails = {"dharshankumarkumar3@gmail.com", "dharsanverse@gmail.com"}
    raw_admins = os.environ.get("ADMIN_EMAILS", "") + "," + os.environ.get("AUTHORIZED_DEV_EMAIL", "")
    for e in raw_admins.split(","):
        if e.strip():
            auth_emails.add(e.strip().lower())

    url_suffix = f"?key={api_key}" if api_key and not api_key.startswith("your_") else ""
    url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/users{url_suffix}"
    try:
        import requests
        resp = requests.get(url, timeout=5)
        if resp.status_code != 200:
            return [], []
        docs = resp.json().get("documents", [])
        users_by_email = {}
        logins = []

        for doc in docs:
            f = doc.get("fields", {})
            email = f.get("email", {}).get("stringValue", "").strip().lower()
            if not email:
                continue
            name = f.get("displayName", {}).get("stringValue", "MediNova User")
            picture = f.get("photoURL", {}).get("stringValue", "")
            uid = f.get("uid", {}).get("stringValue", "")
            last_login = f.get("lastLoginFormatted", {}).get("stringValue", "")
            last_ip = f.get("lastIp", {}).get("stringValue", "")
            is_admin = email in auth_emails
            role = "developer" if is_admin else f.get("role", {}).get("stringValue", "patient")

            if email not in users_by_email:
                users_by_email[email] = {
                    "email": email,
                    "name": name,
                    "picture": picture,
                    "role": role,
                    "provider": "google",
                    "google_id": uid,
                    "last_login": last_login,
                    "first_seen": last_login,
                    "last_ip": last_ip,
                    "login_count": 1
                }
            else:
                users_by_email[email]["login_count"] += 1
                if last_login:
                    users_by_email[email]["last_login"] = last_login

            # Fetch login_sessions subcollection
            doc_name = doc.get("name")
            if doc_name:
                sub_url = f"https://firestore.googleapis.com/v1/{doc_name}/login_sessions{url_suffix}"
                try:
                    s_resp = requests.get(sub_url, timeout=4)
                    if s_resp.status_code == 200:
                        for s_doc in s_resp.json().get("documents", []):
                            sf = s_doc.get("fields", {})
                            logins.append({
                                "login_time": sf.get("formattedTime", {}).get("stringValue", last_login),
                                "email": email,
                                "name": name,
                                "role": role,
                                "login_method": "Google Sign-In (Firebase Cloud)",
                                "ip_address": sf.get("ipAddress", {}).get("stringValue", last_ip or "Remote"),
                                "status": "SUCCESS"
                            })
                except Exception:
                    pass

            if not any(l["email"] == email for l in logins) and last_login:
                logins.append({
                    "login_time": last_login,
                    "email": email,
                    "name": name,
                    "role": role,
                    "login_method": "Google Sign-In (Firebase Cloud)",
                    "ip_address": last_ip or "Remote",
                    "status": "SUCCESS"
                })

        return list(users_by_email.values()), logins
    except Exception as e:
        logger.warning(f"Error fetching Firestore audit data: {e}")
        return [], []


def fetch_firestore_users() -> list:
    """Returns all synchronized user profiles from Cloud Firestore."""
    users, _ = fetch_firestore_audit_data()
    return users


def fetch_firestore_login_history() -> list:
    """Returns all synchronized login sessions from Cloud Firestore."""
    _, logins = fetch_firestore_audit_data()
    return logins
