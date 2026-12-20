-- ==============================================================================
-- MediNova Healthcare — Initial Supabase PostgreSQL Schema & RLS Migration
-- Migration: 0001_medinova_initial_schema
-- Replaces: Cloud Firestore (users, users/{uid}/login_sessions) and provides
--           PostgreSQL persistence + private Storage policies for MediNova.
-- Safety Audit Hardening:
--   - ZERO DROP statements (uses IF NOT EXISTS and guarded DO blocks)
--   - ZERO DELETE / TRUNCATE / standalone UPDATE statements
--   - ZERO ON CONFLICT ... DO UPDATE on existing storage buckets
--   - All client RLS policies explicitly scoped TO authenticated using (SELECT auth.uid())
--   - Role-escalation blocked via BEFORE UPDATE trigger (for anon/authenticated)
--   - SECURITY DEFINER trigger functions pinned to search_path = '' and REVOKED from client roles
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ------------------------------------------------------------------------------
-- 1. PROFILES (synced 1:1 with auth.users; replaces Firestore `users`)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
    id              UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email           TEXT UNIQUE NOT NULL,
    display_name    TEXT NOT NULL DEFAULT 'MediNova Patient',
    given_name      TEXT DEFAULT '',
    family_name     TEXT DEFAULT '',
    avatar_url      TEXT DEFAULT '',
    provider        TEXT NOT NULL DEFAULT 'supabase_google',
    role            TEXT NOT NULL DEFAULT 'patient' CHECK (role IN ('patient', 'developer', 'admin')),
    login_count     INTEGER NOT NULL DEFAULT 1,
    last_login_at   TIMESTAMPTZ DEFAULT NOW(),
    last_ip         TEXT DEFAULT '',
    last_user_agent TEXT DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_profiles_email ON public.profiles(lower(email));
CREATE INDEX IF NOT EXISTS idx_profiles_role ON public.profiles(role);
CREATE INDEX IF NOT EXISTS idx_profiles_last_login ON public.profiles(last_login_at DESC);

-- Auto-create profile row on new Supabase Auth user signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, display_name, avatar_url, provider)
    VALUES (
        NEW.id,
        COALESCE(NULLIF(lower(trim(COALESCE(NEW.email, ''))), ''), NEW.id::text || '@no-email.local'),
        COALESCE(
            NULLIF(NEW.raw_user_meta_data->>'full_name', ''),
            NULLIF(NEW.raw_user_meta_data->>'name', ''),
            split_part(COALESCE(NULLIF(NEW.email, ''), 'patient'), '@', 1)
        ),
        COALESCE(NEW.raw_user_meta_data->>'avatar_url', NEW.raw_user_meta_data->>'picture', ''),
        COALESCE(NEW.raw_app_meta_data->>'provider', 'supabase_google')
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

REVOKE EXECUTE ON FUNCTION public.handle_new_user() FROM PUBLIC, anon, authenticated;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'on_auth_user_created'
          AND tgrelid = 'auth.users'::regclass
    ) THEN
        CREATE TRIGGER on_auth_user_created
            AFTER INSERT ON auth.users
            FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();
    END IF;
END;
$$;

-- Hard block client-side role self-escalation on public.profiles
CREATE OR REPLACE FUNCTION public.prevent_profile_role_escalation()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    IF NEW.role IS DISTINCT FROM OLD.role AND current_user IN ('anon', 'authenticated') THEN
        RAISE EXCEPTION 'Modifying profile role is not permitted for client roles';
    END IF;
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

REVOKE EXECUTE ON FUNCTION public.prevent_profile_role_escalation() FROM PUBLIC, anon, authenticated;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_profiles_prevent_role_escalation'
          AND tgrelid = 'public.profiles'::regclass
    ) THEN
        CREATE TRIGGER trg_profiles_prevent_role_escalation
            BEFORE UPDATE ON public.profiles
            FOR EACH ROW EXECUTE FUNCTION public.prevent_profile_role_escalation();
    END IF;
END;
$$;

-- ------------------------------------------------------------------------------
-- 2. LOGIN SESSIONS (replaces Firestore `users/{uid}/login_sessions`)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.login_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
    email           TEXT NOT NULL,
    login_method    TEXT NOT NULL DEFAULT 'Supabase Google OAuth',
    ip_address      TEXT DEFAULT '',
    user_agent      TEXT DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'SUCCESS',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_login_sessions_user ON public.login_sessions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_login_sessions_email ON public.login_sessions(lower(email));

