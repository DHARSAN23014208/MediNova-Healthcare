# MediNova — Firebase to Supabase Migration Matrix

Branch: `feature/firebase-to-supabase-migration` (branched from `main` at `ebbc950`; not merged to `main` or deployed).

## Live MCP Discovery Results (Honest Status)
- **Supabase MCP:** Connected. Organization `DHARSAN23014208's Org` (`id: wxoxvrbjpnilbpbknikz`). Existing projects: `[]` (none created yet — awaiting user confirmation before calling `create_project`).
- **Firebase MCP:** Not attached in this environment (only `supabase_mcp` and other non-Firebase MCP servers are present). Local repository and `.env` key names were audited without reading or exposing secret values.

## Service Migration Matrix
| Existing Firebase Resource | Actual Usage Discovered | Supabase Target | Status | Verification Method |
|---|---|---|---|---|
| Firebase Authentication (Google) | `verify_firebase_id_token`, `sync_user_to_firebase_auth`, Firebase Web SDK popup in `login.html` | Supabase Auth Google OAuth (server-side PKCE S256: `/auth/supabase/google`, `/auth/supabase/callback`, `/auth/supabase/verify-token`) | COMPLETED (local code) / REQUIRES MANUAL CONFIGURATION (cloud project + Google OAuth) | `tests/test_supabase_migration.py` |
| Cloud Firestore (`users`, `users/{uid}/login_sessions`) | User profiles & login session history (Admin SDK + REST fallback) | PostgreSQL `public.profiles` + `public.login_sessions` with RLS | COMPLETED (migration SQL + service adapter) / REQUIRES MANUAL CONFIGURATION (apply migration after project creation) | SQL migration review + mocked PostgREST tests |
| Firebase Storage | Unused in code (only env var placeholder existed) | Private Supabase Storage bucket `medical-reports` (16 MB, PDF/JPG/PNG/WEBP, user-folder RLS) | COMPLETED (SQL + helper validation) | `test_08_private_storage_validation_and_cross_patient_block` |
| Cloud Functions | Not used | Flask backend routes | NOT APPLICABLE | Repo audit |
| Realtime Database | Not used | PostgreSQL | NOT APPLICABLE | Repo audit |
| Firebase Hosting | Not used (hosted on Render) | Preserve Render deployment | COMPLETED | `render.yaml` |
| Analytics / Remote Config | Not used | None required | NOT APPLICABLE | Repo audit |

## Rollback Plan
1. The original Firebase cloud project and its data were **not** modified or deleted.
2. All migration work lives strictly on branch `feature/firebase-to-supabase-migration`.
3. To roll back locally: `git checkout main`.
