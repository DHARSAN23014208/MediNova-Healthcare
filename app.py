import os
import sys
import gc
import gzip

APP_DIR = os.path.dirname(os.path.abspath(__file__))
try:
    from dotenv import load_dotenv
    _env_file = os.path.join(APP_DIR, '.env')
    if os.path.exists(_env_file):
        load_dotenv(_env_file, override=False)
    else:
        load_dotenv(override=False)
except Exception:
    pass

# Configure environment variables to restrict TensorFlow CPU thread overhead and reduce RAM usage
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "1")
os.environ.setdefault("TF_NUM_INTEROP_THREADS", "1")
# Do NOT force TF_USE_LEGACY_KERAS=1 as our vision CNN models are serialized in Keras 3 schema
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import joblib
import numpy as np
import pandas as pd
import datetime
import json
import re
import uuid
import secrets
import smtplib
import time
import threading
import traceback
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import requests
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file, abort, Response, stream_with_context, current_app
from werkzeug.utils import secure_filename

# Resource-Optimized Lazy Keras / Image Loader (Protects Render 512 MB Budget)
class LazyKerasImage:
    @staticmethod
    def load_img(filepath, target_size=None):
        from PIL import Image
        img = Image.open(filepath).convert('RGB')
        if target_size:
            resample = Image.Resampling.BILINEAR if hasattr(Image, 'Resampling') else Image.BILINEAR
            img = img.resize(target_size, resample)
        return img

    @staticmethod
    def img_to_array(img):
        return np.array(img, dtype=np.float32)

keras_image = LazyKerasImage()

def keras_load_model(*args, **kwargs):
    try:
        import keras
        return keras.models.load_model(*args, **kwargs)
    except ImportError:
        from tensorflow.keras.models import load_model as tf_load_model
        return tf_load_model(*args, **kwargs)

from utils.hospital_service import (
    DISEASE_SPECIALTY_MAP,
    CURATED_GLOBAL_CENTRES,
    get_specialty_mapping,
    discover_hospitals_for_patient,
    resolve_any_address,
    autocomplete_addresses,
    reverse_geocode_coords,
    geocode_address,
    calculate_haversine_distance,
    get_hospital_by_id
)
from utils.appointment_db import (
    create_appointment,
    get_appointment_by_ref,
    get_appointment_by_token,
    list_appointments_admin,
    update_appointment_status,
    cancel_appointment_patient,
    VALID_STATUSES
)
from utils.calendar_service import (
    generate_google_calendar_url,
    generate_ics_content
)
from utils.appointment_notifier import notify_appointment_request
from utils.report_scanner import (
    process_report_pipeline,
    process_universal_report,
    SUPPORTED_MODULES,
    MAX_FILE_SIZE
)
from utils.report_verifier import (
    init_report_verifier_db,
    get_verified_report,
    generate_qr_code_image,
    register_report
)
from utils.diagnostic_predictor import (
    predict_heart,
    predict_diabetes,
    predict_kidney,
    predict_liver,
    predict_breast_cancer,
    predict_thyroid,
    predict_arrhythmia,
    generate_report_id
)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

def _load_env_file(env_path):
    """Zero-dependency .env loader for local developer and production environments."""
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip("'\"")
                        if k and k not in os.environ:
                            os.environ[k] = v
        except Exception:
            pass

_load_env_file(os.path.join(BASE_DIR, ".env"))

# Check environment and enforce secret strength in production and staging
IS_PRODUCTION = (
    os.environ.get("APP_ENV", "").lower() == "production"
    or os.environ.get("FLASK_ENV") == "production"
    or os.environ.get("ENV") == "production"
    or os.environ.get("RENDER") == "true"
    or os.environ.get("PRODUCTION", "").lower() in ["true", "1", "yes"]
)
IS_STAGING = (
    os.environ.get("APP_ENV", "").lower() == "staging"
    or os.environ.get("FLASK_ENV") == "staging"
    or os.environ.get("ENV") == "staging"
)
IS_TESTING = (
    os.environ.get("TESTING", "").lower() in ["true", "1", "yes"]
    or os.environ.get("FLASK_TESTING", "").lower() in ["true", "1", "yes"]
)

RAW_SECRET_KEY = (os.environ.get('SECRET_KEY') or '').strip()
RAW_DEV_ACCESS_KEY = (os.environ.get('DEV_ACCESS_KEY') or '').strip()

BLOCKED_PRODUCTION_SECRETS = (
    'medinova-clinical-secret-key-2026',
    'medinova_clinical_secret_key_2026',
    'medinova-clinical-report-seal-secret-2026',
    'medinova_clinical_report_seal_secret_2026',
    'default-secret-key',
    'your_random_flask_secret_key_minimum_32_chars',
    'secret',
    'changeme',
    '12345678',
    'password',
    'admin'
)

BLOCKED_PRODUCTION_DEV_KEYS = (
    'medinova_dev_2026_dharshan_secret',
    'your_secure_developer_master_key_here',
    'admin',
    'password',
    '12345678'
)

if IS_TESTING:
    RAW_SECRET_KEY = RAW_SECRET_KEY or "test-secret-key-for-local-testing-only-32chars"
    RAW_DEV_ACCESS_KEY = RAW_DEV_ACCESS_KEY or "test_dev_access_key_16chars"
elif IS_PRODUCTION or IS_STAGING:
    if not RAW_SECRET_KEY or RAW_SECRET_KEY in BLOCKED_PRODUCTION_SECRETS or len(RAW_SECRET_KEY) < 32:
        raise RuntimeError(
            "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY must be configured in environment "
            "with at least 32 cryptographically secure characters in production and staging environments. "
            "Insecure default secrets are strictly prohibited."
        )
    if not RAW_DEV_ACCESS_KEY or RAW_DEV_ACCESS_KEY in BLOCKED_PRODUCTION_DEV_KEYS or len(RAW_DEV_ACCESS_KEY) < 16:
        raise RuntimeError(
            "CRITICAL SECURITY CONFIGURATION ERROR: DEV_ACCESS_KEY must be configured in environment "
            "with at least 16 cryptographically secure characters in production and staging environments. "
            "Insecure default keys are strictly prohibited."
        )
else:
    # Non-production local developer mode: generate cryptographically random keys if not provided in .env
    if not RAW_SECRET_KEY or RAW_SECRET_KEY in BLOCKED_PRODUCTION_SECRETS or len(RAW_SECRET_KEY) < 32:
        RAW_SECRET_KEY = secrets.token_hex(32)
        os.environ['SECRET_KEY'] = RAW_SECRET_KEY
    if not RAW_DEV_ACCESS_KEY or RAW_DEV_ACCESS_KEY in BLOCKED_PRODUCTION_DEV_KEYS or len(RAW_DEV_ACCESS_KEY) < 16:
        RAW_DEV_ACCESS_KEY = secrets.token_hex(16)
        os.environ['DEV_ACCESS_KEY'] = RAW_DEV_ACCESS_KEY

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 86400
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.secret_key = RAW_SECRET_KEY
init_report_verifier_db()

# Clinical Security & Session Hardening
app.config.update(
    TEMPLATES_AUTO_RELOAD=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=bool(IS_PRODUCTION or IS_STAGING),
    PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=4)
)

def get_csrf_token():
    """Generates or retrieves a cryptographically secure session-bound CSRF token."""
    if '_csrf_token' not in session:
        session['_csrf_token'] = secrets.token_hex(32)
    return session['_csrf_token']

@app.context_processor
def inject_global_template_context():
    from utils.google_auth_service import get_current_user, is_google_oauth_configured, get_google_client_id
    u = get_current_user()
    is_adm = False
    try:
        is_adm = bool(is_developer_authenticated())
    except Exception:
        is_adm = False
    return dict(
        csrf_token=get_csrf_token,
        current_user=u,
        is_admin=is_adm,
        is_oauth_configured=is_google_oauth_configured(),
        google_client_id=get_google_client_id()
    )

@app.route('/api/csrf-token', methods=['GET'])
def api_csrf_token():
    """Returns a fresh session-bound CSRF token for asynchronous client requests."""
    return jsonify({
        'success': True,
        'csrf_token': get_csrf_token()
    })

@app.after_request
def set_security_headers(response):
    """Applies strict clinical defense-in-depth security headers."""
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=(self)'
    
    csp = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://accounts.google.com/gsi/client; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://fonts.googleapis.com https://api.fontshare.com https://accounts.google.com/gsi/style; "
        "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com https://cdn.fontshare.com https://api.fontshare.com; "
        "img-src 'self' data: blob: https://lh3.googleusercontent.com https://*.googleusercontent.com; "
        "connect-src 'self' https://accounts.google.com/ https://oauth2.googleapis.com; "
        "frame-src 'self' https://accounts.google.com/; "
        "frame-ancestors 'none';"
    )
    response.headers['Content-Security-Policy'] = csp
    if IS_PRODUCTION:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'

    # Cache static assets aggressively so repeat navigations don't re-fetch CSS/JS/images
    if request.path.startswith('/static/') and response.status_code == 200 and 'Cache-Control' not in response.headers:
        response.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'

    # Gzip-compress non-streaming text/JS/CSS/JSON responses > 1KB (cuts Render bandwidth ~75%)
    if (
        response.status_code == 200
        and not response.direct_passthrough
        and 'Content-Encoding' not in response.headers
        and 'gzip' in request.headers.get('Accept-Encoding', '').lower()
    ):
        mimetype = (response.mimetype or '').lower()
        if mimetype in (
            'text/html', 'text/css', 'text/plain', 'text/javascript',
            'application/javascript', 'application/json', 'image/svg+xml'
        ):
            data = response.get_data()
            if len(data) > 1024:
                compressed = gzip.compress(data, compresslevel=5)
                if len(compressed) < len(data):
                    response.set_data(compressed)
                    response.headers['Content-Encoding'] = 'gzip'
                    response.headers['Content-Length'] = str(len(compressed))
                    vary = response.headers.get('Vary', '')
                    if 'Accept-Encoding' not in vary:
                        response.headers['Vary'] = f"{vary}, Accept-Encoding".strip(', ')
    return response


# Thread-safe in-memory sliding-window rate limiter
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS = {}

def check_rate_limit(action: str, limit: int = 30, window_seconds: int = 60):
    """
    Sliding window rate-limiter per client IP.
    Returns (is_allowed: bool, retry_after_or_error: Optional[str]).
    """
    client_ip = request.remote_addr or 'unknown'
    key = f"{action}:{client_ip}"
    now = time.time()
    cutoff = now - window_seconds

    with _RATE_LIMIT_LOCK:
        timestamps = _RATE_LIMIT_BUCKETS.get(key, [])
        valid_ts = [ts for ts in timestamps if ts > cutoff]
        if len(valid_ts) >= limit:
            _RATE_LIMIT_BUCKETS[key] = valid_ts
            retry_after = int(window_seconds - (now - valid_ts[0]))
            return False, f"Rate limit exceeded ({limit} requests/{window_seconds}s). Please retry after {max(1, retry_after)} seconds."
        valid_ts.append(now)
        _RATE_LIMIT_BUCKETS[key] = valid_ts
        return True, None

@app.before_request
def validate_csrf():
    """
    Strict, fail-closed CSRF validation for all state-changing requests.
    Validates cryptographic session-bound token via X-CSRF-Token header, form field, or JSON payload.
    Rejects missing, mismatched, or absent tokens with HTTP 403.
    """
    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        if app.config.get('TESTING') and not app.config.get('ENFORCE_TESTING_CSRF'):
            return None

        # Telemetry ingestion endpoint exempt to allow reliable crash & user issue reporting
        if request.path == '/api/telemetry/report-error':
            return None

        # Public stateless AI copilot streaming & prediction API endpoints
        # Guarded by per-IP token bucket rate limiting, strict JSON validation, and concurrency semaphores
        if request.path in ('/api/chat/stream', '/api/chat/reset', '/api/chat/status') or request.path.startswith('/api/predict/') or request.path.startswith('/predict/'):
            return None

        # Extract submitted token from headers, form data, or JSON body
        token = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token')
        if not token and request.is_json:
            token = (request.get_json(silent=True) or {}).get('csrf_token')

        expected_token = session.get('_csrf_token')

        # Fail closed: reject if token missing, session token missing, or tokens mismatch
        if not expected_token or not token or not secrets.compare_digest(str(token), str(expected_token)):
            app.logger.warning(
                f"[CSRF REJECTION 403] Blocked {request.method} {request.path} from IP {request.remote_addr}. "
                f"HasExpected={bool(expected_token)}, HasSubmitted={bool(token)}"
            )
            err_msg = 'Security verification failed: Invalid CSRF token or missing session token. Please refresh the page.'
            if request.is_json or 'application/json' in request.headers.get('Accept', '') or request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': err_msg}), 403
            return f"<!DOCTYPE html><html><head><title>403 Forbidden</title></head><body><h3>403 Forbidden</h3><p>{err_msg}</p></body></html>", 403

# Public paths exempt from the global sign-in gate (auth flow, static assets, health checks, OAuth legal page)
_PUBLIC_EXACT_PATHS = {
    '/login',
    '/favicon.ico',
    '/robots.txt',
    '/sitemap.xml',
    '/healthz',
    '/health',
    '/readyz',
    '/privacy-policy',
    '/api/telemetry/report-error',
}
_PUBLIC_PREFIX_PATHS = (
    '/auth/',
    '/static/',
)


@app.before_request
def enforce_site_signin():
    """
    Redirects unauthenticated visitors from the homepage and all protected pages
    directly to /login so MediNova content is accessible only after sign-in.
    """
    # Allow existing unit tests to bypass unless explicitly testing auth enforcement
    if app.config.get('TESTING') and not app.config.get('ENFORCE_TESTING_AUTH'):
        return None

    path = request.path or '/'
    if path in _PUBLIC_EXACT_PATHS or path.startswith(_PUBLIC_PREFIX_PATHS):
        return None

    # Allow OPTIONS preflight requests
    if request.method == 'OPTIONS':
        return None

    from utils.google_auth_service import is_user_authenticated, sanitize_redirect_url
    if is_user_authenticated():
        return None

    # Return JSON 401 for API requests so fetch callers handle auth cleanly
    is_api_req = (
        path.startswith('/api/')
        or request.is_json
        or 'application/json' in (request.headers.get('Accept') or '')
    )
    if is_api_req:
        return jsonify({
            'success': False,
            'error': 'Authentication required. Please sign in to continue.',
            'login_url': '/login',
        }), 401

    raw_next = request.full_path.rstrip('?') if request.query_string else path
    safe_next = sanitize_redirect_url(raw_next, '/')
    if safe_next == '/':
        return redirect(url_for('auth_login'))
    return redirect(url_for('auth_login', next=safe_next))


# Super Admin Master Gate (STRICTLY ONE AUTHORIZED DEVELOPER EMAIL)
_DEFAULT_SUPER_ADMIN_EMAIL = 'dharshankumarkumar3@gmail.com'

def get_super_admin_email() -> str:
    """Returns the single authorized Super Admin email (never trusts client input or wildcards)."""
    raw = (
        os.environ.get('MEDINOVA_SUPER_ADMIN_EMAIL', '').strip().lower()
        or _DEFAULT_SUPER_ADMIN_EMAIL
    )
    # Reject wildcards, comma-separated lists, or malformed values — fail closed to single identity
    if not raw or ',' in raw or '*' in raw or '@' not in raw:
        return _DEFAULT_SUPER_ADMIN_EMAIL
    return raw

def get_authorized_dev_emails() -> set:
    """Returns strictly a 1-element set containing only the single authorized Super Admin email."""
    return {get_super_admin_email()}

AUTHORIZED_DEV_EMAIL = get_super_admin_email()


def is_developer_authenticated() -> bool:
    """
    Centralized Super Admin authorization check (single identity: MEDINOVA_SUPER_ADMIN_EMAIL).
    - Validates authenticated server-side session and verified Google identity.
    - Rejects missing, empty, unverified, or unauthorized emails (fails closed).
    """
    super_admin = get_super_admin_email()

    # 1. Verified Google Sign-In session matching the single Super Admin email
    user = session.get('user')
    if user and isinstance(user, dict):
        user_email = str(user.get('email') or '').strip().lower()
        raw_ev = user.get('email_verified')
        if raw_ev is False:
            email_verified = False
        elif raw_ev is True:
            email_verified = True
        else:
            # Strict fail-closed in production/staging; allow omitted field only in TESTING
            email_verified = bool(app.config.get('TESTING', False) and not app.config.get('ENFORCE_TESTING_AUTH'))

        if user_email == super_admin and email_verified:
            session['dev_authenticated'] = True
            session['dev_email'] = user_email
            return True

    # 2. Existing developer authenticated session (MUST carry exact non-empty Super Admin email)
    if session.get('dev_authenticated') is True:
        dev_email = str(session.get('dev_email') or '').strip().lower()
        if dev_email == super_admin:
            return True

    return False


def require_developer(f):
    """Reusable decorator enforcing single-Super-Admin authorization on backend routes."""
    from functools import wraps
    @wraps(f)
    def _wrapped(*args, **kwargs):
        if not is_developer_authenticated():
            return jsonify({"success": False, "message": "403 Forbidden: Authorized Super Admin access required."}), 403
        return f(*args, **kwargs)
    return _wrapped
DEV_ACCESS_KEY = RAW_DEV_ACCESS_KEY

# Thread-safe in-memory OTP storage for developer two-factor authentication
DEV_OTP_LOCK = threading.Lock()
DEV_OTP_CACHE = {
    'otp': None,
    'expires_at': None,
    'email': None,
    'attempts': 0,
    'last_requested_at': 0,
    'max_attempts': 5
}

def send_developer_email(subject, html_content, attachment_path=None, async_dispatch=False):
    """Deliver emails directly to developer via SMTP (supports async background delivery)."""
    if async_dispatch:
        def _bg_sender():
            send_developer_email(subject, html_content, attachment_path=attachment_path, async_dispatch=False)
        t = threading.Thread(target=_bg_sender, daemon=True)
        t.start()
        return True, "Email queued for background delivery."

    smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))
    smtp_user = os.environ.get("SMTP_USERNAME")
    smtp_pass = os.environ.get("SMTP_PASSWORD")
    use_tls = os.environ.get("SMTP_USE_TLS", "true").lower() in ["true", "1", "yes"]

    if not smtp_user or not smtp_pass:
        print(f"[DEVELOPER NOTICE] SMTP credentials not configured. Email to {AUTHORIZED_DEV_EMAIL} skipped.")
        return False, "SMTP credentials (SMTP_USERNAME/SMTP_PASSWORD) are not set in environment or .env."

    try:
        msg = MIMEMultipart()
        msg["From"] = f"MediNova Clinical Diagnostics <{smtp_user}>"
        msg["To"] = AUTHORIZED_DEV_EMAIL
        msg["Subject"] = subject
        msg.attach(MIMEText(html_content, "html"))

        if attachment_path and os.path.exists(attachment_path):
            with open(attachment_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            filename = os.path.basename(attachment_path)
            part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
            msg.attach(part)

        if smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=15)
        else:
            server = smtplib.SMTP(smtp_server, smtp_port, timeout=15)
            if use_tls:
                server.starttls()

        server.login(smtp_user, smtp_pass)
        server.send_message(msg)
        server.quit()
        return True, "Email successfully delivered to developer."
    except Exception as e:
        print(f"[SMTP ERROR] Failed sending to {AUTHORIZED_DEV_EMAIL}: {e}")
        return False, str(e)

def to_python_type(obj):
    if isinstance(obj, dict):
        return {str(k): to_python_type(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple, set)):
        return [to_python_type(v) for v in obj]
    elif isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    elif isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return [to_python_type(x) for x in obj.tolist()]
    return obj


# Configure Upload & Sample Folders (Anchored to BASE_DIR for Cloud WSGI/Gunicorn)
# Patient medical scans are stored privately outside static directory to preserve HIPAA-aligned privacy
PRIVATE_UPLOADS_DIR = os.path.join(BASE_DIR, 'private_uploads')
SAMPLES_FOLDER = os.path.join(BASE_DIR, 'static', 'samples')
MODELS_DIR = os.path.join(BASE_DIR, 'models')
os.makedirs(PRIVATE_UPLOADS_DIR, exist_ok=True)
os.makedirs(SAMPLES_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = PRIVATE_UPLOADS_DIR
app.config['PRIVATE_UPLOADS_FOLDER'] = PRIVATE_UPLOADS_DIR
app.config['SAMPLES_FOLDER'] = SAMPLES_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB max


def validate_and_save_patient_image(uploaded_file):
    """
    Validates uploaded patient image:
    1. Size <= 16MB.
    2. Extension in allowed list: png, jpg, jpeg, webp.
    3. Content validation via PIL.Image to ensure file is not corrupted, unsupported, or a polyglot.
    4. Saves to private_uploads directory (outside static/).
    5. Generates short-lived preview token bound to the current session.
    
    Returns:
        tuple: (filepath, preview_url, error_message)
    """
    if not uploaded_file or uploaded_file.filename == '':
        return None, None, "No file selected."

    filename = secure_filename(uploaded_file.filename)
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in {'png', 'jpg', 'jpeg', 'webp'}:
        return None, None, "Invalid image format. Please upload a PNG, JPG, JPEG, or WebP medical scan."

    file_bytes = uploaded_file.read()
    if len(file_bytes) > 16 * 1024 * 1024:
        return None, None, "File size exceeds 16 MB limit."

    # Validate image content with Pillow
    try:
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(file_bytes))
        img.verify()
        if img.format.lower() not in ['png', 'jpeg', 'webp']:
            return None, None, "Unsupported or corrupted medical image content."
    except Exception:
        return None, None, "The uploaded file is not a valid or readable medical image."

    # Generate secure random filename in private_uploads
    unique_name = f"{uuid.uuid4().hex}_{secrets.token_hex(4)}.{ext}"
    saved_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
    try:
        with open(saved_path, 'wb') as f:
            f.write(file_bytes)
    except Exception as e:
        return None, None, f"Failed to save upload safely: {str(e)}"

    # Generate session-bound preview token
    token = secrets.token_urlsafe(32)
    preview_tokens = session.get('image_preview_tokens', {})
    if not isinstance(preview_tokens, dict):
        preview_tokens = {}
    preview_tokens[token] = {
        'filepath': saved_path,
        'created_at': time.time(),
        'mimetype': uploaded_file.mimetype or f"image/{ext}"
    }
    session['image_preview_tokens'] = preview_tokens

    preview_url = url_for('patient_image_preview', token=token)

    # Opportunistically prune expired uploads older than 30 mins (Finding F-11)
    try:
        from utils.upload_cleanup import cleanup_expired_uploads
        cleanup_expired_uploads(app.config['PRIVATE_UPLOADS_FOLDER'], max_age_seconds=1800)
    except Exception as cleanup_err:
        app.logger.debug(f"[CLEANUP NOTICE] {cleanup_err}")

    return saved_path, preview_url, None

# Load Pre-trained Models
print("Loading medical diagnostic models...")

FILENAME_TO_CONDITION = {
    'heart_disease_model.pkl': 'heart_disease',
    'diabetes_model.pkl': 'diabetes',
    'kidney_model.pkl': 'kidney_disease',
    'liver_model.pkl': 'liver_disease',
    'breast_cancer_model.pkl': 'breast_cancer',
    'thyroid_model.pkl': 'thyroid',
    'ecg_arrhythmia_model.pkl': 'arrhythmia',
    'anemia_model.pkl': 'anemia'
}

def load_pkl_model(filename):
    from utils.model_registry import verify_model_integrity
    condition_id = FILENAME_TO_CONDITION.get(filename)
    if condition_id:
        is_valid, msg = verify_model_integrity(condition_id)
        if not is_valid:
            app.logger.critical(f"[SECURITY ALERT] Refusing to load untrusted or tampered model '{filename}': {msg}")
            return None
    path = os.path.join(MODELS_DIR, filename)
    if os.path.exists(path):
        return joblib.load(path)
    return None

heart_model = load_pkl_model('heart_disease_model.pkl')
diabetes_model = load_pkl_model('diabetes_model.pkl')
kidney_model = load_pkl_model('kidney_model.pkl')
liver_model = load_pkl_model('liver_model.pkl')
breast_cancer_model = load_pkl_model('breast_cancer_model.pkl')
thyroid_model = None
arrhythmia_model = None
anemia_model = None

def get_thyroid_model():
    """Lazy loader for thyroid dysfunction model."""
    global thyroid_model
    if thyroid_model is None:
        thyroid_model = load_pkl_model('thyroid_model.pkl')
    return thyroid_model

def get_arrhythmia_model():
    """Lazy loader for ECG arrhythmia model."""
    global arrhythmia_model
    if arrhythmia_model is None:
        arrhythmia_model = load_pkl_model('ecg_arrhythmia_model.pkl')
    return arrhythmia_model

def get_anemia_model():
    """Lazy loader for hematologic anemia CBC model."""
    global anemia_model
    if anemia_model is None:
        anemia_model = load_pkl_model('anemia_model.pkl')
    return anemia_model

# Absolute filesystem paths to deep learning vision models
pneumonia_model_path = os.path.abspath(os.path.join(MODELS_DIR, 'pneumonia_model_new.h5'))
malaria_model_path = os.path.abspath(os.path.join(MODELS_DIR, 'malaria_cnn_model_fast.h5'))
diabetic_retinopathy_model_path = os.path.abspath(os.path.join(MODELS_DIR, 'diabetic_retinopathy_model.h5'))
melanoma_model_path = os.path.abspath(os.path.join(MODELS_DIR, 'melanoma_model.h5'))
tuberculosis_model_path = os.path.abspath(os.path.join(MODELS_DIR, 'tuberculosis_model.h5'))

# Global model references and diagnostics state
pneumonia_model = None
pneumonia_model_error = None
malaria_model = None
malaria_model_error = None
diabetic_retinopathy_model = None
diabetic_retinopathy_model_error = None
melanoma_model = None
melanoma_model_error = None
tuberculosis_model = None
tuberculosis_model_error = None

