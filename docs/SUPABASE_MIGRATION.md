# MediNova — Firebase to Supabase Migration Matrix

Branch: `feature/firebase-to-supabase-migration` (branched from `main` at `ebbc950`; PR #1 open, not yet merged to `main` or deployed to Render).

## Live MCP Discovery & Current Project Status
- **Supabase MCP:** Connected. Organization `DHARSAN23014208's Org` (`id: wxoxvrbjpnilbpbknikz`).
- **Supabase Project:** `medinova-healthcare` (`id: hlwhtimymhqtdgdtebso`), region `ap-south-1` (Mumbai), PostgreSQL `17.12.0.010`, status `ACTIVE_HEALTHY`.
- **Database Migration:** Migration `20261220050233` (`medinova_initial_schema`) is **applied once** (hardened SQL with zero `DROP`/`DELETE`/`TRUNCATE`/bare `UPDATE` statements).
- **Row Level Security (RLS):** Enabled on all **8** `public.*` tables (`profiles`, `login_sessions`, `screening_records`, `medical_reports`, `extracted_biomarkers`, `appointments`, `appointment_status_history`, `audit_logs`), with client role-escalation blocked by `trg_profiles_prevent_role_escalation` and `audit_logs` restricted to server-side `service_role` only. Verified **26/26** live transactional RLS & storage isolation checks (`BEGIN ... ROLLBACK`).
- **Firebase MCP:** Not attached in this environment. Local repository and `.env` key names were audited without reading or exposing secret values.

## Service Migration Matrix
| Existing Firebase Resource | Actual Usage Discovered | Supabase Target | Status | Verification Method |
|---|---|---|---|---|
| Firebase Authentication (Google) | `verify_firebase_id_token`, `sync_user_to_firebase_auth`, Firebase Web SDK popup in `login.html` | Supabase Auth Google OAuth (server-side PKCE S256: `/auth/supabase/google`, `/auth/supabase/callback`, `/auth/supabase/verify-token`) | **INTEGRATED & VERIFIED LOCALLY** (production Render env vars + redirect URL pending before merge) | Live Google OAuth callback + `tests/test_google_auth.py` + `tests/test_supabase_migration.py` |
| Cloud Firestore (`users`, `users/{uid}/login_sessions`) | User profiles & login session history (Admin SDK + REST fallback) | PostgreSQL `public.profiles` + `public.login_sessions` with RLS & `on_auth_user_created` trigger | **INTEGRATED & VERIFIED LOCALLY** | Live DB sync (`profiles` + `login_sessions`) + `/dev-access` audit merge |
| Screening History / Health Passport | Legacy `localStorage` (`medinova_health_passport`) | PostgreSQL `public.screening_records` + `GET/POST/DELETE /api/screening-records` + `POST /api/screening-records/migrate` | **INTEGRATED & TESTED** (unit/integration tested; zero `localStorage` writes in `report-scanner.js`) | `tests/test_supabase_full_integration.py` + `node --check` |
| Medical Reports & Biomarkers | Local SQLite (`report_verifications.db`) | PostgreSQL `public.medical_reports` + `public.extracted_biomarkers` (best-effort dual-write from `utils/report_verifier.py`) | **DUAL-WRITE WIRED** (SQLite primary preserved; historical `--apply` migration pending owner review) | `utils/report_verifier.py` + `scripts/migrate_sqlite_to_supabase.py --dry-run` |
| Appointments & Status History | Local SQLite (`medinova_appointments.db`) | PostgreSQL `public.appointments` + `public.appointment_status_history` (best-effort dual-write from `utils/appointment_db.py`) | **DUAL-WRITE WIRED** (SQLite primary preserved; synthetic test rows filtered in dry-run) | `utils/appointment_db.py` + `scripts/migrate_sqlite_to_supabase.py --dry-run` |
| System Error / Security Audit Logs | Legacy Firestore `system_errors` (removed) + local SQLite (`system_error_audit`) | PostgreSQL `public.audit_logs` (server-only `service_role`, best-effort dual-write from `utils/error_audit.py`) | **DUAL-WRITE WIRED** (SQLite primary preserved) | `tests/test_error_telemetry.py` + RLS verification |
| Firebase Storage | Unused in code (only env var placeholder existed) | Private Supabase Storage bucket `medical-reports` (`public=false`, 16 MB, PDF/JPG/PNG/WEBP, 3 `TO authenticated` folder-scoped RLS policies) | **BUCKET & HELPERS READY** (live upload wiring from `private_uploads/` pending owner UUID mapping & `--apply`) | Live bucket inspection + `test_08_private_storage_validation_and_cross_patient_block` |
| Cloud Functions | Not used | Flask backend routes | NOT APPLICABLE | Repo audit |
| Realtime Database | Not used | PostgreSQL | NOT APPLICABLE | Repo audit |
| Firebase Hosting | Not used (hosted on Render) | Preserve existing Render deployment (`medinova-clinical-ai`) | **READY — ENV VARS PENDING** | `render.yaml` (`SUPABASE_*` keys added with `sync: false`; region/branch unchanged) |
| Analytics / Remote Config | Not used | None required | NOT APPLICABLE | Repo audit |

## Privacy & Rollback Plan
1. Public Privacy Policy route `/privacy-policy` (`templates/privacy_policy.html`) is implemented and linked from footer and `/login`.
2. The original Firebase cloud project and its data were **not** modified or deleted; local SQLite databases and `private_uploads/` backups are preserved.
3. All migration work lives strictly on branch `feature/firebase-to-supabase-migration` (PR #1). `main` remains at `ebbc950` until Render env vars and OAuth redirect URLs are verified.
4. To roll back locally: `git checkout main`.
