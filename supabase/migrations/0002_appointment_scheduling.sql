-- ==============================================================================
-- MediNova Healthcare — Backward-Compatible Appointment Scheduling Migration
-- Migration: 0002_appointment_scheduling
-- Safety: ZERO DROP / DELETE / TRUNCATE / destructive DDL statements.
--         Not applied to production until approved by repository owner.
-- ==============================================================================

CREATE TABLE IF NOT EXISTS public.hospital_blocked_dates (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_name TEXT NOT NULL,
    blocked_date  DATE NOT NULL,
    reason        TEXT NOT NULL DEFAULT 'Holiday / Closed',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (hospital_name, blocked_date)
);

CREATE INDEX IF NOT EXISTS idx_blocked_dates_lookup
    ON public.hospital_blocked_dates (lower(hospital_name), blocked_date);

-- Prevent concurrent double-booking of active slots in PostgreSQL
CREATE UNIQUE INDEX IF NOT EXISTS idx_appointments_unique_active_slot
    ON public.appointments (lower(hospital_name), preferred_date, preferred_time_slot)
    WHERE status NOT IN ('Cancelled', 'Rejected');

ALTER TABLE public.hospital_blocked_dates ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'hospital_blocked_dates'
          AND policyname = 'blocked_dates_read_authenticated'
    ) THEN
        CREATE POLICY blocked_dates_read_authenticated
            ON public.hospital_blocked_dates
            FOR SELECT TO authenticated
            USING (TRUE);
    END IF;
END;
$$;
