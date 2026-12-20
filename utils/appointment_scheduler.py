"""
MediNova Appointment Availability Engine, Transactional Rescheduling & Explainable Matcher
============================================================================================
Extends utils/appointment_db.py without altering existing routes or breaking backward
compatibility. Provides:
- Configurable time-slot schedules & blocked/holiday date checks.
- Atomic SQLite BEGIN IMMEDIATE conflict checks preventing double-booking & concurrent races.
- Patient-verified rescheduling with full status_history audit trail.
- Constant-time, zero-PII digital appointment slip QR verification.
- Explainable hospital & specialty matching (never fabricates ratings, prices, or live feeds).
"""

import hmac
import json
import time
import sqlite3
import datetime
import logging
from typing import Dict, List, Any, Optional, Tuple

from utils.appointment_db import get_db_connection, get_appointment_by_ref

logger = logging.getLogger("medinova.appointment_scheduler")

DEFAULT_TIME_SLOTS: List[str] = [
    "09:00 AM", "09:30 AM", "10:00 AM", "10:30 AM",
    "11:00 AM", "11:30 AM", "12:00 PM",
    "02:00 PM", "02:30 PM", "03:00 PM", "03:30 PM",
    "04:00 PM", "04:30 PM", "05:00 PM",
]

DEFAULT_SLOT_CAPACITY = 1
TERMINAL_STATUSES = {"Cancelled", "Completed", "Rejected"}
ACTIVE_SLOT_EXCLUDED_STATUSES = ("Cancelled", "Rejected")


def init_scheduler_tables() -> None:
    """Create backward-compatible scheduling tables (never drops or alters existing data)."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS hospital_blocked_dates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hospital_name TEXT NOT NULL,
                blocked_date TEXT NOT NULL,
                reason TEXT DEFAULT 'Holiday / Closed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(hospital_name, blocked_date)
            );
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_apt_slot_lookup
            ON appointments(hospital_name, preferred_date, preferred_time_slot, status);
        """)
        conn.commit()
    finally:
        conn.close()


def _parse_iso_date(date_str: str) -> Optional[datetime.date]:
    try:
        return datetime.date.fromisoformat(str(date_str or "").strip()[:10])
    except Exception:
        return None


def is_date_blocked(conn: sqlite3.Connection, hospital_name: str, date_str: str) -> Tuple[bool, str]:
    cur = conn.cursor()
    cur.execute(
        "SELECT reason FROM hospital_blocked_dates WHERE LOWER(hospital_name) = LOWER(?) AND blocked_date = ?",
        (str(hospital_name or "").strip(), str(date_str or "").strip()[:10]),
    )
    row = cur.fetchone()
    if row:
        return True, str(row["reason"] or "Hospital unavailable on selected date")
    return False, ""


