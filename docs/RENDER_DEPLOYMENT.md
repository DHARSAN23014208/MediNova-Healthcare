# Render Deployment Checklist — Supabase Migration

1. Confirm the Supabase project is created and `supabase/migrations/0001_medinova_initial_schema.sql` has been applied.
2. Enable Google OAuth inside Supabase Dashboard → Authentication → Providers → Google.
3. Add redirect URLs in Supabase Dashboard → Authentication → URL Configuration:
   - `https://medinova-healthcare.onrender.com/auth/supabase/callback`
   - `http://127.0.0.1:5000/auth/supabase/callback`
4. Set these environment variables in **Render Dashboard → Environment** (already declared with `sync: false` in `render.yaml`):
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `SUPABASE_STORAGE_BUCKET=medical-reports`
5. Keep existing `SECRET_KEY`, `REPORT_SIGNING_SECRET`, `DEV_ACCESS_KEY`, `AUTHORIZED_DEV_EMAIL`, `GEMINI_API_KEY`, and `PUBLIC_BASE_URL` intact.
6. After user approval, merge `feature/firebase-to-supabase-migration` into `main` and push. Verify `/healthz`, `/readyz`, `/login`, and one end-to-end Google sign-in + `profiles`/`login_sessions` row.
