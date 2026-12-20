# Firebase Removal Report

## Removed from Local Repository (`feature/firebase-to-supabase-migration`)
- Deleted `utils/firebase_service.py` (replaced by `utils/supabase_service.py`).
- Deleted `tests/test_firebase_auth_and_firestore.py` (replaced by `tests/test_supabase_migration.py`).
- Removed `firebase-admin>=7.0.0` from `requirements.txt` (replaced by `supabase>=2.10.0,<3.0.0`).
- Removed Firebase Compat v10 `<script>` tags (`firebase-app-compat.js`, `firebase-auth-compat.js`, `firebase-firestore-compat.js`) and client Firestore JS from `templates/login.html`.
- Removed `https://www.gstatic.com` from `script-src` CSP in `app.py`.
- Removed 4 legacy Cloud Firestore REST/import blocks (`_sync_error_to_firestore`, fallback merge, fix patch, resolve patch) and stale Firestore docstring from `utils/error_audit.py` (retaining local SQLite error logging).
- Replaced Firebase setup guide in `templates/dev_access.html` with Supabase guide.
- Replaced `FIREBASE_*` variables in `.env.example` with `SUPABASE_*` variables.
- Updated `tests/test_p0_fixes.py` P0-3 test class to cover `/auth/supabase/verify-token`.

## Preserved / Untouched
- Cloud Firebase project and existing Firestore/Auth data were **NOT** deleted (available for rollback).
- Local `.env` was **NOT** modified or committed.
- All 13 ML/CNN models, OCR scanner, Gemini chatbot, hospital discovery, appointments, and QR verification remain untouched.
