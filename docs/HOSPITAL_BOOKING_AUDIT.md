# Hospital Booking System Audit

## Existing Architecture Inspected
- **Discovery:** `utils/hospital_service.py` + `utils/verified_hospital_registry.py` + `/contact`, `/api/hospitals/*`.
- **Persistence:** SQLite (`medinova_appointments.db`) via `utils/appointment_db.py` (WAL mode) with best-effort dual-write to Supabase PostgreSQL (`public.appointments`, `public.appointment_status_history`).
- **Notifications:** `utils/appointment_notifier.py` (SMTP optional; booking succeeds without email config).
- **Calendar:** RFC 5545 `.ics` download protected by `access_token` or matching contact.

## Gaps Identified
1. No slot-availability calculation, Sunday/holiday closure, or blocked-date table.
2. No transactional `BEGIN IMMEDIATE` guard preventing concurrent double-booking.
3. No self-service patient rescheduling endpoint (`/api/appointments/reschedule`).
4. No zero-PII constant-time QR appointment verification endpoint.
5. No explainable specialty-matching endpoint (`/api/hospitals/match`).

## External Availability Disclaimer
MediNova does **not** claim live hospital HIS/EMR doctor-schedule feeds. Slots represent configurable MediNova request windows; hospitals issue final confirmation.
