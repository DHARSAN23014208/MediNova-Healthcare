# Booking Security & Privacy

- **Patient Isolation:** Lookup, `.ics` download, cancellation, and rescheduling require matching `reference_id` + verified `phone`/`email` (or `access_token`).
- **Zero-PII QR Verification:** `GET /api/appointments/verify/<reference_id>?token=...` uses `hmac.compare_digest` and returns **only** non-PII booking metadata (`reference_id`, `hospital_name`, `specialty_label`, `consultation_mode`, `preferred_date`, `preferred_time_slot`, `status`) — never email, phone, or `clinical_notes`.
- **Super Admin Protection:** `POST /api/admin/appointments/block-date` is guarded by `@require_developer` (single exclusive identity: `dharshankumarkumar3@gmail.com`).
- **Data Minimization:** Screening results and reports are never automatically shared with hospitals.
- **No Shared Caching of Private Data:** Only non-sensitive hospital metadata is eligible for caching.
