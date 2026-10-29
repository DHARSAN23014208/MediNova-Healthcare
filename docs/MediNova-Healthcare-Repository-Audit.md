# MediNova-Healthcare — Repository Audit

**Audit date:** 29 October 2026  
**Repository archive:** `MediNova-Healthcare-main.zip`  
**Approach:** static source review, cross-file route/dependency/claim checks, Python syntax compilation, model artifact digest verification.  
**Archive count:** 124 files; folder roll-up below.  
**Overall assessment:** feature-rich prototype with a number of **high-priority security, privacy, and clinical-governance gaps** that should be fixed before it handles real patient data or is presented as production-ready.

## 1. Scope and confidence

The ZIP contains **124 files** across the Flask backend, templates, frontend assets, model artifacts, utility modules, tests, training scripts, documentation and deployment configuration. Every archive path is listed in the file-by-file inventory. Python source files compiled successfully with `py_compile`, and the Python files were parsed for route/function structure. The SHA-256 hashes for all **9 active model artifacts** match the hashes in `models/model_registry.json`. Key security/privacy/model-loading/appointment/scanner/chat paths were inspected in detail; this is a comprehensive static first-pass audit, not a claim that every line of the roughly 30,000-line project was manually reviewed.

I did **not** start the Flask application or execute the test suite. `app.py` loads serialized `.pkl` models with `joblib.load()` during module import, and several test/verification scripts import `app.py`; deserializing untrusted pickle files can execute code. As a result, the runtime state, real prediction quality, memory usage, external integrations and test outcomes remain unverified. This report separates static code findings from behavior that requires a controlled test environment.

The source archive does not contain a `.env`, populated patient database, Google service-account credential file or actual training datasets. It contains placeholder `.env.example` values and a `datasets/README.md`, but the data files described there are not present.

## 2. Executive summary

### Fix before public production use

1. **Report authenticity is not actually verified.** The public page labels any matching database row “Cryptographically Verified Authentic”; lookup does not recompute the HMAC, and the HMAC does not cover the prediction/result fields.
2. **CSRF enforcement is fail-open.** Missing CSRF tokens are accepted, and several mutating API prefixes are exempted entirely.
3. **The privacy statement is materially inconsistent with the implementation.** Clinical inputs/results are sent to Google Sheets; uploaded report images can be sent to Gemini/OpenAI; chat context goes to Gemini; appointment information can be transmitted through email/calendar; histories are stored in browser localStorage; database rows and uploaded images persist. The home page promises local-only processing and zero retention.
4. **Appointment ICS downloads do not require patient verification.** A reference ID alone returns patient name, clinical condition and appointment details. References contain only six random hexadecimal characters; rate limiting is not implemented.
5. **Live diagnosis routes bypass the intended clinical-validation/model-governance layer.** Routes call prediction functions directly rather than `utils/inference_service.py`, so the bounds/OOD validation and registry hash/governance gates are not consistently enforced.
6. **The app describes probability scores as confidence without supported calibration evidence for most models.** The registry says `calibrated_probability: true`, while the supplied training scripts for heart, diabetes, kidney, liver and breast morphometry fit plain RandomForest classifiers.

### Other material findings

- Weak appointment phone matching and consent default behavior.
- Unsafe URL schemes accepted in chatbot Markdown links.
- Uploaded medical images have no evident TTL/deletion path; Docker grants world-writable permissions to private uploads and public samples.
- The SQLite Google Sheets outbox does not replay pending records on worker startup, and ambiguous retries can duplicate remote appends.
- `/healthz` only returns `{ "status": "ok" }`; a separate audit test incorrectly interprets a missing `models_loaded` object as proof all models are loaded.
- Browser geolocation is blocked by the app’s own `Permissions-Policy`.
- `psutil` and `wfdb` are used but absent from `requirements.txt`.
- Architecture documentation and live database paths disagree about where report verification records are stored.

## 3. Findings (ordered by priority)

Severity guide: **High** = fix before accepting real patient data / public deployment; **Medium** = material security, privacy, reliability or governance risk that should be fixed before release; **Low** = maintainability or operational improvement.

### F-01 — High: public report verification never checks the cryptographic seal

**Evidence:** `utils/report_verifier.py:74–78, 129–145`; `app.py:1912–1923`; `templates/verify_report.html:211–216, 249–265`; `tests/test_audit_fixes.py:407–430`.

`generate_verification_hash()` signs only `report_id|module_name|timestamp`. `get_verified_report()` simply fetches and returns the database row. `verify_report_page()` marks the row as verified if it exists; it does not recalculate the signature or compare it with `hmac.compare_digest`. More importantly, the signature does not bind fields displayed as authoritative—`condition_title`, `prediction_text`, `is_positive`, `confidence_score` or `summary_json`—so even a future check using the current signed fields would not detect edits to these values.

The template then states “Cryptographically Verified Authentic.” The unit test verifies that the generated hash is returned with the row, not that a modified prediction or confidence is rejected.

**Fix:** define a canonical, versioned serialization of every integrity-critical report field (or hash the full immutable report payload), sign it with HMAC-SHA256, recompute and constant-time compare on every verification read, and fail closed if the signature or payload is missing/mismatched. Add tests that mutate `prediction_text`, `is_positive`, confidence, timestamp and summary after registration and expect verification failure. Until fixed, remove the “cryptographically verified” claim.

### F-02 — High: CSRF middleware fails open and exemptions are broad

**Evidence:** `app.py:180–196`.

The middleware rejects a request only when **both** the expected session token and a submitted token exist and the submitted value mismatches. If either is absent, the request continues. It also skips the check for every path starting with `/api/scan-report`, `/api/sample-report`, `/api/appointments`, `/api/patient-images`, `/api/chat` or `/api/report-qr`. These prefixes include state-changing endpoints; some are unauthenticated and can create costs, appointments or other side effects.

**Fix:** explicitly reject absent/missing tokens on browser-session state changes; scope exceptions to narrowly defined endpoints with a documented reason. For public JSON APIs, use request schema validation, origin checks where appropriate, rate limiting, and authorization/idempotency controls rather than treating a broad prefix as trusted. Include tests for no token, no session token, mismatched token, and each exempt route.

### F-03 — High: “zero-retention/local-only” privacy promise conflicts with actual data flows

**Evidence:** `templates/home.html:635–640`; `utils/google_sheets_logger.py:646–727`; `utils/report_scanner.py:1320–1348`; `utils/ai_chat_service.py`; `utils/appointment_notifier.py`; `utils/calendar_service.py`; `static/chatbot.js:19–65`; `app.py:283–340, 1697–1712, 2014–2027, 2114–2130`.

