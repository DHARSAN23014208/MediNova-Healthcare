"""
MediNova Official Clinical Report Verification & Cryptographic Gateway
======================================================================
Provides durable, HIPAA-aligned verification registry for all generated
patient screening reports. Backed by dedicated persistent SQLite database
(report_verifications.db) with HMAC-SHA256 tamper-evident integrity seals.
"""

import os
import hmac
import hashlib
import sqlite3
import datetime
import json
import logging
import secrets
from io import BytesIO
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("medinova.report_verifier")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.environ.get("REPORT_VERIFICATION_DB_PATH") or os.path.join(BASE_DIR, "report_verifications.db")
LEGACY_DB_PATH = os.path.join(BASE_DIR, "medinova_appointments.db")

BLOCKED_SECRETS = (
    "medinova-clinical-report-seal-secret-2026",
    "medinova_clinical_report_seal_secret_2026",
    "medinova-clinical-secret-key-2026",
    "default-secret-key",
    "secret",
    "changeme",
    "12345678"
)


_LOCAL_EPHEMERAL_SIGNING_SECRET: Optional[str] = None


def is_production_environment() -> bool:
    """Detects whether application is running under production or staging mode."""
    app_env = os.environ.get("APP_ENV", "").lower()
    flask_env = os.environ.get("FLASK_ENV", "").lower()
    env = os.environ.get("ENV", "").lower()
    return bool(
        app_env in ("production", "staging")
        or flask_env in ("production", "staging")
        or env in ("production", "staging")
        or os.environ.get("RENDER") == "true"
        or os.environ.get("PRODUCTION", "").lower() in ["true", "1", "yes"]
    )


def get_signing_secret() -> str:
    """
    Retrieve report signing secret dynamically.
    Enforces independent secret, minimum length, and fails closed in production and staging.
    """
    global _LOCAL_EPHEMERAL_SIGNING_SECRET
    secret = os.environ.get("REPORT_SIGNING_SECRET")
    is_prod_or_staging = is_production_environment()

    if is_prod_or_staging:
        if not secret:
            raise RuntimeError(
                "CRITICAL SECURITY ERROR: REPORT_SIGNING_SECRET must be configured independently in production and staging. "
                "Do not rely on fallback secrets or Flask session keys."
            )
        if secret in BLOCKED_SECRETS:
            raise RuntimeError("CRITICAL SECURITY ERROR: Known default REPORT_SIGNING_SECRET cannot be used in production or staging.")
        if len(secret) < 32:
            raise RuntimeError("CRITICAL SECURITY ERROR: REPORT_SIGNING_SECRET must be at least 32 characters in production or staging.")
        session_secret = os.environ.get("SECRET_KEY")
        if session_secret and hmac.compare_digest(secret, session_secret):
            raise RuntimeError("CRITICAL SECURITY ERROR: REPORT_SIGNING_SECRET must be independent from Flask SECRET_KEY.")
        return secret

    is_testing = (
        os.environ.get("TESTING", "").lower() in ["true", "1", "yes"]
        or os.environ.get("FLASK_TESTING", "").lower() in ["true", "1", "yes"]
    )
    if is_testing:
        return secret or "test-report-seal-secret-for-testing-only-32chars"

    if not secret:
        if not _LOCAL_EPHEMERAL_SIGNING_SECRET:
            _LOCAL_EPHEMERAL_SIGNING_SECRET = secrets.token_hex(32)
        secret = _LOCAL_EPHEMERAL_SIGNING_SECRET

    return secret


def get_db():
    """Create a thread-safe connection to report_verifications.db with WAL mode and busy timeout (P1-5)."""
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
    except Exception:
        pass
    return conn


_VERIFIER_DB_INITIALIZED = False

