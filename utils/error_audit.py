"""
MediNova System Error Audit & User Issue Telemetry Engine
=========================================================
Captures, persists, and monitors application runtime errors, AI pipeline failures,
HTTP exceptions, client-side JavaScript crashes, and user-reported issue tickets.
Data is stored locally in SQLite and synchronized to Cloud Firestore collection 'system_errors'
to ensure zero telemetry loss across ephemeral server restarts and cloud deployments.
"""

import os
import sqlite3
import datetime
import uuid
import logging
import traceback
from typing import Dict, List, Any, Optional

logger = logging.getLogger("medinova.error_audit")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.environ.get("APPOINTMENTS_DB_PATH") or os.path.join(BASE_DIR, "medinova_appointments.db")


def get_db_connection() -> sqlite3.Connection:
    """Creates a thread-safe connection with row_factory enabled."""
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_error_audit_db():
    """Initializes system_error_audit table with necessary indexes."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_error_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            error_id TEXT UNIQUE NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            formatted_time TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'ERROR',
            category TEXT NOT NULL DEFAULT 'SYSTEM',
            route TEXT DEFAULT '/',
            error_message TEXT NOT NULL,
            technical_details TEXT,
            user_email TEXT DEFAULT 'Anonymous',
            ip_address TEXT DEFAULT 'Unknown',
            user_agent TEXT,
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            resolved_at TIMESTAMP,
            admin_notes TEXT
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_err_status ON system_error_audit(status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_err_severity ON system_error_audit(severity);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_err_timestamp ON system_error_audit(timestamp);")
        conn.commit()
        logger.info(f"[ERROR AUDIT INIT] Verified system_error_audit table at {DB_PATH}")
    except Exception as e:
        logger.error(f"[ERROR AUDIT INIT FAILED] {e}")
    finally:
        conn.close()


def _sync_error_to_firestore(error_record: Dict[str, Any]):
    """Best-effort asynchronous backup to Cloud Firestore 'system_errors' collection."""
    try:
        from utils.firebase_service import get_firebase_config
        cfg = get_firebase_config()
        project_id = cfg.get("projectId")
        api_key = cfg.get("apiKey")
        if not project_id:
            return

        import requests
        err_id = error_record.get("error_id")
        url_suffix = f"?key={api_key}" if api_key and not api_key.startswith("your_") else ""
        url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/system_errors/{err_id}{url_suffix}"

        body = {
            "fields": {
                "error_id": {"stringValue": str(err_id)},
                "formatted_time": {"stringValue": str(error_record.get("formatted_time", ""))},
                "severity": {"stringValue": str(error_record.get("severity", "ERROR"))},
                "category": {"stringValue": str(error_record.get("category", "SYSTEM"))},
                "route": {"stringValue": str(error_record.get("route", "/"))},
                "error_message": {"stringValue": str(error_record.get("error_message", ""))[:1000]},
                "technical_details": {"stringValue": str(error_record.get("technical_details", ""))[:2000]},
                "user_email": {"stringValue": str(error_record.get("user_email", "Anonymous"))},
                "ip_address": {"stringValue": str(error_record.get("ip_address", "Unknown"))},
                "status": {"stringValue": str(error_record.get("status", "ACTIVE"))}
            }
        }
        requests.patch(url, json=body, timeout=4)
    except Exception as fe:
        logger.debug(f"[FIRESTORE ERROR SYNC NOTICE] {fe}")


def record_system_error(
    severity: str = "ERROR",
    category: str = "SYSTEM",
    route: str = "/",
    error_message: str = "An unexpected error occurred",
    technical_details: Optional[str] = None,
    user_email: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> str:
    """
    Logs an application error or user-facing issue into SQLite and Firestore.
    Returns the unique error_id generated.
    """
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    formatted_time = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    rand_suffix = uuid.uuid4().hex[:6].upper()
    error_id = f"ERR-{now_utc.strftime('%Y%m%d')}-{rand_suffix}"

    sev = severity.upper()
    if sev not in ("CRITICAL", "ERROR", "WARNING", "USER_REPORTED"):
        sev = "ERROR"

    record = {
        "error_id": error_id,
        "formatted_time": formatted_time,
        "severity": sev,
        "category": category.upper(),
        "route": route or "/",
        "error_message": error_message or "Unknown exception",
        "technical_details": technical_details or "",
        "user_email": user_email or "Anonymous",
        "ip_address": ip_address or "Unknown",
        "user_agent": user_agent or "Unknown",
        "status": "ACTIVE"
    }

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO system_error_audit (
            error_id, formatted_time, severity, category, route,
            error_message, technical_details, user_email, ip_address,
            user_agent, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (
            record["error_id"], record["formatted_time"], record["severity"],
            record["category"], record["route"], record["error_message"],
            record["technical_details"], record["user_email"], record["ip_address"],
            record["user_agent"], record["status"]
        ))
        conn.commit()
        conn.close()
        logger.info(f"[ERROR AUDIT LOGGED] {error_id} [{sev} / {category}] on {route}: {error_message[:80]}")
    except Exception as e:
        logger.error(f"[ERROR AUDIT SQL ERROR] {e}")

    # Synchronize to Firestore
    _sync_error_to_firestore(record)
    return error_id


def list_system_errors(limit: int = 100, severity: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Fetches error records from SQLite, merging with any recent Cloud Firestore records.
    """
    results = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "SELECT * FROM system_error_audit WHERE 1=1"
        params = []
        if severity:
            query += " AND severity = ?"
            params.append(severity.upper())
        if status:
            query += " AND status = ?"
            params.append(status.upper())
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            results.append(dict(r))
        conn.close()
    except Exception as e:
        logger.error(f"[ERROR AUDIT FETCH FAILED] {e}")

    # Merge from Cloud Firestore if available
    try:
        from utils.firebase_service import get_firebase_config
        cfg = get_firebase_config()
        project_id = cfg.get("projectId")
        api_key = cfg.get("apiKey")
        if project_id:
            import requests
            url_suffix = f"?key={api_key}" if api_key and not api_key.startswith("your_") else ""
            url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/system_errors{url_suffix}"
            resp = requests.get(url, timeout=3)
            if resp.status_code == 200:
                docs = resp.json().get("documents", [])
                existing_ids = {e.get("error_id") for e in results}
                for doc in docs:
                    f = doc.get("fields", {})
                    eid = f.get("error_id", {}).get("stringValue", "")
                    if eid and eid not in existing_ids:
                        results.append({
                            "error_id": eid,
                            "formatted_time": f.get("formatted_time", {}).get("stringValue", "Recent"),
                            "severity": f.get("severity", {}).get("stringValue", "ERROR"),
                            "category": f.get("category", {}).get("stringValue", "SYSTEM"),
                            "route": f.get("route", {}).get("stringValue", "/"),
                            "error_message": f.get("error_message", {}).get("stringValue", "Error detected"),
                            "technical_details": f.get("technical_details", {}).get("stringValue", ""),
                            "user_email": f.get("user_email", {}).get("stringValue", "Anonymous"),
                            "ip_address": f.get("ip_address", {}).get("stringValue", "Unknown"),
                            "status": f.get("status", {}).get("stringValue", "ACTIVE"),
                            "admin_notes": ""
                        })
                        existing_ids.add(eid)
    except Exception as fe:
        logger.debug(f"[FIRESTORE ERROR MERGE NOTICE] {fe}")

    # Sort descending by timestamp / error_id
    results.sort(key=lambda x: str(x.get("formatted_time", "")), reverse=True)
    return results[:limit]