def load_vision_model(model_path, model_name="Vision Model"):
    """
    Safely load a Keras/TensorFlow HDF5 deep learning model with multi-tier fallback architecture,
    absolute path resolution, and comprehensive traceback logging.
    
    Returns:
        tuple: (model_instance, error_message_or_None)
    """
    abs_path = os.path.abspath(model_path)
    if not os.path.exists(abs_path):
        err_msg = f"{model_name} weight file not found at: {abs_path}"
        app.logger.error(f"[MODEL ERROR] {err_msg}")
        print(f"[MODEL ERROR] {err_msg}")
        return None, err_msg

    print(f"[MODEL LOADER] Loading {model_name} from: {abs_path} ({os.path.getsize(abs_path):,} bytes)...")
    from utils.model_registry import verify_model_integrity
    cond_id = next((c for c in ("malaria", "pneumonia", "diabetic_retinopathy", "melanoma", "tuberculosis") if c in model_path.lower()), None)
    if cond_id:
        is_valid, msg = verify_model_integrity(cond_id)
        if not is_valid:
            err_msg = f"[SECURITY ALERT] {model_name} hash verification failed: {msg}"
            app.logger.critical(err_msg)
            return None, err_msg

    # Tier 1: Load via Keras 3 with compile=False (optimal for models serialized in Keras 3 format)
    try:
        import keras
        model = keras.models.load_model(abs_path, compile=False)
        print(f"[MODEL LOADER] SUCCESS: {model_name} loaded via Keras 3 engine.")
        return model, None
    except Exception as e_k3:
        tb_k3 = traceback.format_exc()
        app.logger.warning(f"Keras 3 loader failed for {model_name}: {e_k3}\n{tb_k3}")
        print(f"[MODEL LOADER] Keras 3 attempt failed for {model_name}: {e_k3}")

    # Tier 2: Fallback to tensorflow.keras loader
    try:
        from tensorflow.keras.models import load_model as tf_load_model
        model = tf_load_model(abs_path, compile=False)
        print(f"[MODEL LOADER] SUCCESS: {model_name} loaded via tensorflow.keras engine.")
        return model, None
    except Exception as e_tf:
        tb_tf = traceback.format_exc()
        app.logger.warning(f"tensorflow.keras loader failed for {model_name}: {e_tf}\n{tb_tf}")
        print(f"[MODEL LOADER] tensorflow.keras attempt failed for {model_name}: {e_tf}")

    # Tier 3: Fallback to tf_keras (legacy Keras 2) with PatchedInputLayer for batch_shape
    try:
        import tf_keras
        class PatchedInputLayer(tf_keras.layers.InputLayer):
            @classmethod
            def from_config(cls, config):
                cfg = config.copy()
                if "batch_shape" in cfg:
                    cfg["batch_input_shape"] = cfg.pop("batch_shape")
                return super().from_config(cfg)

        model = tf_keras.models.load_model(
            abs_path,
            compile=False,
            custom_objects={"InputLayer": PatchedInputLayer}
        )
        print(f"[MODEL LOADER] SUCCESS: {model_name} loaded via tf_keras legacy compatibility patch.")
        return model, None
    except Exception as e_tfk:
        tb_tfk = traceback.format_exc()
        app.logger.error(f"tf_keras fallback failed for {model_name}: {e_tfk}\n{tb_tfk}")
        print(f"[MODEL LOADER] tf_keras fallback failed for {model_name}: {e_tfk}")

    # Tier 4: Sanitized HDF5 config fallback (strips Keras 3.13-only keys like quantization_config for older Keras/TF builds)
    try:
        import h5py
        import shutil
        import tempfile

        def _sanitize_h5_cfg(obj):
            if isinstance(obj, dict):
                if obj.get("class_name") == "DTypePolicy" and "config" in obj:
                    return obj["config"].get("name", "float32")
                out = {}
                for k, v in obj.items():
                    if k == "quantization_config":
                        continue
                    if k == "batch_shape" and "batch_input_shape" not in obj:
                        out["batch_input_shape"] = v
                        continue
                    out[k] = _sanitize_h5_cfg(v)
                return out
            if isinstance(obj, list):
                return [_sanitize_h5_cfg(x) for x in obj]
            return obj

        with tempfile.NamedTemporaryFile(suffix=".h5", delete=False) as tfp:
            tmp_h5 = tfp.name
        try:
            shutil.copy2(abs_path, tmp_h5)
            with h5py.File(tmp_h5, "r+") as h5f:
                raw_mc = h5f.attrs.get("model_config")
                if raw_mc is not None:
                    mc_str = raw_mc.decode("utf-8") if isinstance(raw_mc, bytes) else raw_mc
                    sanitized = _sanitize_h5_cfg(json.loads(mc_str))
                    h5f.attrs["model_config"] = json.dumps(sanitized).encode("utf-8")
            try:
                import keras
                model = keras.models.load_model(tmp_h5, compile=False)
                print(f"[MODEL LOADER] SUCCESS: {model_name} loaded via Tier 4 sanitized Keras 3 loader.")
                return model, None
            except Exception:
                from tensorflow.keras.models import load_model as tf_load_model
                model = tf_load_model(tmp_h5, compile=False)
                print(f"[MODEL LOADER] SUCCESS: {model_name} loaded via Tier 4 sanitized TF Keras loader.")
                return model, None
        finally:
            if os.path.exists(tmp_h5):
                os.remove(tmp_h5)
    except Exception as e_san:
        app.logger.error(f"Tier 4 sanitized loader failed for {model_name}: {e_san}", exc_info=True)
        print(f"[MODEL LOADER] Tier 4 sanitized loader failed for {model_name}: {e_san}")

    # All loader tiers failed
    full_err = f"Failed to load {model_name} from {abs_path}. All loader tiers (Keras 3, TF Keras, legacy patch, and sanitized HDF5) raised exceptions."
    app.logger.error(f"[MODEL LOADER FATAL] {full_err}")
    print(f"[MODEL LOADER FATAL] {full_err}")
    return None, full_err

VISION_LOADER_LOCK = threading.Lock()

def _evict_other_vision_models(keep_name):
    """Keep at most one CNN resident in RAM to stay within Render's 512 MB limit."""
    global pneumonia_model, malaria_model, diabetic_retinopathy_model, melanoma_model, tuberculosis_model
    evicted = False
    for attr in ("pneumonia_model", "malaria_model", "diabetic_retinopathy_model", "melanoma_model", "tuberculosis_model"):
        if attr != keep_name and globals().get(attr) is not None:
            globals()[attr] = None
            evicted = True
    if evicted:
        gc.collect()

def get_pneumonia_model():
    """Lazy-load Pneumonia Keras model on demand and cache globally (thread-safe double-check lock)."""
    global pneumonia_model, pneumonia_model_error
    if pneumonia_model is None:
        with VISION_LOADER_LOCK:
            if pneumonia_model is None:
                _evict_other_vision_models("pneumonia_model")
                pneumonia_model, pneumonia_model_error = load_vision_model(pneumonia_model_path, "Pneumonia Radiography CNN Model")
    return pneumonia_model

def get_malaria_model():
    """Lazy-load Malaria Keras model on demand and cache globally (thread-safe double-check lock)."""
    global malaria_model, malaria_model_error
    if malaria_model is None:
        with VISION_LOADER_LOCK:
            if malaria_model is None:
                _evict_other_vision_models("malaria_model")
                malaria_model, malaria_model_error = load_vision_model(malaria_model_path, "Malaria Parasite Vision CNN Model")
    return malaria_model

def get_diabetic_retinopathy_model():
    """Lazy-load Diabetic Retinopathy Keras model on demand."""
    global diabetic_retinopathy_model, diabetic_retinopathy_model_error
    if diabetic_retinopathy_model is None:
        with VISION_LOADER_LOCK:
            if diabetic_retinopathy_model is None:
                _evict_other_vision_models("diabetic_retinopathy_model")
                diabetic_retinopathy_model, diabetic_retinopathy_model_error = load_vision_model(diabetic_retinopathy_model_path, "Diabetic Retinopathy Fundus CNN")
    return diabetic_retinopathy_model

def get_melanoma_model():
    """Lazy-load Cutaneous Melanoma Keras model on demand."""
    global melanoma_model, melanoma_model_error
    if melanoma_model is None:
        with VISION_LOADER_LOCK:
            if melanoma_model is None:
                _evict_other_vision_models("melanoma_model")
                melanoma_model, melanoma_model_error = load_vision_model(melanoma_model_path, "Cutaneous Melanoma Dermoscopy CNN")
    return melanoma_model

def get_tuberculosis_model():
    """Lazy-load Pulmonary Tuberculosis Keras model on demand."""
    global tuberculosis_model, tuberculosis_model_error
    if tuberculosis_model is None:
        with VISION_LOADER_LOCK:
            if tuberculosis_model is None:
                _evict_other_vision_models("tuberculosis_model")
                tuberculosis_model, tuberculosis_model_error = load_vision_model(tuberculosis_model_path, "Pulmonary Tuberculosis CXR CNN")
    return tuberculosis_model

def verify_vision_models_startup(preload=False):
    """
    Startup verification check: verifies model weight paths and file presence on disk.
    If preload=True or PRELOAD_VISION_MODELS=1, pre-warms the models into global memory.
    """
    print("--- [STARTUP VERIFICATION] Vision Deep Learning Models ---")
    for name, p in [("Malaria Vision CNN", malaria_model_path), ("Pneumonia Chest Radiography CNN", pneumonia_model_path)]:
        if os.path.exists(p):
            print(f"  [OK] {name}: Found at {p} ({os.path.getsize(p):,} bytes)")
        else:
            print(f"  [MISSING] {name}: NOT found at {p}")

    if preload or os.environ.get("PRELOAD_VISION_MODELS", "0").lower() in ("1", "true"):
        print("  [PRELOAD] Eagerly loading vision models into global state...")
        get_malaria_model()
        get_pneumonia_model()
    else:
        print("  [LAZY-LOAD] Vision models will be lazy-loaded on first diagnostic request (conserving RAM).")
    print("---------------------------------------------------------")

# Run startup filesystem verification for vision models
verify_vision_models_startup()

