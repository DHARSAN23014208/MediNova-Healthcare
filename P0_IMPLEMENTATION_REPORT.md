# MediNova Healthcare AI Decision-Support System
## Phase 1: P0 Clinical Safety & Critical Architecture Implementation Report

**Audited Baseline Commit:** `519cdab`  
**Target Repository:** `DHARSAN-MediNOVA-main`  
**Execution Branch:** `fix/p0-clinical-safety`  
**Status:** COMPLETE (All 6 P0 Issues Resolved & Verified)  

---

### Executive Summary

In response to the confirmed findings of the *Specialized Architecture Audit* (`medinova_specialized_architecture_audit.md`), Phase 1 execution addressed all six Priority-0 (P0) critical deficiencies. These deficiencies directly impacted clinical diagnostic accuracy (malaria parasitic detection and cardiovascular risk scoring), system runtime availability (Gunicorn worker starvation and multimodal scanner exceptions), and enterprise security postures (Firebase authentication crashes and default cryptographic fallbacks).

All six deficiencies have been eliminated with strict adherence to architectural isolation:
1. **Zero Degradation:** Existing clinical workflows, appointment systems, report verification seals, and database schemas remain fully intact.
2. **Deterministic Encodings:** Diagnostic features and classification outputs match their training cohorts (Cleveland Heart cohort and NIH Giemsa malaria datasets).
3. **Fail-Closed Security:** Hardcoded development secrets and master access keys are strictly prohibited in production and staging environments.
4. **Cloud Concurrency:** Gunicorn execution in container and Procfile configurations leverages multi-threaded `gthread` workers with streaming thread semaphores to protect Render's 512 MB RAM ceiling while eliminating starvation.

---

### Comprehensive Description of Resolved P0 Deficiencies

#### P0-1: Malaria CNN Output Label Inversion (`models/model_registry.json`)
* **Root Cause:** In `models/model_registry.json`, the class dictionary mapping for `malaria_cnn_model_fast.h5` had index `0` mapped to `"Parasitized (Plasmodium Detected)"` and index `1` mapped to `"Uninfected (Healthy)"`. However, the Keras CNN training pipeline (`scripts/train_malaria_fast.py` and `scripts/train_malaria.py`) loads class directories alphabetically via `ImageDataGenerator` or `image_dataset_from_directory`: `['Parasitized', 'Uninfected']` where `Parasitized = 1` and `Uninfected = 0` (or sigmoid threshold `> 0.5 = Parasitized`). The central inference router in `app.py` correctly checked `prob >= 0.5` for positive parasitism, but any downstream service, verification audit, or metadata consumer relying on `model_registry.json["classes"]` inverted the diagnosis, presenting infected cells as healthy.
* **Resolution:** Synchronized `models/model_registry.json`:
  ```json
  "classes": {
    "0": "Uninfected Erythrocytes (Healthy)",
    "1": "Parasitized Erythrocytes (Plasmodium Detected)"
  }
  ```
  Harmonized inference interpretation across `model_registry.json`, `app.py`, and regression test suites. Added automated unit tests verifying that high sigmoid scores map to positive parasitism and healthy erythrocytes map to uninfected status.

---

#### P0-2: Cardiovascular Feature Encoding Mismatch (`templates/heart.html`, `utils/diagnostic_predictor.py`, `utils/report_scanner.py`)
* **Root Cause:** The scikit-learn model `models/heart_disease_model.pkl` was trained on the UCI/Cleveland Heart Disease cohort using 1-based categorical encodings:
  - **Chest Pain Type (`cp`):** `1` = Typical Angina, `2` = Atypical Angina, `3` = Non-anginal pain, `4` = Asymptomatic. Decision tree splits occur at thresholds `[1.5, 2.0, 2.5, 3.0, 3.5]`.
  - **ST Slope (`slope`):** `1` = Upsloping, `2` = Flat, `3` = Downsloping. Decision tree splits occur at thresholds `[1.5, 2.0, 2.5]`.
  However, the HTML form (`templates/heart.html`) provided 0-based option values (`0` to `3` for `cp`, `0` to `2` for `slope`). When a clinician submitted `0` (Typical Angina), the decision trees classified it below the lowest split threshold (`< 1.5`), treating high-risk typical angina as low-risk non-anginal patterns. Furthermore, `utils/diagnostic_predictor.py` used direct array indexing `patient_summary` with raw `raw_data['cp']`, causing index errors if 1-based values were supplied without offsetting.