def get_error_summary_stats() -> Dict[str, Any]:
    """Returns high-level statistics for the admin dashboard error monitoring tab."""
    errors = list_system_errors(limit=200)
    total = len(errors)
    active = sum(1 for e in errors if e.get("status") == "ACTIVE")
    critical = sum(1 for e in errors if e.get("severity") == "CRITICAL" and e.get("status") == "ACTIVE")
    warning = sum(1 for e in errors if e.get("severity") == "WARNING")
    user_reported = sum(1 for e in errors if e.get("severity") == "USER_REPORTED")

    last_time = errors[0].get("formatted_time") if errors else "No Recent Incidents"

    if critical > 0:
        health_status = "Action Required (Critical Alert)"
        health_class = "danger"
    elif active > 0:
        health_status = "Attention Needed (Active Issues)"
        health_class = "warning"
    else:
        health_status = "100% Operational (Healthy)"
        health_class = "success"

    return {
        "total_errors": total,
        "active_errors": active,
        "critical_count": critical,
        "warning_count": warning,
        "user_reported_count": user_reported,
        "last_error_time": last_time,
        "health_status": health_status,
        "health_class": health_class
    }


def resolve_system_error(error_id: str, admin_notes: Optional[str] = None) -> bool:
    """Marks an incident as RESOLVED in SQLite and Firestore."""
    now_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    success = False
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE system_error_audit
        SET status = 'RESOLVED', resolved_at = CURRENT_TIMESTAMP, admin_notes = ?
        WHERE error_id = ?;
        """, (admin_notes or f"Resolved by administrator at {now_str}", error_id))
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
    except Exception as e:
        logger.error(f"[RESOLVE ERROR FAILED] {e}")

    try:
        from utils.firebase_service import get_firebase_config
        cfg = get_firebase_config()
        project_id = cfg.get("projectId")
        api_key = cfg.get("apiKey")
        if project_id:
            import requests
            url_suffix = f"?key={api_key}" if api_key and not api_key.startswith("your_") else ""
            url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/system_errors/{error_id}{url_suffix}"
            patch_body = {
                "fields": {
                    "status": {"stringValue": "RESOLVED"},
                    "admin_notes": {"stringValue": admin_notes or f"Resolved at {now_str}"}
                }
            }
            requests.patch(url, json=patch_body, timeout=4)
    except Exception:
        pass

    return success


def resolve_all_active_errors() -> int:
    """Marks all currently ACTIVE incidents as RESOLVED."""
    now_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    count = 0
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE system_error_audit
        SET status = 'RESOLVED', resolved_at = CURRENT_TIMESTAMP, admin_notes = ?
        WHERE status = 'ACTIVE';
        """, (f"Bulk resolved by administrator at {now_str}",))
        conn.commit()
        count = cursor.rowcount
        conn.close()
    except Exception as e:
        logger.error(f"[RESOLVE ALL ERRORS FAILED] {e}")
    return count