The home page states that inference/OCR run locally, that scans and biometrics are never shared or persisted in third-party clouds, and describes a “strict Zero-Retention Protocol.” Code paths contradict this:

- Diagnostic `form_data`, prediction status, confidence and selected clinical values are queued for Google Sheets. The logger’s own comments describe this as “Silent” logging.
- If a Gemini/OpenAI API key is configured, the report scanner sends uploaded **image bytes** to the provider for vision extraction. This is not gated by explicit per-upload third-party-processing consent.
- Chat messages and history/context are sent to Gemini on the live AI path.
- Appointment requests are sent via SMTP notifications; Google Calendar URLs include patient name and condition in event details if the patient opens them.
- Chat conversations persist in `localStorage`; appointments and report verification records persist in SQLite; uploaded diagnostic images are saved in `private_uploads` and no deletion/TTL cleanup is present in the scanned code.
- The Flask session is client-side signed storage; `last_diagnosis` stores patient summary/diagnostic context in the session cookie (signed does not mean encrypted).

The appointment checkbox says the user consents to transmitting the request to the selected facility, but the backend treats a missing `consent_given` as `True`; that checkbox also does not explain Google Sheets, AI provider processing or developer email notification.

**Fix:** stop describing this as local-only/zero-retention until it is true. Publish an accurate data-flow/retention/vendor disclosure; add granular opt-in before any third-party report-image processing; obtain explicit server-validated consent for analytics/logging; minimize/strip PHI sent to cloud services; use server-side sessions or opaque IDs for sensitive state; provide clear/delete functionality for local chat history; set DB/outbox retention and upload TTL policies; and test the production privacy configuration.

### F-04 — High: ICS endpoint exposes appointment details without contact verification

**Evidence:** `app.py:1409–1421`; `utils/appointment_db.py:108–115, 289–324`; `utils/calendar_service.py:105–133`.

`api_appointment_ics()` calls `get_appointment_by_ref(reference_id)` without a verification contact. With no second argument, `get_appointment_by_ref()` returns any matching record. The ICS includes patient name, condition, hospital, status and appointment details. The reference ID is `APT-{year}-{6 hex chars}` (24 bits of random space), and no route-level rate limit was found. An ICS URL is returned to the client from both booking and lookup routes, but possession of a reference is not a sound authorization mechanism.

**Fix:** require the booking’s high-entropy access token or verify reference plus exact contact at download time, rate-limit misses, avoid exposing sensitive details by default, and rotate/invalidate access tokens when needed. Use an unguessable signed, expiring calendar token instead of the short reference alone.

### F-05 — High: appointment lookup accepts a phone-number substring

**Evidence:** `utils/appointment_db.py:313–322`.

Phone verification normalizes spaces and hyphens, then accepts the submitted value when it is any substring of the stored phone number, provided it is at least five characters long (`verify_phone not in rec_phone` is the rejection condition). That is not exact contact verification and substantially reduces the information needed to access appointment details, including from the lookup API.

**Fix:** normalize phone numbers with a canonical phone parser (e.g. E.164) and compare exact equality; preferably require a one-time verification challenge or high-entropy access token. Add tests for substring, suffix, country-code and whitespace variants.

### F-06 — High: live inference bypasses clinical validation and model-integrity governance

**Evidence:** `app.py:345–357, 1439, 1524, 1563, 1602, 1641, 1689, 2192`; `utils/clinical_validation.py:71–179`; `utils/model_registry.py:55–145`; `utils/inference_service.py:42–176`.

The code contains useful mechanisms: physiological bounds, an OOD helper, hash verification and registry states. However, the active Flask routes directly call `predict_heart`, `predict_diabetes`, `predict_kidney`, `predict_liver`, `predict_breast_cancer`, `predict_thyroid` and `predict_arrhythmia`. The active app does not route those calls through `run_clinical_screening()`, and `app.py` deserializes tabular `.pkl` files directly with `joblib.load()` before serving requests. That bypasses both the centralized validation and the manifest integrity/governance check on that code path. No live `check_out_of_distribution()` call was found. A valid hash manifest is therefore a useful control that the active direct loader does not enforce. There is a second issue in the OOD heuristic: `check_out_of_distribution()` derives its pseudo-standard deviation as one quarter of the full allowed range, so any value still inside the documented min/max bounds can reach at most z≈2, below the z>3.5 alert threshold. Values outside the bounds should already be rejected by the validator. This makes the OOD signal ineffective for plausible in-range inputs, even if the helper is called.

`predict_thyroid()` is a clear example: `utils/diagnostic_predictor.py:822–835` replaces missing or malformed values with medians and then predicts. A direct JSON/API caller can omit values or send malformed text and still receive an assessment that appears to describe the supplied patient, even though values were imputed.

**Fix:** use one validated inference entry point for all routes; fail closed on missing required fields and out-of-range values; surface any permitted imputation in the result and require confirmation; implement a clinically defensible OOD/abstention approach; validate categorical enums; and hash-check artifacts immediately before loading them. Extend the centralized service to handle both image models and ensure preview models cannot be invoked through alternate routes.

### F-07 — High: registry claims calibration for models whose included training scripts do not calibrate probabilities

**Evidence:** `models/model_registry.json`; `scripts/train_heart_disease.py:41–53`; `scripts/train_diabetes.py:33–45`; `scripts/train_kidney.py:86–98`; `scripts/train_liver.py:77–89`; `scripts/train_breast_cancer.py:38–50`; `utils/diagnostic_predictor.py`; `templates/verify_report.html:258–261`.

The registry marks `calibrated_probability: true` for the listed active models. The supplied training scripts for heart, diabetes, kidney, liver and breast cancer instantiate and fit plain `RandomForestClassifier` models and report accuracy/classification reports; they do not apply `CalibratedClassifierCV` or provide calibration measurements. `predict_proba()` from a classifier is not, by itself, proof that probabilities are calibrated. The UI and report verification page display scores as confidence/risk percentages. This may overstate what the model score means.

**Fix:** calibrate each model on a separate calibration split (or remove the calibrated label); record reproducible Brier score, calibration curves/ECE, sensitivity/specificity and clinically chosen thresholds; document external validation and dataset cohort; label outputs as uncalibrated model scores until evidence supports “confidence”; validate performance by subgroup. Do not use near-perfect metrics in user-facing product claims without a reproducible evaluation artifact and independent review.

### F-08 — High: scanner defaults missing vision confidence to 95%

**Evidence:** `utils/report_scanner.py:1336–1348`.

For every extracted value, if the vision provider omits a per-field confidence, the code assigns `0.95`. That turns “not supplied” into an apparently high-confidence field. A downstream user could trust an uncertain OCR extraction as 95% confident.