def block_hospital_date(hospital_name: str, blocked_date: str, reason: str = "Holiday / Closed") -> Tuple[bool, str]:
    """Admin helper to mark a date closed/unavailable for a hospital."""
    d = _parse_iso_date(blocked_date)
    if not d:
        return False, "Invalid date format. Use YYYY-MM-DD."
    init_scheduler_tables()
    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT INTO hospital_blocked_dates (hospital_name, blocked_date, reason)
            VALUES (?, ?, ?)
            ON CONFLICT(hospital_name, blocked_date) DO UPDATE SET reason = excluded.reason
            """,
            (hospital_name.strip(), d.isoformat(), str(reason or "Closed")[:200]),
        )
        conn.commit()
        return True, "Date blocked successfully."
    except Exception as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()


def get_available_slots(
    hospital_name: str,
    target_date: str,
    max_capacity: int = DEFAULT_SLOT_CAPACITY,
) -> Dict[str, Any]:
    """
    Returns configured request slots for a hospital & date with real local booking counts.
    Clearly labels availability_source so the UI never implies an external real-time HIS feed.
    """
    init_scheduler_tables()
    clean_hosp = str(hospital_name or "").strip()
    parsed = _parse_iso_date(target_date)
    if not clean_hosp:
        return {"success": False, "error": "hospital_name is required.", "slots": []}
    if not parsed:
        return {"success": False, "error": "Invalid date format. Use YYYY-MM-DD.", "slots": []}

    iso = parsed.isoformat()
    today = datetime.date.today()
    cap = max(1, int(max_capacity or 1))

    if parsed < today:
        return {
            "success": True,
            "hospital_name": clean_hosp,
            "date": iso,
            "availability_source": "medinova_local_schedule_request",
            "notice": "Selected date is in the past. Please choose today or a future date.",
            "is_blocked": True,
            "slots": [
                {"time_slot": s, "available": False, "booked_count": 0, "capacity": cap, "reason": "Past date"}
                for s in DEFAULT_TIME_SLOTS
            ],
        }

    # Standard clinic working days: Mon-Sat (Sunday closed by default)
    if parsed.weekday() == 6:
        return {
            "success": True,
            "hospital_name": clean_hosp,
            "date": iso,
            "availability_source": "medinova_local_schedule_request",
            "notice": "Standard OPD requests are closed on Sundays. Confirm emergencies directly with the hospital.",
            "is_blocked": True,
            "slots": [
                {"time_slot": s, "available": False, "booked_count": 0, "capacity": cap, "reason": "Sunday closed"}
                for s in DEFAULT_TIME_SLOTS
            ],
        }

    conn = get_db_connection()
    try:
        blocked, block_reason = is_date_blocked(conn, clean_hosp, iso)
        if blocked:
            return {
                "success": True,
                "hospital_name": clean_hosp,
                "date": iso,
                "availability_source": "medinova_local_schedule_request",
                "notice": block_reason,
                "is_blocked": True,
                "slots": [
                    {"time_slot": s, "available": False, "booked_count": 0, "capacity": cap, "reason": block_reason}
                    for s in DEFAULT_TIME_SLOTS
                ],
            }

        cur = conn.cursor()
        cur.execute(
            """
            SELECT preferred_time_slot, COUNT(*) AS cnt
            FROM appointments
            WHERE LOWER(hospital_name) = LOWER(?)
              AND preferred_date = ?
              AND status NOT IN (?, ?)
            GROUP BY preferred_time_slot
            """,
            (clean_hosp, iso, ACTIVE_SLOT_EXCLUDED_STATUSES[0], ACTIVE_SLOT_EXCLUDED_STATUSES[1]),
        )
        counts = {str(r["preferred_time_slot"]): int(r["cnt"]) for r in cur.fetchall()}

        slots = []
        for s in DEFAULT_TIME_SLOTS:
            booked = counts.get(s, 0)
            avail = booked < cap
            slots.append({
                "time_slot": s,
                "available": avail,
                "booked_count": booked,
                "capacity": cap,
                "reason": "" if avail else "Slot full",
            })

        return {
            "success": True,
            "hospital_name": clean_hosp,
            "date": iso,
            "availability_source": "medinova_local_schedule_request",
            "notice": "Slots reflect MediNova booking requests only; final confirmation is issued by the hospital.",
            "is_blocked": False,
            "slots": slots,
        }
    finally:
        conn.close()


def atomic_check_and_reserve_slot(
    conn: sqlite3.Connection,
    hospital_name: str,
    preferred_date: str,
    preferred_time_slot: str,
    max_capacity: int = DEFAULT_SLOT_CAPACITY,
    exclude_reference_id: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Must be called inside a BEGIN IMMEDIATE transaction on `conn`.
    Prevents past-date booking, blocked-date booking, and concurrent double-booking.
    """
    parsed = _parse_iso_date(preferred_date)
    if not parsed:
        return False, "Invalid appointment date format (expected YYYY-MM-DD)."
    if parsed < datetime.date.today():
        return False, "Cannot book an appointment in the past."
    if parsed.weekday() == 6:
        return False, "Standard appointment requests are unavailable on Sundays."

    blocked, reason = is_date_blocked(conn, hospital_name, parsed.isoformat())
    if blocked:
        return False, f"Selected date is unavailable: {reason}"

    cur = conn.cursor()
    if exclude_reference_id:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt FROM appointments
            WHERE LOWER(hospital_name) = LOWER(?)
              AND preferred_date = ?
              AND preferred_time_slot = ?
              AND status NOT IN (?, ?)
              AND reference_id != ?
            """,
            (
                hospital_name.strip(),
                parsed.isoformat(),
                preferred_time_slot.strip(),
                ACTIVE_SLOT_EXCLUDED_STATUSES[0],
                ACTIVE_SLOT_EXCLUDED_STATUSES[1],
                exclude_reference_id.strip().upper(),
            ),
        )
    else:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt FROM appointments
            WHERE LOWER(hospital_name) = LOWER(?)
              AND preferred_date = ?
              AND preferred_time_slot = ?
              AND status NOT IN (?, ?)
            """,
            (
                hospital_name.strip(),
                parsed.isoformat(),
                preferred_time_slot.strip(),
                ACTIVE_SLOT_EXCLUDED_STATUSES[0],
                ACTIVE_SLOT_EXCLUDED_STATUSES[1],
            ),
        )
    cnt = int(cur.fetchone()["cnt"])
    if cnt >= max(1, int(max_capacity or 1)):
        return False, "This time slot is already booked. Please choose another available slot."
    return True, ""


