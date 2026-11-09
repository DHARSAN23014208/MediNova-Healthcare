# MediNova Clinical OS — Comprehensive Frontend & UI Audit (Phase 0)

**Audit Date:** November 9, 2026  
**Target Architecture:** MEDINOVA CLINICAL OS (Obsidian / Chrome / Crimson Palette)  
**Active Working Branch:** `redesign/clinical-os` (branched from `redesign/biogen-obsidian`)  
**Base Test Suite Status:** **193 tests passed (100% OK)** in `tests/test_*.py`  
**Execution Phase:** Phase 0: Repository Audit (INSPECTION ONLY - No backend logic modified)

---

## 1. Executive Summary & Git Safety Status

### 1.1 Branch & Repository Safety
- **Active Branch:** `redesign/clinical-os`
- **Parent Branch:** `redesign/biogen-obsidian` (contains previous token mapping and BioGen motion alignment)
- **Protected Files Integrity:** All backend logic (`app.py`, `utils/`, `scripts/`, `models/`, `training/`, `tests/`, `requirements*.txt`, Docker/Render configurations, and SQLite database `medinova_appointments.db`) remain **strictly untouched** and preserved.
- **Scope of Audit:** Complete inventory of 69 routes, 23 templates (19 standalone views + 4 components), 5 stylesheets (398 KB total), 6 JavaScript modules (218 KB total), 4 vendored client libraries (732 KB total), and 13 models in the clinical registry.

---

## 2. Complete Route Inventory (69 Routes)