**Fix:** represent absent confidence as `null`/“not provided”; only display provider confidence when its schema/range has been checked; independently validate numeric values and units; preserve original text and require human confirmation for ambiguous extraction. Add tests for omitted, malformed, NaN and out-of-range confidence values.

### F-09 — Medium/High: chatbot Markdown renderer accepts arbitrary link schemes

**Evidence:** `static/chatbot.js:128–141, 196–198, 1302, 1467, 1504`.

The renderer escapes general HTML first, but then turns `[label](url)` into an anchor by interpolating the URL into `href` without an allow-list. A `javascript:` URL can therefore become a clickable link in a response rendered through `innerHTML`. This is a click-triggered script-injection risk if unsafe model output or attacker-influenced content reaches the chat.

**Fix:** parse Markdown with a maintained, configured renderer/sanitizer; allow only `https:`, `http:` and narrowly scoped same-origin relative URLs; set `rel="noopener noreferrer"` when opening a new tab; reject `javascript:`, `data:`, `vbscript:` and unknown schemes. Add a regression test for `[x](javascript:alert(1))`.

### F-10 — Medium/High: explicit appointment consent can be bypassed and arbitrary facilities can be submitted

**Evidence:** `utils/appointment_db.py:157–189`; `utils/appointment_db.py` schema at the `consent_given` declaration; `templates/appointments.html:589–596`.

The service checks `if not data.get('consent_given', True)`, so omission is treated as affirmative consent; the DB column also defaults `consent_given` to `1`. A direct request can bypass the required HTML checkbox. In addition, when a `hospital_id` is submitted but does not match the registry, the code does not reject it: caller-supplied `hospital_name` and `hospital_address` remain and can be inserted, despite the “authoritative hospital verification” comment.

**Fix:** require an explicit server-parsed consent boolean and reject omission/false; persist consent wording/version/timestamp. When `hospital_id` is present, reject unknown IDs and derive name/address/website only from the registry; if free-text facilities are allowed, label them as unverified and do not display verified badges.

### F-11 — Medium/High: uploads have no evident retention cleanup and Docker permissions are overly broad

**Evidence:** `app.py:271–340, 1875–1897`; `Dockerfile:31–33`.

Patient images are stored under `private_uploads` outside the static directory (good) and validated with Pillow (good). Preview tokens expire after 30 minutes, but the underlying files are not deleted when the token expires or after inference; no cleanup/deletion job was found. Many repeated uploads can fill persistent disk. The Docker image sets `777` recursively on `static/uploads`, `static/samples` and `private_uploads`, and runs as the default root user. Public sample assets do not need to be writable at runtime.

**Fix:** immediately remove temporary inputs after use unless retention is explicitly required, or schedule a TTL cleanup job with bounded storage quotas; set owner/group-specific permissions (`700`/`750` as appropriate); serve sample files read-only; add a non-root runtime user and validate the deployment volume permissions.

### F-12 — Medium/High: SQLite outbox is not actually replayed after restart and remote append retries can duplicate rows

**Evidence:** `utils/google_sheets_logger.py:154–200, 518–564, 580–601, 641–643, 713–727`.

The logger persists a row in SQLite, then enqueues the payload in an in-memory queue. `_worker_loop()` consumes only `_log_queue`; it does not scan and reload database rows with `QUEUED`, `RETRYING` or `FAILED` status at startup. If spreadsheet credentials/ID are absent when a task is processed, the worker logs “skipped,” calls `task_done()` and drops the in-memory task while the database row remains queued. The claimed outbox is not a self-healing replay queue. Separately, if a remote append succeeds but the process fails before `_update_outbox_progress()` commits, a retry may append a duplicate row because Google Sheets append itself is not idempotent.

**Fix:** make the outbox the source of truth: worker claims pending DB rows, persists state transitions, replays on process startup, and exposes retry/reconcile controls. Include stable idempotency keys in destination rows and periodically reconcile by `record_id`; do not claim “no lost logs” until crash/credential-failure tests prove it. Avoid starting a background worker as an import side effect when possible.

### F-13 — Medium: readiness checks and telemetry give false confidence

**Evidence:** `app.py:3127–3129`; `scripts/audit_repo.py:114–129`; `utils/model_monitoring.py:89–105`; `tests/test_nextgen_cdss.py:68–81`.

`/healthz` always returns HTTP 200 with only `{"status":"ok"}`; it does not report model readiness, database readiness or provider status. The audit script does `all(data.get('models_loaded', {}).values())`; absent `models_loaded` becomes an empty dict, and `all([])` is true, so it can print “all 7 models loaded” without testing any model. `psutil` is not installed in requirements; if absent, `get_system_telemetry()` returns a hardcoded `125.0 MB` memory value, which looks like a measured reading. Also, production routes do not call `record_inference_telemetry()` because they bypass `inference_service.py`, so the monitoring counters will not reflect the main live prediction routes. The model-tampering test in `test_nextgen_cdss.py` only compares a real hash to an all-zero string; it doesn't mutate a real artifact or exercise the verification rejection branch.

**Fix:** split liveness (`/healthz`) from readiness (`/readyz`); verify required dependencies/model manifest/database at readiness time without deserializing unsafe models blindly. Return unknown/unavailable telemetry when measurement fails, not a magic number. Strengthen model tampering tests to exercise `verify_model_integrity()` with a temporary altered file/manifest.

### F-14 — Medium: no rate limiting and several public input dimensions are unbounded

**Evidence:** `app.py:1795–1873, 2359–2409` and public routes; `requirements.txt`.

Chat enforces a 4,000-character current message limit, but does not constrain the shape/count/total bytes of supplied `history`, `page_context`, `current_page` or `conversation_id`. The public streaming chat and scanning endpoints can consume paid provider quota or CPU/OCR time; no general per-IP/session rate limiter is installed. Other public inference/appointment endpoints can also be spammed. The Flask maximum request length limits overall request size to 16 MB, but it is not a rate limiter or semantic payload bound.

**Fix:** validate JSON schemas and field types; enforce maximum history turn count, aggregate text tokens/bytes, context size and output tokens; set provider timeouts; add route-specific rate/concurrency limits and abuse telemetry; consider authentication or API quotas for expensive operations; mock/disable paid provider calls by default in tests.

### F-15 — Medium: browser geolocation feature is disabled by the server policy

**Evidence:** `app.py:157–174`; `templates/contact.html:736–751`.

The app emits `Permissions-Policy: geolocation=()` (disallowing geolocation), while the hospital search page calls `navigator.geolocation.getCurrentPosition()`. The page's “use GPS” button will fail even on browsers where the user permits location.

