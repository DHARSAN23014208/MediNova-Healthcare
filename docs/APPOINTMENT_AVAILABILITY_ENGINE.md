# Appointment Availability Engine

Implemented in `utils/appointment_scheduler.py` + backward-compatible Supabase migration `supabase/migrations/0002_appointment_scheduling.sql`.

## Rules & Concurrency Guarantees
- **Configured Slots:** 14 standard 30-min OPD windows (`09:00 AM–12:00 PM`, `02:00 PM–05:00 PM`), Mon–Sat (Sundays closed by default).
- **Rejections:** Past dates, Sundays, admin-blocked holiday dates (`hospital_blocked_dates`), and slots at capacity (`status NOT IN ('Cancelled', 'Rejected')`).
- **SQLite Concurrency:** `atomic_check_and_reserve_slot()` runs inside `BEGIN IMMEDIATE` (verified with 4-thread race test — exactly 1 winner).
- **PostgreSQL Migration:** `0002_appointment_scheduling.sql` defines a partial unique index `idx_appointments_unique_active_slot` (not yet applied to production).
- **Self-Service Rescheduling:** `POST /api/appointments/reschedule` verifies reference + phone/email, rejects terminal states (`Completed`, `Cancelled`, `Rejected`), checks slot availability atomically, and appends to `status_history`.
