"""
MediNova Authentication Audit & User Account Management Service
==============================================================
Secure, persistent audit logging for user logins and registered clinical profiles.
Features:
- Parameterized SQLite queries to prevent SQL injection.
- User account profiling (Google OAuth, Google GIS, Developer Gate).
- Complete login activity history (timestamp, IP address, user-agent, method).
- Administrative statistics and query helpers for the /admin portal.
"""

import os
import sqlite3
import datetime
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger("medinova.auth_audit")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.environ.get("APPOINTMENTS_DB_PATH") or os.path.join(BASE_DIR, "medinova_appointments.db")


def get_db_connection() -> sqlite3.Connection:
    """Create a thread-safe connection with row_factory enabled."""
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_auth_audit_db():
    """Initializes user_accounts and login_audit tables if not existing."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            given_name TEXT,
            family_name TEXT,
            picture TEXT,
            provider TEXT NOT NULL DEFAULT 'google',
            google_id TEXT,
            role TEXT NOT NULL DEFAULT 'patient',
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_ip TEXT,
            last_user_agent TEXT,
            login_count INTEGER DEFAULT 1
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usr_email ON user_accounts(email);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usr_role ON user_accounts(role);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usr_last_login ON user_accounts(last_login);")

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS login_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            name TEXT,
            role TEXT NOT NULL DEFAULT 'patient',
            provider TEXT NOT NULL,
            login_method TEXT NOT NULL,
            ip_address TEXT,
            user_agent TEXT,
            status TEXT DEFAULT 'SUCCESS',
            login_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            details TEXT
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_email ON login_audit_log(email);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_time ON login_audit_log(login_time);")
        conn.commit()
        logger.info(f"[AUTH AUDIT INIT] User accounts and login audit tables verified at {DB_PATH}")
    except Exception as e:
        logger.error(f"[AUTH AUDIT DB INIT ERROR] {e}", exc_info=True)
    finally:
        conn.close()


def record_user_login(
    email: str,
    name: str = "",
    role: str = "patient",
    provider: str = "google",
    login_method: str = "Google OAuth 2.0",
    google_id: str = "",
    picture: str = "",
    given_name: str = "",
    family_name: str = "",
    ip_address: str = "",
    user_agent: str = "",
    status: str = "SUCCESS",
    details: str = ""
) -> bool:
    """Records a user login event and updates their persistent account profile."""
    if not email or not isinstance(email, str):
        return False

    email = email.strip().lower()
    if not email:
        return False

    name = (name or email.split('@')[0]).strip()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # 1. Update or insert user profile
        cursor.execute("SELECT id, login_count FROM user_accounts WHERE email = ?", (email,))
        row = cursor.fetchone()
        if row:
            user_id = row['id']
            new_count = (row['login_count'] or 0) + 1
            cursor.execute("""
                UPDATE user_accounts 
                SET last_login = ?, login_count = ?, last_ip = ?, last_user_agent = ?,
                    name = COALESCE(NULLIF(?, ''), name),
                    picture = COALESCE(NULLIF(?, ''), picture),
                    google_id = COALESCE(NULLIF(?, ''), google_id),
                    role = CASE WHEN role = 'developer' THEN 'developer' ELSE ? END
                WHERE id = ?
            """, (now_str, new_count, ip_address, user_agent, name, picture, google_id, role, user_id))
        else:
            cursor.execute("""
                INSERT INTO user_accounts 
                (email, name, given_name, family_name, picture, provider, google_id, role, first_seen, last_login, last_ip, last_user_agent, login_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (email, name, given_name, family_name, picture, provider, google_id, role, now_str, now_str, ip_address, user_agent))

        # 2. Append login audit trail
        cursor.execute("""
            INSERT INTO login_audit_log
            (email, name, role, provider, login_method, ip_address, user_agent, status, login_time, details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (email, name, role, provider, login_method, ip_address, user_agent, status, now_str, details))

        conn.commit()
        return True
    except Exception as e:
        logger.error(f"[AUTH AUDIT RECORD ERROR] Failed to record login for {email}: {e}", exc_info=True)
        return False
    finally:
        conn.close()


def list_user_accounts(limit: int = 100) -> List[Dict[str, Any]]:
    """Retrieves list of registered user profiles sorted by last login."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, email, name, given_name, family_name, picture, provider, google_id,
                   role, first_seen, last_login, last_ip, last_user_agent, login_count
            FROM user_accounts
            ORDER BY last_login DESC
            LIMIT ?
        """, (limit,))
        return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"[AUTH AUDIT QUERY ERROR] list_user_accounts: {e}")
        return []
    finally:
        conn.close()


def list_login_history(limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves recent login activity records."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, email, name, role, provider, login_method, ip_address, user_agent, status, login_time, details
            FROM login_audit_log
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
        return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"[AUTH AUDIT QUERY ERROR] list_login_history: {e}")
        return []
    finally:
        conn.close()


def get_auth_summary_stats() -> Dict[str, Any]:
    """Generates overall user and login counts for admin dashboard."""
    conn = get_db_connection()
    stats = {
        "total_users": 0,
        "total_logins": 0,
        "patient_users": 0,
        "developer_users": 0,
        "today_logins": 0,
        "latest_login": "None recorded"
    }
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM user_accounts;")
        stats["total_users"] = cursor.fetchone()["count"]

        cursor.execute("SELECT COUNT(*) as count FROM user_accounts WHERE role = 'patient';")
        stats["patient_users"] = cursor.fetchone()["count"]

        cursor.execute("SELECT COUNT(*) as count FROM user_accounts WHERE role = 'developer' OR role = 'admin';")
        stats["developer_users"] = cursor.fetchone()["count"]

        cursor.execute("SELECT COUNT(*) as count FROM login_audit_log;")
        stats["total_logins"] = cursor.fetchone()["count"]

        today_prefix = datetime.datetime.now().strftime("%Y-%m-%d")
        cursor.execute("SELECT COUNT(*) as count FROM login_audit_log WHERE login_time LIKE ?;", (f"{today_prefix}%",))
        stats["today_logins"] = cursor.fetchone()["count"]

        cursor.execute("SELECT login_time FROM login_audit_log ORDER BY id DESC LIMIT 1;")
        row = cursor.fetchone()
        if row and row["login_time"]:
            stats["latest_login"] = row["login_time"]
    except Exception as e:
        logger.error(f"[AUTH AUDIT STATS ERROR] {e}")
    finally:
        conn.close()
    return stats


# Auto-initialize schema upon module import
init_auth_audit_db()