**Fix:** either remove the GPS feature and clearly use manual location entry, or permit geolocation deliberately (for example `geolocation=(self)`), retain user-initiated permission, and disclose how coordinates are used/shared.

### F-16 — Medium: ICS text fields are not escaped as calendar properties

**Evidence:** `utils/calendar_service.py:90–135`; facility strings may originate from the booking payload in `utils/appointment_db.py:169–189`.

`SUMMARY`, `DESCRIPTION` and `LOCATION` are assembled directly from user-controlled values. RFC5545 property text requires escaping of backslashes, commas, semicolons and newlines. A crafted value containing CR/LF can add extra calendar lines or alter event properties.

**Fix:** apply one tested RFC5545 text-escaping helper to every text property, reject control characters in names/addresses, and use fixed server-side labels for structured event metadata.

### F-17 — Medium: secret fallbacks depend on environment detection, and the report signer’s default check misses its own fallback literal

**Evidence:** `app.py:113–135, 197–199`; `utils/report_verifier.py:22–37`.

`app.py` has hardcoded fallback `SECRET_KEY` and developer access key values, allowing the app to start with them whenever `IS_PRODUCTION` is false. Production protections depend on environment flags being recognized. The report-signing helper’s blocked-value tuple does not include its own exact fallback literal (`medinova-clinical-report-seal-secret-2026`), although absence of a secret raises in recognized production. This makes the guard inconsistent and fragile across deployment environments.

**Fix:** use one explicit environment selector such as `APP_ENV=production`, fail startup if required secrets are missing in any deployed environment, remove shared fallback secrets entirely, validate key length/entropy, and test the boot failure for unset/default secrets. Never use the same key for session signing and report signing.

### F-18 — Medium: appointment and report DB architecture does not match the documentation

**Evidence:** `utils/report_verifier.py:20–21, 46–48`; `README.md:126–127`; `ARCHITECTURE.md:73–82, 414, 586`.

`report_verifier.py` uses `medinova_appointments.db` for `report_verifications`, while the README and architecture diagram describe a separate `report_verifications.db`. This can mislead backup/retention/migration procedures and suggests the documented schema/DB isolation has drifted from implementation.

**Fix:** choose a canonical database layout, update migrations/config/docs/tests together, and document backup, restore, access and retention for each data store. Avoid storing appointments, the Sheets outbox and public report verification records in a single file unless isolation implications are intentional.

### F-19 — Medium: model registry/hospital registry “verification” metadata needs evidence freshness controls

**Evidence:** `models/model_registry.json`; `utils/verified_hospital_registry.py:1–25` and representative records; `utils/hospital_service.py`.

The model registry has a good hash manifest, but the active model loader bypasses it (F-06). The hospital registry includes human-readable claims about accreditation, specialties, ratings, source URLs and verification dates; the code consumes these fields as verified evidence. This repository-only audit did not externally validate each facility record or its source URL. Static text cannot ensure a facility’s current specialty availability, accreditation or ratings remain accurate.

**Fix:** retain source URL, source type, last-checked time and expiration policy per claim; automate link/expiry reviews; avoid presenting a record as “verified” after its evidence expires; make `verification_source_url` correspond to the named authority. Make the hospital registry’s validation process auditable rather than relying on prose in the module docstring.

### F-20 — Medium: chat history and sensitive state persist client-side

**Evidence:** `static/chatbot.js:19–65`; `app.py:1697–1712, 2014–2027, 2114–2130`.

Conversation content is stored in browser `localStorage`, and `last_diagnosis` plus patient summaries are stored in Flask's default signed client-side session cookie. These can persist on shared devices; the session cookie is signed but not encrypted, so its contents are not confidential from the client. Sensitive diagnosis details should not be treated as safe merely because a cookie is integrity-protected.

**Fix:** move sensitive state to a server-side session store keyed by opaque cookie IDs; avoid storing patient health content in browser persistence by default; add an explicit opt-in for chat history, a clear-history control, retention expiration, and privacy notice. Store only the minimum context needed for the next request.

### F-21 — Medium: training/reproducibility dependencies and data are incomplete

**Evidence:** `datasets/README.md`; `training/train_ecg_arrhythmia.py:24`; `utils/model_monitoring.py:93`; `scripts/audit_repo.py:192`; `requirements.txt`.

The archive contains only the dataset governance README, not the files named there. Training scripts therefore cannot reproduce the shipped model artifacts from this ZIP alone. `wfdb` is imported by ECG training/optional MIT-BIH demo paths but is not in the requirements; `psutil` is imported in monitoring and the audit script but is also absent. Telemetry silently substitutes a fixed RAM value if `psutil` is unavailable.

**Fix:** document exact data acquisition and licensing instructions, provide immutable dataset/version metadata and reproducible preprocessing; declare optional/training dependencies in separate requirements files; make missing optional dependencies return explicit “unavailable” states instead of synthetic measurements.



### F-23 — Medium: Gemini vision API key is placed in the URL query string

**Evidence:** `utils/report_scanner.py:903–909, 952–970`.

The vision request constructs a URL containing `?key={api_key}`. URL query strings are more likely than headers to be captured in proxy/request diagnostics, and the exception logger logs the request exception object. This creates avoidable risk of the Gemini API key appearing in logs during network failures.

**Fix:** use the supported API-key request header (such as `x-goog-api-key`), never log the full request URL or credential-bearing errors, and rotate the key if it has already entered logs. Keep the key server-side only.

### F-22 — Low/Medium: frontend/UI copies and legacy files may drift

**Evidence:** `medinova_ekon_ui_kit/medinova-ekon.css` vs `static/css/medinova-ekon.css`; `medinova_ekon_ui_kit/medinova-ui.js` vs `static/js/medinova-ui.js`; multiple template asset URLs; `static/theme.js`; `templates/index.html`.

The repository contains a standalone UI kit and separate deployed copies. The deployed stylesheet is much larger than the kit stylesheet; they are not byte-identical. `static/theme.js` was not referenced by the current templates, and `templates/index.html` is not the template used by the `/` route in `app.py` (the route renders `home.html`). Multiple cache-busting version values for shared scripts/CSS also differ between pages.

**Fix:** designate one canonical asset source, remove unreferenced legacy files after a full reference check, use a deterministic build/sync step, and standardize asset versioning so users do not receive inconsistent behavior across routes.

## 4. Positive controls found