def reschedule_appointment_tx(
    reference_id: str,
    verification_contact: str,
    new_date: str,
    new_time_slot: str,
    reason: str = "",
    max_capacity: int = DEFAULT_SLOT_CAPACITY,
) -> Tuple[bool, Dict[str, Any], Optional[str]]:
    """
    Atomically reschedules an existing appointment after verifying ownership
    (reference_id + matching phone or email) and checking slot availability.
    """
    init_scheduler_tables()
    existing = get_appointment_by_ref(reference_id, verification_contact)
    if not existing:
        return False, {}, "Appointment not found or contact verification failed."

    cur_status = existing.get("status", "")
    if cur_status in TERMINAL_STATUSES:
        return False, {}, f"Cannot reschedule an appointment in '{cur_status}' state."

    clean_slot = str(new_time_slot or "").strip()
    if not clean_slot:
        return False, {}, "New preferred time slot is required."

    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        ok, err = atomic_check_and_reserve_slot(
            conn=conn,
            hospital_name=existing["hospital_name"],
            preferred_date=new_date,
            preferred_time_slot=clean_slot,
            max_capacity=max_capacity,
            exclude_reference_id=existing["reference_id"],
        )
        if not ok:
            conn.rollback()
            return False, {}, err

        history = existing.get("status_history") or []
        if isinstance(history, str):
            try:
                history = json.loads(history)
            except Exception:
                history = []

        old_date = existing.get("preferred_date")
        old_slot = existing.get("preferred_time_slot")
        new_status = "Awaiting Hospital Confirmation"
        now_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        history.append({
            "status": new_status,
            "previous_status": cur_status,
            "timestamp": now_iso,
            "actor": "Patient (Self-Service Reschedule)",
            "note": (reason.strip() or f"Rescheduled from {old_date} {old_slot} to {new_date} {clean_slot}.")[:300],
        })

        conn.execute(
            """
            UPDATE appointments
            SET preferred_date = ?, preferred_time_slot = ?, status = ?, status_history = ?
            WHERE reference_id = ?
            """,
            (new_date[:10], clean_slot, new_status, json.dumps(history), existing["reference_id"]),
        )
        conn.commit()
        return True, {
            "reference_id": existing["reference_id"],
            "hospital_name": existing["hospital_name"],
            "preferred_date": new_date[:10],
            "preferred_time_slot": clean_slot,
            "status": new_status,
            "previous_date": old_date,
            "previous_time_slot": old_slot,
        }, None
    except Exception as e:
        conn.rollback()
        logger.error(f"[RESCHEDULE ERROR] {e}")
        return False, {}, "Unable to reschedule appointment right now."
    finally:
        conn.close()


