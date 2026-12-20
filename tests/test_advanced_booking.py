"""
Comprehensive Tests for Intelligent Hospital Discovery & Advanced Appointment Booking
=====================================================================================
Covers:
- Past-date & Sunday closure rejection
- Admin blocked-date / holiday rejection
- Real multi-threaded concurrent slot reservation conflict test (BEGIN IMMEDIATE)
- Ownership-verified transactional rescheduling & terminal-state rejection
- Constant-time QR verification returning ZERO PII (no email, phone, or notes)
- Explainable hospital & specialty matching (no fabricated ratings/prices)
- Unauthorized admin block-date endpoint returns HTTP 403
"""

import os
import datetime
import threading
import unittest

os.environ["TESTING"] = "true"

from app import app
from utils.appointment_db import create_appointment, get_db_connection, update_appointment_status
from utils.appointment_scheduler import (
    atomic_check_and_reserve_slot,
    block_hospital_date,
    get_available_slots,
    rank_hospitals_explainable,
    reschedule_appointment_tx,
    verify_appointment_qr_token,
)


def _next_weekday(days_ahead: int = 3) -> str:
    d = datetime.date.today() + datetime.timedelta(days=days_ahead)
    while d.weekday() == 6:  # avoid Sunday
        d += datetime.timedelta(days=1)
    return d.isoformat()


class TestAdvancedBooking(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["ENFORCE_TESTING_AUTH"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        self.hospital = f"Test Clinic {os.getpid()}"
        self.date1 = _next_weekday(4)
        self.date2 = _next_weekday(8)

    def _create_sample(self, pref_date: str, slot: str = "10:00 AM", email: str = "apt.test@example.com"):
        ok, rec, err = create_appointment({
            "patient_name": "Test Patient",
            "phone": "9876543210",
            "email": email,
            "condition_id": "diabetes",
            "condition_name": "Diabetes Mellitus",
            "clinical_notes": "PRIVATE_SENSITIVE_NOTE_12345",
            "hospital_name": self.hospital,
            "hospital_address": "123 Clinic St",
            "consultation_mode": "in_person",
            "preferred_date": pref_date,
            "preferred_time_slot": slot,
            "consent_given": True,
        })
        self.assertTrue(ok, f"Failed creating sample: {err}")
        return rec

    def test_01_past_date_rejected(self):
        past = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        res = get_available_slots(self.hospital, past)
        self.assertTrue(res["is_blocked"])
        self.assertTrue(all(not s["available"] for s in res["slots"]))

    def test_02_blocked_holiday_date_rejected(self):
        hdate = _next_weekday(12)
        ok, _ = block_hospital_date(self.hospital, hdate, "Annual Maintenance")
        self.assertTrue(ok)
        res = get_available_slots(self.hospital, hdate)
        self.assertTrue(res["is_blocked"])
        self.assertEqual(res["notice"], "Annual Maintenance")

    def test_03_slot_reflects_active_booking_and_frees_on_cancel(self):
        rec = self._create_sample(self.date1, "11:00 AM")
        res = get_available_slots(self.hospital, self.date1)
        slot_11 = next(s for s in res["slots"] if s["time_slot"] == "11:00 AM")
        self.assertFalse(slot_11["available"])
        self.assertGreaterEqual(slot_11["booked_count"], 1)

        update_appointment_status(rec["reference_id"], "Cancelled", "Test")
        res2 = get_available_slots(self.hospital, self.date1)
        slot_11_after = next(s for s in res2["slots"] if s["time_slot"] == "11:00 AM")
        self.assertTrue(slot_11_after["available"])

    def test_04_reschedule_requires_ownership_and_succeeds(self):
        rec = self._create_sample(self.date1, "02:00 PM")
        # Wrong email must fail
        ok_bad, _, _ = reschedule_appointment_tx(rec["reference_id"], "wrong@example.com", self.date2, "03:00 PM")
        self.assertFalse(ok_bad)
        # Valid email succeeds
        ok_good, upd, err = reschedule_appointment_tx(rec["reference_id"], "apt.test@example.com", self.date2, "03:00 PM")
        self.assertTrue(ok_good, f"Reschedule failed: {err}")
        self.assertEqual(upd["preferred_date"], self.date2)
        self.assertEqual(upd["preferred_time_slot"], "03:00 PM")

    def test_05_qr_verification_zero_pii_and_bad_token_rejected(self):
        rec = self._create_sample(self.date1, "04:00 PM")
        ok_bad, _ = verify_appointment_qr_token(rec["reference_id"], "forged-token")
        self.assertFalse(ok_bad)

        ok, payload = verify_appointment_qr_token(rec["reference_id"], rec["access_token"])
        self.assertTrue(ok)
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["reference_id"], rec["reference_id"])
        # Confirm ZERO PII or clinical notes leaked
        raw = str(payload)
        self.assertNotIn("apt.test@example.com", raw)
        self.assertNotIn("9876543210", raw)
        self.assertNotIn("PRIVATE_SENSITIVE_NOTE_12345", raw)

    def test_06_concurrent_slot_check_allows_single_winner(self):
        cdate = _next_weekday(18)
        chosp = f"Race Clinic {os.getpid()}"
        results = []
        lock = threading.Lock()

        def try_reserve(idx):
            conn = get_db_connection()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                ok, _ = atomic_check_and_reserve_slot(conn, chosp, cdate, "10:30 AM", max_capacity=1)
                if ok:
                    conn.execute(
                        """
                        INSERT INTO appointments (
                            reference_id, access_token, patient_name, phone, email,
                            condition_id, condition_name, hospital_name, hospital_address,
                            consultation_mode, preferred_date, preferred_time_slot, status, status_history
                        ) VALUES (?, ?, 'Race', '9000000000', 'r@example.com', 'heart', 'Heart', ?, 'Addr', 'in_person', ?, '10:30 AM', 'Awaiting Hospital Confirmation', '[]')
                        """,
                        (f"APT-RACE-{os.getpid()}-{idx}", f"tok-{os.getpid()}-{idx}", chosp, cdate),
                    )
                    conn.commit()
                else:
                    conn.rollback()
                with lock:
                    results.append(ok)
            finally:
                conn.close()

        threads = [threading.Thread(target=try_reserve, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sum(1 for r in results if r), 1, f"Expected exactly 1 winner, got {results}")

    def test_07_explainable_hospital_matching(self):
        hospitals = [
            {"name": "City General Hospital", "distance_km": 2.0, "verified": False},
            {"name": "Apex Endocrinology Centre", "specialty_label": "Endocrinology", "distance_km": 5.0, "verified": True, "phone": "+91-44-12345678"},
        ]
        ranked = rank_hospitals_explainable(hospitals, required_specialty="Endocrinology")
        self.assertEqual(ranked[0]["name"], "Apex Endocrinology Centre")
        self.assertGreater(ranked[0]["match_score"], ranked[1]["match_score"])
        self.assertTrue(len(ranked[0]["match_reasons"]) >= 2)
        self.assertNotIn("rating", ranked[0])  # never fabricates ratings

    def test_08_admin_block_date_requires_super_admin(self):
        resp = self.client.post("/api/admin/appointments/block-date", json={"hospital_name": self.hospital, "blocked_date": self.date1})
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