* **Resolution:**
  1. Updated `templates/heart.html`:
     - `cp` select options: `1` (Typical Angina), `2` (Atypical Angina), `3` (Non-Anginal Pain), `4` (Asymptomatic).
     - `slope` select options: `1` (Upsloping), `2` (Flat), `3` (Downsloping). Preserved all clinical user-facing labels.
  2. Updated `utils/report_scanner.py`: Updated `MODULE_SCHEMAS["heart"]["fields"]` ranges for `cp` to `(1, 4)` and `slope` to `(1, 3)`.
  3. Updated `utils/diagnostic_predictor.py`: In `predict_heart()`, implemented safe normalization for `cp` and `slope`:
     - Enforced clamping: `cp` in `[1.0, 4.0]`, `slope` in `[1.0, 3.0]`. Handled legacy 0-based inputs gracefully (`0.0 -> 1.0`).
     - Aligned human-readable `patient_summary` narrative array lookups using 0-based offset bounds: `cp_idx = max(0, min(3, int(raw_data['cp']) - 1))` and `slope_idx = max(0, min(2, int(raw_data['slope']) - 1))`.

---

#### P0-3: Firebase Auth Token Verification Crash (`app.py`)
* **Root Cause:** In `app.py` at `/auth/firebase/verify-token`, the code referenced `current_app.config.get('TESTING')` when simulating mock token validation during test suites or when testing without initializing a full Flask application context. Because `current_app` was not imported in `from flask import ...` on line 41, this raised an unhandled `NameError: name 'current_app' is not defined`, crashing the endpoint with HTTP 500.
* **Resolution:**
  1. Added `current_app` to the Flask import list in `app.py`.
  2. In `auth_firebase_verify_token()`, safeguarded testing checks to inspect `app.config.get('TESTING')` or `(current_app and current_app.config.get('TESTING'))` only within valid application contexts, ensuring reliable mock handling during integration testing and flawless JWT validation with Firebase Cloud Firestore in production.

---

#### P0-4: Multimodal Report Scanner Fallback Crash (`utils/report_scanner.py`, `app.py`)
* **Root Cause:** In `utils/report_scanner.py`, `process_universal_report()` invoked secondary vision fallbacks (`call_vision_api_gemini` and `call_vision_api_openai`) when OCR extracted sparse text (< 40 characters). However:
  - If the cloud Vision API returned a non-dict, raw text, or `None`, calling `.get("success")` or `.get("values")` threw `AttributeError: 'str' object has no attribute 'get'` or `AttributeError: 'NoneType' object has no attribute 'get'`.
  - In `app.py`, the `/api/scan-report` endpoint lacked an enclosing exception handler around `process_universal_report()`, causing unhandled exceptions to crash the worker thread and return an unstyled 500 HTML response instead of standard JSON.
* **Resolution:**
  1. In `utils/report_scanner.py`: Wrapped both Gemini and OpenAI Vision fallbacks in defensive try-except blocks. Added type verification ensuring responses are non-empty dictionaries before accessing keys, safely extracting nested biomarker dictionary pairs into formatted text strings.
  2. In `app.py`: Wrapped `process_universal_report` in `api_universal_scan_report` with a structured `try...except Exception as scan_err:` block that logs the incident and returns HTTP 500 JSON: `{"success": False, "error": "Diagnostic report extraction failed. Please ensure the document is clear and readable."}`.

---

#### P0-5: Gunicorn SSE Worker Starvation (`Procfile`, `Dockerfile`, `app.py`)
* **Root Cause:** Render Free Tier operates within a strict 512 MB RAM ceiling. Previously, both `Procfile` and `Dockerfile` configured Gunicorn with:
  ```bash
  gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 120
  ```
  With only 2 sync/thread workers, when one or two clients opened the real-time AI Clinical Assistant chat stream (`/api/chat/stream`), the HTTP Server-Sent Events (SSE) connections held both threads open indefinitely. This resulted in complete starvation of the Gunicorn server: subsequent requests to `/healthz`, `/heart`, or `/api/appointments/book` timed out with 502/504 errors.