-- ------------------------------------------------------------------------------
-- 3. SCREENING RECORDS (ML prediction history owned by patient)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.screening_records (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
    module_name          TEXT NOT NULL,
    condition_title      TEXT NOT NULL,
    prediction_text      TEXT NOT NULL,
    is_positive          BOOLEAN NOT NULL DEFAULT FALSE,
    confidence_score     DOUBLE PRECISION,
    is_scanner_extracted BOOLEAN NOT NULL DEFAULT FALSE,
    summary_json         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_screening_user ON public.screening_records(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_screening_module ON public.screening_records(module_name);

-- ------------------------------------------------------------------------------
-- 4. MEDICAL REPORTS (QR-verifiable clinical records + private storage path)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.medical_reports (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id            TEXT UNIQUE NOT NULL,
    user_id              UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    module_name          TEXT NOT NULL,
    condition_title      TEXT NOT NULL,
    prediction_text      TEXT NOT NULL,
    is_positive          BOOLEAN NOT NULL DEFAULT FALSE,
    confidence_score     DOUBLE PRECISION,
    is_scanner_extracted BOOLEAN NOT NULL DEFAULT FALSE,
    storage_path         TEXT,
    mime_type            TEXT,
    file_size_bytes      INTEGER,
    summary_json         JSONB NOT NULL DEFAULT '{}'::jsonb,
    verification_hash    TEXT NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_medical_reports_report_id ON public.medical_reports(upper(report_id));
CREATE INDEX IF NOT EXISTS idx_medical_reports_user ON public.medical_reports(user_id, created_at DESC);

-- ------------------------------------------------------------------------------
-- 5. EXTRACTED BIOMARKERS (structured OCR output linked to medical_reports)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.extracted_biomarkers (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_uuid       UUID NOT NULL REFERENCES public.medical_reports(id) ON DELETE CASCADE,
    user_id           UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    name              TEXT NOT NULL,
    normalized_key    TEXT,
    value_num         DOUBLE PRECISION,
    value_text        TEXT,
    unit              TEXT DEFAULT '',
    reference_range   TEXT DEFAULT '',
    status_label      TEXT DEFAULT 'Needs Review',
    plain_explanation TEXT DEFAULT '',
    confidence        DOUBLE PRECISION,
    ocr_corrected     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_biomarkers_report ON public.extracted_biomarkers(report_uuid);
CREATE INDEX IF NOT EXISTS idx_biomarkers_user ON public.extracted_biomarkers(user_id);

-- ------------------------------------------------------------------------------
-- 6. APPOINTMENTS & STATUS HISTORY
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.appointments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_id        TEXT UNIQUE NOT NULL,
    access_token        TEXT UNIQUE NOT NULL,
    user_id             UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    patient_name        TEXT NOT NULL,
    phone               TEXT NOT NULL,
    email               TEXT NOT NULL,
    condition_id        TEXT NOT NULL,
    condition_name      TEXT NOT NULL,
    clinical_notes      TEXT DEFAULT '',
    hospital_id         TEXT,
    hospital_name       TEXT NOT NULL,
    facility_type       TEXT DEFAULT '',
    hospital_address    TEXT NOT NULL,
    hospital_website    TEXT DEFAULT '',
    directions_url      TEXT DEFAULT '',
    distance_km         DOUBLE PRECISION,
    specialty_label     TEXT DEFAULT '',
    consultation_mode   TEXT NOT NULL CHECK (consultation_mode IN ('in_person', 'telemedicine')),
    preferred_date      DATE NOT NULL,
    preferred_time_slot TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'Awaiting Hospital Confirmation',
    notification_status TEXT DEFAULT 'Pending',
    is_urgent           BOOLEAN NOT NULL DEFAULT FALSE,
    consent_given       BOOLEAN NOT NULL DEFAULT TRUE,
    admin_notes         TEXT DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_appointments_ref ON public.appointments(reference_id);
CREATE INDEX IF NOT EXISTS idx_appointments_user ON public.appointments(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_appointments_email ON public.appointments(lower(email));
CREATE INDEX IF NOT EXISTS idx_appointments_status ON public.appointments(status);

CREATE TABLE IF NOT EXISTS public.appointment_status_history (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appointment_id UUID NOT NULL REFERENCES public.appointments(id) ON DELETE CASCADE,
    status         TEXT NOT NULL,
    note           TEXT DEFAULT '',
    changed_by     TEXT DEFAULT 'system',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_apt_history_apt ON public.appointment_status_history(appointment_id, created_at DESC);

-- ------------------------------------------------------------------------------
-- 7. AUDIT LOGS (server-only access via service_role)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    event_type   TEXT NOT NULL,
    actor_email  TEXT DEFAULT '',
    ip_address   TEXT DEFAULT '',
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON public.audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user ON public.audit_logs(user_id);

-- ==============================================================================
-- ROW LEVEL SECURITY (RLS) — STRICT PATIENT ISOLATION
-- Note: service_role key bypasses RLS strictly inside trusted Flask server code.
--       anon/authenticated browser roles NEVER gain cross-patient access.
-- ==============================================================================

ALTER TABLE public.profiles                   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.login_sessions             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.screening_records          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.medical_reports            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extracted_biomarkers       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointments               ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointment_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs                 ENABLE ROW LEVEL SECURITY;

-- Profiles: authenticated users read/update only their own profile (role locked by trigger)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'profiles' AND policyname = 'profiles_select_own'
    ) THEN
        CREATE POLICY profiles_select_own ON public.profiles
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'profiles' AND policyname = 'profiles_update_own'
    ) THEN
        CREATE POLICY profiles_update_own ON public.profiles
            FOR UPDATE TO authenticated
            USING ((SELECT auth.uid()) = id)
            WITH CHECK ((SELECT auth.uid()) = id);
    END IF;

    -- Login sessions: authenticated users read only their own session history
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'login_sessions' AND policyname = 'login_sessions_select_own'
    ) THEN
        CREATE POLICY login_sessions_select_own ON public.login_sessions
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    -- Screening records: strict patient ownership
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'screening_records' AND policyname = 'screening_select_own'
    ) THEN
        CREATE POLICY screening_select_own ON public.screening_records
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'screening_records' AND policyname = 'screening_insert_own'
    ) THEN
        CREATE POLICY screening_insert_own ON public.screening_records
            FOR INSERT TO authenticated
            WITH CHECK ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'screening_records' AND policyname = 'screening_delete_own'
    ) THEN
        CREATE POLICY screening_delete_own ON public.screening_records
            FOR DELETE TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    -- Medical reports: strictly private per patient
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'medical_reports' AND policyname = 'medical_reports_select_own'
    ) THEN
        CREATE POLICY medical_reports_select_own ON public.medical_reports
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'medical_reports' AND policyname = 'medical_reports_insert_own'
    ) THEN
        CREATE POLICY medical_reports_insert_own ON public.medical_reports
            FOR INSERT TO authenticated
            WITH CHECK ((SELECT auth.uid()) = user_id);
    END IF;

    -- Extracted biomarkers: strictly private per patient
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'extracted_biomarkers' AND policyname = 'biomarkers_select_own'
    ) THEN
        CREATE POLICY biomarkers_select_own ON public.extracted_biomarkers
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'extracted_biomarkers' AND policyname = 'biomarkers_insert_own'
    ) THEN
        CREATE POLICY biomarkers_insert_own ON public.extracted_biomarkers
            FOR INSERT TO authenticated
            WITH CHECK ((SELECT auth.uid()) = user_id);
    END IF;

    -- Appointments: patients see/create/update only their own appointments
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'appointments' AND policyname = 'appointments_select_own'
    ) THEN
        CREATE POLICY appointments_select_own ON public.appointments
            FOR SELECT TO authenticated
            USING ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'appointments' AND policyname = 'appointments_insert_own'
    ) THEN
        CREATE POLICY appointments_insert_own ON public.appointments
            FOR INSERT TO authenticated
            WITH CHECK ((SELECT auth.uid()) = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'appointments' AND policyname = 'appointments_update_own'
    ) THEN
        CREATE POLICY appointments_update_own ON public.appointments
            FOR UPDATE TO authenticated
            USING ((SELECT auth.uid()) = user_id)
            WITH CHECK ((SELECT auth.uid()) = user_id);
    END IF;

    -- Appointment history: readable only by owning patient
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'appointment_status_history' AND policyname = 'apt_history_select_own'
    ) THEN
        CREATE POLICY apt_history_select_own ON public.appointment_status_history
            FOR SELECT TO authenticated
            USING (
                EXISTS (
                    SELECT 1 FROM public.appointments a
                    WHERE a.id = appointment_id AND a.user_id = (SELECT auth.uid())
                )
            );
    END IF;