def verify_appointment_qr_token(reference_id: str, token: str) -> Tuple[bool, Dict[str, Any]]:
    """
    Constant-time QR verification for digital appointment slips.
    Returns ONLY non-PII booking metadata (never email, phone, or medical notes).
    """
    clean_ref = str(reference_id or "").strip().upper()
    clean_tok = str(token or "").strip()
    if not clean_ref or not clean_tok:
        return False, {"valid": False, "reason": "Missing reference ID or verification token."}

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT reference_id, access_token, hospital_name, specialty_label,
                   consultation_mode, preferred_date, preferred_time_slot, status
            FROM appointments
            WHERE UPPER(reference_id) = UPPER(?)
            """,
            (clean_ref,),
        )
        row = cur.fetchone()
        if not row:
            return False, {"valid": False, "reason": "Appointment reference not found."}

        stored_tok = str(row["access_token"] or "")
        if not stored_tok or not hmac.compare_digest(stored_tok, clean_tok):
            return False, {"valid": False, "reason": "Invalid verification token."}

        return True, {
            "valid": True,
            "reference_id": row["reference_id"],
            "hospital_name": row["hospital_name"],
            "specialty_label": row["specialty_label"] or "Specialist Care",
            "consultation_mode": row["consultation_mode"],
            "preferred_date": row["preferred_date"],
            "preferred_time_slot": row["preferred_time_slot"],
            "status": row["status"],
            "notice": "Live status retrieved from MediNova server. Do not rely on screenshots alone.",
        }
    finally:
        conn.close()


def rank_hospitals_explainable(
    hospitals: List[Dict[str, Any]],
    required_specialty: str = "",
) -> List[Dict[str, Any]]:
    """
    Transparent, explainable hospital ranking based strictly on real fields present.
    Never fabricates ratings, prices, doctor counts, or live slot availability.
    """
    target_spec = str(required_specialty or "").strip().lower()
    ranked: List[Dict[str, Any]] = []

    for h in hospitals:
        if not isinstance(h, dict):
            continue
        score = 0
        reasons: List[str] = []

        # 1. Specialty match
        specs = " ".join([
            str(h.get("specialty_label") or ""),
            str(h.get("specialties") or ""),
            str(h.get("facility_type") or ""),
            str(h.get("name") or ""),
        ]).lower()
        if target_spec and target_spec in specs:
            score += 50
            reasons.append(f"Matches requested specialty ({required_specialty})")
        elif target_spec:
            reasons.append("General facility match (confirm specialty directly)")

        # 2. Verified registry flag (only when explicitly true)
        if h.get("verified") is True or str(h.get("verification_status") or "").lower() == "verified":
            score += 20
            reasons.append("Listed in verified hospital directory")

        # 3. Distance proximity (only when real distance_km provided)
        dist = h.get("distance_km")
        if isinstance(dist, (int, float)) and dist >= 0:
            dist_pts = max(0, round(25 * (1.0 - min(dist, 50.0) / 50.0)))
            score += dist_pts
            reasons.append(f"Distance: {dist:.1f} km from selected location")

        # 4. Contact completeness
        if h.get("phone") or h.get("website"):
            score += 5
            reasons.append("Verified contact or website listed")

        entry = dict(h)
        entry["match_score"] = min(100, score)
        entry["match_reasons"] = reasons
        entry["matching_disclaimer"] = (
            "Informational ranking based on specialty, verification flag, and distance only. "
            "Does not replace a clinician referral decision."
        )
        ranked.append(entry)

    ranked.sort(key=lambda x: (-x["match_score"], x.get("distance_km") if isinstance(x.get("distance_km"), (int, float)) else 9999))
    return ranked


init_scheduler_tables()