# ============================================================================
# COMPREHENSIVE CLINICAL INSIGHTS & EMERGENCY PROTOCOLS
# ============================================================================
DISEASE_INSIGHTS = {
    'heart_disease': {
        'positive': {
            'is_positive': True,
            'title': 'Cardiovascular Risk Indicators Detected',
            'severity': 'High Clinical Risk - Immediate Consultation Advised',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'AI algorithmic analysis identified significant cardiovascular markers (such as elevated ST depression, atypical chest pressure parameters, or abnormal resting ECG markers) that correlate with coronary artery disease risk.',
            'specialist': 'Board-Certified Cardiologist & Coronary Care Specialist',
            'urgency_window': 'Schedule clinical consultation within 24 to 48 hours.',
            'risk_factors': [
                'Elevated systolic or diastolic resting blood pressure',
                'Hypercholesterolemia (elevated serum cholesterol > 200 mg/dL)',
                'Exercise-induced angina or ischemic ST depression patterns',
                'Fluoroscopy showing multiple major vessels with calcification',
                'Underlying metabolic load or family history of myocardial infarction'
            ],
            'emergency_symptoms': [
                'Crushing, squeezing chest pressure or tightness radiating to left arm, neck, or jaw',
                'Sudden severe shortness of breath, cold sweats, or unprovoked nausea/dizziness',
                'Sudden irregular heart palpitations accompanied by lightheadedness or syncope (fainting)'
            ],
            'recommendations': [
                'Immediately schedule a comprehensive consultation with a cardiologist',
                'Undergo a 12-lead Electrocardiogram (ECG) and an Echocardiogram (Echo Doppler)',
                'Conduct cardiac enzyme biomarkers panel (Troponin I/T, CK-MB, hs-CRP)',
                'Refrain from high-intensity physical exertion or heavy lifting until cleared by a doctor',
                'Maintain an accurate twice-daily resting Blood Pressure and Heart Rate log'
            ],
            'doctor_questions': [
                'Do these clinical biomarkers indicate coronary artery stenosis or microvascular ischemia?',
                'Should I undergo a Coronary CT Angiography or nuclear myocardial perfusion scan?',
                'Are preventive cardioprotective medications (e.g., statins, ACE inhibitors, or beta blockers) indicated for me?',
                'What target resting systolic/diastolic blood pressure and LDL levels should I strictly maintain?'
            ],
            'diet_dos': [
                'Heart-healthy Mediterranean diet: high in leafy greens, avocados, walnuts, and extra virgin olive oil',
                'Omega-3 rich foods (salmon, flaxseeds, chia seeds) to lower systemic arterial inflammation',
                'High-soluble fiber foods (steel-cut oats, legumes, berries) to actively bind and lower serum cholesterol'
            ],
            'diet_donts': [
                'Strictly avoid high sodium (canned soups, processed meats, chips) - keep sodium < 1,500 mg/day',
                'Eliminate trans fats, hydrogenated oils, deep-fried snacks, and fatty cuts of red meat',
                'Avoid excessive caffeine, energy drinks, and tobacco products which cause acute arterial vasoconstriction'
            ],
            'recommended_tests': ['12-Lead ECG', 'Echocardiogram', 'Lipid Panel', 'Troponin-I', 'Coronary CT Angiogram']
        },
        'negative': {
            'is_positive': False,
            'title': 'Cardiovascular Profile Within Normal Limits',
            'severity': 'Low Risk Detected - Favorable Parameters',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'AI assessment detected no statistically significant risk factors for coronary artery disease based on the submitted clinical parameters.',
            'specialist': 'Primary Care Physician / Preventive Cardiologist',
            'urgency_window': 'Routine annual wellness screening recommended.',
            'tips': [
                'Maintain 150 minutes of moderate aerobic cardiovascular activity weekly (e.g., brisk walking, swimming)',
                'Continue maintaining balanced blood pressure below 120/80 mm Hg and cholesterol < 200 mg/dL',
                'Keep fasting blood glucose stable and maintain body mass index (BMI) within 18.5 - 24.9',
                'Perform an annual preventive wellness ECG and lipid panel screening'
            ],
            'diet_dos': [
                'Eat a vibrant rainbow of seasonal fruits, antioxidant-rich berries, and dark leafy vegetables',
                'Incorporate lean proteins (fish, poultry, legumes) and whole unrefined grains'
            ],
            'diet_donts': [
                'Avoid high-sodium fast food and sugar-sweetened beverages to preserve vascular elasticity'
            ],
            'recommended_tests': ['Annual Routine Wellness Lipid Panel', 'Routine Annual Resting ECG Checkup']
        }
    },
    'diabetes': {
        'positive': {
            'is_positive': True,
            'title': 'Elevated Glycemic & Metabolic Risk Detected',
            'severity': 'High Risk of Type 2 Diabetes / Dysglycemia',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Based on submitted biomarkers (glycated hemoglobin HbA1c, fasting plasma glucose, BMI, and hypertension history), the AI model flagged positive indicators consistent with impaired glucose tolerance or clinical diabetes.',
            'specialist': 'Consult an Endocrinologist & Certified Diabetes Educator',
            'urgency_window': 'Schedule a medical consultation within 3 to 5 days.',
            'risk_factors': [
                'Elevated HbA1c level (indicating chronic hyperglycemia over the past 90 days)',
                'Elevated blood glucose levels exceeding normal fasting or post-prandial ranges',
                'Increased Body Mass Index (BMI > 25 kg/m² indicating excess visceral adiposity)',
                'Hypertension or co-existing cardiovascular strain amplifying insulin resistance'
            ],
            'emergency_symptoms': [
                'Sudden extreme thirst (polydipsia) paired with frequent urination (polyuria)',
                'Fruity breath odor, rapid deep breathing, confusion, or severe nausea (symptoms of Diabetic Ketoacidosis - DKA)',
                'Sudden blurred vision, unexplained dizziness, extreme fatigue, or numbness/tingling in hands/feet'
            ],
            'recommendations': [
                'Schedule a confirmatory venous blood draw for Fasting Plasma Glucose and Oral Glucose Tolerance Test (OGTT)',
                'Obtain a home glucometer to record fasting, 2-hour post-meal, and bedtime glucose values',
                'Consult a licensed clinical dietician for a personalized Low-Glycemic Index (GI) meal plan',
                'Engage in 20-30 minutes of daily post-meal moderate walking to boost peripheral insulin sensitivity',
                'Schedule baseline microvascular screenings (diabetic retinal exam and urine microalbuminuria test)'
            ],
            'doctor_questions': [
                'What is my definitive diagnosis: prediabetes, type 2 diabetes, or secondary dysglycemia?',
                'Do you recommend starting oral insulin-sensitizing therapy (such as Metformin) immediately?',
                'What is my individual target HbA1c percentage over the next 3 to 6 months?',
                'How often should I monitor my blood glucose throughout the day?'
            ],
            'diet_dos': [
                'Complex carbohydrates with high fiber: quinoa, brown rice, steel-cut oats, and legumes',
                'Non-starchy cruciferous vegetables: broccoli, spinach, kale, bell peppers, and cauliflower',
                'Healthy fats and lean proteins that stabilize postprandial glucose spikes'
            ],
            'diet_donts': [
                'Eliminate refined sugars, fruit juices, sodas, energy drinks, syrups, and sweetened bakery products',
                'Avoid refined carbohydrates: white bread, instant noodles, white rice, and sugary cereals',
                'Limit excessive tropical fruits with high fructose content (mangoes, ripe bananas, dried dates)'
            ],
            'recommended_tests': ['Venous Fasting Plasma Glucose', 'Oral Glucose Tolerance Test (OGTT)', 'C-Peptide Level', 'Lipid Panel', 'Urine Microalbumin/Creatinine Ratio']
        },
        'negative': {
            'is_positive': False,
            'title': 'Glycemic Markers Within Normal Range',
            'severity': 'Low Risk Detected - Optimal Glucose Regulation',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Your clinical markers (HbA1c, glucose, and body mass metrics) show favorable insulin sensitivity with no indicators of active diabetes.',
            'specialist': 'General Physician / Preventive Health Specialist',
            'urgency_window': 'Annual routine metabolic panel recommended.',
            'tips': [
                'Maintain an active daily lifestyle with regular resistance and cardiovascular exercise',
                'Keep HbA1c below 5.7% and fasting blood sugar within 70 - 99 mg/dL',
                'Practice portion control and limit nighttime snacking on refined sweets',
                'Stay well-hydrated with pure water instead of sweetened sodas and juices'
            ],
            'diet_dos': [
                'Focus on whole foods, diverse dietary fibers, seeds, nuts, and clean lean proteins'
            ],
            'diet_donts': [
                'Avoid regular consumption of sugary beverages and processed ultra-refined snacks'
            ],
            'recommended_tests': ['Annual Fasting Blood Sugar Test', 'Annual HbA1c Screening']
        }
    },
    'kidney_disease': {
        'positive': {
            'is_positive': True,
            'title': 'Renal Functional Markers Abnormal - CKD Risk',
            'severity': 'High Clinical Risk - Nephrology Evaluation Required',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'AI multi-parametric analysis of urinalysis and blood biochemistry detected markers consistent with impaired glomerular filtration rate and chronic kidney disease (CKD).',
            'specialist': 'Consult a Board-Certified Nephrologist',
            'urgency_window': 'Urgent nephrology evaluation recommended within 48 to 72 hours.',
            'risk_factors': [
                'Proteinuria (Albumin present in urine reflecting glomerular leakage)',
                'Elevated Serum Creatinine (> 1.2 mg/dL) and Blood Urea Nitrogen (BUN)',
                'Abnormal urine specific gravity and microscopic sediment indicators (RBCs / Pus cells)',
                'Hypertension causing renal arteriolar nephrosclerosis',
                'Anemia or depleted hemoglobin associated with reduced erythropoietin secretion'
            ],
            'emergency_symptoms': [
                'Severe bilateral lower-extremity peripheral edema (swollen legs/ankles) or facial puffiness',
                'Marked reduction in urine output (oliguria/anuria) or foamy/cola-colored blood in urine',
                'Sudden severe shortness of breath due to pulmonary fluid overload',
                'Severe intractable nausea, metallic taste in mouth, cognitive fog, or muscle twitching (uremia signs)'
            ],
            'recommendations': [
                'Undergo immediate confirmatory Serum Creatinine, eGFR calculation, and 24-hour Urine Protein test',
                'Schedule a Renal Ultrasound (KUB - Kidney, Ureter, Bladder) to assess kidney size and cortical thickness',
                'Strictly avoid all Over-The-Counter Nephrotoxic drugs: Ibuprofen, Naproxen, Diclofenac (NSAIDs)',
                'Undergo strict blood pressure management aiming for systolic BP < 120-130 mm Hg',
                'Work with a renal dietician to regulate dietary protein, sodium, potassium, and phosphorus'
            ],
            'doctor_questions': [
                'What is my estimated Glomerular Filtration Rate (eGFR) and what stage of CKD does it correspond to?',
                'Are ACE inhibitors (like Enalapril) or ARBs (like Losartan) suitable to protect my renal microvasculature?',
                'Do I need to restrict dietary potassium (bananas, potatoes) or dietary phosphorus (dairy)?',
                'Are there reversible etiologies (such as renal stone obstruction, medication effect, or dehydration)?'
            ],
            'diet_dos': [
                'Low-sodium intake: keep sodium under 1,500 mg daily to reduce renal glomerular pressure',
                'Moderate, high-biological-value protein intake (strictly adhere to nephrologist-prescribed grams/day)',
                'Consume kidney-friendly fruits (apples, berries, cauliflower) based on serum potassium levels'
            ],
            'diet_donts': [
                'Strictly avoid excessive salt, processed canned goods, bouillon cubes, and MSG',
                'Avoid protein powders, high-dosage creatine supplements, and crash high-protein keto diets',
                'Avoid excessive dark colas and packaged foods with added phosphate preservatives'
            ],
            'recommended_tests': ['Serum Creatinine & eGFR', 'Blood Urea Nitrogen (BUN)', 'Urine Albumin-to-Creatinine Ratio (uACR)', 'Electrolyte Panel (K+, Na+, Ca2+)', 'Renal Ultrasound']
        },
        'negative': {
            'is_positive': False,
            'title': 'Renal Biomarkers Within Healthy Limits',
            'severity': 'Low Risk Detected - Healthy Kidney Function',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Renal filtration, urinary parameters, serum creatinine, and electrolyte values indicate intact glomerular filtration and healthy renal physiology.',
            'specialist': 'General Practitioner / Family Physician',
            'urgency_window': 'Standard annual wellness checkup.',
            'tips': [
                'Drink adequate water throughout the day (approx. 2 to 2.5 liters) to support renal waste clearance',
                'Avoid habitual misuse of NSAID painkillers (e.g. ibuprofen); choose safer alternatives when needed',
                'Maintain healthy blood pressure and blood sugar, the two primary safeguards against renal damage',
                'Perform an annual routine urinalysis and basic metabolic panel'
            ],
            'diet_dos': [
                'Stay well-hydrated, consume fresh hydrating vegetables, and season foods with fresh herbs instead of excess salt'
            ],
            'diet_donts': [
                'Avoid excessive table salt and chronic dehydration during intense heat or exercise'
            ],
            'recommended_tests': ['Annual Routine Urinalysis', 'Annual Serum Creatinine Screening']
        }
    },
    'liver_disease': {
        'positive': {
            'is_positive': True,
            'title': 'Hepatic Enzyme & Function Indicators Abnormal',
            'severity': 'High Probability of Hepatic Dysfunction / Inflammation',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Elevated transaminases (ALT/AST), alkaline phosphatase, or bilirubin ratios reflect potential hepatocellular injury, cholestasis, fatty liver changes, or hepatic inflammation.',
            'specialist': 'Consult a Hepatologist / Gastroenterologist',
            'urgency_window': 'Schedule a gastroenterologist/hepatologist visit within 3 to 5 days.',
            'risk_factors': [
                'Elevated Direct and Total Bilirubin indicating impaired hepatic clearance',
                'Elevated ALT (Alamine Aminotransferase) and AST indicating active hepatocyte necrosis',
                'Alkaline Phosphatase elevation suggesting biliary duct involvement or inflammation',
                'Altered Albumin and Albumin-to-Globulin (A/G) ratio indicating compromised protein synthesis',
                'Risk factors including metabolic syndrome, steatosis, viral exposure, or alcohol/toxin intake'
            ],
            'emergency_symptoms': [
                'Yellowing of skin or sclera of the eyes (jaundice) accompanied by dark amber urine and pale stools',
                'Abdominal distension or fluid retention in belly (ascites) and swelling in legs',
                'Vomiting blood or dark black tarry stools (melena - signs of esophageal variceal bleeding)',
                'Acute confusion, marked disorientation, slurred speech, or flapping hand tremors (hepatic encephalopathy)'
            ],
            'recommendations': [
                'Schedule a liver ultrasound or FibroScan to evaluate liver stiffness and steatosis stage',
                'Complete viral hepatitis serology panel (HBsAg for Hepatitis B, Anti-HCV for Hepatitis C)',
                'Strictly avoid 100% of alcoholic beverages and all non-essential hepatotoxic supplements/medications',
                'Review every regular prescription with your physician to ensure liver-safe dosing',
                'Undergo coagulation profile screening (Prothrombin Time / INR) to evaluate synthesis function'
            ],
            'doctor_questions': [
                'What is the underlying cause: metabolic dysfunction-associated steatohepatitis (MASH/NASH), viral, or toxic?',
                'Does my liver imaging show any signs of fibrosis or early portal hypertension?',
                'Are my current medications safe for my liver enzymes, or do dosages need adjustments?',
                'What lifestyle and weight loss targets will best reverse hepatic fat infiltration?'
            ],
            'diet_dos': [
                'Emphasize antioxidant-rich foods: cruciferous vegetables, green tea, black coffee (shown to protect hepatocytes)',
                'Anti-inflammatory Mediterranean diet with abundant omega-3s, artichokes, and fiber',
                'High-fiber plant-based proteins (beans, lentils, tofu) and lean poultry'
            ],
            'diet_donts': [
                'Strictly zero alcohol consumption - even small amounts accelerate ongoing hepatocyte damage',
                'Avoid high-fructose corn syrup, candy, sugary sodas (fructose drives hepatic de novo lipogenesis)',
                'Avoid saturated fats, fried foods, raw or undercooked shellfish (risk of Vibrio vulnificus)'
            ],
            'recommended_tests': ['Comprehensive Liver Function Panel (LFT)', 'Liver Ultrasound / FibroScan', 'Hepatitis B & C Serology', 'Coagulation PT/INR', 'Serum Ferritin']
        },
        'negative': {
            'is_positive': False,
            'title': 'Hepatic Function Within Normal Range',
            'severity': 'Low Risk Detected - Healthy Liver Profile',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Serum bilirubin, alkaline phosphatase, transaminases, and protein synthesis parameters are balanced and indicative of normal hepatic metabolic function.',
            'specialist': 'Primary Care Physician',
            'urgency_window': 'Routine annual wellness screening.',
            'tips': [
                'Maintain a healthy weight to prevent metabolic liver infiltration and steatosis',
                'Avoid excessive or binge alcohol consumption to safeguard liver longevity',
                'Ensure Hepatitis A and B vaccinations are up-to-date',
                'Always use prescription and over-the-counter medications only according to directions'
            ],
            'diet_dos': [
                'Stay hydrated, eat fresh seasonal vegetables, and enjoy moderate black coffee for hepatic health'
            ],
            'diet_donts': [
                'Avoid heavy alcohol consumption, excessive fried foods, and untested herbal supplements'
            ],
            'recommended_tests': ['Annual Routine Liver Function Screening']
        }
    },
    'breast_cancer': {
        'malignant': {
            'is_positive': True,
            'title': 'Cellular Metrics Consistent with Malignancy',
            'severity': 'High Priority - Immediate Oncology Referral Required',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'AI feature vector analysis of cellular nucleus morphology (mean radius, texture irregularity, perimeter distortion, area expansion, and edge smoothness) matches characteristics of malignant breast neoplasms.',
            'specialist': 'Consult a Surgical Oncologist & Breast Oncology Specialist',
            'urgency_window': 'Urgent diagnostic confirmation within 24 to 48 hours.',
            'risk_factors': [
                'Increased nuclear mean radius and enlarged cellular area indicating rapid mitotic proliferation',
                'Nuclear border irregularity, high texture variance, and abnormal perimeter ratios',
                'Loss of smooth cellular boundary architecture typical of invasive neoplastic transformation',
                'Associated clinical factors: palpable lump, family history (BRCA1/BRCA2), or prior abnormal imaging'
            ],
            'emergency_symptoms': [
                'Hard, non-tender, immovable solitary breast mass or axillary lymph node enlargement',
                'Skin changes: peau d\'orange (orange-peel skin dimpling), breast skin retraction, or ulceration',
                'Spontaneous serosanguinous (bloody or clear pink) nipple discharge from a single duct',
                'Inverted nipple or newly developed erythema/warmth across the breast tissue'
            ],
            'recommendations': [
                'Consult an oncology center immediately for confirmatory clinical breast examination',
                'Schedule a Diagnostic Digital Bilateral Mammogram and high-resolution Breast Ultrasound',
                'Undergo a Core Needle Biopsy (CNB) of the suspicious lesion with histopathological review',
                'Request immunohistochemical staining (ER, PR, HER2-neu, and Ki-67 proliferation index)',
                'Prepare all prior imaging disks and clinical notes for the multidisciplinary tumor board review'
            ],
            'doctor_questions': [
                'What is the recommended biopsy method (ultrasound-guided core biopsy or stereotactic)?',
                'Do you recommend a Breast MRI to evaluate lesion multicentricity or contralateral tissue?',
                'Should I consult a genetic counselor for BRCA1, BRCA2, or multi-gene panel testing?',
                'What is the staging and anticipated timeline for treatment planning?'
            ],
            'diet_dos': [
                'Nutrient-dense whole-food diet: cruciferous vegetables (rich in sulforaphane), berries, flaxseed',
                'Adequate lean protein to maintain immune reserves and muscle mass during upcoming clinical workup',
                'Plant-based anti-inflammatory foods and hydration'
            ],
            'diet_donts': [
                'Strictly avoid alcohol consumption (alcohol increases circulating estrogens and oncogenic risk)',
                'Avoid ultra-processed meats, trans fats, and excess refined sugars',
                'Do not begin untested alternative supplements without oncologist clearance'
            ],
            'recommended_tests': ['Diagnostic Digital Mammogram', 'Breast Ultrasound', 'Image-Guided Core Needle Biopsy', 'Receptor Status (ER/PR/HER2)', 'Breast MRI']
        },
        'benign': {
            'is_positive': False,
            'title': 'Cellular Metrics Consistent with Benign Tissue',
            'severity': 'Low Risk Detected - Non-Malignant Characteristics',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'The nuclear dimensions, smoothness, and texture parameters align with benign, non-cancerous cellular structures (such as fibroadenoma or normal glandular tissue).',
            'specialist': 'Gynecologist / Women\'s Health Specialist',
            'urgency_window': 'Continue standard age-appropriate breast screening schedule.',
            'tips': [
                'Perform monthly breast self-examinations to stay familiar with your normal tissue texture',
                'Follow clinical guidelines for annual or biennial screening mammography (age 40+ or per doctor advice)',
                'Promptly report any new, persistent, or progressive palpable lumps to your physician',
                'Maintain a healthy body weight and active lifestyle'
            ],
            'diet_dos': [
                'Eat balanced, fiber-rich whole foods, antioxidant-rich fruits, and leafy greens'
            ],
            'diet_donts': [
                'Limit alcohol consumption and avoid smoking'
            ],
            'recommended_tests': ['Routine Screening Mammogram (as recommended by age)', 'Routine Annual Clinical Breast Exam']
        }
    },
    'malaria': {
        'infected': {
            'is_positive': True,
            'title': 'Parasitized Erythrocytes Detected (Malaria Positive)',
            'severity': 'Acute Parasitic Infection - Prompt Medical Treatment Mandated',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Deep convolutional neural network image analysis of the Giemsa-stained thin blood smear detected intracellular trophozoite or ring-form inclusions consistent with Plasmodium parasite invasion.',
            'specialist': 'Consult an Infectious Disease Specialist / Emergency Physician',
            'urgency_window': 'Seek immediate medical evaluation today (within 6 to 12 hours).',
            'risk_factors': [
                'Recent travel to or residence in malaria-endemic tropical/subtropical regions',
                'Exposure to Anopheles mosquito bites without chemoprophylaxis or bed nets',
                'Immunosuppression, pregnancy, or lack of prior acquired immunity',
                'Delayed diagnosis risking progression to severe falciparum malaria complications'
            ],
            'emergency_symptoms': [
                'Paroxysmal shaking chills (rigors) followed by high spiking fever (103-105°F) and drenching sweats',
                'Altered mental status, confusion, seizures, or unresponsiveness (Cerebral Malaria warning!)',
                'Severe dark/black tea-colored urine (Blackwater fever due to massive intravascular hemolysis)',
                'Severe anemia, jaundice, persistent vomiting, or respiratory distress/acidotic breathing'
            ],
            'recommendations': [
                'Go to a clinic or hospital emergency room immediately for definitive blood smear confirmation and parasite density quantification',
                'Initiate prescribed Antimalarial therapy immediately (such as Artemisinin-based Combination Therapy - ACT)',
                'Maintain vigorous oral hydration with electrolyte solutions to support renal perfusion',
                'Do not discontinue antimalarial medication early; complete the exact full prescribed course',
                'Monitor for signs of hypoglycemia and severe hemolytic anemia'
            ],
            'doctor_questions': [
                'Which Plasmodium species is present (Plasmodium falciparum, vivax, ovale, or malariae)?',
                'What is the quantitative parasite count / percentage of infected red blood cells?',
                'If P. vivax or P. ovale, will Primaquine therapy be needed to eradicate dormant liver hypnozoites (after G6PD testing)?',
                'Do my platelet counts and hemoglobin levels require close in-hospital monitoring?'
            ],
            'diet_dos': [
                'High-electrolyte fluids: coconut water, oral rehydration salts (ORS), clear broths to replace sweat losses',
                'Easily digestible, nutrient-dense soft foods: rice congee, boiled potatoes, bananas, and yogurt',
                'Iron and vitamin C-rich foods during recovery to assist erythrocyte replenishment'
            ],
            'diet_donts': [
                'Avoid heavy, greasy, fried, or spicy foods that irritate a fever-stressed gastrointestinal tract',
                'Avoid caffeine, alcohol, and unpasteurized drinks',
                'Do not take unverified herbal remedies in place of verified antimalarial medication'
            ],
            'recommended_tests': ['Thick and Thin Blood Smears with Parasite Count', 'Malaria Rapid Diagnostic Test (RDT)', 'Complete Blood Count (CBC) with Platelets', 'Serum Bilirubin & Liver Panel', 'G6PD Enzyme Assay']
        },
        'uninfected': {
            'is_positive': False,
            'title': 'No Intra-Erythrocytic Parasites Detected',
            'severity': 'Negative for Malaria Parasites in Sample',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Deep learning vision analysis found clean, normal erythrocyte morphology with no identifiable Plasmodium ring stages, schizonts, or trophozoites in the submitted blood smear image.',
            'specialist': 'General Practitioner / Travel Medicine Physician',
            'urgency_window': 'If active unexplained fever persists, follow up for repeat blood smear.',
            'tips': [
                'If you have an active fever after tropical travel, note that repeat blood smears over 48 hours may be needed as parasite levels fluctuate',
                'Continue mosquito bite prevention: DEET-based repellents, permethrin-treated clothing, bed nets',
                'Consider prescribed antimalarial prophylaxis if currently traveling in high-transmission areas',
                'Seek prompt medical evaluation if high fevers or rigors reoccur'
            ],
            'diet_dos': [
                'Maintain regular hydration, balanced nutrition, and adequate rest'
            ],
            'diet_donts': [
                'Avoid unprotected exposure to mosquitoes during dusk-to-dawn peak biting hours'
            ],
            'recommended_tests': ['Repeat Peripheral Blood Smear in 24-48 hours if febrile symptoms persist']
        }
    },
    'pneumonia': {
        'positive': {
            'is_positive': True,
            'title': 'Pulmonary Infiltrates / Consolidation Detected',
            'severity': 'Acute Lower Respiratory Infection - Clinical Action Required',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Deep neural network chest radiograph visual analyzer detected radiographic opacification, alveolar consolidation, or interstitial infiltrates characteristic of bacterial or viral pneumonia.',
            'specialist': 'Consult a Pulmonologist / Respiratory Physician or Visit Urgent Care',
            'urgency_window': 'Obtain medical evaluation today (within 12 to 24 hours).',
            'risk_factors': [
                'Airspace consolidation or patchy opacity obscuring normal lung parenchyma on X-ray',
                'Recent viral upper respiratory infection (Influenza, RSV, COVID-19) predisposing to secondary pneumonia',
                'Age > 65 or underlying comorbidities (COPD, asthma, diabetes, heart failure, immunocompromise)',
                'History of smoking, vaping, or environmental pollutant inhalation'
            ],
            'emergency_symptoms': [
                'Severe shortness of breath or rapid labored breathing even while resting',
                'Pulse oximeter reading below 92% SpO2 (hypoxemia!) or blue/gray discoloration of lips/fingernails (cyanosis)',
                'Sharp stabbing pleuritic chest pain exacerbated by deep breathing or coughing',
                'Confusion, delirium, or severe lethargy, especially in older adults'
            ],
            'recommendations': [
                'Seek immediate clinical consultation for chest auscultation (stethoscope crackles/rhonchi evaluation)',
                'Have your blood oxygen saturation (SpO2) and respiratory rate measured',
                'Obtain sputum culture and Complete Blood Count (CBC) with differential to distinguish bacterial vs viral etiology',
                'Take all prescribed antibiotics or antivirals exactly on schedule; do not miss or discontinue doses early',
                'Practice deep breathing exercises or use an incentive spirometer to prevent alveolar collapse (atelectasis)'
            ],
            'doctor_questions': [
                'Is my pneumonia radiographic pattern bacterial (lobar) or viral/atypical (interstitial)?',
                'What is my CURB-65 or Pneumonia Severity Index (PSI) score, and is outpatient management safe for me?',
                'Do I require supplemental oxygen or nebulizer bronchodilator therapy?',
                'When should I schedule a follow-up chest radiograph to confirm complete resolution of infiltrates?'
            ],
            'diet_dos': [
                'Continuous warm hydration: broths, herbal teas with honey, warm water to thin mucus and ease expectoration',
                'Anti-inflammatory foods: garlic, turmeric, citrus fruits rich in Vitamin C, and clean proteins',
                'Small, frequent nutrient-dense meals that do not demand heavy respiratory effort to digest'
            ],
            'diet_donts': [
                'Strictly avoid active cigarette smoking, vaping, and secondhand smoke exposure',
                'Avoid cold dairy or ultra-thick sweet drinks if they worsen mucus sensation',
                'Avoid alcohol which impairs respiratory immune defense and dehydrates bronchial mucosa'
            ],
            'recommended_tests': ['Official Radiologist Chest X-Ray Review', 'Pulse Oximetry / Arterial Blood Gas', 'Complete Blood Count (CBC)', 'Sputum Gram Stain & Culture', 'Influenza & Respiratory Viral Panel']
        },
        'negative': {
            'is_positive': False,
            'title': 'Clear Lung Fields - No Consolidation Detected',
            'severity': 'Low Risk Detected - Clear Chest Radiograph',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Deep learning radiograph visual inspection shows clear bilateral lung fields, sharp costophrenic angles, and normal bronchovascular markings without evidence of acute pneumonia consolidation.',
            'specialist': 'Primary Care Physician / General Practitioner',
            'urgency_window': 'If cough or fever persists, consult doctor for non-pneumonia conditions.',
            'tips': [
                'Maintain respiratory hygiene: regular hand washing and avoiding close contact with sick individuals',
                'Stay current with seasonal respiratory immunizations (Flu vaccine, Pneumococcal conjugate vaccine, COVID booster)',
                'Protect your lungs by staying in smoke-free environments and using masks during air quality alerts',
                'If symptoms like fever or persistent cough develop, consult a physician for clinical assessment'
            ],
            'diet_dos': [
                'Maintain good daily hydration, colorful antioxidant-rich vegetables, and clean whole foods'
            ],
            'diet_donts': [
                'Avoid tobacco products and occupational inhalant exposure'
            ],
            'recommended_tests': ['Routine Clinical Respiratory Auscultation as needed']
        }
    },
    'thyroid': {
        'positive': {
            'is_positive': True,
            'title': 'Serum Thyroid Dysfunction Detected (Hypothyroidism Marker)',
            'severity': 'Moderate Clinical Priority - Endocrine Follow-up Indicated',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Laboratory biochemical panel analysis identified elevated serum TSH accompanied by suppressed or borderline free thyroxine (FT4/FTI) parameters, characteristic of primary or subclinical hypothyroidism.',
            'specialist': 'Board-Certified Endocrinologist & Thyroid Specialist',
            'urgency_window': 'Schedule clinical endocrine consultation within 7 to 10 days.',
            'risk_factors': [
                'Elevated Serum Thyroid-Stimulating Hormone (TSH > 4.5 mIU/L)',
                'Decreased Free Thyroxine Index (FTI < 85) or Total Thyroxine (TT4 < 60 nmol/L)',
                'Subnormal serum Triiodothyronine (T3 < 1.2 nmol/L)',
                'Prior history of thyroiditis, auto-antibodies, or thyroid surgery'
            ],
            'emergency_symptoms': [
                'Severe hypothermia, profound lethargy, confusion, or periorbital edema (Myxedema crisis)',
                'Severe bradycardia (heart rate < 45 bpm) or hemodynamic instability',
                'Acute onset of hoarseness, dysphagia, or rapidly enlarging anterior neck mass'
            ],
            'recommendations': [
                'Confirm results with a repeat venous Thyroid Panel (Serum TSH, Free T4, and Free T3)',
                'Test serum Anti-Thyroid Peroxidase (Anti-TPO) and Anti-Thyroglobulin antibodies to screen for Hashimoto thyroiditis',
                'Undergo high-resolution Thyroid Ultrasound if palpable goiter or nodules are present',
                'Consult an endocrinologist regarding appropriate Levothyroxine replacement titration'
            ],
            'doctor_questions': [
                'Does this panel reflect subclinical hypothyroidism or overt clinical thyroid failure?',
                'Should an autoimmune antibody panel (Anti-TPO / Anti-TG) be performed?',
                'Is daily Levothyroxine sodium therapy recommended at this stage?',
                'At what frequency should TSH levels be rechecked to monitor therapeutic titration?'
            ],
            'diet_dos': [
                'Incorporate adequate dietary iodine sources (iodized salt, sea vegetables, eggs, dairy)',
                'Consume selenium-rich foods (Brazil nuts, sunflower seeds, fish) to support deiodinase enzyme conversion',
                'Include zinc-rich proteins (lean poultry, pumpkin seeds, lentils) for thyroid hormone synthesis'
            ],
            'diet_donts': [
                'Avoid consuming raw cruciferous vegetables (broccoli, cabbage, kale) in large quantities without cooking',
                'Avoid taking iron or calcium supplements within 4 hours of thyroid medications',
                'Limit ultra-processed soy isolates which can interfere with thyroid hormone uptake'
            ],
            'recommended_tests': ['Repeat Serum TSH', 'Free T4 (FT4)', 'Free T3 (FT3)', 'Anti-TPO Antibodies', 'High-Resolution Thyroid Ultrasound']
        },
        'negative': {
            'is_positive': False,
            'title': 'Serum Thyroid Analytes Within Physiological Limits',
            'severity': 'Optimal Endocrine Profile - Euthyroid Status',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Serum Thyroid-Stimulating Hormone (TSH), Total Thyroxine (TT4), and Free Thyroxine Index (FTI) values fall within recognized standard clinical laboratory reference intervals.',
            'specialist': 'Primary Care Physician / General Practitioner',
            'urgency_window': 'Routine annual wellness laboratory screening.',
            'tips': [
                'Maintain a balanced, nutrient-dense diet supporting endocrine homeostasis',
                'Stay active and get 7 to 8 hours of restorative sleep nightly to regulate hypothalamic-pituitary-thyroid axis',
                'Perform routine preventive wellness screenings if constitutional fatigue develops'
            ],
            'diet_dos': [
                'Balanced diet with adequate dietary iodine and micronutrients'
            ],
            'diet_donts': [
                'Avoid excessive iodine megadoses from unverified kelp supplements'
            ],
            'recommended_tests': ['Routine Annual Wellness Chemistry Panel']
        }
    },
    'diabetic_retinopathy': {
        'positive': {
            'is_positive': True,
            'title': 'Diabetic Retinopathy Signs Detected',
            'severity': 'Moderate-to-High Ophthalmic Priority',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Fundus image analysis identified retinal microvascular patterns (microaneurysms, hemorrhages, or exudative changes) consistent with diabetic retinopathy.',
            'specialist': 'Ophthalmologist / Vitreoretinal Specialist',
            'urgency_window': 'Schedule dilated fundus examination within 7 to 14 days.',
            'recommended_tests': ['Dilated Slit-Lamp Fundus Exam', 'Optical Coherence Tomography (OCT)', 'HbA1c & Blood Pressure Panel']
        },
        'negative': {
            'is_positive': False,
            'title': 'Healthy Retinal Fundus Profile',
            'severity': 'Low Risk - No Retinopathy Detected',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'No significant microaneurysms, retinal hemorrhages, or neovascular changes detected on screening fundus photography.',
            'specialist': 'Primary Care Physician / Optometrist',
            'urgency_window': 'Continue annual dilated retinal screening.',
            'recommended_tests': ['Annual Retinal Screening', 'Routine HbA1c']
        }
    },
    'melanoma': {
        'positive': {
            'is_positive': True,
            'title': 'Suspicious Melanocytic Lesion Detected',
            'severity': 'High Dermatologic Triage Priority',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Dermoscopic image analysis detected pigment asymmetry, border irregularity, or color variegation suspicious for cutaneous melanoma.',
            'specialist': 'Board-Certified Dermatologist / Surgical Oncologist',
            'urgency_window': 'Schedule in-person dermoscopy and excisional biopsy evaluation within 7 days.',
            'recommended_tests': ['Digital Dermoscopy', 'Excisional Skin Biopsy', 'Full-Body Skin Exam']
        },
        'negative': {
            'is_positive': False,
            'title': 'Low Melanoma Risk (Benign Pattern)',
            'severity': 'Low Risk - Benign Lesion Morphology',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Dermoscopic features align with benign pigmented nevus or keratosis; continue routine ABCDE self-monitoring.',
            'specialist': 'Dermatologist / Primary Care Physician',
            'urgency_window': 'Routine annual skin surveillance or earlier if lesion changes.',
            'recommended_tests': ['Annual Full-Body Skin Check']
        }
    },
    'tuberculosis': {
        'positive': {
            'is_positive': True,
            'title': 'Pulmonary Tuberculosis Pattern Detected',
            'severity': 'High Infectious Disease & Pulmonary Priority',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Chest radiograph analysis detected apical infiltration, nodular opacities, or cavitary patterns suggestive of pulmonary tuberculosis.',
            'specialist': 'Pulmonologist / Infectious Disease Specialist',
            'urgency_window': 'Seek prompt medical isolation guidance and sputum testing within 24 hours.',
            'recommended_tests': ['Sputum AFB Smear & Culture', 'GeneXpert MTB/RIF Assay', 'Official Radiologist CXR Read']
        },
        'negative': {
            'is_positive': False,
            'title': 'No Active Pulmonary Tuberculosis Detected',
            'severity': 'Low TB Risk on Chest Radiograph',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'No characteristic cavitary or apical tuberculosis infiltrates detected on chest radiograph screening.',
            'specialist': 'Primary Care Physician / Pulmonologist',
            'urgency_window': 'If chronic cough or night sweats persist, consult a physician.',
            'recommended_tests': ['Clinical Respiratory Follow-up as needed']
        }
    },
    'anemia': {
        'positive': {
            'is_positive': True,
            'title': 'Hematologic Anemia Indicators Detected',
            'severity': 'Clinical Hematology Follow-up Indicated',
            'badge': 'ATTENTION REQUIRED',
            'status_color': 'danger',
            'description': 'Complete Blood Count (CBC) hemoglobin and red cell indices (MCV, MCH, MCHC) indicate likely hematologic anemia.',
            'specialist': 'Hematologist / Internal Medicine Physician',
            'urgency_window': 'Schedule physician review and iron/B12/folate studies within 3 to 7 days.',
            'recommended_tests': ['Serum Ferritin & Iron Panel', 'Vitamin B12 & Folate', 'Reticulocyte Count', 'Peripheral Blood Smear']
        },
        'negative': {
            'is_positive': False,
            'title': 'Normal Hematologic CBC Profile',
            'severity': 'Optimal Erythrocyte & Hemoglobin Indices',
            'badge': 'OPTIMAL HEALTH',
            'status_color': 'safe',
            'description': 'Hemoglobin and red blood cell indices (MCH, MCHC, MCV) fall within non-anemic reference ranges.',
            'specialist': 'Primary Care Physician',
            'urgency_window': 'Routine annual wellness CBC screening.',
            'recommended_tests': ['Routine Annual CBC']
        }
    },
    'arrhythmia': {
        'positive': {
            'is_positive': True,
            'title': 'Cardiac Arrhythmia / Ectopic Ventricular Activity Detected',
            'severity': 'High Clinical Priority - Cardiology Evaluation Advised',
            'badge': 'ARRHYTHMIA DETECTED',
            'status_color': 'danger',
            'description': 'Computerized digital biosignal analysis of single-lead ECG telemetry detected Premature Ventricular Contractions (PVCs) or ectopic rhythm disturbance with abnormal R-R interval coupling and altered QRS morphology.',
            'specialist': 'Cardiologist & Cardiac Electrophysiologist',
            'urgency_window': 'Schedule formal diagnostic cardiology appointment within 24 to 48 hours.',
            'risk_factors': [
                'Premature ectopic ventricular depolarizations (PVCs)',
                'Marked R-R interval variability and prematurity index',
                'Altered QRS complex width and elevated morphological skewness',
                'Underlying ischemic heart disease, electrolyte imbalance, or autonomic dysregulation'
            ],
            'emergency_symptoms': [
                'Sustained palpitations accompanied by dizziness, near-syncope, or loss of consciousness',
                'Acute onset of chest pressure, squeezing pain, or diaphoresis (cold sweats)',
                'Severe sudden dyspnea (shortness of breath) or acute confusion'
            ],
            'recommendations': [
                'Obtain a comprehensive standard clinical 12-lead Electrocardiogram (ECG)',
                'Wear a 24-48 hour ambulatory continuous Holter ECG monitor to quantify total ectopic burden',
                'Check basic serum metabolic panel for electrolyte anomalies (Serum Potassium, Magnesium, Calcium)',
                'Undergo a 2D Doppler Echocardiogram to evaluate left ventricular ejection fraction and structural heart health'
            ],
            'doctor_questions': [
                'What is my 24-hour total ventricular premature contraction burden percentage?',
                'Is there evidence of structural or ischemic substrate predisposing to arrhythmia?',
                'Are antiarrhythmic pharmacotherapies or catheter ablation indicated?',
                'Should I avoid specific triggers like caffeine, decongestants, or strenuous athletic exertion?'
            ],
            'diet_dos': [
                'Maintain optimal hydration and consume electrolyte-rich foods (bananas, spinach, sweet potatoes, coconut water)',
                'Incorporate magnesium-rich foods (pumpkin seeds, almonds, dark leafy greens, whole grains)',
                'Practice daily vagal tone optimization techniques (mindful breathing, meditation, stress management)'
            ],
            'diet_donts': [
                'Avoid high doses of caffeine, pre-workout supplements, and energy drinks containing taurine/guarana',
                'Strictly avoid recreational stimulants, excessive alcohol, and tobacco/nicotine products',
                'Avoid OTC decongestants containing pseudoephedrine or phenylephrine without doctor approval'
            ],
            'recommended_tests': ['12-Lead Diagnostic ECG', '24-Hour Ambulatory Holter Monitor', '2D Doppler Echocardiogram', 'Serum Potassium & Magnesium Panel', 'Exercise Stress ECG']
        },
        'negative': {
            'is_positive': False,
            'title': 'Regular Sinus Rhythm - No Ectopic Beats Detected',
            'severity': 'Normal Rhythm - Stable Physiological Electrophysiology',
            'badge': 'NORMAL SINUS RHYTHM',
            'status_color': 'safe',
            'description': 'Surface ECG biosignal evaluation demonstrates regular P-QRS-T complexes, uniform R-R intervals, and absence of significant ectopic or premature ventricular depolarizations during the recorded window.',
            'specialist': 'Primary Care Physician / Preventive Cardiologist',
            'urgency_window': 'Routine annual cardiovascular checkup.',
            'tips': [
                'Continue regular cardiovascular aerobic conditioning (150 minutes weekly)',
                'Manage lifestyle stress and maintain balanced electrolyte hydration',
                'If symptoms such as sudden fluttering or dizzy spells occur, request an on-demand rhythm strip'
            ],
            'diet_dos': [
                'Heart-healthy balanced diet with plenty of water and natural dietary electrolytes'
            ],
            'diet_donts': [
                'Avoid excessive consumption of energy drinks or high-stimulant dietary supplements'
            ],
            'recommended_tests': ['Routine Annual Wellness Physical & Resting ECG Checkup']
        }
    }
}

# ============================================================================
# GOOGLE AUTHENTICATION & USER MANAGEMENT ROUTES
# ============================================================================

def enforce_diagnosis_gate(route_name: str):
    """Enforces authentication gate on diagnosis screening if configured."""
    from utils.google_auth_service import is_diagnosis_auth_required, is_user_authenticated
    if is_diagnosis_auth_required() and not is_user_authenticated():
        if app.config.get('TESTING') and not app.config.get('ENFORCE_TESTING_AUTH'):
            return None
        return redirect(url_for('auth_login', next=request.path, error='unauthorized'))
    return None

@app.route('/login', methods=['GET'])
def auth_login():
    """Renders the Google & Supabase Sign-In gateway or redirects if already authenticated."""
    from utils.google_auth_service import (
        is_user_authenticated, sanitize_redirect_url,
        is_google_oauth_configured, get_google_client_id
    )
    from utils.supabase_service import get_supabase_config, is_supabase_configured
    next_url = sanitize_redirect_url(request.args.get('next'), '/')
    if is_user_authenticated():
        return redirect(next_url)
    return render_template(
        'login.html',
        google_client_id=get_google_client_id(),
        is_configured=is_google_oauth_configured(),
        supabase_config=get_supabase_config(),
        is_supabase_configured=is_supabase_configured(),
        next_url=next_url,
        error=request.args.get('error')
    )