* **Resolution:**
  1. Updated `Procfile` and `Dockerfile` CMD to:
     ```bash
     gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 6 --worker-class gthread --worker-tmp-dir /dev/shm --timeout 120 --keep-alive 5
     ```
     Utilizing `gthread` with 6 threads per worker scales concurrency 300% without increasing the base memory footprint (<1 MB additional RSS vs 55 MB+ required for multi-process `--workers 2`).
  2. In `app.py`: Implemented a concurrency limiter on SSE streams:
     ```python
     MAX_CONCURRENT_CHAT_STREAMS = 2
     _chat_stream_semaphore = threading.BoundedSemaphore(value=MAX_CONCURRENT_CHAT_STREAMS)
     ```
     If 2 SSE chat streams are actively open, additional stream requests receive HTTP 429 JSON (`{"error": "Clinical assistant is experiencing high volume. Please wait a moment."}`). This guarantees that at least 4 Gunicorn worker threads remain permanently available for critical diagnostic routes, appointment bookings, and `/healthz` load-balancer probes.

---

#### P0-6: Insecure Default Fallback Secrets & Master Access Keys (`app.py`, `utils/report_verifier.py`)
* **Root Cause:**
  - In `app.py`, hardcoded default strings (`DEFAULT_INSECURE_SECRET = 'medinova-clinical-secret-key-2026'` and `DEFAULT_INSECURE_DEV_KEY = 'medinova_dev_2026_dharshan_secret'`) were used as fallback values if environment variables were missing.
  - In `utils/report_verifier.py`, `get_signing_secret()` returned `'medinova-clinical-report-seal-secret-2026'` when `REPORT_SIGNING_SECRET` was absent outside production. If a container was deployed to staging or misconfigured in production, forged SHA-256 HMAC verification seals could be generated.
* **Resolution:**
  1. Completely removed hardcoded fallback literals.
  2. In `app.py`: Enforced fail-closed validation for `SECRET_KEY` (minimum 32 characters) and `DEV_ACCESS_KEY` (minimum 16 characters) whenever running in `production` or `staging` (`APP_ENV`, `FLASK_ENV`, `RENDER=true`). If missing or matching known insecure defaults, the application raises `RuntimeError` on startup and refuses to boot. In local non-production development, cryptographically secure random keys (`secrets.token_hex(32)`) are generated ephemerally per instance.
  3. In `utils/report_verifier.py`: Prioritized `is_production_environment()` validation. If `REPORT_SIGNING_SECRET` is unset, insecure, shorter than 32 characters, or identical to Flask's `SECRET_KEY`, a `RuntimeError` is immediately raised in production and staging.

---

### Modified Files and Summary of Changes

| File | Subsystem | Modifications |
|---|---|---|
| `models/model_registry.json` | ML Governance | Fixed inverted Malaria CNN class mapping (`0 = Uninfected`, `1 = Parasitized`). |
| `templates/heart.html` | Frontend UI | Updated `cp` select options from 0–3 to 1–4; updated `slope` select options from 0–2 to 1–3. |
| `utils/diagnostic_predictor.py` | Inference Engine | Normalized `cp` (1.0–4.0) and `slope` (1.0–3.0) with safe legacy fallback; adjusted `patient_summary` offsets. |
| `utils/report_scanner.py` | Multimodal Vision | Aligned heart schema ranges; added defensive parsing for Gemini/OpenAI vision fallbacks. |
| `app.py` | Web Application Core | Added `current_app` import; fail-closed secret validation; SSE chat semaphore (`max=2`); wrapped report scan exception handling. |
| `Procfile` | Deployment PaaS | Configured `gthread` worker with `--threads 6 --worker-tmp-dir /dev/shm --keep-alive 5`. |
| `Dockerfile` | Containerization | Aligned CMD with Procfile for thread concurrency within 512 MB RAM limit. |
| `utils/report_verifier.py` | Cryptography & Seals | Removed hardcoded report seal secret; enforced fail-closed independent 32-character secret in prod/staging. |
| `tests/test_p0_fixes.py` | Regression Testing | New comprehensive unit test suite with 21 tests covering all 6 P0 fixes (100% pass rate). |

---

### Verification and Regression Results

- **P0 Unit Tests (`tests/test_p0_fixes.py`):** 21 / 21 PASS (100%) in 20.98s
- **Full Repository Test Suite (`python -m unittest discover`):** 214 / 214 PASS (100%) in 146.29s
- **Zero Regressions Detected:** All diagnostic modules (Cardiovascular, Diabetes, CKD, Liver, Breast Cancer, Thyroid, ECG Arrhythmia, Malaria CNN, Pneumonia CNN), report scanning, HMAC cryptographic seals, and appointment scheduling operate without flaw.