| Route Path | HTTP Methods | Handler Function | Template Rendered | Auth Required | Category |
|---|---|---|---|---|---|
| `/` | `GET` | `home` | `home.html` | No | Marketing / Hero |
| `/features` | `GET` | `features` | `features.html` | No | Marketing |
| `/hospitals` | `GET` | `contact` | `contact.html` | No | Care Network |
| `/contact` | `GET` | `contact` | `contact.html` | No | Care Network |
| `/appointments` | `GET` | `appointments` | `appointments.html` | No | Care Network |
| `/login` | `GET` | `auth_login` | `login.html` | No | Authentication |
| `/auth/google` | `GET` | `auth_google` | None (Redirect) | No | Auth Flow |
| `/auth/google/callback` | `GET` | `auth_google_callback` | None (Redirect) | No | Auth Flow |
| `/auth/google/verify-token` | `POST` | `auth_google_verify_token` | None (JSON) | No | Auth API |
| `/auth/firebase/verify-token` | `POST` | `auth_firebase_verify_token` | None (JSON) | No | Auth API |
| `/auth/logout` | `GET, POST` | `auth_logout` | None (Redirect) | No | Auth Flow |
| `/logout` | `GET, POST` | `auth_logout` | None (Redirect) | No | Auth Flow |
| `/dashboard` | `GET` | `dashboard` | `dashboard.html` | Yes (Session/Auth) | Operations Console |
| `/api/auth/status` | `GET` | `api_auth_status` | None (JSON) | No | Auth API |
| `/heart` | `GET, POST` | `heart` | `heart.html` | No | Diagnostic (Tabular) |
| `/diabetes` | `GET, POST` | `diabetes` | `diabetes.html` | No | Diagnostic (Tabular) |
| `/kidney` | `GET, POST` | `kidney` | `kidney.html` | No | Diagnostic (Tabular) |
| `/liver` | `GET, POST` | `liver` | `liver.html` | No | Diagnostic (Tabular) |
| `/breast_cancer` | `GET, POST` | `breast_cancer` | `breast_cancer.html` | No | Diagnostic (Tabular) |
| `/thyroid` | `GET, POST` | `thyroid` | `thyroid.html` | No | Diagnostic (Tabular/Biosignal) |
| `/malaria` | `GET, POST` | `malaria` | `malaria.html` | No | Diagnostic (Vision CNN) |
| `/pneumonia` | `GET, POST` | `pneumonia` | `pneumonia.html` | No | Diagnostic (Vision CNN) |
| `/arrhythmia` | `GET, POST` | `arrhythmia` | `arrhythmia.html` | No | Diagnostic (Biosignal ECG) |
| `/scan-report` | `GET` | `scan_report_workstation` | `scan_report_workstation.html` | No | Workstation |
| `/verify-report` | `GET` | `verify_report_page` | `verify_report.html` | No | Verification |
| `/verify-report/<report_id>` | `GET` | `verify_report_page` | `verify_report.html` | No | Verification |
| `/dev-access` | `GET, POST` | `developer_patient_records` | `dev_access.html` | No | Operations / Admin |
| `/admin` | `GET, POST` | `developer_patient_records` | `dev_access.html` | No | Operations / Admin |
| `/admin/dashboard` | `GET, POST` | `developer_patient_records` | `dev_access.html` | No | Operations / Admin |
| `/developer/patient-records` | `GET, POST` | `developer_patient_records` | `dev_access.html` | No | Operations / Admin |
| `/developer/request-otp` | `POST` | `developer_request_otp` | None (JSON) | No | Admin Auth API |
| `/developer/logout` | `GET` | `developer_logout` | None (Redirect) | No | Admin Auth |
| `/diabetic_retinopathy` | `GET, POST` | `roadmap_gated_modules` | Roadmap Gated | No | Preview Gate |
| `/melanoma` | `GET, POST` | `roadmap_gated_modules` | Roadmap Gated | No | Preview Gate |
| `/tuberculosis` | `GET, POST` | `roadmap_gated_modules` | Roadmap Gated | No | Preview Gate |
| `/anemia` | `GET, POST` | `roadmap_gated_modules` | Roadmap Gated | No | Preview Gate |
| `/api/catalog` | `GET` | `api_catalog` | None (JSON) | No | System API |
| `/api/monitoring` | `GET` | `api_monitoring` | None (JSON) | No | System API |
| `/healthz` | `GET` | `healthz` | None (JSON) | No | Health Probe |
| `/readyz` | `GET` | `readyz` | None (JSON) | No | Readiness Probe |
| `/api/hospitals/<hospital_id>` | `GET` | `api_get_hospital_record` | None (JSON) | No | Care API |
| `/api/hospitals/specialties` | `GET` | `api_hospital_specialties` | None (JSON) | No | Care API |
| `/api/hospitals/geocode` | `GET` | `api_hospital_geocode` | None (JSON) | No | Care API |
| `/api/hospitals/search` | `GET` | `api_hospital_search` | None (JSON) | No | Care API |
| `/api/appointments/book` | `POST` | `api_book_appointment` | None (JSON) | No | Care API |
| `/api/appointments/lookup` | `POST` | `api_lookup_appointment` | None (JSON) | No | Care API |
| `/api/appointments/cancel` | `POST` | `api_cancel_appointment` | None (JSON) | No | Care API |
| `/api/appointments/<reference_id>/ics` | `GET` | `api_appointment_ics` | None (ICS) | No | Calendar API |
| `/api/scan-report` | `POST` | `api_universal_scan_report` | None (JSON) | No | Scanner API |
| `/api/scan-report/<module_name>` | `POST` | `scan_report` | None (JSON) | No | Scanner API |
| `/api/sample-report/<sample_type>` | `GET` | `get_sample_report` | None (File) | No | Sample API |
| `/api/sample-report/<module_name>/<sample_type>` | `GET` | `get_sample_report` | None (File) | No | Sample API |
| `/api/patient-images/preview/<token>` | `GET` | `patient_image_preview` | None (Image) | No | Security API |
| `/api/report-qr/<report_id>` | `GET` | `report_qr_code` | None (PNG) | No | Report QR API |
| `/api/chat/status` | `GET` | `api_chat_status` | None (JSON) | No | Chat API |
| `/api/chat/stream` | `POST` | `api_chat_stream` | None (SSE Stream) | No | Chat API |
| `/api/chat` | `POST` | `api_chat` | None (JSON) | No | Chat API |
| `/api/chat/reset` | `POST` | `api_chat_reset` | None (JSON) | No | Chat API |
| `/api/chat/clear` | `POST` | `api_chat_reset` | None (JSON) | No | Chat API |
| `/api/admin/appointments` | `GET` | `api_admin_list_appointments` | None (JSON) | Admin | Admin API |
| `/api/admin/appointments/update-status` | `POST` | `api_admin_update_appointment_status` | None (JSON) | Admin | Admin API |
| `/api/admin/audit-log` | `GET` | `api_admin_audit_log` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/summary` | `GET` | `api_admin_errors_summary` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/scan-now` | `POST` | `api_admin_errors_scan_now` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/resolve-all` | `POST` | `api_admin_errors_resolve_all` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/execute-fix` | `POST` | `api_admin_errors_execute_fix` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/simulate-test` | `POST` | `api_admin_errors_simulate_test` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/simulate-critical` | `POST` | `api_admin_errors_simulate_critical` | None (JSON) | Admin | Admin API |
| `/api/admin/errors/simulate-auto-heal` | `POST` | `api_admin_errors_simulate_auto_heal` | None (JSON) | Admin | Admin API |
| `/api/telemetry/report-error` | `POST` | `api_telemetry_report_error` | None (JSON) | No | Telemetry API |