@app.route('/auth/google', methods=['GET'])
def auth_google():
    """Initiates Google OAuth 2.0 flow via Supabase Auth (preferred) or direct Google OAuth."""
    from utils.supabase_service import is_supabase_configured
    from utils.google_auth_service import (
        is_google_oauth_configured, generate_oauth_state,
        build_google_auth_url, sanitize_redirect_url
    )
    next_url = sanitize_redirect_url(request.args.get('next'), '/')
    if is_supabase_configured():
        return redirect(url_for('auth_supabase_google', next=next_url))
    if not is_google_oauth_configured():
        return redirect(url_for('auth_login', error='google_auth_pending'))
    
    state = generate_oauth_state()
    session['_oauth_state'] = state
    session['_oauth_next'] = next_url
    session.modified = True
    
    auth_url = build_google_auth_url(state=state)
    return redirect(auth_url)

@app.route('/auth/google/callback', methods=['GET'])
def auth_google_callback():
    """Handles Google OAuth 2.0 authorization code redirect, validates ID token, logs user in."""
    from utils.google_auth_service import (
        exchange_code_for_tokens, verify_google_id_token,
        sanitize_user_profile, login_user, sanitize_redirect_url
    )
    # Check for cancellation or error returned by Google
    if request.args.get('error'):
        app.logger.info(f"Google OAuth cancelled by user: {request.args.get('error')}")
        return redirect(url_for('auth_login', error='cancelled'))
    
    # Verify state CSRF protection
    received_state = request.args.get('state')
    expected_state = session.pop('_oauth_state', None)
    if not expected_state or not received_state or not secrets.compare_digest(received_state, expected_state):
        app.logger.warning("Google OAuth state mismatch detected.")
        return redirect(url_for('auth_login', error='state_mismatch'))
    
    code = request.args.get('code')
    if not code:
        return redirect(url_for('auth_login', error='missing_code'))
    
    token_data, err = exchange_code_for_tokens(code)
    if err or not token_data or 'id_token' not in token_data:
        app.logger.warning(f"Google token exchange failed: {err}")
        return redirect(url_for('auth_login', error=err or 'Token exchange failed.'))
    
    id_info, err = verify_google_id_token(token_data['id_token'])
    if err or not id_info:
        app.logger.warning(f"Google ID token verification failed: {err}")
        return redirect(url_for('auth_login', error=err or 'Invalid Google ID token.'))
    
    user_profile = sanitize_user_profile(id_info)
    login_user(user_profile)
    app.logger.info(f"User {user_profile.get('email')} signed in successfully via Google OAuth.")
    
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = request.headers.get('User-Agent', '')

    # Synchronize user account and login session to Supabase PostgreSQL
    try:
        from utils.supabase_service import store_user_in_supabase
        store_user_in_supabase(user_profile, client_ip, user_agent, login_method="Google OAuth 2.0 (OpenID Connect)")
    except Exception as e:
        app.logger.warning(f"Failed to record Google OAuth login to Supabase: {e}")

    try:
        from utils.auth_audit import record_user_login
        record_user_login(
            email=user_profile.get('email', ''),
            name=user_profile.get('name', ''),
            role='patient',
            provider='google',
            login_method='Google OAuth 2.0 (OpenID Connect)',
            google_id=user_profile.get('google_id', ''),
            picture=user_profile.get('picture', ''),
            given_name=user_profile.get('given_name', ''),
            family_name=user_profile.get('family_name', ''),
            ip_address=client_ip,
            user_agent=user_agent,
            status='SUCCESS'
        )
    except Exception as e:
        app.logger.warning(f"Failed to record OAuth login audit: {e}")
    
    next_url = session.pop('_oauth_next', '/')
    return redirect(sanitize_redirect_url(next_url, '/'))

@app.route('/auth/google/verify-token', methods=['POST'])
def auth_google_verify_token():
    """Validates Google ID Token received from Google Identity Services (GIS) One Tap / Button."""
    from utils.google_auth_service import (
        verify_google_id_token, sanitize_user_profile,
        login_user, sanitize_redirect_url
    )
    data = request.get_json(silent=True) or {}
    credential = data.get('credential', '').strip()
    if not credential:
        return jsonify({'success': False, 'error': 'Google credential token is missing.'}), 400
    
    id_info, err = verify_google_id_token(credential)
    if err or not id_info:
        return jsonify({'success': False, 'error': err or 'Invalid Google ID token.'}), 401
    
    user_profile = sanitize_user_profile(id_info)
    login_user(user_profile)
    next_url = sanitize_redirect_url(data.get('next'), '/')
    app.logger.info(f"User {user_profile.get('email')} authenticated via Google GIS One Tap.")
    
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = request.headers.get('User-Agent', '')

    # Synchronize user account and login session to Supabase PostgreSQL
    try:
        from utils.supabase_service import store_user_in_supabase
        store_user_in_supabase(user_profile, client_ip, user_agent, login_method="Google Identity Services (One Tap)")
    except Exception as e:
        app.logger.warning(f"Failed to record GIS login to Supabase: {e}")

    try:
        from utils.auth_audit import record_user_login
        record_user_login(
            email=user_profile.get('email', ''),
            name=user_profile.get('name', ''),
            role='patient',
            provider='google_one_tap',
            login_method='Google Identity Services (One Tap)',
            google_id=user_profile.get('google_id', ''),
            picture=user_profile.get('picture', ''),
            given_name=user_profile.get('given_name', ''),
            family_name=user_profile.get('family_name', ''),
            ip_address=client_ip,
            user_agent=user_agent,
            status='SUCCESS'
        )
    except Exception as e:
        app.logger.warning(f"Failed to record GIS login audit: {e}")
    return jsonify({
        'success': True,
        'redirect_url': next_url,
        'user': user_profile
    })

@app.route('/auth/supabase/google', methods=['GET'])
def auth_supabase_google():
    """Initiates Google OAuth 2.0 via Supabase Auth using server-side PKCE (S256)."""
    from utils.supabase_service import (
        is_supabase_configured, generate_pkce_pair, build_supabase_google_oauth_url
    )
    from utils.google_auth_service import sanitize_redirect_url

    if not is_supabase_configured():
        return redirect(url_for('auth_login', error='supabase_auth_pending'))

    verifier, challenge = generate_pkce_pair()
    session['_sb_pkce_verifier'] = verifier
    session['_oauth_next'] = sanitize_redirect_url(request.args.get('next'), '/')
    session.modified = True

    base_url = os.environ.get('PUBLIC_BASE_URL', '').strip().rstrip('/')
    callback_url = f"{base_url}/auth/supabase/callback" if base_url else url_for('auth_supabase_callback', _external=True)
    auth_url = build_supabase_google_oauth_url(redirect_to=callback_url, code_challenge=challenge)
    if not auth_url:
        return redirect(url_for('auth_login', error='supabase_auth_pending'))
    return redirect(auth_url)


@app.route('/auth/supabase/callback', methods=['GET'])
def auth_supabase_callback():
    """Handles Supabase Google OAuth PKCE callback, validates token server-side, creates HttpOnly session."""
    from utils.supabase_service import (
        exchange_supabase_oauth_code, verify_supabase_access_token, store_user_in_supabase
    )
    from utils.google_auth_service import login_user, sanitize_redirect_url
    from utils.auth_audit import record_user_login

    if request.args.get('error'):
        return redirect(url_for('auth_login', error='cancelled'))

    auth_code = (request.args.get('code') or '').strip()
    code_verifier = session.pop('_sb_pkce_verifier', None)
    if not auth_code or not code_verifier:
        return redirect(url_for('auth_login', error='missing_code'))

    token_data, err = exchange_supabase_oauth_code(auth_code, code_verifier)
    if err or not token_data:
        return redirect(url_for('auth_login', error=err or 'supabase_exchange_failed'))

    verified_claims, err = verify_supabase_access_token(token_data.get('access_token', ''))
    if err or not verified_claims:
        return redirect(url_for('auth_login', error=err or 'Invalid Supabase session token.'))

    email = verified_claims['email']
    name = verified_claims['name']
    uid = verified_claims['uid']
    picture = verified_claims.get('picture', '')

    user_profile = {
        'uid': uid,
        'google_id': uid,
        'email': email,
        'email_verified': bool(verified_claims.get('email_verified', True)),
        'name': name,
        'given_name': name.split(' ')[0],
        'family_name': ' '.join(name.split(' ')[1:]) if ' ' in name else '',
        'picture': picture,
        'provider': 'supabase_google',
        'authenticated_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
        'session_ref': secrets.token_hex(8),
    }

    login_user(user_profile)
    # Keep refresh token only inside server-signed HttpOnly Flask session cookie (never localStorage)
    if token_data.get('refresh_token'):
        session['_sb_refresh_token'] = token_data['refresh_token']

    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = request.headers.get('User-Agent', '')

    try:
        store_user_in_supabase(user_profile, client_ip, user_agent, login_method='Supabase Google OAuth (PKCE)')
    except Exception as e:
        app.logger.warning(f"Supabase profile sync notice: {e}")

    try:
        record_user_login(
            email=email,
            name=name,
            role='patient',
            provider='supabase_google',
            login_method='Supabase Google OAuth (PKCE)',
            google_id=uid,
            picture=picture,
            ip_address=client_ip,
            user_agent=user_agent,
            status='SUCCESS',
        )
    except Exception as e:
        app.logger.warning(f"Local audit log notice: {e}")

    next_url = session.pop('_oauth_next', '/')
    return redirect(sanitize_redirect_url(next_url, '/'))


@app.route('/auth/supabase/verify-token', methods=['POST'])
def auth_supabase_verify_token():
    """
    Validates a Supabase JWT access token server-side via Supabase Auth (/auth/v1/user),
    establishes an authenticated HttpOnly Flask session, and syncs profile to PostgreSQL & SQLite.
    Never trusts browser-supplied user IDs or email claims.
    """
    from utils.supabase_service import verify_supabase_access_token, store_user_in_supabase
    from utils.google_auth_service import login_user, sanitize_redirect_url
    from utils.auth_audit import record_user_login

    data = request.get_json(silent=True) or {}
    access_token = (data.get('access_token') or data.get('credential') or data.get('token') or '').strip()

    if not access_token:
        return jsonify({'success': False, 'error': 'Supabase access token is missing.'}), 400

    verified_claims, err = verify_supabase_access_token(access_token)
    if not verified_claims:
        return jsonify({'success': False, 'error': err or 'Invalid Supabase token.'}), 401

    email = verified_claims['email']
    name = verified_claims['name']
    uid = verified_claims['uid']
    picture = verified_claims.get('picture', '')

    user_profile = {
        'uid': uid,
        'google_id': uid,
        'email': email,
        'email_verified': bool(verified_claims.get('email_verified', True)),
        'name': name,
        'given_name': name.split(' ')[0],
        'family_name': ' '.join(name.split(' ')[1:]) if ' ' in name else '',
        'picture': picture,
        'provider': 'supabase',
        'authenticated_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
        'session_ref': secrets.token_hex(8),
    }

    login_user(user_profile)
    next_url = sanitize_redirect_url(data.get('next'), '/')
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = request.headers.get('User-Agent', '')

    try:
        store_user_in_supabase(user_profile, client_ip, user_agent, login_method="Supabase Auth (Google)")
    except Exception as e:
        app.logger.warning(f"Supabase sync notice: {e}")

    try:
        record_user_login(
            email=email,
            name=name,
            role='patient',
            provider='supabase',
            login_method='Supabase Authentication (Google)',
            google_id=uid,
            picture=picture,
            ip_address=client_ip,
            user_agent=user_agent,
            status='SUCCESS',
        )
    except Exception as e:
        app.logger.warning(f"Local audit log notice: {e}")

    return jsonify({
        'success': True,
        'redirect_url': next_url,
        'user': user_profile,
    })

@app.route('/auth/logout', methods=['GET', 'POST'])
@app.route('/logout', methods=['GET', 'POST'])
def auth_logout():
    """Safely logs out the authenticated user and terminates session (P1-3)."""
    try:
        from utils.google_auth_service import logout_user
        logout_user()
    except Exception:
        pass
    session.clear()
    return redirect(url_for('home', logged_out=1))

@app.route('/dashboard', methods=['GET'])
def dashboard():
    """Personal clinical intelligence dashboard for authenticated users."""
    from utils.google_auth_service import login_required, get_current_user
    @login_required
    def _dashboard_view():
        user = get_current_user()
        last_diagnosis = session.get('last_diagnosis')
        return render_template('dashboard.html', user=user, last_diagnosis=last_diagnosis)
    return _dashboard_view()

@app.route('/api/auth/status', methods=['GET'])
def api_auth_status():
    """Returns authentication state, user identity, and OAuth configuration status."""
    from utils.google_auth_service import (
        get_current_user, is_user_authenticated,
        is_google_oauth_configured, get_google_client_id
    )
    user = get_current_user()
    return jsonify({
        'authenticated': is_user_authenticated(),
        'user': user,
        'is_configured': is_google_oauth_configured(),
        'client_id_present': bool(get_google_client_id())
    })

# ============================================================================
# WEB ROUTES
# ============================================================================

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/features')
def features():
    return render_template('features.html')

@app.route('/privacy-policy')
def privacy_policy():
    """Publicly accessible Privacy Policy (required for Google OAuth consent screen)."""
    return render_template('privacy_policy.html')

@app.route('/hospitals')
@app.route('/favicon.ico')
def favicon():
    return redirect(url_for('static', filename='images/medinova-logo.svg') + '?v=2')


@app.route('/contact')
def contact():
    raw_cond = (request.args.get('condition') or request.args.get('specialty') or '').strip().lower()
    prefill_result = request.args.get('result', '').strip().lower()
    prefill_location = request.args.get('location', '').strip()
    tracking_ref = request.args.get('track', '').strip().upper()

    last_diag = session.get('last_diagnosis') or {}
    pos_list = list(session.get('positive_predictions') or [])

    # Sync latest positive diagnosis from session into positive_predictions list (session-isolated)
    if isinstance(last_diag, dict) and last_diag.get('is_positive') and last_diag.get('route'):
        diag_cond = last_diag['route'].lstrip('/').strip().lower()
        diag_spec = get_specialty_mapping(diag_cond)
        if diag_cond and not any(p.get('condition_id') == diag_spec.get('id', diag_cond) for p in pos_list):
            pos_list.insert(0, {
                'condition_id': diag_spec.get('id', diag_cond),
                'condition_name': last_diag.get('condition') or diag_spec.get('canonical_name', diag_cond),
                'specialty': diag_spec.get('primary_specialty', 'Specialist Care'),
                'confidence_score': last_diag.get('confidence_score')
            })
            session['positive_predictions'] = pos_list[:6]
            session.modified = True

    if not raw_cond and isinstance(last_diag, dict) and last_diag.get('is_positive') and last_diag.get('route'):
        raw_cond = last_diag['route'].lstrip('/').strip().lower()
        if not prefill_result:
            prefill_result = 'positive'
    elif not raw_cond and pos_list:
        raw_cond = pos_list[0].get('condition_id', '')
        if not prefill_result:
            prefill_result = 'positive'

    prefill_condition = get_specialty_mapping(raw_cond).get('id', '') if raw_cond else ''
    return render_template(
        'contact.html',
        prefill_condition=prefill_condition,
        prefill_result=prefill_result,
        prefill_location=prefill_location,
        tracking_ref=tracking_ref,
        last_diagnosis=last_diag if isinstance(last_diag, dict) else None,
        positive_predictions=pos_list,
        active_page='contact'
    )

@app.route('/appointments')
def appointments():
    prefill_condition = request.args.get('condition', '').strip().lower()
    prefill_result = request.args.get('result', '').strip()
    prefill_hospital = request.args.get('hospital', '').strip()
    prefill_hospital_id = request.args.get('hospital_id', '').strip()
    prefill_address = request.args.get('address', '').strip()
    prefill_location = request.args.get('location', '').strip()
    tracking_ref = request.args.get('track', '').strip().upper()
    
    selected_hospital = None
    if prefill_hospital_id:
        selected_hospital = get_hospital_by_id(prefill_hospital_id)
    
    # If no registry record found by ID but name is provided, build client structure
    if not selected_hospital and prefill_hospital:
        selected_hospital = {
            "id": prefill_hospital_id or "hosp-custom",
            "name": prefill_hospital,
            "address": prefill_address or "Accredited Medical Center",
            "condition_ids": [prefill_condition] if prefill_condition else ["general"],
            "primary_specialty": "Specialist Consultation",
            "accreditation_status": "Verified Facility"
        }

    return render_template(
        'appointments.html',
        prefill_condition=prefill_condition,
        prefill_result=prefill_result,
        prefill_hospital=prefill_hospital,
        prefill_hospital_id=prefill_hospital_id,
        prefill_address=prefill_address,
        prefill_location=prefill_location,
        selected_hospital=selected_hospital,
        tracking_ref=tracking_ref,
        active_page='appointments'
    )

@app.route('/api/hospitals/<hospital_id>', methods=['GET'])
def api_get_hospital_record(hospital_id):
    """Retrieve verified hospital record by unique ID."""
    hosp = get_hospital_by_id(hospital_id)
    if hosp:
        return jsonify({"status": "success", "hospital": hosp})
    return jsonify({"status": "not_found", "message": f"Verified hospital with ID '{hospital_id}' not found."}), 404

@app.route('/api/hospitals/specialties', methods=['GET'])
def api_hospital_specialties():
    """Return canonical seven-disease specialty mappings and curated global specialty centres."""
    return jsonify({
        "status": "success",
        "specialties": DISEASE_SPECIALTY_MAP,
        "global_centres": CURATED_GLOBAL_CENTRES
    })

@app.route('/api/hospitals/geocode', methods=['GET'])
def api_hospital_geocode():
    """Universal address geocoding endpoint (Nominatim progressive + Photon backup)."""
    raw_query = request.args.get('query', '').strip()
    if not raw_query:
        return jsonify({"status": "error", "message": "Location search query is required."}), 400
    res = resolve_any_address(raw_query)
    if res and res.get("success"):
        return jsonify({"status": "success", "location": res})
    return jsonify({
        "status": "not_found",
        "message": res.get("error", "Location not found. Please refine your search.") if res else "Location not found."
    }), 404


@app.route('/api/hospitals/autocomplete', methods=['GET'])
def api_hospital_autocomplete():
    """Address autocomplete suggestions for manual city, district, landmark, or PIN entry."""
    raw_query = request.args.get('query', '').strip()
    if len(raw_query) < 2:
        return jsonify({"status": "success", "suggestions": []})
    suggestions = autocomplete_addresses(raw_query, limit=5)
    return jsonify({"status": "success", "suggestions": suggestions})


@app.route('/api/hospitals/reverse-geocode', methods=['GET'])
def api_hospital_reverse_geocode():
    """Convert browser GPS coordinates to a readable city/district address."""
    lat_val = request.args.get('lat')
    lon_val = request.args.get('lon')
    if lat_val is None or lon_val is None:
        return jsonify({"status": "error", "message": "Latitude and longitude are required."}), 400
    try:
        lat = float(lat_val)
        lon = float(lon_val)
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid coordinate format."}), 400
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        return jsonify({"status": "error", "message": "Coordinates out of bounds."}), 400
    label = reverse_geocode_coords(lat, lon)
    return jsonify({"status": "success", "display_name": label})

