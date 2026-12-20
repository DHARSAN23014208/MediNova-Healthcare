# MediNova PostgreSQL Database Schema (Supabase)

Source of truth: `supabase/migrations/0001_medinova_initial_schema.sql`

| Table | Purpose | Key Ownership Column | RLS |
|---|---|---|---|
| `public.profiles` | User accounts synced 1:1 with `auth.users` (replaces Firestore `users`) | `id` (FK `auth.users.id`) | Enabled (`select`/`update` own, no role escalation) |
| `public.login_sessions` | Authentication audit trail (replaces `users/{uid}/login_sessions`) | `user_id` | Enabled (`select` own) |
| `public.screening_records` | ML/CNN prediction history per patient | `user_id` | Enabled (`select`/`insert`/`delete` own) |
| `public.medical_reports` | QR-verifiable reports + private storage path & HMAC hash | `user_id` | Enabled (`select`/`insert` own) |
| `public.extracted_biomarkers` | Normalized OCR values linked to `medical_reports` | `user_id` | Enabled (`select`/`insert` own) |
| `public.appointments` | Specialist consultation requests | `user_id` | Enabled (`select`/`insert`/`update` own) |
| `public.appointment_status_history` | Timestamped status transitions | via `appointments.user_id` | Enabled (`select` own) |
| `public.audit_logs` | Privileged system/admin audit records | `user_id` (nullable) | Enabled (server `service_role` only) |

Storage bucket: `medical-reports` (**private**, `16 MB` limit, allowed MIME types: `application/pdf`, `image/jpeg`, `image/png`, `image/webp`).
