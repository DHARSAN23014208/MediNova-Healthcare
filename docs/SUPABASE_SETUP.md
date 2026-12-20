# Supabase Setup Guide — MediNova Healthcare

## 1. Create the Supabase Project
- Organization: `DHARSAN23014208's Org` (`wxoxvrbjpnilbpbknikz`)
- Recommended project name: `medinova-healthcare`
- Recommended region: `ap-south-1` (Mumbai)

## 2. Apply Schema, RLS & Private Storage Migration
Run `supabase/migrations/0001_medinova_initial_schema.sql` in the Supabase SQL Editor or via `supabase_mcp` `apply_migration`.

## 3. Configure Google OAuth Provider
1. In **Supabase Dashboard → Authentication → Providers → Google**, toggle **Enable**.
2. Paste your Google Cloud Console OAuth **Client ID** and **Client Secret**.
3. Copy Supabase's callback URL (`https://<project_ref>.supabase.co/auth/v1/callback`) into Google Cloud Console → Authorized redirect URIs.
4. In **Supabase Dashboard → Authentication → URL Configuration**, add:
   - `https://medinova-healthcare.onrender.com/auth/supabase/callback`
   - `http://127.0.0.1:5000/auth/supabase/callback`
   - `http://localhost:5000/auth/supabase/callback`

## 4. Environment Variables (Local `.env` & Render Dashboard)
```bash
SUPABASE_URL=https://<project_ref>.supabase.co
SUPABASE_ANON_KEY=<anon_or_publishable_key>
SUPABASE_SERVICE_ROLE_KEY=<service_role_key_server_only>
SUPABASE_STORAGE_BUCKET=medical-reports
```
**Security rule:** Never expose `SUPABASE_SERVICE_ROLE_KEY` in frontend code, templates, screenshots, or GitHub.