@app.route('/api/hospitals/search', methods=['GET'])
def api_hospital_search():
    """
    Search healthcare facilities and specialist referral centres:
    Strictly filters nearby facilities within the selected radius (distanceKm <= radius_km).
    Never substitutes worldwide hospitals for local searches.
    """
    raw_condition = request.args.get('condition')
    if not raw_condition or not raw_condition.strip():
        return jsonify({
            "status": "error",
            "message": "Diagnostic condition is required. Please select a valid clinical condition."
        }), 400

    condition = raw_condition.strip().lower()
    spec_map = get_specialty_mapping(condition)
    if spec_map.get("is_unmapped_condition"):
        return jsonify({
            "status": "error",
            "message": f"Unsupported diagnostic condition '{condition}'. Please select a valid supported condition."
        }), 400

    # Coordinate validation
    lat_val = request.args.get('lat')
    lon_val = request.args.get('lon')
    lat = None
    lon = None

    if lat_val is not None or lon_val is not None:
        if lat_val is None or lon_val is None:
            return jsonify({
                "status": "error",
                "message": "Both latitude and longitude must be provided."
            }), 400
        try:
            lat = float(lat_val)
            lon = float(lon_val)
        except (ValueError, TypeError):
            return jsonify({
                "status": "error",
                "message": "Invalid coordinates format. Latitude and longitude must be numbers."
            }), 400

        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            return jsonify({
                "status": "error",
                "message": "Coordinates out of bounds. Latitude must be in [-90, 90] and longitude in [-180, 180]."
            }), 400

    query = request.args.get('query', '').strip()
    
    # Radius validation
    radius_val = request.args.get('radius_km', default=25)
    try:
        radius_km = int(radius_val)
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Invalid radius. Must be an integer between 1 and 100 km."
        }), 400

    if radius_km < 1 or radius_km > 100:
        return jsonify({
            "status": "error",
            "message": "Search radius must be between 1 km and 100 km."
        }), 400

    min_rating = request.args.get('min_rating', default=3.0, type=float)
    mode = request.args.get('mode', 'all').strip().lower()

    # If user provided coordinates or query, default include_global is False (strict nearby search)
    has_location_input = bool((lat is not None and lon is not None) or query)
    default_include_global = 'false' if has_location_input else 'true'
    include_global = request.args.get('include_global', default_include_global).lower() in ['true', '1', 'yes']
    strict_radius = request.args.get('strict_radius', 'true').lower() in ['true', '1', 'yes']
    include_directory = request.args.get('include_directory', 'true').lower() in ['true', '1', 'yes']

    page = max(1, request.args.get('page', default=1, type=int) or 1)
    per_page = min(50, max(1, request.args.get('per_page', default=20, type=int) or 20))

    try:
        results = discover_hospitals_for_patient(
            condition_id=condition,
            patient_lat=lat,
            patient_lon=lon,
            manual_query=query,
            radius_km=radius_km,
            min_rating=min_rating,
            preferred_mode=mode,
            include_global=include_global,
            strict_radius=strict_radius,
            include_directory=include_directory
        )
        all_recs = results.get("recommendations", [])
        total_items = len(all_recs)
        loc_meta = results.get("location")
        if (
            total_items == 0
            and radius_km >= 100
            and isinstance(loc_meta, dict)
            and "Try expanding your search radius" in str(loc_meta.get("expansion_message", ""))
        ):
            spec_label = (results.get("condition") or {}).get("primary_specialty") or "specialist"
            loc_label = loc_meta.get("display_name") or query or "this location"
            loc_meta["expansion_message"] = (
                f"No matching {spec_label} hospitals were found within the maximum 100 km search radius "
                f"of {loc_label}. Try broadening the specialty or searching a nearby district hub or major metro."
            )
        total_pages = max(1, (total_items + per_page - 1) // per_page)
        start_idx = (page - 1) * per_page
        results["recommendations"] = all_recs[start_idx:start_idx + per_page]
        results["pagination"] = {
            "page": page,
            "per_page": per_page,
            "total": total_items,
            "total_pages": total_pages
        }
        return jsonify(results)
    except Exception as e:
        app.logger.error(f"[HOSPITAL SEARCH ERROR]: {type(e).__name__}")
        return jsonify({
            "status": "error",
            "message": "Failed to discover facilities. Please refine location."
        }), 500

@app.route('/api/appointments/book', methods=['POST'])
def api_book_appointment():
    """
    Submit and validate a new priority specialist consultation appointment request.
    Creates persistent database record and sets initial status to 'Awaiting Hospital Confirmation'.
    """
    try:
        data = request.get_json(silent=True) or request.form.to_dict()
        if not data:
            return jsonify({"success": False, "message": "Invalid request: missing appointment payload."}), 400

        # Check for acute red-flag symptoms in clinical notes
        notes = str(data.get('clinical_notes', '')).lower()
        emergency_keywords = [
            "crushing chest pain", "cannot breathe", "severe dyspnea", "stroke", "loss of consciousness",
            "vomiting blood", "coughing blood", "anaphylaxis", "passed out", "seizure", "unresponsive"
        ]
        is_emergency = any(kw in notes for kw in emergency_keywords)
        if is_emergency:
            data['is_urgent'] = 1

        success, record, err = create_appointment(data)
        if not success:
            return jsonify({"success": False, "message": err}), 400

        # Dispatch notification to clinic care coordinator / developer (async to prevent blocking patient request)
        email_sent, email_msg = notify_appointment_request(
            record,
            lambda subj, body: send_developer_email(subj, body, async_dispatch=True)
        )

        # Generate Google Calendar and ICS links
        gcal_url = generate_google_calendar_url(record)
        ics_url = f"/api/appointments/{record['reference_id']}/ics?token={record.get('access_token', '')}"

        return jsonify({
            "success": True,
            "message": "Priority consultation request submitted successfully.",
            "appointment": record,
            "google_calendar_url": gcal_url,
            "ics_url": ics_url,
            "notification_dispatched": email_sent,
            "notification_notice": email_msg,
            "urgent_alert": is_emergency
        }), 201
    except Exception as e:
        app.logger.error(f"[BOOK APPOINTMENT ERROR]: {e}")
        return jsonify({"success": False, "message": "A system error occurred while processing your request. Please try again."}), 500

@app.route('/api/appointments/lookup', methods=['POST'])
def api_lookup_appointment():
    """
    Patient appointment lookup and status tracking.
    Enforces strict access control: requires Reference ID and matching Phone or Email.
    """
    data = request.get_json(silent=True) or {}
    ref_id = data.get('reference_id', '').strip().upper()
    contact = data.get('contact', '').strip()

    if not ref_id or not contact:
        return jsonify({"success": False, "message": "Reference ID and contact email/phone are both required."}), 400

    record = get_appointment_by_ref(ref_id, verification_contact=contact)
    if not record:
        return jsonify({"success": False, "message": "No matching appointment found with the provided Reference ID and contact details."}), 404

    gcal_url = generate_google_calendar_url(record)
    ics_url = f"/api/appointments/{record['reference_id']}/ics?token={record.get('access_token', '')}"

    return jsonify({
        "success": True,
        "appointment": record,
        "google_calendar_url": gcal_url,
        "ics_url": ics_url
    })

@app.route('/api/appointments/cancel', methods=['POST'])
def api_cancel_appointment():
    """Allows patient to cancel an appointment if in an eligible pending state."""
    data = request.get_json(silent=True) or {}
    ref_id = data.get('reference_id', '').strip().upper()
    contact = data.get('contact', '').strip()
    reason = data.get('reason', '').strip()

    if not ref_id or not contact:
        return jsonify({"success": False, "message": "Reference ID and contact verification are required."}), 400

    success, msg = cancel_appointment_patient(ref_id, verification_contact=contact, reason=reason)
    if success:
        return jsonify({"success": True, "message": msg})
    return jsonify({"success": False, "message": msg}), 400

@app.route('/api/appointments/<reference_id>/ics', methods=['GET'])
def api_appointment_ics(reference_id):
    """
    Download RFC 5545 compliant iCalendar (.ics) file for an appointment.
    Requires patient authorization: either matching access_token (?token=...)
    or matching verification contact (?contact=...).
    """
    token = request.args.get('token') or request.headers.get('X-Access-Token') or ''
    contact = request.args.get('contact') or ''

    if not token and not contact:
        app.logger.warning(f"[ICS PRIVACY 403] Blocked unauthorized calendar download for {reference_id}: No token or contact supplied")
        abort(403)

    record = get_appointment_by_ref(reference_id, verification_contact=contact if contact else None, access_token=token if token else None)
    if not record:
        app.logger.warning(f"[ICS PRIVACY 403] Authorization failed for appointment {reference_id}")
        abort(403)

    ics_text = generate_ics_content(record)
    from flask import Response
    return Response(
        ics_text,
        mimetype="text/calendar",
        headers={"Content-Disposition": f"attachment; filename=appointment_{reference_id}.ics"}
    )


# --- Advanced Appointment Scheduling, Rescheduling, QR Verify & Explainable Matching ---

@app.route('/api/appointments/availability', methods=['GET'])
def api_appointment_availability():
    """Returns configured request slots and real local booking counts for a hospital & date."""
    from utils.appointment_scheduler import get_available_slots
    hospital_name = (request.args.get('hospital_name') or request.args.get('hospital') or '').strip()
    target_date = (request.args.get('date') or '').strip()
    res = get_available_slots(hospital_name=hospital_name, target_date=target_date)
    return jsonify(res), (200 if res.get("success") else 400)


@app.route('/api/appointments/reschedule', methods=['POST'])
def api_appointment_reschedule():
    """Atomically reschedules an appointment after ownership verification (ref + phone/email)."""
    from utils.appointment_scheduler import reschedule_appointment_tx
    data = request.get_json(silent=True) or {}
    ref_id = str(data.get('reference_id') or '').strip().upper()
    contact = str(data.get('verification_contact') or data.get('email') or data.get('phone') or '').strip()
    new_date = str(data.get('new_date') or data.get('preferred_date') or '').strip()
    new_slot = str(data.get('new_time_slot') or data.get('preferred_time_slot') or '').strip()
    reason = str(data.get('reason') or '').strip()
    if not ref_id or not contact or not new_date or not new_slot:
        return jsonify({"success": False, "message": "reference_id, verification_contact, new_date, and new_time_slot are required."}), 400
    ok, updated, err = reschedule_appointment_tx(ref_id, contact, new_date, new_slot, reason=reason)
    if ok:
        return jsonify({"success": True, "appointment": updated, "message": "Appointment rescheduled and awaiting hospital confirmation."}), 200
    return jsonify({"success": False, "message": err or "Unable to reschedule appointment."}), 400


@app.route('/api/appointments/verify/<reference_id>', methods=['GET'])
def api_appointment_verify_qr(reference_id):
    """Constant-time QR verification returning ONLY non-PII booking metadata."""
    from utils.appointment_scheduler import verify_appointment_qr_token
    token = (request.args.get('token') or request.headers.get('X-Access-Token') or '').strip()
    ok, payload = verify_appointment_qr_token(reference_id, token)
    return jsonify(payload), (200 if ok else 403)


@app.route('/api/hospitals/match', methods=['POST'])
def api_hospitals_match():
    """Explainable ranking of supplied hospital candidates by specialty, verification, and distance."""
    from utils.appointment_scheduler import rank_hospitals_explainable
    data = request.get_json(silent=True) or {}
    hospitals = data.get('hospitals')
    if not isinstance(hospitals, list):
        return jsonify({"success": False, "message": "hospitals array is required."}), 400
    specialty = str(data.get('specialty') or data.get('required_specialty') or '').strip()
    ranked = rank_hospitals_explainable(hospitals[:50], required_specialty=specialty)
    return jsonify({"success": True, "count": len(ranked), "hospitals": ranked}), 200


@app.route('/api/admin/appointments/block-date', methods=['POST'])
@require_developer
def api_admin_block_hospital_date():
    """Super Admin endpoint to mark a hospital date closed/holiday."""
    from utils.appointment_scheduler import block_hospital_date
    data = request.get_json(silent=True) or {}
    hosp = str(data.get('hospital_name') or '').strip()
    bdate = str(data.get('blocked_date') or '').strip()
    reason = str(data.get('reason') or 'Holiday / Closed').strip()
    if not hosp or not bdate:
        return jsonify({"success": False, "message": "hospital_name and blocked_date are required."}), 400
    ok, msg = block_hospital_date(hosp, bdate, reason)
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


# --- Heart Disease ---
@app.route('/heart', methods=['GET', 'POST'])
def heart():
    gate_resp = enforce_diagnosis_gate('heart')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
        try:
            req_data = request.get_json(silent=True) if request.is_json else None
            if not req_data:
                req_data = request.form.to_dict()

            if heart_model is None:
                err_msg = "Heart disease diagnostic model is not loaded or missing from server."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 503
                return render_template('heart.html', error=err_msg)
            
            _t0 = time.perf_counter()
            res = predict_heart(req_data, heart_model, DISEASE_INSIGHTS, is_scanner=False)
            try:
                from utils.model_monitoring import record_inference_telemetry
                record_inference_telemetry('heart_disease', (time.perf_counter() - _t0) * 1000.0, True)
            except Exception:
                pass
            
            # Normalize confidence, percent, risk_label, probability, and feature contributions
            conf_val = res.get("confidence_score") or res.get("confidence") or res.get("percent")
            risk_label = res.get("risk_label", res.get("prediction", "Evaluated"))
            prob_val = round(float(conf_val) / 100.0, 4) if conf_val is not None else None
            feat_contribs = res.get("feature_contributions", res.get("top_risk_factors", []))
            gauges = res.get("biomarker_gauges", [])

            # Safe validation for each biomarker gauge and feature contribution
            for g in gauges:
                if isinstance(g, dict):
                    g["percent"] = g.get("percent", 0) if isinstance(g, dict) else getattr(g, "percent", 0)
                    g["low"] = g.get("low", 0)
                    g["high"] = g.get("high", 0)
                    g["analyte"] = g.get("analyte", g.get("name", ""))

            for f in feat_contribs:
                if isinstance(f, dict):
                    f["percent"] = f.get("percent", 0) if isinstance(f, dict) else getattr(f, "percent", 0)
                    f["weight"] = f.get("weight", f.get("global_sensitivity_weight", f.get("percent", 10.0) / 100.0))
                    f["feature_name"] = f.get("feature_name", f.get("label", f.get("feature", "Clinical Indicator")))
                    f["clinical_context"] = f.get("clinical_context", f.get("benchmark", ""))

            session['last_diagnosis'] = to_python_type({
                'condition': 'Heart Disease',
                'route': '/heart',
                'prediction': res['prediction'],
                'risk_label': risk_label,
                'is_positive': res['is_positive'],
                'confidence_score': conf_val,
                'percent': conf_val,
                'probability': prob_val,
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })
            
            if is_json_req:
                return jsonify({
                    "success": True,
                    "prediction": res['prediction'],
                    "risk_label": risk_label,
                    "is_positive": res['is_positive'],
                    "confidence": conf_val,
                    "confidence_score": conf_val,
                    "percent": conf_val,
                    "probability": prob_val,
                    "patient_summary": res['patient_summary'],
                    "report_id": res['report_id'],
                    "biomarker_gauges": gauges,
                    "top_risk_factors": feat_contribs,
                    "feature_contributions": feat_contribs,
                    "insights": res['insights']
                }), 200

            return render_template(
                'heart.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=conf_val,
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=gauges,
                top_risk_factors=feat_contribs
            )
        except Exception as e:
            app.logger.error(f"[HEART EVALUATION ERROR] {e}", exc_info=True)
            if is_json_req:
                return jsonify({"success": False, "error": str(e)}), 400
            return render_template('heart.html', error=str(e))
    return render_template('heart.html')

# --- Diabetes ---
@app.route('/diabetes', methods=['GET', 'POST'])
def diabetes():
    gate_resp = enforce_diagnosis_gate('diabetes')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
        try:
            req_data = request.get_json(silent=True) if request.is_json else None
            if not req_data:
                req_data = request.form.to_dict()

            if diabetes_model is None:
                err_msg = "Diabetes diagnostic model is not loaded or missing from server."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 503
                return render_template('diabetes.html', error=err_msg)
            
            _t0 = time.perf_counter()
            res = predict_diabetes(req_data, diabetes_model, DISEASE_INSIGHTS, is_scanner=False)
            try:
                from utils.model_monitoring import record_inference_telemetry
                record_inference_telemetry('diabetes', (time.perf_counter() - _t0) * 1000.0, True)
            except Exception:
                pass
            
            session['last_diagnosis'] = to_python_type({
                'condition': 'Diabetes',
                'route': '/diabetes',
                'prediction': res['prediction'],
                'is_positive': res['is_positive'],
                'confidence_score': res['confidence_score'],
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            if is_json_req:
                conf_val = res.get("confidence_score")
                prob_val = round(float(conf_val) / 100.0, 4) if conf_val is not None else None
                return jsonify({
                    "success": True,
                    "condition": "Diabetes",
                    "prediction": res.get("prediction"),
                    "is_positive": res.get("is_positive"),
                    "confidence": conf_val,
                    "probability": prob_val,
                    "report_id": res.get("report_id"),
                    "patient_summary": res.get("patient_summary"),
                    "biomarker_gauges": res.get("biomarker_gauges", []),
                    "top_risk_factors": res.get("top_risk_factors", [])
                }), 200
            
            return render_template(
                'diabetes.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=res['confidence_score'],
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=res['biomarker_gauges'],
                top_risk_factors=res['top_risk_factors']
            )
        except Exception as e:
            app.logger.error(f"[DIABETES EVALUATION ERROR] {e}", exc_info=True)
            if is_json_req:
                return jsonify({"success": False, "error": str(e)}), 400
            return render_template('diabetes.html', error=str(e))
    return render_template('diabetes.html')

# --- Kidney Disease ---
@app.route('/kidney', methods=['GET', 'POST'])
def kidney():
    gate_resp = enforce_diagnosis_gate('kidney')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
        try:
            req_data = request.get_json(silent=True) if request.is_json else None
            if not req_data:
                req_data = request.form.to_dict()

            if kidney_model is None:
                err_msg = "Kidney disease diagnostic model is not loaded or missing from server."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 503
                return render_template('kidney.html', error=err_msg)
            
            res = predict_kidney(req_data, kidney_model, DISEASE_INSIGHTS, is_scanner=False)
            
            session['last_diagnosis'] = to_python_type({
                'condition': 'Kidney Disease',
                'route': '/kidney',
                'prediction': res['prediction'],
                'is_positive': res['is_positive'],
                'confidence_score': res['confidence_score'],
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            if is_json_req:
                conf_val = res.get("confidence_score")
                prob_val = round(float(conf_val) / 100.0, 4) if conf_val is not None else None
                return jsonify({
                    "success": True,
                    "condition": "Kidney Disease",
                    "prediction": res.get("prediction"),
                    "is_positive": res.get("is_positive"),
                    "confidence": conf_val,
                    "probability": prob_val,
                    "report_id": res.get("report_id"),
                    "patient_summary": res.get("patient_summary"),
                    "biomarker_gauges": res.get("biomarker_gauges", []),
                    "top_risk_factors": res.get("top_risk_factors", [])
                }), 200
            
            return render_template(
                'kidney.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=res['confidence_score'],
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=res['biomarker_gauges'],
                top_risk_factors=res['top_risk_factors']
            )
        except Exception as e:
            app.logger.error(f"[KIDNEY EVALUATION ERROR] {e}", exc_info=True)
            if is_json_req:
                return jsonify({"success": False, "error": str(e)}), 400
            return render_template('kidney.html', error=str(e))
    return render_template('kidney.html')

# --- Liver Disease ---
@app.route('/liver', methods=['GET', 'POST'])
def liver():
    gate_resp = enforce_diagnosis_gate('liver')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        try:
            if liver_model is None:
                return render_template('liver.html', error="Liver disease diagnostic model is not loaded or missing from server.")
            
            res = predict_liver(request.form.to_dict(), liver_model, DISEASE_INSIGHTS, is_scanner=False)
            
            session['last_diagnosis'] = to_python_type({
                'condition': 'Liver Disease',
                'route': '/liver',
                'prediction': res['prediction'],
                'is_positive': res['is_positive'],
                'confidence_score': res['confidence_score'],
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })
            
            return render_template(
                'liver.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=res['confidence_score'],
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=res['biomarker_gauges'],
                top_risk_factors=res['top_risk_factors']
            )
        except Exception as e:
            return render_template('liver.html', error=str(e))
    return render_template('liver.html')

# --- Breast Cancer ---
@app.route('/breast_cancer', methods=['GET', 'POST'])
@app.route('/breast-cancer', methods=['GET', 'POST'])
def breast_cancer():
    gate_resp = enforce_diagnosis_gate('breast_cancer')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        try:
            if breast_cancer_model is None:
                return render_template('breast_cancer.html', error="Breast cancer diagnostic model is not loaded or missing from server.")
            
            res = predict_breast_cancer(request.form.to_dict(), breast_cancer_model, DISEASE_INSIGHTS, is_scanner=False)
            
            session['last_diagnosis'] = to_python_type({
                'condition': 'Breast Cancer',
                'route': '/breast_cancer',
                'prediction': res['prediction'],
                'is_positive': res['is_positive'],
                'confidence_score': res['confidence_score'],
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })
            
            return render_template(
                'breast_cancer.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=res['confidence_score'],
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=res['biomarker_gauges'],
                top_risk_factors=res['top_risk_factors']
            )
        except Exception as e:
            return render_template('breast_cancer.html', error=str(e))
    return render_template('breast_cancer.html')

# --- Thyroid Dysfunction ---
@app.route('/thyroid', methods=['GET', 'POST'])
def thyroid():
    gate_resp = enforce_diagnosis_gate('thyroid')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
        try:
            req_data = request.get_json(silent=True) if request.is_json else None
            if not req_data:
                req_data = request.form.to_dict()

            t_model = get_thyroid_model()
            if t_model is None:
                err_msg = "Thyroid diagnostic model is not loaded or missing from server."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 503
                return render_template('thyroid.html', error=err_msg)

            res = predict_thyroid(req_data, t_model, DISEASE_INSIGHTS, is_scanner=False)

            conf_val = res.get("confidence_score") or res.get("confidence") or res.get("percent")
            risk_label = res.get("risk_label", res.get("prediction", "Evaluated"))
            prob_val = res.get("probability")
            feat_contribs = res.get("feature_contributions", res.get("top_risk_factors", []))
            gauges = res.get("biomarker_gauges", [])

            session['last_diagnosis'] = to_python_type({
                'condition': 'Thyroid Dysfunction',
                'route': '/thyroid',
                'prediction': res['prediction'],
                'risk_label': risk_label,
                'is_positive': res['is_positive'],
                'confidence_score': conf_val,
                'percent': conf_val,
                'probability': prob_val,
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            if is_json_req:
                return jsonify({
                    "success": True,
                    "prediction": res['prediction'],
                    "risk_label": risk_label,
                    "is_positive": res['is_positive'],
                    "confidence": conf_val,
                    "confidence_score": conf_val,
                    "percent": conf_val,
                    "probability": prob_val,
                    "patient_summary": res['patient_summary'],
                    "report_id": res['report_id'],
                    "biomarker_gauges": gauges,
                    "top_risk_factors": feat_contribs,
                    "feature_contributions": feat_contribs,
                    "insights": res['insights']
                }), 200

            return render_template(
                'thyroid.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=conf_val,
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=gauges,
                top_risk_factors=feat_contribs
            )
        except Exception as e:
            app.logger.error(f"[THYROID EVALUATION ERROR] {e}", exc_info=True)
            if is_json_req:
                return jsonify({"success": False, "error": str(e)}), 400
            return render_template('thyroid.html', error=str(e))
    return render_template('thyroid.html')



# ============================================================================
# SMART MEDICAL LAB REPORT SCANNER & VERIFICATION APIS
# ============================================================================

@app.route('/api/sample-report/<sample_type>', methods=['GET'])
@app.route('/api/sample-report/<module_name>/<sample_type>', methods=['GET'])
def get_sample_report(sample_type, module_name=None):
    """
    Dedicated GET endpoint serving realistic clinical laboratory report PDFs.
    Returns 200 OK with Content-Type: application/pdf.
    """
    clean_type = 'positive' if 'pos' in sample_type.lower() else 'negative'
    samples_dir = os.path.join(BASE_DIR, 'static', 'samples')
    
    candidates = []
    if module_name:
        candidates.append(f"{module_name}_sample_{clean_type}.pdf")
    candidates.append(f"sample_{clean_type}.pdf")
    candidates.append(f"diabetes_sample_{clean_type}.pdf")
    
    for candidate in candidates:
        pdf_path = os.path.join(samples_dir, candidate)
        if os.path.isfile(pdf_path):
            return send_file(pdf_path, mimetype='application/pdf', as_attachment=False)
            
    return jsonify({"error": f"Sample report '{sample_type}' not found"}), 404


def _get_scanner_owner() -> str:
    user = session.get('user')
    if isinstance(user, dict) and user.get('email'):
        return f"user:{user['email'].lower()}"
    if '_scanner_owner' not in session:
        session['_scanner_owner'] = f"sess:{uuid.uuid4().hex}"
        session.modified = True
    return session['_scanner_owner']


def _is_scanner_admin() -> bool:
    if session.get('dev_authenticated'):
        return True
    user = session.get('user')
    if isinstance(user, dict) and user.get('email'):
        return user['email'].strip().lower() in get_authorized_dev_emails()
    return False


@app.route('/scan-report', methods=['GET', 'POST'])
def scan_report_workstation():
    """
    Universal Medical Intelligence Scanner 2.0 Workstation.
    GET: Renders the workstation UI.
    POST: Accepts one or multiple medical reports (PDF/JPG/PNG), classifies document type,
          runs native PDF / OCR extraction, normalizes biomarkers, evaluates 13-disease
          compatibility, and returns Path A/B guidance with a session-owned job_id.
    """
    if request.method == 'GET':
        return render_template('scan_report_workstation.html')

    uploaded_files = request.files.getlist('report_files') or request.files.getlist('report_file') or request.files.getlist('file')
    if not uploaded_files:
        return jsonify({'success': False, 'error': 'No medical report files provided.'}), 400

    allowed_exts = {'.pdf', '.jpg', '.jpeg', '.png'}
    payload_list = []
    for idx, f in enumerate(uploaded_files[:10]):
        fname = secure_filename(f.filename or '') or f"report_{idx + 1}.pdf"
        _, ext = os.path.splitext(fname.lower())
        if ext not in allowed_exts:
            return jsonify({'success': False, 'error': f"Unsupported file type '{ext}'. Allowed: PDF, JPG, JPEG, PNG."}), 400
        raw = f.read()
        if not raw:
            return jsonify({'success': False, 'error': f"File '{fname}' is empty."}), 400
        if len(raw) > MAX_FILE_SIZE:
            return jsonify({'success': False, 'error': f"File '{fname}' exceeds maximum allowed size."}), 413
        payload_list.append((raw, fname))

    try:
        from services.universal_scanner import run_universal_scan_job
        res = run_universal_scan_job(payload_list, owner_id=_get_scanner_owner())
        return jsonify({'success': True, **res}), 200
    except Exception as exc:
        app.logger.error(f"[UNIVERSAL SCANNER 2.0 ERROR] {type(exc).__name__}", exc_info=True)
        return jsonify({'success': False, 'error': 'Document processing failed. Please verify the file is a valid PDF or image.'}), 400


@app.route('/scan-report/status/<job_id>', methods=['GET'])
def scan_report_job_status(job_id):
    from services.universal_scanner import get_scan_job
    ok, data, err = get_scan_job(job_id, _get_scanner_owner(), is_admin=_is_scanner_admin())
    if not ok:
        code = 403 if 'Forbidden' in err else 404
        return jsonify({'success': False, 'error': err}), code
    return jsonify({'success': True, 'job_id': job_id, 'status': data.get('status'), 'verified': data.get('verified', False)}), 200


@app.route('/scan-report/result/<job_id>', methods=['GET'])
def scan_report_job_result(job_id):
    from services.universal_scanner import get_scan_job
    ok, data, err = get_scan_job(job_id, _get_scanner_owner(), is_admin=_is_scanner_admin())
    if not ok:
        code = 403 if 'Forbidden' in err else 404
        return jsonify({'success': False, 'error': err}), code
    return jsonify({'success': True, **data}), 200


@app.route('/scan-report/compatibility/<job_id>', methods=['GET'])
def scan_report_job_compatibility(job_id):
    from services.universal_scanner import get_scan_job
    ok, data, err = get_scan_job(job_id, _get_scanner_owner(), is_admin=_is_scanner_admin())
    if not ok:
        code = 403 if 'Forbidden' in err else 404
        return jsonify({'success': False, 'error': err}), code
    return jsonify({'success': True, 'job_id': job_id, 'compatibility': data.get('compatibility')}), 200


@app.route('/scan-report/verify', methods=['POST'])
def scan_report_verify_and_run():
    data = request.get_json(silent=True) or {}
    job_id = str(data.get('job_id') or '').strip()
    if not job_id:
        return jsonify({'success': False, 'error': 'job_id is required.'}), 400
    edited_biomarkers = data.get('biomarkers') if isinstance(data.get('biomarkers'), list) else []
    patient_context = data.get('patient_context') if isinstance(data.get('patient_context'), dict) else None

    from services.universal_scanner import verify_and_execute_compatible_models
    ok, updated, err = verify_and_execute_compatible_models(
        job_id=job_id,
        owner_id=_get_scanner_owner(),
        edited_biomarkers=edited_biomarkers,
        disease_insights=DISEASE_INSIGHTS,
        patient_context=patient_context,
        is_admin=_is_scanner_admin(),
    )
    if not ok:
        code = 403 if 'Forbidden' in err else 404
        return jsonify({'success': False, 'error': err}), code

    # Sync any positive ML predictions into session so /contact auto-fills them
    pos_preds = [p for p in (updated.get('ml_predictions') or []) if p.get('is_positive')]
    if pos_preds:
        existing_pos = list(session.get('positive_predictions') or [])
        for p in pos_preds:
            did = p.get('disease_id') or ''
            spec = get_specialty_mapping(did)
            cid = spec.get('id', did)
            if cid and not any(item.get('condition_id') == cid for item in existing_pos):
                existing_pos.insert(0, {
                    'condition_id': cid,
                    'condition_name': p.get('display_name') or spec.get('canonical_name', cid),
                    'specialty': p.get('specialty_routing') or spec.get('primary_specialty', 'Specialist Care'),
                    'confidence_score': p.get('confidence_score'),
                })
        session['positive_predictions'] = existing_pos[:6]
        first_p = pos_preds[0]
        first_cid = get_specialty_mapping(first_p.get('disease_id') or '').get('id', first_p.get('disease_id') or '')
        session['last_diagnosis'] = to_python_type({
            'condition': first_p.get('display_name') or first_cid,
            'route': f'/{first_cid}',
            'prediction': first_p.get('prediction') or 'Positive',
            'is_positive': True,
            'confidence_score': first_p.get('confidence_score'),
        })
        session.modified = True

    return jsonify({'success': True, **updated}), 200


@app.route('/scan-report/history', methods=['GET'])
def scan_report_history():
    from services.universal_scanner import list_owner_scan_history
    items = list_owner_scan_history(_get_scanner_owner())
    return jsonify({'success': True, 'history': items}), 200


@app.route('/api/scan-report', methods=['POST'])
def api_universal_scan_report():
    """
    Master Phase 1 Universal Intelligent Medical Report Scanner Endpoint.
    Accepts laboratory PDFs and clinical scans, runs 3-stage extraction,
    normalizes biomarkers, and auto-routes across 8 disease modules with
    multi-disease comorbidity detection.
    """
    uploaded_file = request.files.get('report_file') or request.files.get('file')
    if not uploaded_file:
        return jsonify({'success': False, 'error': "No report file provided in upload request."}), 400

    raw_filename = uploaded_file.filename or ''
    clean_filename = secure_filename(raw_filename)
    if not clean_filename:
        clean_filename = f"report_upload_{uuid.uuid4().hex[:6]}.pdf"

    allowed_exts = {'.jpg', '.jpeg', '.png', '.webp', '.pdf'}
    _, ext = os.path.splitext(clean_filename.lower())
    if ext not in allowed_exts:
        return jsonify({
            'success': False,
            'error': f"Unsupported file type '{ext}'. Supported formats: .pdf, .jpg, .png, .webp"
        }), 400

    file_bytes = uploaded_file.read()
    if not file_bytes:
        return jsonify({'success': False, 'error': "Uploaded file is empty (0 bytes)."}), 400

    if len(file_bytes) > MAX_FILE_SIZE:
        max_mb = MAX_FILE_SIZE // (1024 * 1024)
        return jsonify({'success': False, 'error': f"File size exceeds maximum upload limit of {max_mb} MB."}), 413

    try:
        scan_res = process_universal_report(
            file_bytes=file_bytes,
            filename=clean_filename,
            mime_type=uploaded_file.mimetype or 'application/octet-stream'
        )
        status_code = 200 if scan_res.get('success') else 400
        return jsonify(scan_res), status_code
    except Exception as scan_err:
        app.logger.error(f"[UNIVERSAL SCANNER ROUTE ERROR] Failed processing report: {scan_err}", exc_info=True)
        return jsonify({
            'success': False,
            'error': f"Clinical report processing failed: {str(scan_err)}",
            'biomarkers': [],
            'routing': None,
            'instant_predict': None
        }), 500


@app.route('/api/scan-report/<module_name>', methods=['POST'])
def scan_report(module_name):
    """
    Unified Smart Medical Lab Report Scanner Endpoint.
    Accepts image/PDF uploads, runs 3-tier extraction, returns structured metadata,
    and optionally executes validated instant prediction.
    """
    if module_name not in SUPPORTED_MODULES:
        return jsonify({
            'success': False,
            'error': f"Unsupported diagnostic module: '{module_name}'. Allowed: {sorted(list(SUPPORTED_MODULES))}"
        }), 400

    uploaded_file = request.files.get('report_file') or request.files.get('file')
    if not uploaded_file:
        return jsonify({'success': False, 'error': "No report file provided in upload request."}), 400

    raw_filename = uploaded_file.filename or ''
    clean_filename = secure_filename(raw_filename)
    if not clean_filename:
        clean_filename = f"report_upload_{uuid.uuid4().hex[:6]}.pdf"

    allowed_exts = {'.jpg', '.jpeg', '.png', '.webp', '.pdf'}
    _, ext = os.path.splitext(clean_filename.lower())
    if ext not in allowed_exts:
        return jsonify({
            'success': False,
            'error': f"Unsupported file type '{ext}'. Please upload an image (.jpg, .png, .webp) or PDF report."
        }), 400

    file_bytes = uploaded_file.read()
    if not file_bytes:
        return jsonify({'success': False, 'error': "Uploaded file is empty (0 bytes)."}), 400

    if len(file_bytes) > MAX_FILE_SIZE:
        max_mb = MAX_FILE_SIZE // (1024 * 1024)
        return jsonify({'success': False, 'error': f"File size exceeds maximum upload limit of {max_mb} MB."}), 413

    mode = request.form.get('mode', 'autofill').strip().lower()

    # Execute modular extraction pipeline with real stage-by-stage latency timings
    import time as _t
    _t_start = _t.perf_counter()
    scan_res = process_report_pipeline(
        file_bytes=file_bytes,
        filename=clean_filename,
        module_name=module_name,
        mime_type=uploaded_file.mimetype or 'application/octet-stream'
    )
    _extract_ms = round((_t.perf_counter() - _t_start) * 1000, 2)

    if not scan_res.get('success'):
        return jsonify(scan_res), 400

    # Fast Hybrid Document Classification & Wrong-Disease-Report Guard
    _t_cls = _t.perf_counter()
    try:
        from utils.document_classifier import classify_medical_document, detect_medical_image_modality
        raw_text_for_check = (
            str(scan_res.get('raw_text') or '') + ' ' +
            str(scan_res.get('extracted_text') or '') + ' ' +
            str(scan_res.get('document_summary') or '')
        ).strip()
        # Only pass ACTUALLY extracted fields (NEVER baseline-imputed defaults!)
        real_extracted_only = {
            k: scan_res['values'][k]
            for k in (scan_res.get('extracted_keys') or [])
            if k in (scan_res.get('values') or {})
        }
        cls_res = classify_medical_document(
            raw_text=raw_text_for_check,
            filename=clean_filename,
            expected_module=module_name,
            extracted_values=real_extracted_only,
        )
        scan_res['document_classification'] = cls_res
        _cls_ms = round((_t.perf_counter() - _t_cls) * 1000, 2)

        # If text didn't catch a mismatch and 0 real lab biomarkers were found on an image,
        # run the fast visual medical-image modality detector (e.g. Chest X-Ray on /kidney)
        visual_mm = None
        if not cls_res.get('is_mismatch') and len(real_extracted_only) == 0:
            visual_mm = detect_medical_image_modality(file_bytes, filename=clean_filename)

        if cls_res.get('is_mismatch') or visual_mm:
            mm_src = visual_mm if visual_mm else {
                'is_mismatch': True,
                'detected_module': cls_res.get('primary_module'),
                'detected_title': cls_res.get('primary_title'),
                'redirect_url': cls_res.get('redirect_url'),
                'universal_scanner_url': '/scan-report',
                'confidence': cls_res.get('confidence'),
                'matched_signals': cls_res.get('evidence', [])[:6],
                'message': cls_res.get('message'),
            }
            mm_src['expected_module'] = module_name
            mm_src['expected_title'] = module_name.replace('_', ' ').title()
            scan_res['mismatch'] = mm_src
            scan_res['can_predict'] = False
            scan_res['stage_timings_ms'] = {
                'ocr_and_extract_ms': _extract_ms,
                'classification_ms': _cls_ms,
                'prediction_ms': 0.0,
                'total_ms': round((_t.perf_counter() - _t_start) * 1000, 2),
            }
            scan_res.setdefault('warnings', []).insert(0, mm_src['message'])
            return jsonify(scan_res), 200
    except Exception as mm_err:
        _cls_ms = round((_t.perf_counter() - _t_cls) * 1000, 2)
        app.logger.debug(f"[CLASSIFIER NOTICE] {mm_err}")

    scan_res['stage_timings_ms'] = {
        'ocr_and_extract_ms': _extract_ms,
        'classification_ms': _cls_ms,
        'prediction_ms': 0.0,
        'total_ms': round((_t.perf_counter() - _t_start) * 1000, 2),
    }

    # If instant predict requested and module input policy permits:
    if mode == 'instant_predict':
        if not scan_res.get('can_predict'):
            return jsonify(scan_res), 200

        model_map = {
            'heart': (heart_model, predict_heart),
            'diabetes': (diabetes_model, predict_diabetes),
            'kidney': (kidney_model, predict_kidney),
            'liver': (liver_model, predict_liver),
            'breast_cancer': (breast_cancer_model, predict_breast_cancer),
            'thyroid': (get_thyroid_model(), predict_thyroid)
        }

        m_inst, p_func = model_map[module_name]
        if m_inst is None:
            return jsonify({
                'success': False,
                'error': f"Diagnostic model for {module_name} is currently not loaded on server."
            }), 503

        try:
            pred_res = p_func(scan_res['values'], m_inst, DISEASE_INSIGHTS, is_scanner=True)
            scan_res['prediction'] = pred_res['prediction']
            scan_res['risk_label'] = pred_res.get('risk_label', pred_res['prediction'])
            scan_res['is_positive'] = pred_res['is_positive']
            conf_val = pred_res.get("confidence_score") or pred_res.get("confidence") or pred_res.get("percent")
            scan_res['confidence'] = conf_val
            scan_res['confidence_score'] = conf_val
            scan_res['percent'] = conf_val
            scan_res['probability'] = round(float(conf_val) / 100.0, 4) if conf_val is not None else None
            scan_res['report_id'] = pred_res['report_id']
            scan_res['insights'] = pred_res['insights']
            scan_res['biomarker_gauges'] = pred_res['biomarker_gauges']
            scan_res['top_risk_factors'] = pred_res['top_risk_factors']
            scan_res['feature_contributions'] = pred_res.get('feature_contributions', pred_res['top_risk_factors'])
            scan_res['patient_summary'] = pred_res['patient_summary']
        except Exception as e:
            app.logger.error(f"[SCANNER INSTANT PREDICT ERROR] {e}", exc_info=True)
            scan_res['warnings'].append(f"Instant prediction could not complete: {str(e)}")

    return jsonify(scan_res), 200


@app.route('/api/patient-images/preview/<token>', methods=['GET'])
def patient_image_preview(token):
    """
    Protected preview mechanism for patient-uploaded medical images.
    Enforces session isolation: only the session that uploaded the image can preview it.
    Tokens expire after 30 minutes.
    """
    preview_tokens = session.get('image_preview_tokens', {})
    if not isinstance(preview_tokens, dict) or token not in preview_tokens:
        abort(404)

    token_info = preview_tokens[token]
    filepath = token_info.get('filepath')
    created_at = token_info.get('created_at', 0)

    # Check 30-minute expiry
    if time.time() - created_at > 1800:
        abort(404)

    if not filepath or not os.path.exists(filepath):
        abort(404)

    return send_file(filepath, mimetype=token_info.get('mimetype', 'image/png'))


@app.route('/api/report-qr/<report_id>', methods=['GET'])
def report_qr_code(report_id):
    """Dynamically generates high-resolution PNG QR code for verification."""
    clean_id = secure_filename(report_id)
    public_base = os.environ.get('PUBLIC_BASE_URL', '').strip()
    if not public_base:
        public_base = request.host_url.rstrip('/')
    qr_png = generate_qr_code_image(clean_id, public_base)
    from io import BytesIO
    return send_file(BytesIO(qr_png), mimetype='image/png')


@app.route('/verify-report', methods=['GET'])
@app.route('/verify-report/<report_id>', methods=['GET'])
@app.route('/verify_report', methods=['GET'])
@app.route('/verify_report/<report_id>', methods=['GET'])
def verify_report_page(report_id=None):
    """Official public verification page for authenticating clinical screening reports."""
    raw_id = report_id or request.args.get('id') or request.args.get('report_id') or request.args.get('verify') or ''
    clean_id = secure_filename(raw_id).strip()
    if not clean_id:
        return render_template('verify_report.html', verified=False, query_id="None"), 404
    record = get_verified_report(clean_id)
    if record:
        if record.get('is_authentic'):
            return render_template('verify_report.html', verified=True, report=record)
        else:
            return render_template('verify_report.html', verified=False, tampered=True, report=record), 400
    return render_template('verify_report.html', verified=False, query_id=clean_id), 404

# --- Malaria ---
@app.route('/malaria', methods=['GET', 'POST'])
def malaria():
    gate_resp = enforce_diagnosis_gate('malaria')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        try:
            # Check for sample trigger or file upload
            sample_type = request.form.get('sample_type')
            filepath = None
            filename = None

            if sample_type == 'infected':
                filepath = os.path.join(app.config['SAMPLES_FOLDER'], 'malaria_infected.png')
                filename = 'malaria_infected.png'
                uploaded_url = url_for('static', filename='samples/malaria_infected.png')
            elif sample_type == 'uninfected':
                filepath = os.path.join(app.config['SAMPLES_FOLDER'], 'malaria_uninfected.png')
                filename = 'malaria_uninfected.png'
                uploaded_url = url_for('static', filename='samples/malaria_uninfected.png')
            else:
                if 'file' not in request.files:
                    return render_template('malaria.html', error="No file selected")
                file = request.files['file']
                if file.filename == '':
                    return render_template('malaria.html', error="No selected file")
                
                filepath, uploaded_url, val_err = validate_and_save_patient_image(file)
                if val_err:
                    return render_template('malaria.html', error=val_err)
                filename = os.path.basename(filepath)

            model = get_malaria_model()
            if model is None:
                err_detail = malaria_model_error or "Model file missing or deserialization failed. Check server logs."
                app.logger.error(f"Malaria diagnosis request aborted: {err_detail}")
                return render_template('malaria.html', error=f"Analysis Error: Malaria model could not be loaded ({err_detail})")

            img = keras_image.load_img(filepath, target_size=(50, 50))
            img_array = keras_image.img_to_array(img)
            img_array = np.expand_dims(img_array, axis=0) / 255.0
            
            pred = model.predict(img_array, verbose=0)
            pred_class = int(np.argmax(pred[0]))  # 0 = Uninfected, 1 = Parasitized
            confidence = float(pred[0][pred_class]) * 100

            gradcam_overlay_url = None
            gradcam_meta = None
            try:
                from utils.gradcam import generate_gradcam_overlay
                gradcam_overlay_url, gradcam_meta = generate_gradcam_overlay(model, img_array, filepath)
            except Exception as cam_err:
                app.logger.warning(f"[MALARIA GRAD-CAM SKIP] {cam_err}")

            # Free inference memory immediately to stay under 512 MB RAM limit
            gc.collect()

            is_pos = bool(int(pred_class) == 1)
            result = f"Infected (Parasitized) - {confidence:.1f}% Confidence" if is_pos else f"Uninfected (Healthy) - {confidence:.1f}% Confidence"
            insight_key = 'infected' if is_pos else 'uninfected'
            insights = DISEASE_INSIGHTS['malaria'][insight_key]

            patient_summary = [
                {'label': 'Image Analyzed', 'value': filename},
                {'label': 'Resolution Tested', 'value': '50 x 50 pixels (Deep CNN Microscopic Analysis)'},
                {'label': 'Detection Classification', 'value': 'Parasitized (Infected)' if is_pos else 'Uninfected (Negative)'},
                {'label': 'AI Confidence Score', 'value': f"{confidence:.1f}%"}
            ]

            report_id = generate_report_id("MALA")
            register_report(
                report_id=report_id,
                module_name="malaria",
                condition_title="Malaria Microscopic Vision Screening",
                prediction_text=result,
                is_positive=is_pos,
                confidence_score=confidence,
                is_scanner_extracted=False,
                summary_data={"patient_summary": patient_summary}
            )

            session['last_diagnosis'] = to_python_type({
                'condition': 'Malaria',
                'route': '/malaria',
                'prediction': result,
                'is_positive': is_pos,
                'confidence_score': confidence,
                'patient_summary': patient_summary,
                'report_id': report_id,
                'specialist': insights.get('specialist'),
                'urgency_window': insights.get('urgency_window'),
                'recommended_tests': insights.get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            return render_template('malaria.html', prediction=result, insights=insights, is_positive=is_pos, 
                                   patient_summary=patient_summary, uploaded_image_url=uploaded_url,
                                   gradcam_overlay_url=gradcam_overlay_url, gradcam_meta=gradcam_meta, report_id=report_id)
        except Exception as e:
            return render_template('malaria.html', error=str(e))
    return render_template('malaria.html')

# --- Pneumonia ---
@app.route('/pneumonia', methods=['GET', 'POST'])
def pneumonia():
    gate_resp = enforce_diagnosis_gate('pneumonia')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        try:
            sample_type = request.form.get('sample_type')
            filepath = None
            filename = None

            if sample_type == 'detected':
                filepath = os.path.join(app.config['SAMPLES_FOLDER'], 'pneumonia_detected.jpeg')
                filename = 'pneumonia_detected.jpeg'
                uploaded_url = url_for('static', filename='samples/pneumonia_detected.jpeg')
            else:
                if 'file' not in request.files:
                    return render_template('pneumonia.html', error="No file selected")
                file = request.files['file']
                if file.filename == '':
                    return render_template('pneumonia.html', error="No selected file")
                
                filepath, uploaded_url, val_err = validate_and_save_patient_image(file)
                if val_err:
                    return render_template('pneumonia.html', error=val_err)
                filename = os.path.basename(filepath)

            model = get_pneumonia_model()
            if model is None:
                err_detail = pneumonia_model_error or "Model file missing or deserialization failed. Check server logs."
                app.logger.error(f"Pneumonia diagnosis request aborted: {err_detail}")
                return render_template('pneumonia.html', error=f"Analysis Error: Pneumonia model could not be loaded ({err_detail})")

            img = keras_image.load_img(filepath, target_size=(150, 150))
            img_array = keras_image.img_to_array(img)
            img_array = np.expand_dims(img_array, axis=0) / 255.0
            
            pred = model.predict(img_array, verbose=0)
            prob = float(pred[0][0])
            is_pos = bool(float(prob) > 0.5)
            confidence = (prob if is_pos else (1.0 - prob)) * 100

            gradcam_overlay_url = None
            gradcam_meta = None
            try:
                from utils.gradcam import generate_gradcam_overlay
                gradcam_overlay_url, gradcam_meta = generate_gradcam_overlay(model, img_array, filepath)
            except Exception as cam_err:
                app.logger.warning(f"[PNEUMONIA GRAD-CAM SKIP] {cam_err}")

            # Free inference memory immediately to stay under 512 MB RAM limit
            gc.collect()

            result = f"Pneumonia Detected - {confidence:.1f}% Confidence" if is_pos else f"Normal Lung Fields - {confidence:.1f}% Confidence"
            insight_key = 'positive' if is_pos else 'negative'
            insights = DISEASE_INSIGHTS['pneumonia'][insight_key]

            patient_summary = [
                {'label': 'Chest X-Ray File', 'value': filename},
                {'label': 'Matrix Dimension', 'value': '150 x 150 Deep Convolutional Layer Scan'},
                {'label': 'Pulmonary Assessment', 'value': 'Consolidation / Infiltrates Present' if is_pos else 'Clear / Unremarkable'},
                {'label': 'AI Confidence Level', 'value': f"{confidence:.1f}%"}
            ]

            report_id = generate_report_id("PNEU")
            register_report(
                report_id=report_id,
                module_name="pneumonia",
                condition_title="Pneumonia Chest Radiography",
                prediction_text=result,
                is_positive=is_pos,
                confidence_score=confidence,
                is_scanner_extracted=False,
                summary_data={"patient_summary": patient_summary}
            )

            session['last_diagnosis'] = to_python_type({
                'condition': 'Pneumonia',
                'route': '/pneumonia',
                'prediction': result,
                'is_positive': is_pos,
                'confidence_score': confidence,
                'patient_summary': patient_summary,
                'report_id': report_id,
                'specialist': insights.get('specialist'),
                'urgency_window': insights.get('urgency_window'),
                'recommended_tests': insights.get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            return render_template('pneumonia.html', prediction=result, insights=insights, is_positive=is_pos,
                                   patient_summary=patient_summary, uploaded_image_url=uploaded_url,
                                   gradcam_overlay_url=gradcam_overlay_url, gradcam_meta=gradcam_meta, report_id=report_id)
        except Exception as e:
            return render_template('pneumonia.html', error=str(e))
    return render_template('pneumonia.html')

def _generate_demo_ecg(pvc: bool = False):
    """Synthesize deterministic 10s 360 Hz ECG fallback when MIT-BIH .dat files are not bundled."""
    fs = 360.0
    t = np.arange(0, 10.0, 1.0 / fs)
    sig = np.zeros_like(t)
    beats = [0.5, 1.33, 2.16, 3.00, 3.83, 4.66, 5.50, 6.33, 7.16, 8.00, 8.83, 9.60]
    pvc_idx = {3, 7} if pvc else set()
    if pvc:
        beats[3] = 2.60
        beats[7] = 5.95
    for idx, bt in enumerate(beats):
        if idx in pvc_idx:
            sig += -1.8 * np.exp(-((t - bt) / 0.045) ** 2) + 0.9 * np.exp(-((t - (bt + 0.08)) / 0.05) ** 2)
        else:
            sig += 0.12 * np.exp(-((t - (bt - 0.16)) / 0.025) ** 2)
            sig += -0.15 * np.exp(-((t - (bt - 0.025)) / 0.010) ** 2)
            sig += 1.15 * np.exp(-((t - bt) / 0.012) ** 2)
            sig += -0.25 * np.exp(-((t - (bt + 0.025)) / 0.012) ** 2)
            sig += 0.28 * np.exp(-((t - (bt + 0.24)) / 0.045) ** 2)
    return sig.tolist()


# --- ECG Arrhythmia Biosignal Screening ---
@app.route('/arrhythmia', methods=['GET', 'POST'])
def arrhythmia():
    gate_resp = enforce_diagnosis_gate('arrhythmia')
    if gate_resp:
        return gate_resp
    if request.method == 'POST':
        is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
        try:
            a_model = get_arrhythmia_model()
            if a_model is None:
                err_msg = "ECG Arrhythmia diagnostic model artifact is not loaded or missing from server."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 503
                return render_template('arrhythmia.html', error=err_msg)

            signal_data = None
            sample_rate = 360.0

            demo_type = request.form.get('demo_sample') if not request.is_json else None
            if not demo_type and request.is_json:
                req_json = request.get_json(silent=True) or {}
                demo_type = req_json.get('demo_sample')

            if demo_type in ('normal_sinus', 'mitbih_100'):
                demo_path = os.path.join(BASE_DIR, 'datasets', 'mitbih', '100.dat')
                if os.path.exists(demo_path):
                    import wfdb
                    rec = wfdb.rdrecord(os.path.join(BASE_DIR, 'datasets', 'mitbih', '100'), sampto=3600)
                    signal_data = rec.p_signal[:, 0].tolist()
                    sample_rate = float(rec.fs)
                else:
                    signal_data = _generate_demo_ecg(pvc=False)
                    sample_rate = 360.0
            elif demo_type in ('pvc_arrhythmia', 'mitbih_119'):
                demo_path = os.path.join(BASE_DIR, 'datasets', 'mitbih', '119.dat')
                if os.path.exists(demo_path):
                    import wfdb
                    rec = wfdb.rdrecord(os.path.join(BASE_DIR, 'datasets', 'mitbih', '119'), sampto=3600)
                    signal_data = rec.p_signal[:, 0].tolist()
                    sample_rate = float(rec.fs)
                else:
                    signal_data = _generate_demo_ecg(pvc=True)
                    sample_rate = 360.0

            if signal_data is None:
                if 'ecg_file' in request.files and request.files['ecg_file'].filename:
                    f = request.files['ecg_file']
                    filename = secure_filename(f.filename)
                    ext = os.path.splitext(filename)[1].lower()
                    allowed_exts = {'.csv', '.txt', '.dat', '.hea', '.tsv', '.json'}
                    if ext not in allowed_exts:
                        err_msg = f"Invalid file format '{ext}'. Allowed ECG formats: CSV, TXT, DAT, HEA, TSV, JSON."
                        if is_json_req:
                            return jsonify({"success": False, "error": err_msg}), 400
                        return render_template('arrhythmia.html', error=err_msg), 400

                    raw_bytes = f.read(10 * 1024 * 1024 + 1)
                    if len(raw_bytes) > 10 * 1024 * 1024:
                        err_msg = "ECG file exceeds maximum allowed upload size (10 MB)."
                        if is_json_req:
                            return jsonify({"success": False, "error": err_msg}), 400
                        return render_template('arrhythmia.html', error=err_msg), 400

                    content = raw_bytes.decode('utf-8', errors='ignore')
                    signal_data = content
                elif request.is_json:
                    req_json = request.get_json(silent=True) or {}
                    signal_data = req_json.get('signal') or req_json.get('signal_data')
                    sample_rate = float(req_json.get('sample_rate', 360.0))
                else:
                    signal_data = request.form.get('signal_data') or request.form.get('signal')

            if not signal_data:
                err_msg = "Please provide an ECG signal recording (upload CSV/TXT, paste telemetry data, or select a demo MIT-BIH recording)."
                if is_json_req:
                    return jsonify({"success": False, "error": err_msg}), 400
                return render_template('arrhythmia.html', error=err_msg)

            res = predict_arrhythmia(signal_data, a_model, DISEASE_INSIGHTS, sample_rate=sample_rate)

            session['last_diagnosis'] = to_python_type({
                'condition': 'ECG Arrhythmia',
                'route': '/arrhythmia',
                'prediction': res['prediction'],
                'risk_label': res['risk_label'],
                'is_positive': res['is_positive'],
                'confidence_score': res['confidence_score'],
                'patient_summary': res['patient_summary'],
                'report_id': res['report_id'],
                'specialist': res['insights'].get('specialist'),
                'urgency_window': res['insights'].get('urgency_window'),
                'recommended_tests': res['insights'].get('recommended_tests', []),
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

            if is_json_req:
                return jsonify({
                    "success": True,
                    "prediction": res['prediction'],
                    "risk_label": res['risk_label'],
                    "is_positive": res['is_positive'],
                    "confidence_score": res['confidence_score'],
                    "patient_summary": res['patient_summary'],
                    "report_id": res['report_id'],
                    "biomarker_gauges": res['biomarker_gauges'],
                    "arrhythmic_beat_count": res['arrhythmic_beat_count'],
                    "total_beats": res['total_beats'],
                    "rhythm_strip_samples": res['rhythm_strip_samples'],
                    "r_peak_indices": res['r_peak_indices'],
                    "top_risk_factors": res['top_risk_factors'],
                    "insights": res['insights']
                }), 200

            return render_template(
                'arrhythmia.html',
                prediction=res['prediction'],
                insights=res['insights'],
                is_positive=res['is_positive'],
                confidence_score=res['confidence_score'],
                patient_summary=res['patient_summary'],
                report_id=res['report_id'],
                biomarker_gauges=res['biomarker_gauges'],
                arrhythmic_beat_count=res['arrhythmic_beat_count'],
                total_beats=res['total_beats'],
                rhythm_strip_samples=json.dumps(res['rhythm_strip_samples']),
                r_peak_indices=json.dumps(res['r_peak_indices']),
                top_risk_factors=res['top_risk_factors']
            )
        except Exception as e:
            app.logger.error(f"[ARRHYTHMIA EVALUATION ERROR] {e}", exc_info=True)
            if is_json_req:
                return jsonify({"success": False, "error": str(e)}), 400
            return render_template('arrhythmia.html', error=str(e))
    return render_template('arrhythmia.html')

# --- Model Governance, Monitoring, & Research Gating Endpoints ---
@app.route('/api/catalog', methods=['GET'])
def api_catalog():
    """Returns verified model catalog with real provenance and evaluation benchmarks."""
    from utils.model_registry import get_catalog_summary
    return jsonify(get_catalog_summary()), 200

@app.route('/api/monitoring', methods=['GET'])
@require_developer
def api_monitoring():
    """Returns runtime telemetry, latency, error rates, and system resource metrics (Super Admin only)."""
    from utils.model_monitoring import get_system_telemetry
    return jsonify(get_system_telemetry()), 200

def _run_vision_screening(module_name, template_name, condition_title, report_prefix,
                          model_getter, sample_prefix, pos_label, neg_label):
    """Shared handler for 128x128 MobileNetV2 medical imaging screening modules."""
    gate_resp = enforce_diagnosis_gate(module_name)
    if gate_resp:
        return gate_resp
    if request.method != 'POST':
        return render_template(template_name)

    try:
        sample_type = request.form.get('sample_type')
        if sample_type in ('detected', 'normal'):
            filename = f"{sample_prefix}_{sample_type}.jpg"
            filepath = os.path.join(app.config['SAMPLES_FOLDER'], filename)
            uploaded_url = url_for('static', filename=f"samples/{filename}")
        else:
            file = request.files.get('file')
            if not file or file.filename == '':
                return render_template(template_name, error="No file selected")
            filepath, uploaded_url, val_err = validate_and_save_patient_image(file)
            if val_err:
                return render_template(template_name, error=val_err)
            filename = os.path.basename(filepath)

        model = model_getter()
        if model is None:
            err_detail = globals().get(f"{module_name}_model_error") or "Model file missing or deserialization failed."
            return render_template(template_name, error=f"{condition_title} model could not be loaded ({err_detail}).")

        img = keras_image.load_img(filepath, target_size=(128, 128))
        img_array = np.expand_dims(keras_image.img_to_array(img), axis=0) / 255.0
        prob = float(model.predict(img_array, verbose=0)[0][0])

        gradcam_overlay_url = None
        gradcam_meta = None
        try:
            from utils.gradcam import generate_gradcam_overlay
            gradcam_overlay_url, gradcam_meta = generate_gradcam_overlay(model, img_array, filepath)
        except Exception as cam_err:
            app.logger.warning(f"[{module_name.upper()} GRAD-CAM SKIP] {cam_err}")

        gc.collect()

        is_pos = prob >= 0.5
        confidence = (prob if is_pos else (1.0 - prob)) * 100.0
        result = f"{pos_label} - {confidence:.1f}% Confidence" if is_pos else f"{neg_label} - {confidence:.1f}% Confidence"
        insights = DISEASE_INSIGHTS[module_name]['positive' if is_pos else 'negative']

        patient_summary = [
            {'label': 'Analyzed Image', 'value': filename},
            {'label': 'Input Matrix', 'value': '128 x 128 RGB MobileNetV2'},
            {'label': 'Screening Assessment', 'value': pos_label if is_pos else neg_label},
            {'label': 'AI Confidence Level', 'value': f"{confidence:.1f}%"},
        ]

        report_id = generate_report_id(report_prefix)
        register_report(
            report_id=report_id,
            module_name=module_name,
            condition_title=condition_title,
            prediction_text=result,
            is_positive=is_pos,
            confidence_score=confidence,
            is_scanner_extracted=False,
            summary_data={"patient_summary": patient_summary}
        )

        session['last_diagnosis'] = to_python_type({
            'condition': condition_title,
            'route': f'/{module_name}',
            'prediction': result,
            'is_positive': is_pos,
            'confidence_score': confidence,
            'patient_summary': patient_summary,
            'report_id': report_id,
            'specialist': insights.get('specialist'),
            'urgency_window': insights.get('urgency_window'),
            'recommended_tests': insights.get('recommended_tests', []),
            'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })

        return render_template(
            template_name,
            prediction=result,
            insights=insights,
            is_positive=is_pos,
            patient_summary=patient_summary,
            uploaded_image_url=uploaded_url,
            gradcam_overlay_url=gradcam_overlay_url,
            gradcam_meta=gradcam_meta,
            report_id=report_id
        )
    except Exception as e:
        app.logger.error(f"[{module_name.upper()} EVALUATION ERROR] {e}", exc_info=True)
        return render_template(template_name, error=str(e))


@app.route('/diabetic_retinopathy', methods=['GET', 'POST'])
def diabetic_retinopathy():
    return _run_vision_screening(
        'diabetic_retinopathy', 'diabetic_retinopathy.html', 'Diabetic Retinopathy', 'RET',
        get_diabetic_retinopathy_model, 'retinopathy',
        'Diabetic Retinopathy Detected', 'Healthy Retinal Fundus'
    )


@app.route('/melanoma', methods=['GET', 'POST'])
def melanoma():
    return _run_vision_screening(
        'melanoma', 'melanoma.html', 'Cutaneous Melanoma', 'MEL',
        get_melanoma_model, 'melanoma',
        'Suspicious Melanocytic Lesion', 'Benign Lesion Pattern'
    )


@app.route('/tuberculosis', methods=['GET', 'POST'])
def tuberculosis():
    return _run_vision_screening(
        'tuberculosis', 'tuberculosis.html', 'Pulmonary Tuberculosis', 'TB',
        get_tuberculosis_model, 'tuberculosis',
        'Pulmonary Tuberculosis Pattern Detected', 'No Active TB Detected'
    )


@app.route('/anemia', methods=['GET', 'POST'])
def anemia():
    gate_resp = enforce_diagnosis_gate('anemia')
    if gate_resp:
        return gate_resp
    if request.method != 'POST':
        return render_template('anemia.html')

    is_json_req = bool(request.is_json or 'application/json' in request.headers.get('Accept', '') or (request.content_type and 'application/json' in request.content_type))
    try:
        req_data = request.get_json(silent=True) if request.is_json else request.form.to_dict()
        model = get_anemia_model()
        if model is None:
            err_msg = "Anemia diagnostic model is not loaded or missing from server."
            return (jsonify({"success": False, "error": err_msg}), 503) if is_json_req else render_template('anemia.html', error=err_msg)

        gender = float(req_data.get('Gender', req_data.get('gender', 0)))
        hb = float(req_data.get('Hemoglobin', req_data.get('hemoglobin', 13.5)))
        mch = float(req_data.get('MCH', req_data.get('mch', 27.5)))
        mchc = float(req_data.get('MCHC', req_data.get('mchc', 32.0)))
        mcv = float(req_data.get('MCV', req_data.get('mcv', 85.0)))

        X_df = pd.DataFrame([[gender, hb, mch, mchc, mcv]], columns=['Gender', 'Hemoglobin', 'MCH', 'MCHC', 'MCV'])
        prob = float(model.predict_proba(X_df)[0][1])
        is_pos = prob >= 0.5
        confidence = (prob if is_pos else (1.0 - prob)) * 100.0
        result = f"Anemia Indicators Detected - {confidence:.1f}% Confidence" if is_pos else f"Normal CBC Profile - {confidence:.1f}% Confidence"
        insights = DISEASE_INSIGHTS['anemia']['positive' if is_pos else 'negative']

        anemia_factors = []
        anemia_gauges = []
        try:
            from utils.diagnostic_predictor import extract_top_contributing_factors
            from utils.model_explanations import build_clinical_gauges
            anemia_factors = extract_top_contributing_factors(
                model, ['Gender', 'Hemoglobin', 'MCH', 'MCHC', 'MCV'],
                [gender, hb, mch, mchc, mcv], 'anemia'
            )
            anemia_gauges = build_clinical_gauges({'Hemoglobin': hb, 'MCH': mch, 'MCHC': mchc, 'MCV': mcv})
        except Exception as exp_err:
            app.logger.warning(f"[ANEMIA EXPLAIN SKIP] {exp_err}")

        patient_summary = [
            {'label': 'Biological Sex', 'value': 'Female (1)' if int(round(gender)) == 1 else 'Male (0)'},
            {'label': 'Hemoglobin', 'value': f"{hb:.1f} g/dL"},
            {'label': 'MCH', 'value': f"{mch:.1f} pg"},
            {'label': 'MCHC', 'value': f"{mchc:.1f} g/dL"},
            {'label': 'MCV', 'value': f"{mcv:.1f} fL"},
        ]

        report_id = generate_report_id("ANEM")
        register_report(
            report_id=report_id,
            module_name="anemia",
            condition_title="Hematologic Anemia",
            prediction_text=result,
            is_positive=is_pos,
            confidence_score=confidence,
            is_scanner_extracted=False,
            summary_data={"patient_summary": patient_summary}
        )

        session['last_diagnosis'] = to_python_type({
            'condition': 'Hematologic Anemia',
            'route': '/anemia',
            'prediction': result,
            'is_positive': is_pos,
            'confidence_score': confidence,
            'patient_summary': patient_summary,
            'report_id': report_id,
            'specialist': insights.get('specialist'),
            'urgency_window': insights.get('urgency_window'),
            'recommended_tests': insights.get('recommended_tests', []),
            'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })

        if is_json_req:
            return jsonify({
                "success": True,
                "prediction": result,
                "is_positive": is_pos,
                "confidence": round(confidence, 2),
                "probability": round(prob, 4),
                "patient_summary": patient_summary,
                "report_id": report_id,
                "insights": insights,
                "top_risk_factors": anemia_factors,
                "biomarker_gauges": anemia_gauges
            }), 200

        return render_template(
            'anemia.html',
            prediction=result,
            insights=insights,
            is_positive=is_pos,
            confidence_score=confidence,
            patient_summary=patient_summary,
            top_risk_factors=anemia_factors,
            biomarker_gauges=anemia_gauges,
            report_id=report_id
        )
    except Exception as e:
        app.logger.error(f"[ANEMIA EVALUATION ERROR] {e}", exc_info=True)
        return (jsonify({"success": False, "error": str(e)}), 400) if is_json_req else render_template('anemia.html', error=str(e))




# ============================================================================

# MEDINOVA AI CLINICAL COPILOT ENGINE (DUAL-ENGINE ARCHITECTURE)

# ============================================================================

from utils.clinical_copilot import (

    EMERGENCY_TRIGGERS,

    MEDICAL_EXPLAINERS,

    CLINICAL_DOMAINS,

    EXTENDED_SYMPTOMS_KB,

    MEDICATIONS_KB,

    GENERAL_CONVERSATION_RESPONSES,

    call_live_llm,

    medinova_clinical_copilot_engine,

    detect_clinical_domain,
    is_clinical_query,

    extract_form_auto_fill,

    analyze_patient_biomarkers,

    parse_num,

    generate_situation_action_plan as copilot_generate_action_plan,

    handle_explain_test_result as copilot_explain_test_result

)



def generate_situation_action_plan(domain_key, severity, associated_symptoms):

    """Wrapper ensuring backward compatibility with DISEASE_INSIGHTS in app.py."""

    return copilot_generate_action_plan(domain_key, severity, associated_symptoms, disease_insights=DISEASE_INSIGHTS)



def handle_explain_test_result(last_diagnosis):

    """Wrapper ensuring backward compatibility with last_diagnosis in app.py."""

    return copilot_explain_test_result(last_diagnosis)





# ============================================================================
# API ENDPOINTS: REAL-TIME AI CHATBOT STREAMING (GEMINI 3.8 FLASH)
# ============================================================================

@app.route('/api/chat/status', methods=['GET'])
def api_chat_status():
    """Returns AI model connection state and active model identifier."""
    from utils.ai_chat_service import get_gemini_credentials
    _, model_name, is_configured = get_gemini_credentials()
    return jsonify({
        'status': 'online' if is_configured else 'unconfigured',
        'has_api_key': is_configured,
        'model': model_name,
        'engine': f'Google Gemini ({model_name})' if is_configured else 'Google Gemini (Setup Required)',
        'streaming_supported': True
    })


# Concurrency limit for long-held SSE streams: guarantees max 2 concurrent chat streams,
# leaving at least 4 worker threads free for /healthz, diagnostics, auth, and appointments.
MAX_CONCURRENT_CHAT_STREAMS = 2
_chat_stream_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_CHAT_STREAMS)


@app.route('/api/chat/stream', methods=['POST'])
def api_chat_stream():
    """
    Real-time streaming AI chat endpoint for MediNova Copilot.
    Streams Server-Sent Events (SSE) directly from Google Gemini API.
    Guarded with strict thread concurrency control to prevent worker starvation.
    """
    acquired = False
    try:
        data = request.get_json(silent=True) or {}
        # Rate Limiting Guard (60 requests/minute)
        allowed, rl_err = check_rate_limit('chat_stream', limit=60, window_seconds=60)
        if not allowed:
            return jsonify({'error': rl_err}), 429

        user_message = data.get('message', '').strip()
        # Bound incoming conversation history to max 20 turns and sanitize lengths
        raw_history = data.get('history', [])
        history = []
        if isinstance(raw_history, list):
            for turn in raw_history[-20:]:
                if isinstance(turn, dict):
                    role = str(turn.get('role', 'user'))[:20]
                    t_content = str(turn.get('content', ''))[:2000]
                    history.append({'role': role, 'content': t_content})
        current_page = data.get('current_page', '')
        page_context = data.get('page_context', {})
        conversation_id = data.get('conversation_id', '')

        # Server-side validation
        if not user_message:
            return jsonify({'error': 'Message content cannot be empty.'}), 400
        if len(user_message) > 4000:
            return jsonify({'error': 'Message length exceeds the 4000-character safety limit.'}), 400

        # Retrieve active diagnostic context from session
        last_diagnosis = session.get('last_diagnosis')

        # Concurrency guard: acquire semaphore non-blocking so excess chat streams return 429 immediately
        acquired = _chat_stream_semaphore.acquire(blocking=False)
        if not acquired:
            return jsonify({
                'error': 'The clinical AI copilot is currently serving maximum concurrent consultations. Please retry in a few moments.'
            }), 429

        def generate_sse():
            from utils.ai_chat_service import stream_gemini_ai
            try:
                for event in stream_gemini_ai(
                    user_message=user_message,
                    history=history,
                    current_page=current_page,
                    page_context=page_context,
                    last_diagnosis=last_diagnosis,
                    conversation_id=conversation_id
                ):
                    yield f"data: {json.dumps(event)}\n\n"
            except Exception as e:
                app.logger.error(f"Error in chat streaming generator: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'error': 'An internal error occurred during response streaming.'})}\n\n"
            finally:
                try:
                    _chat_stream_semaphore.release()
                except ValueError:
                    pass

        return Response(
            stream_with_context(generate_sse()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache, no-transform',
                'X-Accel-Buffering': 'no'
            }
        )
    except Exception as e:
        if acquired:
            try:
                _chat_stream_semaphore.release()
            except ValueError:
                pass
        app.logger.error(f"Error initializing chat stream: {e}", exc_info=True)
        return jsonify({'error': 'Failed to initiate chat stream.'}), 500


@app.route('/api/chat', methods=['POST'])

def api_chat():

    try:

        data = request.get_json(force=True) or {}

        user_message = data.get('message', '').strip()

        current_page = data.get('current_page', '')

        page_context = data.get('page_context', {})



        initial_chips = [

            '🫀 Chest pain or high BP',

            '🩸 High blood sugar advice',

            '🦋 Thyroid or fatigue check',

            '⚡ Heart rhythm or palpitations',

            '🧪 Kidney or Liver symptom check',

            '📊 Explain my latest test result'

        ]

        initial_actions = [

            {'label': '🫀 Heart Screening', 'url': '/heart'},

            {'label': '🩸 Diabetes Screening', 'url': '/diabetes'},

            {'label': '🦋 Thyroid Screening', 'url': '/thyroid'},

            {'label': '⚡ ECG Arrhythmia', 'url': '/arrhythmia'},

            {'label': '🔍 All 9 Suites', 'url': '/features'}

        ]

        def respond(d, code=200):
            if isinstance(d, dict):
                d.setdefault('success', True)
                if 'reply' in d and 'response' not in d:
                    d['response'] = d['reply']
                elif 'response' in d and 'reply' not in d:
                    d['reply'] = d['response']
                if 'is_medical' not in d:
                    d['is_medical'] = is_clinical_query(user_message)
                if 'domain' not in d:
                    dom = detect_clinical_domain(user_message)
                    if dom and dom in CLINICAL_DOMAINS:
                        d['domain'] = CLINICAL_DOMAINS[dom]['name'].split('&')[0].strip()
                    else:
                        d['domain'] = 'Clinical Guidance' if d['is_medical'] else 'General Conversation'
                if 'quick_replies' not in d:
                    d['quick_replies'] = d.get('follow_up_chips', initial_chips)
                if 'actions' not in d:
                    d['actions'] = d.get('suggested_actions', initial_actions)
                if 'is_emergency' not in d:
                    d['is_emergency'] = any(trig in msg_lower for trig in EMERGENCY_TRIGGERS)
            return jsonify(d), code




        if not user_message:

            return respond({

                'reply': "Hi! I'm your **MediNova Clinical AI Advisor & Medical Copilot**. Tell me how you're feeling, ask any medical or general question, or choose a situation below—I'm here to provide evidence-based guidance and assist you step-by-step.",

                'quick_replies': initial_chips,

                'actions': initial_actions,

                'confidence_badge': 'Clinical Advisor Online',

                'is_emergency': False,

                'suggested_actions': initial_actions,

                'follow_up_chips': initial_chips

            })



        msg_lower = user_message.lower()



        # 1. Reset / restart check

        if msg_lower in ['reset', 'restart', 'clear', 'start over', '↺ reset consultation', 'reset chat', 'start new']:

            session['chat_state'] = {'stage': 'idle', 'topic': None, 'severity': None, 'associated_symptoms': None}

            session.pop('last_diagnosis', None)

            session['chat_history'] = []

            session.modified = True

            return respond({

                'status': 'success',

                'message': 'Chat session and diagnostic state reset successfully.',

                'reply': 'I have reset our consultation. How are you feeling right now? Pick a symptom or situation below, or describe how you feel in your own words:',

                'quick_replies': initial_chips,

                'actions': initial_actions,

                'confidence_badge': 'Advisor Reset',

                'is_emergency': False,

                'suggested_actions': initial_actions,

                'follow_up_chips': initial_chips

            })



        # 2. Check Explain my test result
        is_explain_query = any(k in msg_lower for k in [
            'explain my result', 'explain my test', 'explain my diagnosis', 'explain test result',
            'explain latest test', 'explain my latest test', 'explain results', 'my test result',
            'what caused my result', 'biomarker breakdown', 'biomarker analysis'
        ])

        if is_explain_query:
            last_diag = session.get('last_diagnosis')
            resp = handle_explain_test_result(last_diag)
            if isinstance(resp, dict):
                resp.setdefault('success', True)
                resp.setdefault('is_medical', True)
                resp.setdefault('domain', last_diag.get('condition', 'Diagnosis Breakdown') if last_diag else 'Diagnosis Breakdown')
            return respond(resp)



        # 3. Emergency Red-Flag Protocol (Preempts all conversational turns)
        if any(trig in msg_lower for trig in EMERGENCY_TRIGGERS):
            return respond(medinova_clinical_copilot_engine(user_message, current_page, page_context, session.get('last_diagnosis')))

        # 4. Retrieve conversation state

        chat_state = session.get('chat_state')

        if not isinstance(chat_state, dict):

            chat_state = {'stage': 'idle', 'topic': None, 'severity': None, 'associated_symptoms': None}



        current_stage = chat_state.get('stage', 'idle')

        current_topic = chat_state.get('topic')



        # Check if user is answering Turn 1 (Severity & Duration)

        if current_stage == 'turn1_asked' and current_topic and current_topic in CLINICAL_DOMAINS:

            d_info = CLINICAL_DOMAINS[current_topic]

            chat_state['severity'] = user_message

            chat_state['stage'] = 'turn2_asked'

            session['chat_state'] = chat_state

            session.modified = True



            is_emergency = any(trig in msg_lower for trig in EMERGENCY_TRIGGERS)



            reply = f"### 🩺 MediNova Clinical AI Advisor\n**Noted Severity & Duration:** *\"{user_message}\"*\n\nThank you for sharing that important context. To check for critical complications or red-flag warning signs:\n\n👉 **Follow-Up Question 2 of 2:**\n{d_info['q2_text']}"

            actions = [{'label': d_info['action_label'], 'url': d_info['route']}]

            if is_emergency:

                actions.insert(0, {'label': '🚨 Call 112 / 911 / 108 Immediately', 'url': '/contact'})



            return respond({

                'reply': reply,

                'quick_replies': d_info['q2_chips'],

                'actions': actions,

                'confidence_badge': f"Triage Step 2/2 • {d_info['name']}",

                'is_emergency': is_emergency,

                'suggested_actions': actions,

                'follow_up_chips': d_info['q2_chips']

            })



        # Check if user is answering Turn 2 (Red-Flag / Associated Symptoms -> Action Plan)

        elif current_stage == 'turn2_asked' and current_topic and current_topic in CLINICAL_DOMAINS:

            chat_state['associated_symptoms'] = user_message

            chat_state['stage'] = 'completed'

            session['chat_state'] = chat_state

            session.modified = True



            plan_response = generate_situation_action_plan(

                current_topic,

                chat_state.get('severity'),

                user_message

            )

            return respond(plan_response)



        # 4. Check Emergency Red Flags directly

        is_emergency = any(trig in msg_lower for trig in EMERGENCY_TRIGGERS)

        if is_emergency:

            return respond(medinova_clinical_copilot_engine(user_message, current_page, page_context, session.get('last_diagnosis')))



        # 5. Check if user explicitly presents clinical domain symptoms

        matched_domain = detect_clinical_domain(user_message)

        is_symptom_presentation = any(w in msg_lower for w in [

            'i have', 'i feel', 'suffering from', 'experiencing', 'my symptoms are', 'pain in my',

            'started having', 'high bp', 'high sugar', 'chest pain', 'palpitations', 'chills',

            'coughing', 'jaundice', 'swelling', 'lump in'

        ])



        # If user directly asks for diet or nutrition

        if any(k in msg_lower for k in ['diet', 'food', 'eat', 'avoid', 'doctor questions', 'nutrition']) and matched_domain:

            plan_response = generate_situation_action_plan(matched_domain, 'Routine Dietary Inquiry', 'General Guidance')

            return respond(plan_response)



        # If user presents symptoms and wants triage questionnaire

        if matched_domain and (is_symptom_presentation or any(chip.lower() in msg_lower for chip in initial_chips)):

            d_info = CLINICAL_DOMAINS[matched_domain]

            session['chat_state'] = {

                'stage': 'turn1_asked',

                'topic': matched_domain,

                'severity': None,

                'associated_symptoms': None

            }

            session.modified = True



            reply = f"### 🩺 MediNova Clinical AI Advisor\n**Symptom Domain Identified:** {d_info['name']}\n\nI hear your concern, and I will help you handle this safely and step-by-step. To recommend the right immediate first-aid, safe diet protocol, and matching MediNova AI screening:\n\n👉 **Follow-Up Question 1 of 2:**\n{d_info['q1_text']}"

            actions = [{'label': d_info['action_label'], 'url': d_info['route']}]

            return respond({

                'reply': reply,

                'quick_replies': d_info['q1_chips'],

                'actions': actions,

                'confidence_badge': f"Triage Step 1/2 • {d_info['name']}",

                'is_emergency': False,

                'suggested_actions': actions,

                'follow_up_chips': d_info['q1_chips']

            })



        # 6. Check Real-Time Gemini AI Copilot
        last_diagnosis = session.get('last_diagnosis')
        chat_history = session.get('chat_history', [])

        if os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY'):
            from utils.ai_chat_service import generate_sync_ai_chat
            try:
                ai_resp = generate_sync_ai_chat(
                    user_message=user_message,
                    history=chat_history,
                    current_page=current_page,
                    page_context=page_context,
                    last_diagnosis=last_diagnosis
                )
                if ai_resp and ai_resp.get('reply'):
                    if not isinstance(chat_history, list):
                        chat_history = []
                    chat_history.append({'role': 'user', 'content': user_message})
                    chat_history.append({'role': 'model', 'content': ai_resp['reply']})
                    session['chat_history'] = chat_history[-10:]
                    session.modified = True
                    return respond(ai_resp)
            except Exception as e:
                app.logger.warning(f"Sync AI chat failed, falling back: {e}")

        llm_response = call_live_llm(user_message, current_page, page_context, last_diagnosis, chat_history)
        if llm_response:
            if not isinstance(chat_history, list):
                chat_history = []
            chat_history.append({'role': 'user', 'content': user_message})
            chat_history.append({'role': 'model', 'content': llm_response['reply']})
            session['chat_history'] = chat_history[-8:]
            session.modified = True

            actions = [{'label': '🔍 Explore 9 Suites', 'url': '/features'}]
            if any(k in msg_lower for k in ['heart', 'cardiac', 'chest', 'bp']):
                actions.insert(0, {'label': '🫀 Heart Screening', 'url': '/heart'})
            elif any(k in msg_lower for k in ['diabetes', 'sugar', 'glucose', 'hba1c']):
                actions.insert(0, {'label': '🩸 Diabetes Screening', 'url': '/diabetes'})
            elif any(k in msg_lower for k in ['thyroid', 'tsh', 't3', 't4']):
                actions.insert(0, {'label': '🦋 Thyroid Screening', 'url': '/thyroid'})
            elif any(k in msg_lower for k in ['ecg', 'arrhythmia', 'palpitation']):
                actions.insert(0, {'label': '⚡ ECG Arrhythmia', 'url': '/arrhythmia'})
            elif any(k in msg_lower for k in ['kidney', 'creatinine', 'urea']):
                actions.insert(0, {'label': '🩺 Kidney Screening', 'url': '/kidney'})
            elif any(k in msg_lower for k in ['liver', 'bilirubin', 'jaundice']):
                actions.insert(0, {'label': '🧬 Liver Screening', 'url': '/liver'})
            elif any(k in msg_lower for k in ['doctor', 'hospital', 'appointment', 'specialist', 'clinic']):
                actions.insert(0, {'label': '🏥 Book Hospital Appointment', 'url': '/contact'})

            chips = ['Explain my results', 'Normal biomarker reference ranges', 'What are my next steps?', 'Check another symptom']
            is_med = is_clinical_query(user_message)
            return respond({
                'success': True,
                'reply': llm_response['reply'],
                'confidence_badge': llm_response['confidence_badge'],
                'is_emergency': False,
                'is_medical': is_med,
                'domain': detect_clinical_domain(user_message) or ('Clinical Guidance' if is_med else 'General Conversation'),
                'actions': actions,
                'quick_replies': chips,
                'suggested_actions': actions,
                'follow_up_chips': chips
            })

        # 7. Fallback to Local Comprehensive Clinical & Conversational Engine
        response_data = medinova_clinical_copilot_engine(user_message, current_page, page_context, last_diagnosis)
        if isinstance(response_data, dict):
            response_data.setdefault('success', True)
            if 'is_medical' not in response_data:
                response_data['is_medical'] = is_clinical_query(user_message)
            if 'domain' not in response_data:
                response_data['domain'] = detect_clinical_domain(user_message) or ('Clinical Guidance' if response_data['is_medical'] else 'General Conversation')
            if 'quick_replies' not in response_data:
                response_data['quick_replies'] = response_data.get('follow_up_chips', initial_chips)
            if 'actions' not in response_data:
                response_data['actions'] = response_data.get('suggested_actions', initial_actions)
        return respond(response_data)



    except Exception as e:

        app.logger.error(f"Error in /api/chat: {e}", exc_info=True)

        return jsonify({

            'reply': f"An unexpected error occurred while processing your request: {str(e)}",

            'confidence_badge': 'System Alert',

            'is_emergency': False,

            'actions': [{'label': '🏠 Return to Home', 'url': '/'}],

            'quick_replies': ['🫀 Chest pain or high BP', '🩸 High blood sugar advice', '🌡️ Fever or cough', '↺ Reset Consultation']

        }), 500





@app.route('/api/chat/reset', methods=['POST'])

@app.route('/api/chat/clear', methods=['POST'])

def api_chat_reset():

    session['chat_state'] = {'stage': 'idle', 'topic': None, 'severity': None, 'associated_symptoms': None}

    session.pop('last_diagnosis', None)

    session['chat_history'] = []

    session.modified = True

    return jsonify({

        'status': 'success',

        'message': 'Chat session and diagnostic state reset successfully.',

        'reply': "I've reset our conversation. How can I help you today? Tell me how you're feeling or choose a situation below:",

        'quick_replies': [

            '🫀 Chest pain or high BP',

            '🩸 High blood sugar advice',

            '🦋 Thyroid or fatigue check',

            '⚡ Heart rhythm or palpitations',

            '🌡️ Fever, chills, or persistent cough',

            '🧪 Kidney or Liver symptom check',

            '📊 Explain my latest test result'

        ],

        'actions': [

            {'label': '🫀 Heart Screening', 'url': '/heart'},

            {'label': '🩸 Diabetes Screening', 'url': '/diabetes'},

            {'label': '🦋 Thyroid Screening', 'url': '/thyroid'},

            {'label': '⚡ ECG Arrhythmia', 'url': '/arrhythmia'},

            {'label': '🩺 Kidney Screening', 'url': '/kidney'},

            {'label': '🔍 All 9 Diagnostic Suites', 'url': '/features'}

        ]

    })





# ============================================================================
# DEVELOPER-ONLY PORTAL & CLINICAL AUDIT GATEWAY
# Strict Security Access: dharshankumarkumar3@gmail.com Only
# (is_developer_authenticated and @require_developer are defined near top of app.py)
# ============================================================================


@app.route('/admin', methods=['GET', 'POST'])
@app.route('/admin/dashboard', methods=['GET', 'POST'])
@app.route('/dev-access', methods=['GET', 'POST'])
@app.route('/dev_access', methods=['GET', 'POST'])
@app.route('/developer/patient-records', methods=['GET', 'POST'])
def developer_patient_records():
    """
    Developer-only portal for inspecting platform status and appointment triage.
    Accessible only to dharshankumarkumar3@gmail.com with secret key or OTP.
    Zero patient visibility: Not exposed in any patient template.
    """
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)

    # 1. If already authenticated and GET request, render Dashboard view
    if request.method == 'GET':
        if is_developer_authenticated():
            appointments = list_appointments_admin()

            from utils.auth_audit import list_user_accounts, list_login_history, get_auth_summary_stats
            user_accounts = list_user_accounts(limit=200)
            login_history = list_login_history(limit=100)
            auth_stats = get_auth_summary_stats()

            # Merge with live Supabase PostgreSQL users & login activity
            try:
                from utils.supabase_service import fetch_supabase_audit_data
                sb_users, sb_logins = fetch_supabase_audit_data()
                authorized = get_authorized_dev_emails()

                known_emails = {u.get('email', '').lower() for u in user_accounts}
                for su in sb_users:
                    su_email = su.get('email', '').lower()
                    if su_email in authorized:
                        su['role'] = 'developer'
                    if su_email not in known_emails:
                        user_accounts.append(su)
                        known_emails.add(su_email)

                auth_stats['total_users'] = max(auth_stats.get('total_users', 0), len(user_accounts))

                known_logins = {(l.get('email', '').lower(), l.get('login_time', '')) for l in login_history}
                for sl in sb_logins:
                    key = (sl.get('email', '').lower(), sl.get('login_time', ''))
                    if key not in known_logins:
                        login_history.insert(0, sl)
                        known_logins.add(key)

                auth_stats['total_logins'] = max(auth_stats.get('total_logins', 0), len(login_history))
            except Exception as se:
                app.logger.warning(f"Supabase audit data fetch notice: {se}")

            from utils.google_auth_service import (
                get_google_client_id, get_google_client_secret,
                get_google_redirect_uri, is_google_oauth_configured
            )
            raw_cid = get_google_client_id()
            raw_secret = get_google_client_secret()

            if raw_cid and len(raw_cid) > 20:
                masked_cid = f"{raw_cid[:8]}...{raw_cid[-14:]}"
            elif raw_cid:
                masked_cid = raw_cid
            else:
                masked_cid = "Not Configured in Environment"

            masked_secret = f"{raw_secret[:6]}********" if raw_secret else "Not Configured in Environment"
            redirect_uri = get_google_redirect_uri()

            env_status = {
                'google_client_id_set': bool(raw_cid and not raw_cid.startswith('your_')),
                'google_client_id_preview': masked_cid,
                'google_client_secret_set': bool(raw_secret and not raw_secret.startswith('your_')),
                'google_client_secret_preview': masked_secret,
                'google_redirect_uri': redirect_uri,
                'is_oauth_ready': is_google_oauth_configured(),
                'authorized_dev_email': AUTHORIZED_DEV_EMAIL,
                'dev_key_set': bool(DEV_ACCESS_KEY),
                'gemini_api_key_set': bool(os.environ.get('GEMINI_API_KEY')),
                'gemini_model': os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
                'is_production': bool(os.environ.get('RENDER') or os.environ.get('ENV') == 'production')
            }

            from utils.supabase_service import get_supabase_status
            supabase_status = get_supabase_status()

            from utils.error_audit import list_system_errors, get_error_summary_stats
            system_errors = list_system_errors(limit=100)
            error_summary = get_error_summary_stats()

            return render_template(
                'dev_access.html',
                is_authenticated=True,
                developer_email=session.get('dev_email'),
                appointments=appointments,
                user_accounts=user_accounts,
                login_history=login_history,
                auth_stats=auth_stats,
                env_status=env_status,
                supabase_status=supabase_status,
                system_errors=system_errors,
                error_summary=error_summary
            )
        return render_template('dev_access.html', is_authenticated=False, prefill_email='')

    # 2. Handle POST: Developer Authentication Gate
    email = request.form.get('email', '').strip().lower()
    auth_method = request.form.get('auth_method', 'key').strip().lower()
    access_key = request.form.get('access_key', '').strip()
    otp_entered = request.form.get('otp', '').strip()

    # Layer 1: Authorized Admin/Developer Email Verification
    authorized_targets = get_authorized_dev_emails()
    if email not in authorized_targets:
        app.logger.warning(
            f"[SECURITY 403] Unauthorized access attempt blocked from IP {client_ip} with email '{email}'. "
            f"Authorized targets are {authorized_targets}."
        )
        return render_template(
            'dev_access.html',
            error=f"403 Forbidden: Email '{email}' is not authorized for administrator access.",
            error_code=403,
            is_authenticated=False,
            prefill_email=email
        ), 403

    # Layer 2: Verification of Key or OTP
    authenticated = False
    auth_failure_reason = ""

    if auth_method == 'otp' or otp_entered:
        with DEV_OTP_LOCK:
            cached_otp = DEV_OTP_CACHE.get('otp')
            expires_at = DEV_OTP_CACHE.get('expires_at')
            attempts = DEV_OTP_CACHE.get('attempts', 0)
            max_attempts = DEV_OTP_CACHE.get('max_attempts', 5)

            if attempts >= max_attempts:
                DEV_OTP_CACHE['otp'] = None
                DEV_OTP_CACHE['expires_at'] = None
                auth_failure_reason = "Too many failed attempts. Verification code invalidated. Please request a new OTP."
            elif not cached_otp or not expires_at:
                auth_failure_reason = "No active OTP found. Please click 'Send OTP' to request a new verification code."
            elif datetime.datetime.now() > expires_at:
                DEV_OTP_CACHE['otp'] = None
                DEV_OTP_CACHE['expires_at'] = None
                auth_failure_reason = "OTP has expired. Please request a new 6-digit code."
            elif not secrets.compare_digest(otp_entered, str(cached_otp)):
                DEV_OTP_CACHE['attempts'] = attempts + 1
                if DEV_OTP_CACHE['attempts'] >= max_attempts:
                    DEV_OTP_CACHE['otp'] = None
                    DEV_OTP_CACHE['expires_at'] = None
                    auth_failure_reason = "Too many failed attempts. Verification code invalidated. Please request a new OTP."
                else:
                    remaining = max_attempts - (attempts + 1)
                    auth_failure_reason = f"Invalid OTP verification code. {remaining} attempt(s) remaining."
            else:
                authenticated = True
                DEV_OTP_CACHE['otp'] = None
                DEV_OTP_CACHE['expires_at'] = None
                DEV_OTP_CACHE['attempts'] = 0
    else:
        # Access Key verification with constant-time comparison
        if access_key and secrets.compare_digest(access_key, DEV_ACCESS_KEY):
            authenticated = True
        else:
            auth_failure_reason = "Invalid Developer Master Access Key."

    if not authenticated:
        app.logger.warning(
            f"[SECURITY 403] Failed developer authentication attempt from IP {client_ip} for '{email}'. Reason: {auth_failure_reason}"
        )
        return render_template(
            'dev_access.html',
            error=f"403 Forbidden: {auth_failure_reason}",
            error_code=403,
            is_authenticated=False,
            prefill_email=email
        ), 403

    # Success: Establish authenticated developer session
    session['dev_authenticated'] = True
    session['dev_email'] = AUTHORIZED_DEV_EMAIL
    session['dev_login_time'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    app.logger.info(f"[SECURITY AUDIT] Developer '{AUTHORIZED_DEV_EMAIL}' successfully authenticated from IP {client_ip}.")

    try:
        from utils.auth_audit import record_user_login
        record_user_login(
            email=AUTHORIZED_DEV_EMAIL,
            name='Principal Engineer & System Administrator',
            role='developer',
            provider='developer_gate',
            login_method=f"Developer Master Gate ({auth_method.upper()})",
            ip_address=client_ip,
            user_agent=request.headers.get('User-Agent', ''),
            status='SUCCESS',
            details='Authenticated via Master Key' if auth_method == 'key' else 'Authenticated via 6-Digit Email OTP'
        )
    except Exception as e:
        app.logger.warning(f"Failed to record developer login audit: {e}")

    return redirect(url_for('developer_patient_records'))


@app.route('/developer/request-otp', methods=['POST'])
def developer_request_otp():
    """Generates and sends a 6-digit OTP to AUTHORIZED_DEV_EMAIL."""
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    data = request.get_json(silent=True) or {}
    email = data.get('email', '').strip().lower()

    if email not in get_authorized_dev_emails():
        app.logger.warning(f"[SECURITY 403] OTP generation blocked for unauthorized email '{email}' from IP {client_ip}")
        return jsonify({"success": False, "message": "403 Forbidden: Email is not authorized for developer access."}), 403

    now_ts = time.time()
    with DEV_OTP_LOCK:
        last_req = DEV_OTP_CACHE.get('last_requested_at', 0)
        cooldown = 60
        if now_ts - last_req < cooldown:
            wait_sec = int(cooldown - (now_ts - last_req))
            return jsonify({
                "success": False,
                "message": f"Rate limit reached. Please wait {wait_sec} seconds before requesting a new code."
            }), 429

        # Generate cryptographically secure 6-digit OTP
        otp_val = f"{secrets.randbelow(900000) + 100000}"
        DEV_OTP_CACHE['otp'] = otp_val
        DEV_OTP_CACHE['expires_at'] = datetime.datetime.now() + datetime.timedelta(minutes=10)
        DEV_OTP_CACHE['email'] = email
        DEV_OTP_CACHE['attempts'] = 0
        DEV_OTP_CACHE['last_requested_at'] = now_ts

    subject = "[MediNova Developer Core] One-Time Verification Code"
    body_html = f"""
    <div style="font-family: Arial, sans-serif; background: #0b1120; color: #f8fafc; padding: 24px; border-radius: 8px;">
        <h2 style="color: #38bdf8; margin-top: 0;">MediNova Developer Security Gate</h2>
        <p>You requested developer access to the MediNova Patient Diagnostic Records database.</p>
        <div style="background: #1e293b; padding: 18px; border-radius: 6px; text-align: center; margin: 20px 0;">
            <span style="font-size: 32px; font-weight: bold; letter-spacing: 6px; color: #38bdf8;">{otp_val}</span>
        </div>
        <p style="color: #94a3b8; font-size: 13px;">This code is valid for 10 minutes. If you did not request this code, no action is required.</p>
    </div>
    """
    email_sent, email_msg = send_developer_email(subject, body_html)
    if not email_sent:
        with DEV_OTP_LOCK:
            DEV_OTP_CACHE['otp'] = None
            DEV_OTP_CACHE['expires_at'] = None
        app.logger.error(f"[SECURITY OTP] Failed to send developer OTP via SMTP: {email_msg}")
        return jsonify({
            "success": False,
            "message": "Failed to deliver verification code via SMTP. Please ensure SMTP configuration is active on the server."
        }), 502

    app.logger.info(f"[SECURITY OTP] One-time verification code dispatched to developer email.")
    return jsonify({
        "success": True,
        "message": f"A 6-digit verification code has been dispatched to {AUTHORIZED_DEV_EMAIL}."
    }), 200


@app.route('/developer/logout', methods=['GET'])
def developer_logout():
    """Clear developer session, user session, and return to home page."""
    session.pop('dev_authenticated', None)
    session.pop('dev_email', None)
    session.pop('dev_login_time', None)
    try:
        from utils.google_auth_service import logout_user
        logout_user()
    except Exception:
        pass
    session.clear()
    return redirect(url_for('home', logged_out=1))


@app.route('/api/admin/appointments', methods=['GET'])
@require_developer
def api_admin_list_appointments():
    """Retrieve appointment records for authenticated clinic administrators."""
    status = request.args.get('status')
    condition = request.args.get('condition')
    appointments = list_appointments_admin(status_filter=status, condition_filter=condition)
    return jsonify({"success": True, "appointments": appointments})


@app.route('/api/admin/appointments/update-status', methods=['POST'])
@require_developer
def api_admin_update_status():
    """Perform an authenticated status transition on an appointment record with an audit entry."""
    data = request.get_json(silent=True) or {}
    ref_id = data.get('reference_id', '').strip().upper()
    new_status = data.get('status', '').strip()
    notes = data.get('admin_notes', '').strip()

    if not ref_id or not new_status:
        return jsonify({"success": False, "message": "Reference ID and target status are required."}), 400

    admin_actor = f"Clinic Admin ({session.get('dev_email', 'dharshan')})"
    success, err = update_appointment_status(ref_id, new_status, admin_actor, admin_notes=notes)
    if success:
        return jsonify({"success": True, "message": f"Appointment {ref_id} status updated to '{new_status}'."})
    return jsonify({"success": False, "message": err or "Failed to update status."}), 400


# ============================================================================
# Authenticated Patient Screening Records (Health Passport -> Supabase)
# ============================================================================

@app.route('/api/screening-records', methods=['GET'])
def api_list_screening_records():
    """Returns the authenticated user's screening records from Supabase PostgreSQL."""
    user = session.get('user')
    if not user or not isinstance(user, dict) or not user.get('uid'):
        return jsonify({"success": False, "error": "Authentication required."}), 401
    from utils.supabase_service import list_screening_records_for_user
    records = list_screening_records_for_user(str(user['uid']), limit=25)
    return jsonify({"success": True, "records": records}), 200


@app.route('/api/screening-records', methods=['POST'])
def api_create_screening_record():
    """Persists a screening record for the authenticated user in Supabase PostgreSQL."""
    user = session.get('user')
    if not user or not isinstance(user, dict) or not user.get('uid'):
        return jsonify({"success": False, "error": "Authentication required."}), 401
    data = request.get_json(silent=True) or {}
    module_name = str(data.get('module_name') or data.get('module') or 'general').strip()[:80]
    condition_title = str(data.get('condition_title') or data.get('condition') or module_name).strip()[:160]
    prediction_text = str(data.get('prediction_text') or data.get('prediction') or 'Screening recorded').strip()[:500]
    is_positive = bool(data.get('is_positive', False))
    conf = data.get('confidence_score')
    try:
        conf_val = float(conf) if conf is not None and conf != '' else None
    except (ValueError, TypeError):
        conf_val = None
    is_scanner = bool(data.get('is_scanner_extracted', False))
    summary = data.get('summary_json') if isinstance(data.get('summary_json'), dict) else {}

    from utils.supabase_service import save_screening_record
    saved = save_screening_record(
        user_id=str(user['uid']),
        module_name=module_name,
        condition_title=condition_title,
        prediction_text=prediction_text,
        is_positive=is_positive,
        confidence_score=conf_val,
        is_scanner_extracted=is_scanner,
        summary_json=summary,
    )
    if saved is None:
        return jsonify({"success": False, "error": "Unable to persist screening record."}), 503
    return jsonify({"success": True, "record": saved}), 201


@app.route('/api/screening-records', methods=['DELETE'])
def api_delete_screening_records():
    """Deletes all screening records owned by the authenticated user."""
    user = session.get('user')
    if not user or not isinstance(user, dict) or not user.get('uid'):
        return jsonify({"success": False, "error": "Authentication required."}), 401
    from utils.supabase_service import delete_screening_records_for_user
    ok = delete_screening_records_for_user(str(user['uid']))
    if not ok:
        return jsonify({"success": False, "error": "Unable to clear screening records."}), 503
    return jsonify({"success": True}), 200


@app.route('/api/screening-records/migrate', methods=['POST'])
def api_migrate_screening_records():
    """One-time migration of legacy localStorage Health Passport items into Supabase."""
    user = session.get('user')
    if not user or not isinstance(user, dict) or not user.get('uid'):
        return jsonify({"success": False, "error": "Authentication required."}), 401
    data = request.get_json(silent=True) or {}
    items = data.get('records')
    if not isinstance(items, list):
        return jsonify({"success": False, "error": "Invalid records payload."}), 400

    from utils.supabase_service import save_screening_record
    migrated = 0
    for item in items[:25]:
        if not isinstance(item, dict):
            continue
        mod = str(item.get('module_name') or item.get('module') or 'general').strip()[:80]
        cond = str(item.get('condition_title') or item.get('condition') or mod).strip()[:160]
        pred = str(item.get('prediction_text') or item.get('prediction') or item.get('result') or 'Migrated screening').strip()[:500]
        is_pos = bool(item.get('is_positive', False))
        conf = item.get('confidence_score')
        try:
            conf_val = float(conf) if conf is not None and conf != '' else None
        except (ValueError, TypeError):
            conf_val = None
        saved = save_screening_record(
            user_id=str(user['uid']),
            module_name=mod,
            condition_title=cond,
            prediction_text=pred,
            is_positive=is_pos,
            confidence_score=conf_val,
            is_scanner_extracted=bool(item.get('is_scanner_extracted', False)),
            summary_json=item.get('summary_json') if isinstance(item.get('summary_json'), dict) else {"migrated_from": "localStorage"},
        )
        if saved is not None:
            migrated += 1
    return jsonify({"success": True, "migrated": migrated}), 200


@app.route('/healthz', methods=['GET'])
def healthz():
    """Liveness probe verifying that the HTTP server is responsive."""
    return jsonify({"status": "ok", "app": "MediNova", "version": "5.0.0"}), 200


@app.route('/readyz', methods=['GET'])
def readyz():
    """
    Readiness probe verifying operational status of databases, model manifests, and runtime components.
    Returns HTTP 200 if ready for clinical traffic, or HTTP 503 if unready.
    """
    checks = {}
    is_ready = True
    import sqlite3

    # Check Appointments & Outbox Database
    try:
        from utils.appointment_db import DB_PATH as APPT_DB_PATH
        conn = sqlite3.connect(APPT_DB_PATH, timeout=3.0)
        conn.execute("SELECT 1;").fetchone()
        conn.close()
        checks["appointments_db"] = "ok"
    except Exception as e:
        checks["appointments_db"] = f"error: {e}"
        is_ready = False

    # Check Report Verifications Database
    try:
        from utils.report_verifier import DB_PATH as V_DB_PATH
        conn = sqlite3.connect(V_DB_PATH, timeout=3.0)
        conn.execute("SELECT 1;").fetchone()
        conn.close()
        checks["report_verifications_db"] = "ok"
    except Exception as e:
        checks["report_verifications_db"] = f"error: {e}"
        is_ready = False

    # Check Model Registry Manifest
    try:
        from utils.model_registry import load_registry_manifest
        manifest = load_registry_manifest()
        models = manifest.get("models", {})
        if len(models) >= 5:
            checks["model_registry"] = f"ok ({len(models)} models registered)"
        else:
            checks["model_registry"] = "warning: fewer models registered than expected"
    except Exception as e:
        checks["model_registry"] = f"error: {e}"
        is_ready = False

    status_code = 200 if is_ready else 503
    return jsonify({
        "status": "ready" if is_ready else "unready",
        "timestamp": datetime.datetime.now().isoformat(),
        "checks": checks
    }), status_code








# ============================================================================
# System Errors, Incident Detection & User Issue Telemetry Endpoints
# ============================================================================

@app.route('/api/telemetry/report-error', methods=['POST'])
def api_report_error():
    """Client-side telemetry and user issue report ingestion endpoint with rate limiting and sanitization."""
    try:
        # P1-2: Enforce rate limiting to prevent database lockouts and storage flooding
        allowed, reason = check_rate_limit('telemetry_error', limit=20, window_seconds=60)
        if not allowed:
            return jsonify({"success": False, "error": reason}), 429

        data = request.get_json(silent=True) or {}
        raw_severity = str(data.get('severity', 'ERROR')).upper().strip()
        severity = raw_severity if raw_severity in {'INFO', 'WARNING', 'ERROR', 'CRITICAL'} else 'ERROR'

        raw_category = str(data.get('category', 'USER_REPORT')).strip()
        category = re.sub(r'[^A-Za-z0-9_\-]', '', raw_category)[:50] or 'USER_REPORT'

        raw_route = str(data.get('route') or request.headers.get('Referer', '/')).strip()
        route = raw_route[:200]

        raw_message = str(data.get('message', 'User reported an issue')).strip()
        message = raw_message[:500]

        raw_details = str(data.get('details', '')).strip()
        details = raw_details[:2000]

        client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or 'unknown').split(',')[0].strip()[:64]
        user_agent = str(request.headers.get('User-Agent', ''))[:256]

        user_email = data.get('user_email')
        if not user_email:
            u = session.get('user')
            if u and isinstance(u, dict):
                user_email = u.get('email')
        if user_email:
            user_email = str(user_email).strip()[:120]

        from utils.error_audit import record_system_error
        err_id = record_system_error(
            severity=severity,
            category=category,
            route=route,
            error_message=message,
            technical_details=details,
            user_email=user_email,
            ip_address=client_ip,
            user_agent=user_agent
        )
        return jsonify({"success": True, "error_id": err_id, "message": "Issue recorded in telemetry."}), 200
    except Exception as e:
        app.logger.warning(f"Error reporting endpoint notice: {e}")
        return jsonify({"success": False, "error": str(e)}), 400


@app.route('/api/admin/errors/execute-fix', methods=['POST'])
@require_developer
def api_admin_execute_fix():
    """Executes an autonomous fix upon administrator permission approval."""
    data = request.get_json(silent=True) or {}
    error_id = data.get('error_id')
    action_type = data.get('action_type', 'generic_resolve')
    if not error_id:
        return jsonify({"success": False, "message": "error_id required."}), 400

    from utils.error_audit import execute_admin_approved_fix
    admin_email = session.get('dev_email', 'dharshankumarkumar3@gmail.com')
    result = execute_admin_approved_fix(error_id, action_type, admin_email=admin_email)
    return jsonify(result)


@app.route('/api/admin/errors/scan-now', methods=['POST'])
@require_developer
def api_admin_scan_errors():
    """Runs an immediate diagnostic error sweep across all subsystems."""
    from utils.error_audit import run_live_system_diagnostic_scan
    scan_results = run_live_system_diagnostic_scan()
    return jsonify({"success": True, "scan": scan_results})


@app.route('/api/admin/errors/simulate-auto-heal', methods=['POST'])
@require_developer
def api_admin_simulate_auto_heal():
    """Simulates a non-breaking error to test automatic self-healing."""
    from utils.error_audit import record_system_error
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    err_id = record_system_error(
        severity="WARNING",
        category="SIMULATED_AUTO_HEAL",
        route="/predict/heart",
        error_message="Simulated non-breaking telemetry lag: Offline SQLite outbox buffer activated",
        technical_details="Detector evaluated impact: does not affect page or user flow. Automated self-healing executed in 4ms.",
        user_email=session.get('dev_email', 'dharshankumarkumar3@gmail.com'),
        ip_address=client_ip
    )
    return jsonify({
        "success": True,
        "error_id": err_id,
        "auto_healed": True,
        "message": "Simulated non-breaking anomaly auto-healed with 0 user impact."
    })


@app.route('/api/admin/errors/simulate-critical', methods=['POST'])
@require_developer
def api_admin_simulate_critical():
    """Simulates a page-affecting error to test the Admin Permission Gate."""
    from utils.error_audit import record_system_error
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    err_id = record_system_error(
        severity="CRITICAL",
        category="SIMULATED_CRITICAL",
        route="/predict/clinical-triage",
        error_message="Simulated core model integrity fault: Tensors memory limit reached on /predict",
        technical_details="Detector evaluated impact: affects page functionality (patient screening blocked). Held for Admin permission.",
        user_email=session.get('dev_email', 'dharshankumarkumar3@gmail.com'),
        ip_address=client_ip
    )
    return jsonify({
        "success": True,
        "error_id": err_id,
        "requires_permission": True,
        "message": "Simulated critical error queued. Awaiting Administrator Permission Approval."
    })


@app.route('/api/admin/errors/resolve', methods=['POST'])
@require_developer
def api_admin_resolve_error():
    """Allows authenticated developer to mark an error incident as resolved."""
    data = request.get_json(silent=True) or {}
    error_id = data.get('error_id')
    admin_notes = data.get('notes', '')
    if not error_id:
        return jsonify({"success": False, "message": "error_id required."}), 400

    from utils.error_audit import resolve_system_error
    success = resolve_system_error(error_id, admin_notes)
    return jsonify({"success": success, "error_id": error_id})


@app.route('/api/admin/errors/resolve-all', methods=['POST'])
@require_developer
def api_admin_resolve_all_errors():
    """Allows authenticated developer to bulk resolve all active errors."""
    from utils.error_audit import resolve_all_active_errors
    count = resolve_all_active_errors()
    return jsonify({"success": True, "resolved_count": count})


@app.route('/api/admin/errors/simulate-test', methods=['POST'])
@require_developer
def api_admin_simulate_test_error():
    """Generates a test error incident to verify real-time monitoring and alert notification."""
    data = request.get_json(silent=True) or {}
    sev = data.get('severity', 'WARNING')
    msg = data.get('message', 'Simulated Diagnostic Telemetry Alert: Model latency boundary test')
    from utils.error_audit import record_system_error
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    err_id = record_system_error(
        severity=sev,
        category='SIMULATED_TEST',
        route='/admin/test-telemetry',
        error_message=msg,
        technical_details='Test incident created by administrator to verify error column and notification indicators.',
        user_email=session.get('dev_email', 'dharshankumarkumar3@gmail.com'),
        ip_address=client_ip
    )
    return jsonify({"success": True, "error_id": err_id, "message": "Simulated test error logged."})


# ============================================================================
# GLOBAL ERROR HANDLERS (P2-12: Standardized JSON Envelopes for API Requests)
# ============================================================================

def _is_api_request():
    return bool(
        request.path.startswith('/api/') or
        request.path.startswith('/telemetry/') or
        request.is_json or
        'application/json' in request.headers.get('Accept', '')
    )

@app.errorhandler(400)
def handle_bad_request(e):
    if _is_api_request():
        msg = getattr(e, 'description', 'Bad Request')
        return jsonify({"success": False, "error": str(msg), "status_code": 400}), 400
    return render_template('home.html', error=str(e)), 400

@app.errorhandler(404)
def handle_not_found(e):
    if _is_api_request():
        return jsonify({"success": False, "error": "Endpoint or resource not found.", "status_code": 404}), 404
    return render_template('home.html', error="Requested resource not found."), 404

@app.errorhandler(405)
def handle_method_not_allowed(e):
    if _is_api_request():
        return jsonify({"success": False, "error": "HTTP method not allowed for this endpoint.", "status_code": 405}), 405
    return render_template('home.html', error="Method Not Allowed"), 405

@app.errorhandler(500)
def handle_internal_server_error(e):
    app.logger.error(f"[GLOBAL 500 HANDLER] Internal Server Error on {request.path}: {e}", exc_info=True)
    if _is_api_request():
        return jsonify({"success": False, "error": "An internal clinical server error occurred. Please retry or contact system administrator.", "status_code": 500}), 500
    return render_template('home.html', error="An unexpected system error occurred."), 500


# ============================================================================
# SESSION COOKIE OVERFLOW GUARD (P2-9: Enforce 3800-byte Cookie Safety Bound)
# ============================================================================

@app.after_request
def enforce_session_cookie_budget(response):
    """
    Guards client sessions against 4096-byte browser cookie overflow (P2-9).
    Prunes verbose chat history or diagnostics if serialized cookie approaches limit.
    """
    for header, value in response.headers:
        if header.lower() == 'set-cookie' and 'session=' in value:
            if len(value) > 3800:
                app.logger.warning(f"[SESSION GUARD] Cookie size ({len(value)} bytes) approaching 4KB browser limit. Pruning session state.")
                if 'chat_history' in session and len(session['chat_history']) > 2:
                    session['chat_history'] = session['chat_history'][-2:]
                    session.modified = True
                if 'last_diagnosis' in session and isinstance(session['last_diagnosis'], dict):
                    diag = session['last_diagnosis']
                    session['last_diagnosis'] = {
                        'condition': diag.get('condition'),
                        'route': diag.get('route'),
                        'prediction': diag.get('prediction'),
                        'is_positive': diag.get('is_positive'),
                        'confidence_score': diag.get('confidence_score'),
                        'report_id': diag.get('report_id')
                    }
                    session.modified = True
            break
    return response


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n* MediNova Enterprise Core starting on http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