---

## 3. Template Dependency & Architecture Analysis

### 3.1 Structural Flaw: Absence of Base Template
A critical architectural finding of Phase 0 is that **no `base.html` template exists**. Every template is an independent, 400-1500 line HTML document containing duplicated boilerplate:
- Duplicate `<head>` metadata, viewport tags, OpenGraph tags
- Inconsistent `<link rel="stylesheet">` tags
- Inconsistent script tags and inline scripts
- Repeated `{% include 'components/ekon_navbar.html' %}` and `{% include 'components/ekon_footer.html' %}`
- Inline `<style>` blocks and hundreds of hardcoded `style="..."` attributes

### 3.2 Template Inventory Table

| Template File | Size (Bytes) | Forms | IDs | Jinja Variables | Includes | Inline Styles | Style Tag |
|---|---|---|---|---|---|---|---|
| `home.html` | 51,967 | 0 | 25 | 1 | `ekon_navbar.html`, `ekon_footer.html` | 2 | Yes |
| `features.html` | 27,249 | 0 | 1 | 0 | `ekon_navbar.html`, `ekon_footer.html` | 0 | Yes |
| `contact.html` | 31,010 | 0 | 24 | 0 | `ekon_navbar.html`, `ekon_footer.html` | 26 | Yes |
| `appointments.html` | 28,881 | 0 | 24 | 1 | `ekon_navbar.html`, `ekon_footer.html` | 23 | Yes |
| `heart.html` | 33,656 | 1 | 14 | 13 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 99 | Yes |
| `diabetes.html` | 28,143 | 1 | 8 | 18 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 89 | Yes |
| `kidney.html` | 32,544 | 1 | 9 | 19 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 102 | Yes |
| `liver.html` | 29,195 | 1 | 9 | 17 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 93 | Yes |
| `breast_cancer.html` | 29,885 | 1 | 8 | 19 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 95 | Yes |
| `thyroid.html` | 31,806 | 1 | 10 | 26 | `ekon_navbar.html`, `scanner_panel.html`, `ekon_footer.html` | 107 | Yes |
| `malaria.html` | 20,793 | 3 | 5 | 17 | `ekon_navbar.html`, `ekon_footer.html` | 42 | No |
| `pneumonia.html` | 20,417 | 2 | 5 | 17 | `ekon_navbar.html`, `ekon_footer.html` | 41 | No |
| `arrhythmia.html` | 31,489 | 1 | 10 | 18 | `ekon_navbar.html`, `ekon_footer.html` | 101 | Yes |
| `scan_report_workstation.html` | 25,846 | 0 | 12 | 0 | `ekon_navbar.html`, `ekon_footer.html` | 25 | Yes |
| `verify_report.html` | 20,323 | 0 | 6 | 6 | `ekon_navbar.html`, `ekon_footer.html` | 32 | Yes |
| `dashboard.html` | 26,170 | 0 | 10 | 10 | `ekon_navbar.html`, `ekon_footer.html` | 2 | Yes |
| `login.html` | 24,196 | 0 | 3 | 2 | None | 0 | Yes |
| `dev_access.html` | 33,654 | 1 | 24 | 1 | `ekon_navbar.html`, `starfield.html`, `ekon_footer.html` | 28 | Yes |
| `components/ekon_navbar.html` | 6,921 | 0 | 7 | 3 | `starfield.html` | 1 | No |
| `components/ekon_footer.html` | 9,161 | 1 | 3 | 0 | None | 2 | No |
| `components/scanner_panel.html` | 11,020 | 0 | 17 | 0 | None | 13 | No |
| `components/starfield.html` | 702 | 0 | 1 | 0 | None | 1 | No |

