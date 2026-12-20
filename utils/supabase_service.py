"""
MediNova Supabase Auth, PostgreSQL & Private Storage Service
============================================================
Replaces utils/firebase_service.py cleanly with Supabase:
- Public configuration getter (NEVER exposes SUPABASE_SERVICE_ROLE_KEY).
- Server-side PKCE Google OAuth 2.0 URL builder & authorization code exchange.
- Cryptographic/server-verified JWT validation via Supabase Auth (/auth/v1/user).
- PostgreSQL user profile & login session sync via PostgREST (service_role only).
- Private `medical-reports` Storage upload & signed URL download helpers.
- Strict MIME type, file size (16 MB), and patient-folder ownership checks.
"""

import os
import re
import json
import math
import uuid
import base64
import hashlib
import secrets
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple, List
from urllib.parse import urlencode

import requests

logger = logging.getLogger("medinova.supabase")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

DEFAULT_STORAGE_BUCKET = "medical-reports"
MAX_REPORT_FILE_BYTES = 16 * 1024 * 1024  # 16 MB
ALLOWED_REPORT_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _is_placeholder(val: str) -> bool:
    if not val:
        return True
    low = val.strip().lower()
    return low.startswith("your_") or low.startswith("replace_") or "example.supabase.co" in low


def get_supabase_url() -> str:
    return os.environ.get("SUPABASE_URL", "").strip().rstrip("/")


def get_supabase_anon_key() -> str:
    return (
        os.environ.get("SUPABASE_ANON_KEY", "").strip()
        or os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    )


def _get_service_role_key() -> str:
    """Server-only privileged credential. NEVER pass to templates or JSON responses."""
    return os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()


def get_storage_bucket_name() -> str:
    return os.environ.get("SUPABASE_STORAGE_BUCKET", DEFAULT_STORAGE_BUCKET).strip() or DEFAULT_STORAGE_BUCKET


def get_supabase_config() -> Dict[str, str]:
    """
    Public-safe Supabase client configuration (URL + anon/publishable key only).
    NEVER includes SUPABASE_SERVICE_ROLE_KEY.
    """
    return {
        "url": get_supabase_url(),
        "anonKey": get_supabase_anon_key(),
        "storageBucket": get_storage_bucket_name(),
    }


def is_supabase_configured() -> bool:
    """Returns True when SUPABASE_URL and a non-placeholder anon/publishable key exist."""
    url = get_supabase_url()
    anon = get_supabase_anon_key()
    return bool(
        url
        and url.startswith(("https://", "http://localhost", "http://127.0.0.1"))
        and not _is_placeholder(url)
        and anon
        and not _is_placeholder(anon)
    )


def is_supabase_admin_configured() -> bool:
    """Returns True when trusted server-side service_role access is configured."""
    sr = _get_service_role_key()
    return bool(is_supabase_configured() and sr and not _is_placeholder(sr))