- No `.env`, populated patient database, or service-account credential file is included in this ZIP; `.env.example` uses placeholders.
- `.gitignore` excludes real `.env` values, databases, `private_uploads`, and most generated patient data.
- The image upload helper uses `secure_filename`, allow-listed image extensions, Pillow content validation, random filenames and storage outside the public static directory.
- Preview tokens are random and time-limited; the route checks the token against the session mapping and expiry.
- The Flask upload request has a 16 MB global content-length cap; the report scanner applies its own file-size cap and allow-listed extensions.
- SQL queries in the appointment store use parameterized values for normal data lookups/inserts.
- Appointment lookup intends to require contact verification and cancellation reuses the lookup check; the current phone comparison needs correction.
- The model manifest’s SHA-256 digest matches all nine checked-in active model files. This confirms these files match this manifest, not that a file is safe to deserialize or that the model is clinically valid.
- Four roadmap models are marked `research_preview`/`inference_enabled: false` in the manifest; retain and enforce that disabled state through every live inference path.
- User-facing diagnostic pages include an advisory that the system is preliminary decision support, not a substitute for clinician diagnosis/treatment.
- The hospital search route validates coordinate bounds and radius range before invoking discovery logic.

## 5. Recommended remediation order

### Phase A — before public launch / real patient data
1. Repair report HMAC payload signing and verification; add DB-tamper tests; remove false authenticity badge until fixed.
2. Enforce CSRF correctly and add rate limits to appointment, chat, scan and inference endpoints.
3. Replace the privacy/zero-retention promise with an accurate data-flow notice; disable cloud vision extraction until consent exists; add server-enforced logging consent and retention controls.
4. Protect ICS downloads with opaque authorization tokens and fix phone verification.
5. Route every diagnostic request through strict validation, hash/governance checks and a safe abstention path; remove silent thyroid imputation for manual clinical forms.
6. Reassess displayed probability/confidence claims and add calibration evidence or relabel them.
7. Remove Docker `777` permissions, add a non-root runtime user, and implement upload cleanup.

### Phase B — reliability and quality
8. Make the database outbox replayable/idempotent and add restart/credential-failure/duplicate tests.
9. Replace the all-green health check with a distinct readiness check and fix misleading audit tests/telemetry fallbacks.
10. Fix `Permissions-Policy`, ICS escaping and chatbot link sanitization.
11. Add the missing optional/training dependencies and reproducible dataset acquisition instructions.
12. Reconcile README/architecture/workflow claims with actual code, especially report DB location, patient-data flows, model calibration and validation.

### Phase C — maintainability
13. Reduce the `app.py` monolith by separating route blueprints and app initialization from model deserialization/background workers.
14. Standardize frontend assets/components and delete unused legacy paths after a reference scan.
15. Automate regression tests, static analysis and artifact provenance checks in CI; keep external API calls mocked in test runs.

## 6. Runtime verification still required

A controlled test environment should verify: clean installation under Python 3.10; app startup time and RAM in the target deployment tier; lazy loading and predictions for every model; real input range rejection; scanner extraction from synthetic PDFs/images; provider timeouts and privacy consent; Google Sheets restart/replay and duplicate behavior; OTP behavior with multiple workers/replicas; DB migrations and restore; CSRF/rate-limit/access-control tests; HTML/Markdown injection; and hospital source freshness. None of these runtime outcomes is claimed as tested in this report.

## 7. Complete archive inventory (all 124 files)

Each file in the ZIP is listed below. Binary model files were inventoried and hashed; they were not deserialized or evaluated. Source and documentation files were statically reviewed and cross-referenced according to the limitations above.

### Folder roll-up

| Area | File count |
|---|---:|
| `(root)` | 11 |
| `datasets` | 1 |
| `docs` | 2 |
| `medinova_ekon_ui_kit` | 6 |
| `models` | 10 |
| `scripts` | 18 |
| `static` | 31 |
| `templates` | 19 |
| `tests` | 5 |
| `training` | 3 |
| `utils` | 18 |

### File-by-file inventory