---

## 4. CSS Architecture & Token Audit

### 4.1 Stylesheet Inventory

| File Path | Size (KB) | Lines | CSS Variables Defined | Legacy Color Traces | Primary Purpose |
|---|---|---|---|---|---|
| `static/css/tokens.css` | 12.2 KB | 371 | 132 | 0 cream, 0 olive, 1 violet | Canonical design tokens & compatibility layer |
| `static/style.css` | 135.5 KB | 5,263 | 77 | 0 cream, 0 olive, 37 violet | Legacy global styles & diagnostic forms |
| `static/css/medinova-ekon.css` | 122.2 KB | 4,763 | 95 | 0 cream, 0 olive, 33 violet | Ekon design system styles |
| `static/css/stillroom.css` | 99.1 KB | 4,022 | 0 | 8 cream, 1 olive, 1 sand, 1 forest | Legacy Stillroom palette styling |
| `static/css/report-scanner.css` | 31.8 KB | 1,250 | 32 | 0 cream, 0 olive, 18 sand, 2 violet | Workstation & scanner UI styles |

### 4.2 Key Token Mapping Status
- **Canonical BioGen Tokens:**
  - `--obsidian`: `#080808`
  - `--chrome`: `#CDCBCA`
  - `--crimson`: `#D41514`
- **Legacy Residuals to Eliminate:**
  - `static/css/stillroom.css` still contains legacy `#FDFBF7` (cream), `#2D3B2D` (olive), and `#1A241A` (forest green) declarations.
  - Diagnostic forms have hundreds of inline `style="background: #ffffff; color: #1a1a1a;"` and `#4f46e5` (purple/indigo) accents.
  - Phase 1 will centralize all styling into a unified, modular design system.

---

## 5. JavaScript Architecture & State Audit

| Script Path | Size (KB) | Lines | DOM Targets / IDs | External Dependencies | Findings & Status |
|---|---|---|---|---|---|
| `static/js/animations.js` | 14.3 KB | 401 | Scroll observers, counters, tab triggers | GSAP, ScrollTrigger, Lenis | Cleaned in previous work; 0 unverified claims |
| `static/js/medinova-ui.js` | 25.7 KB | 680 | 14 DOM IDs (mobile menu, modals, toasts, tabs) | Vanilla JS | Active UI orchestration; 0 unverified claims |
| `static/js/biogen-hero-3d.js` | 9.6 KB | 307 | `#biogenHeroCanvas` | Three.js | Procedural 3D hero capsule animation |
| `static/js/report-scanner.js` | 82.9 KB | 1,607 | 2 DOM IDs (`dropzone`, `scanner-progress`) | Vanilla JS / Fetch | Handles universal document extraction & OCR |
| `static/js/starfield.js` | 25.4 KB | 807 | `#medinova-starfield` | Canvas 2D | **TO BE REMOVED**: Space / star particles effect |
| `static/chatbot.js` | 65.7 KB | 1,589 | `#medinova-chat-widget`, `#chat-trigger` | SSE / Markdown | Restyled to Obsidian/Crimson; 0 unverified claims |

---

## 6. Space & Particle Effects Audit (Marked for Removal)

Per Non-Negotiable Execution Rule: **Remove space/star effects completely**.

### Detected Files & Inclusions:
1. `templates/components/starfield.html` (702 bytes) — Contains `<canvas id="medinova-starfield">` and loads `static/js/starfield.js`.
2. `static/js/starfield.js` (25,360 bytes, 807 lines) — Canvas 2D particle simulation with stars, comets, and spacecraft.
3. `templates/components/ekon_navbar.html` — Includes `{% include 'components/starfield.html' %}` on line 4.
4. `templates/dev_access.html` — Includes `{% include 'components/starfield.html' %}` on line 12.

**Action Plan (Phase 1/Phase 2):**
- Delete `templates/components/starfield.html` or replace with an empty placeholder during transition.
- Remove `{% include 'components/starfield.html' %}` from navbar and dev_access.
- Remove references to `static/js/starfield.js`.

---

## 7. Model Registry & Medical Claims Audit