def _auth_headers(bearer_token: Optional[str] = None, use_service_role: bool = False) -> Dict[str, str]:
    key = _get_service_role_key() if use_service_role else get_supabase_anon_key()
    token = bearer_token if bearer_token else key
    return {
        "apikey": key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


# ------------------------------------------------------------------------------
# PKCE Google OAuth 2.0 via Supabase Auth
# ------------------------------------------------------------------------------

def generate_pkce_pair() -> Tuple[str, str]:
    """Returns (code_verifier, S256 code_challenge) for OAuth PKCE."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_supabase_google_oauth_url(redirect_to: str, code_challenge: str = "") -> Optional[str]:
    """Builds the Supabase Auth Google OAuth authorize URL using PKCE S256."""
    if not is_supabase_configured():
        return None
    params = {
        "provider": "google",
        "redirect_to": redirect_to,
        "scopes": "email profile",
    }
    if code_challenge:
        params["code_challenge"] = code_challenge
        params["code_challenge_method"] = "s256"
    return f"{get_supabase_url()}/auth/v1/authorize?{urlencode(params)}"


def exchange_supabase_oauth_code(
    auth_code: str,
    code_verifier: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Exchanges a Supabase PKCE authorization code for verified session tokens server-side."""
    if not is_supabase_configured():
        return None, "Supabase Auth is not configured on this server."
    if not auth_code or not code_verifier:
        return None, "Missing OAuth authorization code or PKCE verifier."
    try:
        resp = requests.post(
            f"{get_supabase_url()}/auth/v1/token?grant_type=pkce",
            headers={"apikey": get_supabase_anon_key(), "Content-Type": "application/json"},
            json={"auth_code": auth_code, "code_verifier": code_verifier},
            timeout=10,
        )
        if resp.status_code != 200:
            logger.warning(f"[SUPABASE OAUTH] PKCE exchange returned {resp.status_code}")
            return None, "Unable to complete Google sign-in with Supabase."
        data = resp.json()
        if not data.get("access_token"):
            return None, "Supabase response did not include a valid access token."
        return data, None
    except Exception as e:
        logger.warning(f"[SUPABASE OAUTH] PKCE exchange error: {e}")
        return None, "Authentication service temporarily unreachable."


def refresh_supabase_session(refresh_token: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Refreshes an expiring Supabase Auth session server-side."""
    if not is_supabase_configured() or not refresh_token:
        return None, "Missing Supabase configuration or refresh token."
    try:
        resp = requests.post(
            f"{get_supabase_url()}/auth/v1/token?grant_type=refresh_token",
            headers={"apikey": get_supabase_anon_key(), "Content-Type": "application/json"},
            json={"refresh_token": refresh_token},
            timeout=10,
        )
        if resp.status_code != 200:
            return None, "Session expired. Please sign in again."
        return resp.json(), None
    except Exception as e:
        logger.warning(f"[SUPABASE AUTH] Token refresh error: {e}")
        return None, "Unable to refresh session."


def verify_supabase_access_token(access_token: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Validates a Supabase JWT access token server-side by querying Supabase Auth
    `/auth/v1/user` (verifies signature, expiration, and revocation server-side).
    Never trusts browser-supplied user IDs or email claims.
    """
    if not access_token or not isinstance(access_token, str):
        return None, "Supabase access token is missing or invalid."
    if not is_supabase_configured():
        return None, "Supabase Auth is not configured on this server."

    try:
        resp = requests.get(
            f"{get_supabase_url()}/auth/v1/user",
            headers=_auth_headers(bearer_token=access_token, use_service_role=False),
            timeout=8,
        )
        if resp.status_code != 200:
            logger.warning(f"[SUPABASE AUTH] Token validation returned {resp.status_code}")
            return None, "Invalid or expired Supabase session token."

        user_data = resp.json()
        if not user_data or not user_data.get("id") or not user_data.get("email"):
            return None, "Verified token is missing required user claims."

        meta = user_data.get("user_metadata") or {}
        app_meta = user_data.get("app_metadata") or {}
        email = str(user_data["email"]).strip().lower()
        name = (
            meta.get("full_name")
            or meta.get("name")
            or (email.split("@")[0] if email else "MediNova Patient")
        )
        return {
            "sub": str(user_data["id"]),
            "uid": str(user_data["id"]),
            "email": email,
            "email_verified": bool(user_data.get("email_confirmed_at") or meta.get("email_verified", True)),
            "name": str(name),
            "picture": str(meta.get("avatar_url") or meta.get("picture") or ""),
            "provider": str(app_meta.get("provider") or "supabase_google"),
        }, None
    except Exception as e:
        logger.warning(f"[SUPABASE AUTH] Token verification error: {e}")
        return None, "Unable to verify Supabase session token."


# ------------------------------------------------------------------------------
# PostgreSQL Profile & Login Session Sync (service_role server-side only)
# ------------------------------------------------------------------------------

def store_user_in_supabase(
    user_profile: Dict[str, Any],
    ip_address: str = "",
    user_agent: str = "",
    login_method: str = "Supabase Google OAuth",
) -> bool:
    """
    Upserts a user into `public.profiles` and records an audit row in `public.login_sessions`.
    Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server. Fails gracefully when not configured.
    """
    email = (user_profile.get("email") or "").strip().lower()
    raw_uid = str(user_profile.get("uid") or user_profile.get("google_id") or "").strip()
    if not email:
        logger.warning("Cannot sync user to Supabase: missing email.")
        return False

    if not is_supabase_admin_configured():
        logger.info(f"[SUPABASE SYNC] Service role not configured. Profile for {email} kept in local audit DB.")
        return False

    base = get_supabase_url()
    headers = _auth_headers(use_service_role=True)
    now_iso = datetime.now(timezone.utc).isoformat()
    display_name = user_profile.get("name") or email.split("@")[0]
    role = user_profile.get("role", "patient")
    if role not in ("patient", "developer", "admin"):
        role = "patient"

    try:
        profile_id = raw_uid if _UUID_RE.match(raw_uid) else None
        if profile_id:
            # Upsert profile row matching auth.users.id
            upsert_headers = {**headers, "Prefer": "resolution=merge-duplicates,return=minimal"}
            profile_body = {
                "id": profile_id,
                "email": email,
                "display_name": str(display_name),
                "given_name": str(user_profile.get("given_name") or ""),
                "family_name": str(user_profile.get("family_name") or ""),
                "avatar_url": str(user_profile.get("picture") or ""),
                "provider": str(user_profile.get("provider") or "supabase_google"),
                "role": role,
                "last_login_at": now_iso,
                "last_ip": str(ip_address)[:64],
                "last_user_agent": str(user_agent)[:255],
                "updated_at": now_iso,
            }
            p_resp = requests.post(
                f"{base}/rest/v1/profiles",
                headers=upsert_headers,
                json=profile_body,
                timeout=8,
            )
            if p_resp.status_code not in (200, 201, 204):
                logger.warning(f"[SUPABASE SYNC] Profile upsert returned {p_resp.status_code}")

        # Always record login session row
        s_body: Dict[str, Any] = {
            "email": email,
            "login_method": str(login_method)[:120],
            "ip_address": str(ip_address)[:64],
            "user_agent": str(user_agent)[:255],
            "status": "SUCCESS",
        }
        if profile_id:
            s_body["user_id"] = profile_id

        s_resp = requests.post(
            f"{base}/rest/v1/login_sessions",
            headers={**headers, "Prefer": "return=minimal"},
            json=s_body,
            timeout=8,
        )
        if s_resp.status_code in (200, 201, 204):
            logger.info(f"[SUPABASE SYNC] Login session recorded for {email}.")
            return True
        logger.warning(f"[SUPABASE SYNC] login_sessions insert returned {s_resp.status_code}")
        return False
    except Exception as e:
        logger.warning(f"[SUPABASE SYNC] Error synchronizing profile: {e}")
        return False


def fetch_supabase_audit_data() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Fetches user profiles and recent login sessions for the authenticated Developer Admin portal.
    Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server.
    """
    if not is_supabase_admin_configured():
        return [], []

    base = get_supabase_url()
    headers = _auth_headers(use_service_role=True)
    auth_emails = {"dharshankumarkumar3@gmail.com"}
    raw_admins = os.environ.get("ADMIN_EMAILS", "") + "," + os.environ.get("AUTHORIZED_DEV_EMAIL", "")
    for e in raw_admins.split(","):
        if e.strip():
            auth_emails.add(e.strip().lower())

    try:
        users: List[Dict[str, Any]] = []
        u_resp = requests.get(
            f"{base}/rest/v1/profiles?select=id,email,display_name,avatar_url,role,provider,last_login_at,last_ip,login_count,created_at&order=last_login_at.desc&limit=200",
            headers=headers,
            timeout=8,
        )
        if u_resp.status_code == 200:
            for row in u_resp.json():
                email = (row.get("email") or "").strip().lower()
                if not email:
                    continue
                role = "developer" if email in auth_emails else (row.get("role") or "patient")
                users.append({
                    "email": email,
                    "name": row.get("display_name") or email.split("@")[0],
                    "picture": row.get("avatar_url") or "",
                    "role": role,
                    "provider": row.get("provider") or "supabase_google",
                    "google_id": str(row.get("id") or ""),
                    "last_login": row.get("last_login_at") or "",
                    "first_seen": row.get("created_at") or "",
                    "last_ip": row.get("last_ip") or "",
                    "login_count": int(row.get("login_count") or 1),
                })

        logins: List[Dict[str, Any]] = []
        l_resp = requests.get(
            f"{base}/rest/v1/login_sessions?select=email,login_method,ip_address,status,created_at&order=created_at.desc&limit=100",
            headers=headers,
            timeout=8,
        )
        if l_resp.status_code == 200:
            for row in l_resp.json():
                email = (row.get("email") or "").strip().lower()
                logins.append({
                    "login_time": row.get("created_at") or "",
                    "email": email,
                    "name": email.split("@")[0] if email else "MediNova User",
                    "role": "developer" if email in auth_emails else "patient",
                    "login_method": row.get("login_method") or "Supabase Auth",
                    "ip_address": row.get("ip_address") or "Remote",
                    "status": row.get("status") or "SUCCESS",
                })
        return users, logins
    except Exception as e:
        logger.warning(f"[SUPABASE AUDIT] Error fetching audit data: {e}")
        return [], []


def get_supabase_status() -> Dict[str, Any]:
    """Masked summary status for the Developer Admin Portal (never leaks full keys)."""
    url = get_supabase_url()
    anon = get_supabase_anon_key()
    sr = _get_service_role_key()
    return {
        "is_configured": is_supabase_configured(),
        "admin_configured": is_supabase_admin_configured(),
        "url": url if (url and not _is_placeholder(url)) else "Not Configured",
        "anon_key_set": bool(anon and not _is_placeholder(anon)),
        "anon_key_preview": f"{anon[:10]}...{anon[-6:]}" if len(anon) > 18 else ("Set" if anon else "Not Configured"),
        "service_role_set": bool(sr and not _is_placeholder(sr)),
        "storage_bucket": get_storage_bucket_name(),
    }


# ------------------------------------------------------------------------------
# Private Medical Reports Storage (owner-scoped paths + signed URLs)
# ------------------------------------------------------------------------------

def validate_report_upload(file_bytes: bytes, mime_type: str) -> Tuple[bool, Optional[str]]:
    """Validates MIME type and max 16 MB size before private storage upload."""
    if not file_bytes:
        return False, "Report file is empty."
    if len(file_bytes) > MAX_REPORT_FILE_BYTES:
        return False, "Report file exceeds the 16 MB limit."
    clean_mime = (mime_type or "").split(";")[0].strip().lower()
    if clean_mime not in ALLOWED_REPORT_MIME_TYPES:
        return False, f"Unsupported file type '{clean_mime}'. Allowed: PDF, JPG, PNG, WEBP."
    return True, None


def _sanitize_object_filename(filename: str) -> str:
    base = os.path.basename(filename or "report.pdf")
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:80]
    return clean or "report.pdf"


def upload_medical_report_private(
    owner_user_id: str,
    file_bytes: bytes,
    filename: str,
    mime_type: str,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Uploads a patient medical report into the PRIVATE `medical-reports` bucket
    under `<owner_user_id>/<uuid>_<sanitized_filename>`.
    Returns (storage_path, error_message).
    """
    if not owner_user_id or not _UUID_RE.match(str(owner_user_id)):
        return None, "Valid authenticated user ID is required for private storage."
    ok, err = validate_report_upload(file_bytes, mime_type)
    if not ok:
        return None, err
    if not is_supabase_admin_configured():
        return None, "Supabase Storage service role is not configured."

    object_path = f"{owner_user_id}/{uuid.uuid4().hex}_{_sanitize_object_filename(filename)}"
    bucket = get_storage_bucket_name()
    headers = {
        "apikey": _get_service_role_key(),
        "Authorization": f"Bearer {_get_service_role_key()}",
        "Content-Type": mime_type.split(";")[0].strip().lower(),
        "x-upsert": "false",
    }
    try:
        resp = requests.post(
            f"{get_supabase_url()}/storage/v1/object/{bucket}/{object_path}",
            headers=headers,
            data=file_bytes,
            timeout=20,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"[SUPABASE STORAGE] Upload returned {resp.status_code}")
            return None, "Failed to store medical report securely."
        return object_path, None
    except Exception as e:
        logger.warning(f"[SUPABASE STORAGE] Upload error: {e}")
        return None, "Private storage temporarily unavailable."


def create_signed_report_url(
    owner_user_id: str,
    object_path: str,
    expires_in_seconds: int = 300,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Generates a short-lived signed download URL ONLY after verifying folder ownership.
    Prevents cross-patient file access even server-side.
    """
    if not owner_user_id or not object_path:
        return None, "Missing user ID or report path."
    if not object_path.startswith(f"{owner_user_id}/") or ".." in object_path:
        return None, "Access denied: report does not belong to this patient."
    if not is_supabase_admin_configured():
        return None, "Supabase Storage is not configured."

    ttl = max(30, min(int(expires_in_seconds), 3600))
    bucket = get_storage_bucket_name()
    try:
        resp = requests.post(
            f"{get_supabase_url()}/storage/v1/object/sign/{bucket}/{object_path}",
            headers=_auth_headers(use_service_role=True),
            json={"expiresIn": ttl},
            timeout=10,
        )
        if resp.status_code != 200:
            return None, "Unable to generate signed report URL."
        signed_rel = resp.json().get("signedURL") or resp.json().get("signedUrl")
        if not signed_rel:
            return None, "Signed URL missing from storage response."
        if signed_rel.startswith("http"):
            return signed_rel, None
        return f"{get_supabase_url()}/storage/v1{signed_rel}", None
    except Exception as e:
        logger.warning(f"[SUPABASE STORAGE] Signed URL error: {e}")
        return None, "Unable to generate signed report URL."


# ------------------------------------------------------------------------------
# Server-Only Persistence Helpers (service_role only, zero PII/token logging)
# ------------------------------------------------------------------------------

def _normalize_uuid(value: Any) -> Optional[str]:
    """Returns a valid UUID string or None so non-UUID values never break Postgres UUID columns."""
    if not value:
        return None
    text = str(value).strip()
    return text if _UUID_RE.match(text) else None


def _safe_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        num = float(value)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_json_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except (TypeError, ValueError):
            pass
    return {}


def save_screening_record(
    user_id: Optional[str],
    module_name: str,
    condition_title: str,
    prediction_text: str,
    is_positive: bool,
    confidence_score: Optional[float] = None,
    is_scanner_extracted: bool = False,
    summary_json: Optional[Any] = None,
) -> Optional[Dict[str, Any]]:
    """
    Persists an ML screening prediction into `public.screening_records`.
    Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server.
    """
    if not is_supabase_admin_configured():
        return None
    if not module_name or not condition_title or not prediction_text:
        return None

    payload: Dict[str, Any] = {
        "user_id": _normalize_uuid(user_id),
        "module_name": str(module_name)[:120],
        "condition_title": str(condition_title)[:200],
        "prediction_text": str(prediction_text)[:500],
        "is_positive": bool(is_positive),
        "confidence_score": _safe_float(confidence_score),
        "is_scanner_extracted": bool(is_scanner_extracted),
        "summary_json": _normalize_json_dict(summary_json),
    }

    try:
        headers = {**_auth_headers(use_service_role=True), "Prefer": "return=representation"}
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/screening_records",
            headers=headers,
            json=payload,
            timeout=10,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"[SUPABASE DB] screening_records insert returned {resp.status_code}")
            return None
        rows = resp.json()
        if isinstance(rows, list) and rows:
            return rows[0]
        return rows if isinstance(rows, dict) else None
    except Exception as e:
        logger.warning(f"[SUPABASE DB] screening_records insert error: {type(e).__name__}")
        return None


def list_screening_records_for_user(
    user_id: str,
    limit: int = 25,
) -> List[Dict[str, Any]]:
    """Lists recent screening records owned by the specified authenticated user UUID."""
    uid = _normalize_uuid(user_id)
    if not uid or not is_supabase_admin_configured():
        return []

    lim = max(1, min(int(limit or 25), 200))
    try:
        resp = requests.get(
            f"{get_supabase_url()}/rest/v1/screening_records",
            headers=_auth_headers(use_service_role=True),
            params={
                "user_id": f"eq.{uid}",
                "select": "id,user_id,module_name,condition_title,prediction_text,is_positive,confidence_score,is_scanner_extracted,summary_json,created_at",
                "order": "created_at.desc",
                "limit": str(lim),
            },
            timeout=10,
        )
        if resp.status_code != 200:
            logger.warning(f"[SUPABASE DB] screening_records query returned {resp.status_code}")
            return []
        data = resp.json()
        return data if isinstance(data, list) else []
    except Exception as e:
        logger.warning(f"[SUPABASE DB] screening_records query error: {type(e).__name__}")
        return []


def save_medical_report_record(
    report_id: str,
    user_id: Optional[str],
    module_name: str,
    condition_title: str,
    prediction_text: str,
    verification_hash: str,
    is_positive: bool = False,
    confidence_score: Optional[float] = None,
    is_scanner_extracted: bool = False,
    storage_path: Optional[str] = None,
    mime_type: Optional[str] = None,
    file_size_bytes: Optional[int] = None,
    summary_json: Optional[Any] = None,
) -> Optional[Dict[str, Any]]:
    """
    Idempotently upserts a QR-verifiable report record into `public.medical_reports`
    keyed on `report_id`. Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server.
    """
    if not is_supabase_admin_configured():
        return None
    clean_report_id = str(report_id or "").strip()
    clean_hash = str(verification_hash or "").strip()
    if not clean_report_id or not clean_hash or not module_name or not condition_title or not prediction_text:
        return None

    payload: Dict[str, Any] = {
        "report_id": clean_report_id[:120],
        "user_id": _normalize_uuid(user_id),
        "module_name": str(module_name)[:120],
        "condition_title": str(condition_title)[:200],
        "prediction_text": str(prediction_text)[:500],
        "is_positive": bool(is_positive),
        "confidence_score": _safe_float(confidence_score),
        "is_scanner_extracted": bool(is_scanner_extracted),
        "storage_path": str(storage_path)[:500] if storage_path else None,
        "mime_type": str(mime_type).split(";")[0].strip().lower()[:120] if mime_type else None,
        "file_size_bytes": _safe_int(file_size_bytes),
        "summary_json": _normalize_json_dict(summary_json),
        "verification_hash": clean_hash[:256],
    }

    try:
        headers = {
            **_auth_headers(use_service_role=True),
            "Prefer": "resolution=merge-duplicates,return=representation",
        }
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/medical_reports",
            headers=headers,
            params={"on_conflict": "report_id"},
            json=payload,
            timeout=10,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"[SUPABASE DB] medical_reports upsert returned {resp.status_code}")
            return None
        rows = resp.json()
        if isinstance(rows, list) and rows:
            return rows[0]
        return rows if isinstance(rows, dict) else None
    except Exception as e:
        logger.warning(f"[SUPABASE DB] medical_reports upsert error: {type(e).__name__}")
        return None


def save_extracted_biomarkers(
    report_uuid: str,
    user_id: Optional[str],
    biomarkers: List[Dict[str, Any]],
) -> int:
    """
    Batch-inserts structured OCR biomarker rows linked to `public.medical_reports(id)`.
    Returns the number of inserted rows.
    """
    rep_uuid = _normalize_uuid(report_uuid)
    if not rep_uuid or not biomarkers or not is_supabase_admin_configured():
        return 0

    uid = _normalize_uuid(user_id)
    rows: List[Dict[str, Any]] = []
    for item in biomarkers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("biomarker") or "").strip()
        if not name:
            continue
        val_num = _safe_float(item.get("value_num", item.get("value")))
        raw_val_text = item.get("value_text")
        if raw_val_text is None and item.get("value") is not None:
            raw_val_text = str(item.get("value"))
        rows.append({
            "report_uuid": rep_uuid,
            "user_id": uid,
            "name": name[:160],
            "normalized_key": str(item.get("normalized_key") or "")[:120] or None,
            "value_num": val_num,
            "value_text": str(raw_val_text)[:120] if raw_val_text is not None else None,
            "unit": str(item.get("unit") or "")[:64],
            "reference_range": str(item.get("reference_range") or "")[:120],
            "status_label": str(item.get("status_label") or item.get("status") or "Needs Review")[:80],
            "plain_explanation": str(item.get("plain_explanation") or item.get("explanation") or "")[:1000],
            "confidence": _safe_float(item.get("confidence")),
            "ocr_corrected": bool(item.get("ocr_corrected", False)),
        })

    if not rows:
        return 0

    try:
        headers = {**_auth_headers(use_service_role=True), "Prefer": "return=representation"}
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/extracted_biomarkers",
            headers=headers,
            json=rows,
            timeout=12,
        )
        if resp.status_code not in (200, 201, 204):
            logger.warning(f"[SUPABASE DB] extracted_biomarkers insert returned {resp.status_code}")
            return 0
        if resp.status_code == 204 or not resp.text:
            return len(rows)
        data = resp.json()
        return len(data) if isinstance(data, list) else len(rows)
    except Exception as e:
        logger.warning(f"[SUPABASE DB] extracted_biomarkers insert error: {type(e).__name__}")
        return 0


def save_appointment_record(
    appointment_data: Dict[str, Any],
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Idempotently upserts an appointment into `public.appointments` keyed on `reference_id`.
    Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server.
    """
    if not is_supabase_admin_configured() or not isinstance(appointment_data, dict):
        return None

    required = (
        "reference_id",
        "access_token",
        "patient_name",
        "phone",
        "email",
        "condition_id",
        "condition_name",
        "hospital_name",
        "hospital_address",
        "preferred_date",
        "preferred_time_slot",
    )
    if any(not str(appointment_data.get(k) or "").strip() for k in required):
        logger.warning("[SUPABASE DB] appointments upsert skipped: missing required fields")
        return None

    mode = str(appointment_data.get("consultation_mode") or "in_person").strip().lower()
    if mode not in ("in_person", "telemedicine"):
        mode = "in_person"

    resolved_uid = _normalize_uuid(user_id if user_id is not None else appointment_data.get("user_id"))
    payload: Dict[str, Any] = {
        "reference_id": str(appointment_data["reference_id"]).strip()[:120],
        "access_token": str(appointment_data["access_token"]).strip()[:256],
        "user_id": resolved_uid,
        "patient_name": str(appointment_data["patient_name"]).strip()[:200],
        "phone": str(appointment_data["phone"]).strip()[:64],
        "email": str(appointment_data["email"]).strip().lower()[:254],
        "condition_id": str(appointment_data["condition_id"]).strip()[:120],
        "condition_name": str(appointment_data["condition_name"]).strip()[:200],
        "clinical_notes": str(appointment_data.get("clinical_notes") or "")[:4000],
        "hospital_id": str(appointment_data.get("hospital_id") or "").strip()[:120] or None,
        "hospital_name": str(appointment_data["hospital_name"]).strip()[:240],
        "facility_type": str(appointment_data.get("facility_type") or "")[:120],
        "hospital_address": str(appointment_data["hospital_address"]).strip()[:500],
        "hospital_website": str(appointment_data.get("hospital_website") or "")[:500],
        "directions_url": str(appointment_data.get("directions_url") or "")[:1000],
        "distance_km": _safe_float(appointment_data.get("distance_km")),
        "specialty_label": str(appointment_data.get("specialty_label") or "")[:160],
        "consultation_mode": mode,
        "preferred_date": str(appointment_data["preferred_date"]).strip()[:10],
        "preferred_time_slot": str(appointment_data["preferred_time_slot"]).strip()[:80],
        "status": str(appointment_data.get("status") or "Awaiting Hospital Confirmation")[:120],
        "notification_status": str(appointment_data.get("notification_status") or "Pending")[:120],
        "is_urgent": bool(appointment_data.get("is_urgent", False)),
        "consent_given": bool(appointment_data.get("consent_given", True)),
        "admin_notes": str(appointment_data.get("admin_notes") or "")[:2000],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        headers = {
            **_auth_headers(use_service_role=True),
            "Prefer": "resolution=merge-duplicates,return=representation",
        }
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/appointments",
            headers=headers,
            params={"on_conflict": "reference_id"},
            json=payload,
            timeout=10,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"[SUPABASE DB] appointments upsert returned {resp.status_code}")
            return None
        rows = resp.json()
        if isinstance(rows, list) and rows:
            return rows[0]
        return rows if isinstance(rows, dict) else None
    except Exception as e:
        logger.warning(f"[SUPABASE DB] appointments upsert error: {type(e).__name__}")
        return None


def append_appointment_status_history(
    appointment_uuid: str,
    status: str,
    note: str = "",
    changed_by: str = "system",
) -> bool:
    """Appends an immutable status transition entry to `public.appointment_status_history`."""
    apt_uuid = _normalize_uuid(appointment_uuid)
    clean_status = str(status or "").strip()
    if not apt_uuid or not clean_status or not is_supabase_admin_configured():
        return False

    payload: Dict[str, Any] = {
        "appointment_id": apt_uuid,
        "status": clean_status[:120],
        "note": str(note or "")[:1000],
        "changed_by": str(changed_by or "system")[:120],
    }

    try:
        headers = {**_auth_headers(use_service_role=True), "Prefer": "return=minimal"}
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/appointment_status_history",
            headers=headers,
            json=payload,
            timeout=8,
        )
        if resp.status_code not in (200, 201, 204):
            logger.warning(f"[SUPABASE DB] appointment_status_history insert returned {resp.status_code}")
            return False
        return True
    except Exception as e:
        logger.warning(f"[SUPABASE DB] appointment_status_history insert error: {type(e).__name__}")
        return False


def list_appointments_for_user(
    user_id: str,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Lists recent appointments owned by the specified authenticated user UUID."""
    uid = _normalize_uuid(user_id)
    if not uid or not is_supabase_admin_configured():
        return []

    lim = max(1, min(int(limit or 50), 200))
    try:
        resp = requests.get(
            f"{get_supabase_url()}/rest/v1/appointments",
            headers=_auth_headers(use_service_role=True),
            params={
                "user_id": f"eq.{uid}",
                "select": (
                    "id,reference_id,user_id,patient_name,phone,email,condition_id,condition_name,"
                    "clinical_notes,hospital_id,hospital_name,facility_type,hospital_address,"
                    "hospital_website,directions_url,distance_km,specialty_label,consultation_mode,"
                    "preferred_date,preferred_time_slot,status,notification_status,is_urgent,"
                    "consent_given,admin_notes,created_at,updated_at"
                ),
                "order": "created_at.desc",
                "limit": str(lim),
            },
            timeout=10,
        )
        if resp.status_code != 200:
            logger.warning(f"[SUPABASE DB] appointments query returned {resp.status_code}")
            return []
        data = resp.json()
        return data if isinstance(data, list) else []
    except Exception as e:
        logger.warning(f"[SUPABASE DB] appointments query error: {type(e).__name__}")
        return []


def record_audit_log(
    event_type: str,
    user_id: Optional[str] = None,
    actor_email: str = "",
    ip_address: str = "",
    details_json: Optional[Dict[str, Any]] = None,
) -> bool:
    """Writes a server-side audit event to `public.audit_logs` (service_role only)."""
    clean_event = str(event_type or "").strip()
    if not clean_event or not is_supabase_admin_configured():
        return False

    payload: Dict[str, Any] = {
        "user_id": _normalize_uuid(user_id),
        "event_type": clean_event[:120],
        "actor_email": str(actor_email or "").strip().lower()[:254],
        "ip_address": str(ip_address or "").strip()[:64],
        "details_json": _normalize_json_dict(details_json),
    }

    try:
        headers = {**_auth_headers(use_service_role=True), "Prefer": "return=minimal"}
        resp = requests.post(
            f"{get_supabase_url()}/rest/v1/audit_logs",
            headers=headers,
            json=payload,
            timeout=8,
        )
        if resp.status_code not in (200, 201, 204):
            logger.warning(f"[SUPABASE DB] audit_logs insert returned {resp.status_code}")
            return False
        return True
    except Exception as e:
        logger.warning(f"[SUPABASE DB] audit_logs insert error: {type(e).__name__}")
        return False


def delete_screening_records_for_user(user_id: str) -> bool:
    """Deletes only the specified authenticated user's screening records (service_role only)."""
    uid = _normalize_uuid(user_id)
    if not uid or not is_supabase_admin_configured():
        return False

    try:
        resp = requests.delete(
            f"{get_supabase_url()}/rest/v1/screening_records",
            headers={**_auth_headers(use_service_role=True), "Prefer": "return=minimal"},
            params={"user_id": f"eq.{uid}"},
            timeout=10,
        )
        if resp.status_code not in (200, 204):
            logger.warning(f"[SUPABASE DB] screening_records delete returned {resp.status_code}")
            return False
        return True
    except Exception as e:
        logger.warning(f"[SUPABASE DB] screening_records delete error: {type(e).__name__}")
        return False