def init_report_verifier_db(force: bool = False):
    """
    Initializes the report_verifications table in report_verifications.db.
    Safely migrates historical records from legacy database if present.
    Cached via _VERIFIER_DB_INITIALIZED to eliminate redundant DDL on every query (P3-4).
    """
    global _VERIFIER_DB_INITIALIZED
    if _VERIFIER_DB_INITIALIZED and not force:
        return

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS report_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                module_name TEXT NOT NULL,
                condition_title TEXT NOT NULL,
                prediction_text TEXT NOT NULL,
                is_positive INTEGER NOT NULL,
                confidence_score REAL,
                is_scanner_extracted INTEGER DEFAULT 0,
                summary_json TEXT,
                verification_hash TEXT NOT NULL
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_rep_id ON report_verifications (report_id)")
        conn.commit()

        # Migrate legacy records if table exists in medinova_appointments.db and target table has fewer records
        if os.path.exists(LEGACY_DB_PATH) and LEGACY_DB_PATH != DB_PATH:
            try:
                cur.execute("SELECT COUNT(*) FROM report_verifications")
                target_count = cur.fetchone()[0]
                if target_count == 0:
                    leg_conn = None
                    try:
                        leg_conn = sqlite3.connect(LEGACY_DB_PATH, timeout=10.0)
                        leg_cur = leg_conn.cursor()
                        leg_cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='report_verifications'")
                        if leg_cur.fetchone():
                            leg_cur.execute("""
                                SELECT report_id, created_at, module_name, condition_title,
                                       prediction_text, is_positive, confidence_score,
                                       is_scanner_extracted, summary_json, verification_hash
                                FROM report_verifications
                            """)
                            rows = leg_cur.fetchall()
                            if rows:
                                cur.executemany("""
                                    INSERT OR IGNORE INTO report_verifications (
                                        report_id, created_at, module_name, condition_title,
                                        prediction_text, is_positive, confidence_score,
                                        is_scanner_extracted, summary_json, verification_hash
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """, rows)
                                conn.commit()
                                logger.info(f"[VERIFIER DB] Migrated {len(rows)} historical records to {DB_PATH}")
                    finally:
                        if leg_conn:
                            leg_conn.close()
            except Exception as mig_err:
                logger.warning(f"[VERIFIER DB] Legacy migration notice: {mig_err}")

        _VERIFIER_DB_INITIALIZED = True
    except Exception as e:
        logger.error(f"[VERIFIER DB] Init failed: {e}")
    finally:
        conn.close()


def compute_canonical_report_payload(
    report_id: str,
    module_name: str,
    created_at: str,
    condition_title: str,
    prediction_text: str,
    is_positive: bool,
    confidence_score: Optional[float],
    is_scanner_extracted: bool,
    summary_json: Optional[str]
) -> bytes:
    """
    Constructs a deterministic canonical byte string encompassing all immutable report fields.
    Version: 2 (v2)
    """
    conf_val = None
    if confidence_score is not None:
        try:
            conf_val = round(float(confidence_score), 4)
        except (ValueError, TypeError):
            conf_val = None

    parsed_summary = {}
    if summary_json:
        if isinstance(summary_json, str):
            try:
                parsed_summary = json.loads(summary_json)
            except Exception:
                parsed_summary = {"raw": summary_json}
        elif isinstance(summary_json, dict):
            parsed_summary = summary_json

    canonical_dict = {
        "version": 2,
        "report_id": str(report_id).strip().upper(),
        "module_name": str(module_name).strip().lower(),
        "created_at": str(created_at).strip(),
        "condition_title": str(condition_title).strip(),
        "prediction_text": str(prediction_text).strip(),
        "is_positive": 1 if is_positive else 0,
        "confidence_score": conf_val,
        "is_scanner_extracted": 1 if is_scanner_extracted else 0,
        "summary": parsed_summary
    }
    return json.dumps(canonical_dict, sort_keys=True, separators=(',', ':')).encode('utf-8')


def generate_verification_hash(
    report_id: str,
    module_name: str,
    created_at: str,
    condition_title: str = "",
    prediction_text: str = "",
    is_positive: bool = False,
    confidence_score: Optional[float] = None,
    is_scanner_extracted: bool = False,
    summary_data: Optional[Any] = None
) -> str:
    """
    Computes HMAC-SHA256 integrity seal over all critical report fields.
    Format: MNV2-{32 hex chars}
    """
    secret = get_signing_secret()
    summary_str = json.dumps(summary_data or {}) if isinstance(summary_data, dict) else (summary_data or "{}")
    payload = compute_canonical_report_payload(
        report_id=report_id,
        module_name=module_name,
        created_at=created_at,
        condition_title=condition_title,
        prediction_text=prediction_text,
        is_positive=is_positive,
        confidence_score=confidence_score,
        is_scanner_extracted=is_scanner_extracted,
        summary_json=summary_str
    )
    sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest().upper()
    return f"MNV2-{sig[:32]}"