END;
$$;

-- Audit logs: NO direct client read/write policies (strictly server service_role only)

-- ==============================================================================
-- PRIVATE STORAGE BUCKET: medical-reports (16 MB max, clinical MIME types only)
-- ==============================================================================
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'medical-reports',
    'medical-reports',
    FALSE,
    16777216,
    ARRAY['application/pdf', 'image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO NOTHING;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'medical_reports_obj_select_own'
    ) THEN
        CREATE POLICY medical_reports_obj_select_own ON storage.objects
            FOR SELECT TO authenticated
            USING (
                bucket_id = 'medical-reports'
                AND (SELECT auth.uid())::text = (storage.foldername(name))[1]
                AND name NOT LIKE '%..%'
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'medical_reports_obj_insert_own'
    ) THEN
        CREATE POLICY medical_reports_obj_insert_own ON storage.objects
            FOR INSERT TO authenticated
            WITH CHECK (
                bucket_id = 'medical-reports'
                AND (SELECT auth.uid())::text = (storage.foldername(name))[1]
                AND name NOT LIKE '%..%'
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'medical_reports_obj_delete_own'
    ) THEN
        CREATE POLICY medical_reports_obj_delete_own ON storage.objects
            FOR DELETE TO authenticated
            USING (
                bucket_id = 'medical-reports'
                AND (SELECT auth.uid())::text = (storage.foldername(name))[1]
                AND name NOT LIKE '%..%'
            );
    END IF;
END;
$$;