### 7.1 Production vs. Preview Engines (from `models/model_registry.json`)
The registry contains **13 models**:
- **9 Production / Active Engines (`status: "available"`):**
  1. `heart_disease` (v4.2.0, RandomForest)
  2. `diabetes` (v4.2.0, RandomForest)
  3. `kidney_disease` (v4.2.0, RandomForest)
  4. `liver_disease` (v4.2.0, RandomForest)
  5. `breast_cancer` (v4.2.0, RandomForest)
  6. `malaria` (v4.0.0, Vision CNN, 3.5 MB)
  7. `pneumonia` (v4.0.0, Vision CNN, 58 MB)
  8. `thyroid` (v4.2.0, RandomForest)
  9. `arrhythmia` (v4.0.0, Biosignal 1D-CNN)
- **4 Research Preview Engines (`status: "research_preview"`):**
  10. `diabetic_retinopathy` (Roadmap gated)
  11. `melanoma` (Roadmap gated)
  12. `tuberculosis` (Roadmap gated)
  13. `anemia` (Roadmap gated)

**Verification:** The claim of **"9 Clinical AI Engines"** is 100% verified by `models/model_registry.json`.

### 7.2 Unverified Claims Audit
- **"99.4%" accuracy**: Successfully eliminated from all marketing and home templates.
- **"< 50ms" latency**: Successfully eliminated.
- **"100% Zero-Retention"**: Replaced with truthful "30-Minute Ephemeral Upload Quarantine" (since SQLite stores appointments and Google Sheets logs predictions).
- **Residual Claims Detected in Diagnostic Templates:**
  - `templates/breast_cancer.html` (line 148): "...analyzed by the 95% accuracy model" -> **MUST BE REMOVED in Phase 3**.
  - `templates/kidney.html` (line 152): "...evaluated by the 98% accuracy Random Forest model" -> **MUST BE REMOVED in Phase 3**.

---

## 8. Test Invariants & Safety Guardrails

### 8.1 Test Baseline Verification
- **Test Command:** `& 'C:\Python313\python.exe' -m unittest discover -s tests -p 'test_*.py'`
- **Total Test Files:** 11 files in `tests/`
- **Total Test Cases:** 193 unit tests
- **Result:** **193 PASSED, 0 FAILED, 0 ERRORS (Ran in 114.89s)**

### 8.2 UI Invariants Preserved
The test suite validates specific DOM IDs, form endpoints, and strings:
- Form actions: `/heart`, `/diabetes`, `/kidney`, `/liver`, `/breast_cancer`, `/thyroid`, `/malaria`, `/pneumonia`, `/arrhythmia`
- Scanner dropzone: element with `dropzone` class or ID
- Report workstation route: `/scan-report`
- Medical condition title strings in diagnostic outputs:
  - `"Thyroid Dysfunction Screening"`, `"Serum TSH"`, `"Euthyroid"`
  - `"ECG Arrhythmia Biosignal Screening"`, `"Normal Sinus Rhythm (10s)"`
  - `"Universal Medical Report Scanner"`
- Google GIS OAuth: `client_id=mock-client-id.apps.googleusercontent.com` in login/dashboard

### 8.3 Protected Files
Under no circumstances will any of the following be modified during the redesign:
- `app.py`
- `utils/**`
- `models/**`
- `datasets/**`
- `training/**`
- `scripts/**`
- `tests/**`
- `requirements*.txt`, `Dockerfile`, `Procfile`, `render.yaml`
- `medinova_appointments.db`
- `legacy_archive/`, `medinova_ekon_ui_kit/`

---

## 9. Phase 0 Conclusions & Recommendations for Phase 1

1. **Establish Base Template:** Phase 1 must implement `templates/base.html` with unified `<head>`, typography, token loading, command palette, and skip links.
2. **Modular CSS Architecture:** Replace the sprawling 5 CSS files with a single clean modern architecture using CSS variables, container queries, and CSS Grid.
3. **Remove Starfield Assets:** Strip `starfield.html` and `starfield.js` to achieve the clean, clinical OS aesthetic.
4. **Implement Command Palette (`cmd+k`):** Build the clinical navigation quick-switcher in the foundational shell.
5. **Phase-Gated Execution:** Stop and report at the completion of Phase 0. Wait for user command `"PROCEED TO PHASE 1"`.