def verify_report_integrity(record: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Verifies that the HMAC-SHA256 signature matches all fields in the record.
    Returns (is_valid, reason).
    """
    stored_hash = record.get("verification_hash", "")
    if not stored_hash:
        return False, "Missing cryptographic signature."

    secret = get_signing_secret()

    # 1. Check current V2 signature (covers all immutable clinical fields)
    expected_payload = compute_canonical_report_payload(
        report_id=record.get("report_id", ""),
        module_name=record.get("module_name", ""),
        created_at=record.get("created_at", ""),
        condition_title=record.get("condition_title", ""),
        prediction_text=record.get("prediction_text", ""),
        is_positive=bool(record.get("is_positive")),
        confidence_score=record.get("confidence_score"),
        is_scanner_extracted=bool(record.get("is_scanner_extracted")),
        summary_json=record.get("summary_json")
    )
    expected_sig = hmac.new(secret.encode("utf-8"), expected_payload, hashlib.sha256).hexdigest().upper()
    expected_hash_v2 = f"MNV2-{expected_sig[:32]}"

    if hmac.compare_digest(stored_hash, expected_hash_v2):
        return True, "Authentic cryptographic seal verified (HMAC-SHA256 V2)."

    # 2. Check legacy V1 signature (from before v2 hardening)
    # V1 signature format: 24 hex characters signing report_id|module_name|created_at
    legacy_msg = f"{record.get('report_id')}|{record.get('module_name')}|{record.get('created_at')}".encode("utf-8")
    legacy_hash = hmac.new(secret.encode("utf-8"), legacy_msg, hashlib.sha256).hexdigest()[:24].upper()
    if hmac.compare_digest(stored_hash, legacy_hash):
        return False, "Legacy unsealed report: cryptographic seal does not bind clinical results. Re-certification required."

    return False, "Cryptographic signature mismatch: report content, prediction, confidence, or timestamp has been altered."


def register_report(
    report_id: str,
    module_name: str,
    condition_title: str,
    prediction_text: str,
    is_positive: bool,
    confidence_score: Optional[float],
    is_scanner_extracted: bool = False,
    summary_data: Optional[Dict[str, Any]] = None
) -> str:
    """
    Registers a report verification record with full cryptographic binding.
    Returns verification_hash.
    """
    init_report_verifier_db()
    conn = get_db()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    v_hash = generate_verification_hash(
        report_id=report_id,
        module_name=module_name,
        created_at=now_str,
        condition_title=condition_title,
        prediction_text=prediction_text,
        is_positive=is_positive,
        confidence_score=confidence_score,
        is_scanner_extracted=is_scanner_extracted,
        summary_data=summary_data
    )

    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO report_verifications (
                report_id, created_at, module_name, condition_title,
                prediction_text, is_positive, confidence_score,
                is_scanner_extracted, summary_json, verification_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(report_id) DO UPDATE SET
                created_at=excluded.created_at,
                module_name=excluded.module_name,
                condition_title=excluded.condition_title,
                prediction_text=excluded.prediction_text,
                is_positive=excluded.is_positive,
                confidence_score=excluded.confidence_score,
                is_scanner_extracted=excluded.is_scanner_extracted,
                summary_json=excluded.summary_json,
                verification_hash=excluded.verification_hash
        """, (
            report_id,
            now_str,
            module_name,
            condition_title,
            prediction_text,
            1 if is_positive else 0,
            float(confidence_score) if confidence_score is not None else None,
            1 if is_scanner_extracted else 0,
            json.dumps(summary_data or {}),
            v_hash
        ))
        conn.commit()
        # Best-effort server-side dual-write to Supabase PostgreSQL (never breaks local verification)
        try:
            from utils.supabase_service import save_medical_report_record
            save_medical_report_record(
                report_id=report_id,
                user_id=None,
                module_name=module_name,
                condition_title=condition_title,
                prediction_text=prediction_text,
                verification_hash=v_hash,
                is_positive=bool(is_positive),
                confidence_score=float(confidence_score) if confidence_score is not None else None,
                is_scanner_extracted=bool(is_scanner_extracted),
                summary_json=summary_data or {},
            )
        except Exception:
            pass
        return v_hash
    except Exception as e:
        logger.error(f"[VERIFIER DB] Registration error for {report_id}: {e}")
        return v_hash
    finally:
        conn.close()


def get_verified_report(report_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieves verified report record by report_id (case-insensitive and trimmed),
    and validates cryptographic seal with hmac.compare_digest.
    """
    if not report_id:
        return None
    init_report_verifier_db()
    conn = get_db()
    clean_id = report_id.strip()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM report_verifications WHERE UPPER(report_id) = UPPER(?)", (clean_id,))
        row = cur.fetchone()
        if not row:
            return None
        record = dict(row)
        is_valid, reason = verify_report_integrity(record)
        record["is_authentic"] = is_valid
        record["verification_message"] = reason
        return record
    except Exception as e:
        logger.error(f"[VERIFIER DB] Fetch error for {report_id}: {e}")
        return None
    finally:
        conn.close()


def generate_qr_code_image(report_id: str, base_url: str) -> bytes:
    """
    Generates a PNG QR code for the public verification link.
    Guarantees no external third-party image dependencies.
    """
    import qrcode
    clean_base = base_url.rstrip("/")
    verification_url = f"{clean_base}/verify-report/{report_id}"

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(verification_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()
