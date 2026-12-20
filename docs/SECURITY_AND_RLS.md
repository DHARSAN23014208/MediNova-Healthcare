# Security & Row Level Security (RLS) Model

- **Zero browser tokens:** Supabase PKCE OAuth runs server-side (`/auth/supabase/google` → `/auth/supabase/callback`). Tokens are never stored in `localStorage` or `sessionStorage`.
- **No trusted client claims:** `/auth/supabase/verify-token` validates the JWT server-side against Supabase Auth `/auth/v1/user` and ignores any browser-supplied `uid` or `email`.
- **Service-role isolation:** `SUPABASE_SERVICE_ROLE_KEY` is read strictly inside `utils/supabase_service.py` on the Flask server and is never passed to Jinja templates, JSON responses, or logs.
- **Role escalation blocked:** `profiles_update_own` checks `role = (SELECT role FROM public.profiles WHERE id = auth.uid())`.
- **Private medical storage:** Bucket `medical-reports` sets `public = FALSE`, enforces `16 MB` and clinical MIME allowlist, and scopes objects to `<auth.uid()>/<uuid>_<filename>`. `create_signed_report_url` verifies folder ownership and blocks `..` traversal before generating short-lived signed URLs (30–3600 s).
- **CSRF & Cookies:** Session cookies remain HttpOnly/SameSite; Flask CSRF protection stays enabled.