| File path | Size (bytes) | Purpose / review note |
|---|---:|---|
| `.dockerignore` | 307 | Docker build-context exclusions. It excludes local data, secrets, datasets, the `scripts/` directory and `training/`; it does not exclude the separate `tests/` directory. The models and public sample assets remain in the production image. |
| `.env.example` | 2,790 | Placeholder-only environment template for developer access, Google Sheets, SMTP, Flask session, Gemini, and report signing. `PUBLIC_BASE_URL` uses localhost as its example default; replace it in a deployed environment. |
| `.gitignore` | 569 | Good baseline exclusions for environment files, databases, uploads, credentials, generated artifacts, and dataset files. It intentionally retains `datasets/README.md` and does not ignore the model artifacts. |
| `ARCHITECTURE.md` | 47,370 | Detailed intended architecture, schema descriptions, invariants, deployment and monitoring claims. Several claims do not match the executable code (report DB, HMAC verification, zero-retention, validation and readiness). |
| `Dockerfile` | 1,044 | Python 3.10 image with TensorFlow/OCR native dependencies. High-risk deployment choices: no non-root USER, `chmod -R 777` on uploads/samples, and single-worker memory is not measured. |
| `Procfile` | 81 | Gunicorn entry point, one worker/two threads/120-second timeout. One worker helps in-memory OTP/queue consistency but also limits concurrency; changing worker count changes those semantics. |
| `README.md` | 23,884 | User-facing feature overview, setup, metrics, structure and advisory. Privacy and calibrated-confidence claims should be revised to match runtime data flows and the provided training scripts. |
| `WORKFLOW.md` | 30,765 | Operational workflows and lifecycle guarantees. Useful design reference, but some safeguards described here are not enforced by the active routes. |
| `app.py` | 149,865 | Main Flask application (~3,137 lines). It owns routing, auth/session/security headers, model loading, diagnostics, scanning, appointments, report verification and admin APIs; concerns detailed in findings below. |
| `datasets/README.md` | 6,247 | Dataset provenance and intended train/test split notes. The actual datasets referenced by this document are absent from the archive, so training/evaluation cannot be reproduced from this ZIP alone. |
| `docs/model_cards/ecg_arrhythmia_model_card.md` | 3,953 | Arrhythmia model card covering intended use, signal preprocessing and evaluation claims. Treat metrics as project documentation, not independently validated clinical evidence. |
| `docs/model_cards/thyroid_model_card.md` | 3,674 | Thyroid model card covering cohort, intended use, metrics and calibration. Data files needed to reproduce results are not included in the repository archive. |
| `medinova_ekon_ui_kit/ANTIGRAVITY_IMPLEMENTATION_PROMPT.md` | 3,324 | Prompt/source note for translating the separate UI kit into the MediNova app; not a backend security control. |
| `medinova_ekon_ui_kit/README.md` | 3,910 | UI-kit documentation and implementation guidance. It describes the kit, not necessarily the exact production assets currently loaded. |
| `medinova_ekon_ui_kit/SOURCE_NOTES.md` | 686 | Design reference/licensing notes for the Ekon-inspired UI; confirms this is a separate reference kit, not the original Framer project source. |
| `medinova_ekon_ui_kit/demo.html` | 9,139 | Standalone static demo for the UI kit. Not referenced by the Flask route table; avoid maintaining it as a second source of truth. |
| `medinova_ekon_ui_kit/medinova-ekon.css` | 22,040 | UI-kit stylesheet. A separate, much smaller counterpart exists under `static/css/`; differences can drift unless one is canonical. |
| `medinova_ekon_ui_kit/medinova-ui.js` | 7,556 | UI-kit interactions. A separate copy exists under `static/js/`; keep only one canonical source or add a build/sync process. |
| `models/breast_cancer_model.pkl` | 550,073 | Breast-cancer morphometry model binary (~0.55 MB); SHA-256 matches registry. Not deserialized/run in this audit. |
| `models/diabetes_model.pkl` | 55,136,313 | Diabetes model binary (~55.1 MB); SHA-256 matches registry. Its size and eager import-time loading contribute to startup/memory pressure. |
| `models/ecg_arrhythmia_model.pkl` | 82,996 | ECG arrhythmia model binary (~83 KB); SHA-256 matches registry. Not deserialized/run in this audit. |
| `models/heart_disease_model.pkl` | 654,329 | Heart-disease model binary (~0.65 MB); SHA-256 matches registry. Not deserialized/run in this audit. |
| `models/kidney_model.pkl` | 272,377 | Kidney model binary (~0.27 MB); SHA-256 matches registry. Not deserialized/run in this audit. |
| `models/liver_model.pkl` | 1,332,633 | Liver model binary (~1.33 MB); SHA-256 matches registry. Not deserialized/run in this audit. |
| `models/malaria_cnn_model_fast.h5` | 3,505,648 | Malaria image CNN artifact (~3.5 MB); SHA-256 matches registry. Keras runtime load/inference not tested. |
| `models/model_registry.json` | 12,934 | Manifest for 9 active artifacts plus 4 research-preview entries. SHA-256 digests for all 9 artifacts in this ZIP match. Calibration claims for several models are not supported by the included simple RandomForest training scripts. |
| `models/pneumonia_model_new.h5` | 57,988,896 | Pneumonia image CNN artifact (~58.0 MB); SHA-256 matches registry. Largest artifact; lazy load/runtime memory not tested. |
| `models/thyroid_model.pkl` | 3,983,113 | Thyroid model binary (~4.0 MB); SHA-256 matches registry. The training pipeline does calibration, but route validation/default behavior needs fixes. |
| `render.yaml` | 235 | Render Docker service and `/healthz` health-check path. It only sets general runtime logging environment variables; deployment secrets must be configured outside this file. |
| `requirements.txt` | 624 | Production Python dependencies with upper bounds for most libraries. Missing `wfdb` (training and optional MIT-BIH demo) and `psutil` (monitoring/audit script); dependencies are not fully lock-pinned. |
| `scripts/audit_repo.py` | 11,637 | Production-audit runner. It imports `app.py` (therefore deserializes model pickles) and its health check treats a missing `models_loaded` object as `{}`, for which `all({}.values())` is true—so it can falsely print that models are loaded. |
| `scripts/generate_synthetic_reports.py` | 19,313 | Builds synthetic PDF reports for testing the scanner. Keep generated documents clearly marked synthetic and never substitute real patient records in fixtures. |
| `scripts/test_chat_stream_e2e.py` | 5,963 | End-to-end test script for SSE chat behavior; not executed because it imports the app path and the full runtime was not launched. |
| `scripts/test_enhanced_chatbot.py` | 6,507 | Chat service/route checks. Review alongside `tests/`; verify provider calls are mocked and API-key costs cannot be incurred by an ordinary test run. |
| `scripts/test_hospital_system.py` | 32,997 | Hospital discovery and appointment workflow tests. Static review only; should be run with external geocoding and SMTP mocked. |
| `scripts/train_breast_cancer.py` | 1,937 | Trains a RandomForest on the breast morphometry dataset with a random split; it does not calibrate probabilities. Input data is not bundled. |
| `scripts/train_diabetes.py` | 1,785 | Trains a RandomForest on diabetes data with a random split; no probability calibration step is present. Input data is not bundled. |
| `scripts/train_heart_disease.py` | 2,395 | Trains a RandomForest on heart disease data with a random split; no probability calibration step is present. Input data is not bundled. |
| `scripts/train_kidney.py` | 3,823 | Trains a RandomForest on kidney data with a random split; no probability calibration step is present. Input data is not bundled. |
| `scripts/train_liver.py` | 3,690 | Trains a RandomForest on liver data with a random split; no probability calibration step is present. Input data is not bundled. |
| `scripts/train_malaria.py` | 2,586 | Earlier malaria CNN training path. Dataset absent, and trained artifact cannot be reproduced from the supplied archive. |
| `scripts/train_malaria_fast.py` | 5,693 | Fast malaria CNN training path with image split and fit; dataset absent, and the script is separate from a validated deployment pipeline. |
| `scripts/train_pneumonia.py` | 3,013 | Pneumonia CNN training path. Dataset absent, so training and claimed metrics cannot be reproduced from the archive. |
| `scripts/verify_chat_flow.py` | 6,196 | Chat flow checks; not executed because the app runtime was not launched. |
| `scripts/verify_google_sheets_logging.py` | 12,193 | Google Sheets logging verification script. It requires service credentials or mocks; the worker is asynchronous and must be tested for restart recovery and duplicate appends. |
| `scripts/verify_image_models.py` | 3,404 | Image-model smoke checks. Would deserialize/load model artifacts; not run in this static-only audit. |
| `scripts/verify_malaria_only.py` | 1,612 | Focused malaria model verification helper. Not run because it loads an untrusted model artifact. |
| `scripts/verify_render_readiness.py` | 2,614 | Render readiness smoke test. Review its readiness assertions against `/healthz`, which currently returns only `{status: ok}`. |
| `static/chatbot.js` | 61,226 | Main chat widget: SSE client, markdown renderer and persistent localStorage sessions. Findings: local health conversations persist on the browser; Markdown links accept arbitrary URL schemes. |
| `static/css/medinova-ekon.css` | 86,445 | Production Ekon-style theme CSS; large stylesheet loaded by templates. Separate kit counterpart exists under `medinova_ekon_ui_kit/`. |
| `static/css/report-scanner.css` | 30,089 | Scanner-specific styling; ensure no version drift with `static/js/report-scanner.js` and shared scanner component. |
| `static/images/hero_cinematic_medical.jpg` | 677,346 | Local home/hero image asset. Check image licensing/provenance before public/commercial deployment. |
| `static/images/hero_clinical_imaging.jpg` | 318,789 | Local clinical imaging hero asset. Check licensing/provenance before public/commercial deployment. |
| `static/images/hero_clinician_portrait.jpg` | 564,697 | Local clinician portrait/hero asset. Check licensing/provenance before public/commercial deployment. |
| `static/images/hero_forma_avatar.webp` | 23,418 | Local UI avatar asset. |
| `static/images/hero_medical_consult.jpg` | 255,560 | Local consultation hero image. Check licensing/provenance before public/commercial deployment. |
| `static/js/medinova-ui.js` | 6,456 | Production navigation/interaction script; a different UI-kit copy exists under `medinova_ekon_ui_kit/`. |
| `static/js/report-scanner.js` | 81,004 | Large client-side scanner/camera/autofill and localization engine; uploads to the server scanner API. Review browser camera/permission and no-retention messaging. |
| `static/medical_report.js` | 38,554 | Client-side print/PDF report generator. Loaded on diagnostic pages alongside the scanner engine; verify generated report labels/confidence do not overstate clinical validity. |
| `static/samples/breast_cancer_sample_negative.pdf` | 2,962 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/breast_cancer_sample_positive.pdf` | 2,970 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/diabetes_sample_negative.pdf` | 3,162 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/diabetes_sample_positive.pdf` | 3,168 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/heart_sample_negative.pdf` | 3,340 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/heart_sample_positive.pdf` | 3,418 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/kidney_sample_negative.pdf` | 3,625 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/kidney_sample_positive.pdf` | 3,625 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/liver_sample_negative.pdf` | 3,254 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/liver_sample_positive.pdf` | 3,259 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/malaria_infected.png` | 18,152 | Public sample microscopy image for malaria demonstration; ensure the output remains explicitly a screening result, not a definitive diagnosis. |
| `static/samples/malaria_uninfected.png` | 9,160 | Public sample microscopy image for malaria demonstration; ensure the output remains explicitly a screening result, not a definitive diagnosis. |
| `static/samples/pneumonia_detected.jpeg` | 99,258 | Public sample chest image used by the pneumonia example path. Verify rights/licensing and ensure sample detections are not confused with a real patient result. |
| `static/samples/sample_negative.pdf` | 3,443 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/sample_positive.pdf` | 3,438 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/thyroid_sample_negative.pdf` | 3,168 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/samples/thyroid_sample_positive.pdf` | 3,165 | Public synthetic/sample PDF report served under Flask static assets. Useful demo fixtures, but keep them clearly labelled as synthetic and never populate them with real patient data. |
| `static/style.css` | 130,274 | Main legacy/global stylesheet, very large and loaded with Ekon CSS on many pages; overlapping CSS increases cascade and regression risk. |
| `static/theme.js` | 1,114 | Legacy theme toggle script; no direct template reference was found, so it appears unused in the current route/template set. |
| `static/uploads/.gitkeep` | 36 | Placeholder only; no patient uploads were included in the ZIP. Runtime uploads are written to `private_uploads`, not this public static folder. |
| `templates/appointments.html` | 52,240 | Appointment booking, lookup, cancellation and client-side consent/calendar flow; server-side consent must not rely on this required checkbox. |
| `templates/arrhythmia.html` | 27,020 | ECG telemetry upload/demo, chart/result display and scanner/navigation integration. |
| `templates/breast_cancer.html` | 30,555 | Breast morphometry screening form and result/report scanner UI; server should validate feature ranges and labels. |
| `templates/components/ekon_footer.html` | 6,181 | Shared footer, policy/nav links; verify the linked privacy page/policy exists and matches actual third-party data processing. |
| `templates/components/ekon_navbar.html` | 7,418 | Shared navigation component included by many templates; maintain as canonical nav instead of duplicating markup. |
| `templates/components/scanner_panel.html` | 11,020 | Shared report-scanner UI component reused by disease pages and features landing page; scanner behavior still depends on backend validation and consent. |
| `templates/contact.html` | 49,063 | Hospital search/location UI with browser GPS. `navigator.geolocation` is blocked by `Permissions-Policy: geolocation=()` set in `app.py`. |
| `templates/dev_access.html` | 41,763 | Developer/admin access and OTP UI. Server-side authorization remains the security boundary; do not rely on hiding UI elements. |
| `templates/diabetes.html` | 34,334 | Diabetes screening form/result UI and report scanner; validates HTML inputs client-side but server route must independently validate all required fields and enums. |
| `templates/features.html` | 35,587 | Disease module catalog and scanner/feature landing page; keep preview/inactive model states consistent with registry. |
| `templates/heart.html` | 57,293 | Heart screening form/result/report UI. Server route calls predictor directly rather than unified clinical validation gateway. |
| `templates/home.html` | 45,781 | Home/FAQ and privacy claims. Line 639 describes local-only zero-retention, which is contradicted by external API/Google Sheets/localStorage/database/upload flows. |
| `templates/index.html` | 323 | Minimal 12-line legacy template that is not the current `/` route target (the app route renders `home.html`); likely removable after reference check. |
| `templates/kidney.html` | 37,807 | Kidney screening form/result/report UI; direct predictor route needs server-side schema/range checks. |
| `templates/liver.html` | 33,529 | Liver screening form/result/report UI; direct predictor route needs server-side schema/range checks. |
| `templates/malaria.html` | 19,259 | Malaria image screening form/result/sample UI. Uploaded image is stored in private storage without an evident retention cleanup policy. |
| `templates/pneumonia.html` | 18,968 | Pneumonia image screening form/result UI; uses private uploaded file path and large lazy-loaded CNN artifact. |
| `templates/thyroid.html` | 30,959 | Thyroid analyte form/result/gauges. Browser fields have required/min/max, but direct API payload can omit values and the predictor silently substitutes medians. |
| `templates/verify_report.html` | 17,365 | Public report verification display. It renders “Cryptographically Verified Authentic” whenever the database lookup finds a row; the current code does not verify the HMAC. |
| `tests/test_audit_fixes.py` | 23,389 | Tests security, upload privacy, hospital validation, appointment lifecycle, logging, HMAC and navigation. The HMAC test verifies record retrieval/hash equality but does not mutate a signed result and prove tampering is rejected. |
| `tests/test_care_network.py` | 17,982 | Acceptance tests for care-network/hospital discovery flows. |
| `tests/test_location_and_navigation.py` | 15,958 | Tests geolocation/location query and navigation behavior; client geolocation is contradicted by the app Permissions-Policy header. |
| `tests/test_nextgen_cdss.py` | 13,834 | Tests model registry, clinical validation, arrhythmia, routes and headers. `test_tampered_model_rejection` only compares the actual hash to a fake string; it does not exercise the production verifier against an altered artifact/manifest. |
| `tests/test_scanner_pipeline.py` | 23,831 | Scanner parsing, file validation and API/QR integration tests. The existing verification coverage should add DB tampering, malformed confidence and external image-processing consent cases. |
| `training/benchmark_tabular.py` | 5,159 | Tabular metrics/benchmark helper. Requires source datasets not included in this archive; reported metrics are not reproduced here. |
| `training/train_ecg_arrhythmia.py` | 10,111 | ECG model training pipeline using `wfdb`; `wfdb` is absent from `requirements.txt` and the MIT-BIH data files are not bundled. |
| `training/train_thyroid.py` | 8,202 | More rigorous thyroid training flow using `CalibratedClassifierCV` and metrics. Depends on thyroid source files excluded from the archive. |
| `utils/__init__.py` | 29 | Package marker; no functional logic. |
| `utils/ai_chat_service.py` | 17,265 | Gemini-backed streaming/synchronous chat and fallback logic. Server-side API key handling is appropriate, but request history/page context should be bounded, rate-limited and disclosed as a cloud data flow. |
| `utils/appointment_db.py` | 19,020 | SQLite appointment schema and lifecycle. Issues include defaulting absent consent to true, weak substring phone verification, and accepting caller-provided facility details when a supplied hospital ID is invalid. |
| `utils/appointment_notifier.py` | 6,348 | SMTP notification delivery for appointment requests; sends appointment/patient information outside the application and should be named in privacy disclosures and consent. |
| `utils/calendar_service.py` | 5,362 | Google Calendar URL and ICS construction. URLs include patient/condition data in the event description; ICS fields are interpolated without RFC5545 escaping, enabling newline/property injection through untrusted booking text. |
| `utils/clinical_copilot.py` | 111,264 | Large rule-based/LLM clinical copilot and guidance helpers. Treat outputs as educational triage only; external live-LLM paths require clear vendor/privacy disclosure and output safeguards. |
| `utils/clinical_validation.py` | 8,466 | Plausibility bounds and a simple OOD heuristic. Positive design, but not wired into the active Flask prediction routes; the OOD heuristic uses a range-derived pseudo-standard deviation rather than learned distributions. |
| `utils/diagnostic_predictor.py` | 48,961 | Shared predictors for tabular models and ECG, plus report/gauge/explanation construction. Live predictors lack a uniform schema/range gate; thyroid silently imputes invalid/missing fields to medians; probability/confidence semantics need calibration evidence. |
| `utils/google_sheets_logger.py` | 30,502 | Asynchronous Google Sheets sync with SQLite outbox. It exports form data/results to a third party without a per-diagnosis consent gate; the daemon uses only an in-memory queue and does not replay pending outbox rows on startup; ambiguous append retries can duplicate rows. |
| `utils/hospital_service.py` | 59,081 | Hospital geocoding, ranking, filtering and specialist routing, including third-party geocoding fallbacks. Validate registry evidence freshness and handle provider timeouts/rate limits; do not present static claims as freshly verified. |
| `utils/inference_service.py` | 8,100 | Unified inference path intended to enforce registry governance, validation, integrity checks and telemetry, but active Flask routes call predictors directly and do not use this service; it also lacks explicit dispatch for malaria/pneumonia. |
| `utils/model_explanations.py` | 11,136 | Biomarker gauges and feature-contribution display helpers. Verify the UI distinguishes global feature importance from patient-specific causal explanation. |
| `utils/model_monitoring.py` | 3,700 | In-process inference counters and resource telemetry. `psutil` is not declared; missing import falls back to a fabricated `125.0 MB`, which looks like a measured value. |
| `utils/model_registry.py` | 8,489 | Model manifest hashing, governance status and loading. Hash checks are useful, but actual app startup bypasses them by calling `joblib.load` directly. |
| `utils/report_scanner.py` | 63,003 | PDF text parsing/OCR, lab-field extraction, image vision API fallbacks, validation and optional instant prediction. Uploaded images go to Gemini/OpenAI when keys are configured; missing field confidence defaults to 0.95. |
| `utils/report_verifier.py` | 6,045 | Report table, HMAC generation and lookup. HMAC includes only report ID/module/timestamp, and lookup never recomputes it; code uses the appointments DB instead of the separate DB described in docs. |
| `utils/signal_processor.py` | 10,134 | ECG signal validation, filtering, resampling, R-peak and feature extraction. Needs adversarial tests for oversized/degenerate signal input and clinical recording-format assumptions. |
| `utils/verified_hospital_registry.py` | 79,005 | Large static facility registry and verification metadata. Its records are treated as authoritative by code; a periodically verified provenance/expiry workflow is needed because static strings alone do not prove current accreditation/specialty availability. |


## 8. Folder-level architecture map

- `models/`: shipped serialized estimators/CNNs plus governance manifest.
- `utils/`: predictor, scanner, hospital, appointment, chatbot, registry, validation, logging and report-verifier services.
- `templates/`: Jinja pages for the landing/catalog pages, eight diagnostic modules, appointment workflow, developer portal and report verification, plus three shared components.
- `static/`: large CSS/JS surface, local images, public synthetic report samples and an upload placeholder. Patient uploads are written to `private_uploads/` at runtime instead.
- `tests/`: five unittest modules, but some assertions do not actually exercise the safeguard their test names claim to cover.
- `scripts/`: model training, synthetic report generation and test/verification runners; many import the full application.
- `training/`: thyroid/ECG training and tabular benchmarking; datasets and one optional dependency are not included.
- `docs/model_cards/`, `datasets/README.md`, `ARCHITECTURE.md`, `WORKFLOW.md` and `README.md`: documentation and model-card claims. These should be revised after fixes to avoid promising controls that the application does not enforce.
- `medinova_ekon_ui_kit/`: separate design reference/demo implementation; keep it distinct from the canonical deployed assets or add a deliberate synchronization/build process.

## 9. Bottom line

MediNova has substantial functionality and several good components, particularly the private upload location, input-file checks, model checksum manifest, modular scanner/parser, and the intent to add validation and outbox reliability. The main concern is **consistency between the architecture promised in documentation and the code path actually used at runtime**. Before expanding features or connecting more AI services, address the authenticity verification, clinical validation/calibration, patient privacy, appointment access control and retention gaps. These are more important than further UI polish.
