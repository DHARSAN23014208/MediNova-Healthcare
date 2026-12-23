<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:060914,50:0B1F2E,100:0D9488&height=190&section=header&text=MediNova%20Healthcare&fontSize=46&fontColor=E2F8FF&fontAlignY=38&desc=Multimodal%20Clinical%20AI%20%E2%80%A2%20Universal%20Report%20Scanner%202.0%20%E2%80%A2%20Care%20Routing&descSize=15&descAlignY=62&descColor=67E8F9" width="100%" alt="MediNova Healthcare Banner"/>

<a href="https://medinova-healthcare.onrender.com/">
  <img src="https://readme-typing-svg.demolab.com?font=Plus+Jakarta+Sans&weight=700&size=20&duration=3000&pause=900&color=06B6D4&center=true&vCenter=true&width=760&lines=13+ML+%26+Deep+CNN+Disease+Screening+Engines;Universal+Medical+Intelligence+Scanner+2.0+(PDF+%2B+OCR);360+Hz+ECG+Signal+DSP+%2B+Medical+Imaging+Inference;HMAC-SHA256+Signed+Reports+%26+Verified+Hospital+Routing" alt="MediNova Capabilities" />
</a>

<p>
  <a href="https://medinova-healthcare.onrender.com/"><img src="https://img.shields.io/badge/Live%20Demo-Render-0D9488?style=for-the-badge&logo=render&logoColor=white" alt="Live Demo"/></a>
  <img src="https://img.shields.io/badge/Python-3.10--3.13-0F172A?style=for-the-badge&logo=python&logoColor=38BDF8" alt="Python"/>
  <img src="https://img.shields.io/badge/Flask-3.0+-0F172A?style=for-the-badge&logo=flask&logoColor=06B6D4" alt="Flask"/>
  <img src="https://img.shields.io/badge/TensorFlow-CPU%202.15+-0F172A?style=for-the-badge&logo=tensorflow&logoColor=FF6F00" alt="TensorFlow"/>
  <img src="https://img.shields.io/badge/Scikit--Learn-1.3+-0F172A?style=for-the-badge&logo=scikitlearn&logoColor=F7931E" alt="Scikit-Learn"/>
  <img src="https://img.shields.io/badge/Gemini-Google%20GenAI-0F172A?style=for-the-badge&logo=googlegemini&logoColor=38BDF8" alt="Google Gemini"/>
  <img src="https://img.shields.io/badge/Supabase-Auth%20%26%20Storage-0F172A?style=for-the-badge&logo=supabase&logoColor=3ECF8E" alt="Supabase"/>
  <img src="https://img.shields.io/badge/Docker-Ready-0F172A?style=for-the-badge&logo=docker&logoColor=2496ED" alt="Docker"/>
</p>

<p>
  <a href="#-overview">Overview</a> •
  <a href="#-key-capabilities">Capabilities</a> •
  <a href="#-13-screening-modules">13 Screening Modules</a> •
  <a href="#-system-architecture">Architecture</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-deployment">Deployment</a> •
  <a href="#-security--responsible-ai">Safety &amp; Security</a>
</p>

</div>

---

## 🌐 Overview

**MediNova Healthcare** is a full-stack Flask **Clinical Decision Support System (CDSS)** that brings together **13 preliminary disease screening engines** (tabular ML, single-lead ECG digital signal processing, and deep learning medical imaging), OCR lab report parsing, specialty hospital discovery, appointment tracking, and `HMAC-SHA256` signed report verification.

| | |
| :--- | :--- |
| **Live Demo** | [https://medinova-healthcare.onrender.com/](https://medinova-healthcare.onrender.com/) |
| **Source Repo** | [https://github.com/DHARSAN23014208/MediNova-Healthcare](https://github.com/DHARSAN23014208/MediNova-Healthcare) |
| **Registry Standard** | `models/model_registry.json` v5.0.0 — SHA-256 checksum verified at runtime |
| **UI Stack** | Dark obsidian clinical interface (`#000000`), interactive Three.js 3D anatomical views, glassmorphism |

---

## ✨ Key Capabilities

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🧬 Multimodal Screening</h3>
      <p>13 SHA-256 verified models spanning tabular biomarkers, 360 Hz Lead II ECG waveforms, chest X-rays, retinal fundus scans, dermoscopy, and blood smears.</p>
    </td>
    <td width="33%" valign="top">
      <h3>📄 Universal Scanner 2.0</h3>
      <p>Parses digital PDFs (<code>pypdf</code>) and scanned lab images (<code>pytesseract</code>), normalizes synonyms, and converts units (e.g., <code>mmol/L</code> → <code>mg/dL</code>).</p>
    </td>
    <td width="33%" valign="top">
      <h3>🤖 Streaming AI Copilot</h3>
      <p>Real-time SSE clinical assistant powered by <code>google-genai</code> with non-diagnostic guardrails and emergency escalation (<code>112 / 911 / 102</code>).</p>
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>🏥 Specialty Care Routing</h3>
      <p>Maps each screening output to its matching clinical department with a 7-tier progressive geocoder, Haversine distance, and Google Maps links.</p>
    </td>
    <td width="33%" valign="top">
      <h3>📅 Appointment Workflow</h3>
      <p>SQLite-backed state machine (<code>WAL</code> mode), privacy-gated lookup, RFC 5545 <code>.ics</code> export, Google Calendar links, and optional SMTP alerts.</p>
    </td>
    <td width="33%" valign="top">
      <h3>🔐 Signed Report &amp; QR</h3>
      <p>Cryptographically seals screening outputs with <code>HMAC-SHA256</code> and embeds a scannable QR code pointing to <code>/verify-report/&lt;id&gt;</code>.</p>
    </td>
  </tr>
</table>

---

## ⚡ Interactive Explorer

Expand any subsystem to inspect the routes and core files behind it:

<details>
<summary><b>📄 1. Lab Report OCR &amp; Biomarker Normalization</b> — <code>/scan-report</code>, <code>/api/scan-report</code></summary>

- **Supported Inputs:** Digital PDFs (`pypdf`) and scanned report images (`PDF`, `PNG`, `JPG`, `JPEG`, `WebP`) up to **16 MB**.
- **OCR Engine:** Extracts embedded text via `pypdf` or runs `pytesseract` OCR on image/scanned documents.
- **Normalization:** Maps synonym lab names and converts units (such as `mmol/L` → `mg/dL` or `µmol/L` → `mg/dL`) into canonical model features.
- **Sample Reports:** Built-in test samples under `static/samples/` served via `/api/sample-report/<module_name>/<sample_type>`.
- **Key Files:** `utils/report_scanner.py`, `utils/biomarker_normalizer.py`, `templates/scan_report_workstation.html`.

</details>

<details>
<summary><b>🤖 2. Streaming AI Healthcare Assistant</b> — <code>/api/chat/stream</code>, <code>/api/chat</code></summary>

- **Real-Time Streaming:** Built with `google-genai` using Server-Sent Events (SSE), alongside `/api/chat/reset` and `/api/chat/status`.
- **Clinical Guardrails:** Explains extracted biomarkers and screening outputs while enforcing non-diagnostic boundaries and emergency escalation (`112 / 911 / 102`).
- **Stability Controls:** Per-IP rate limiting, concurrency semaphores, and 4 KB cookie overflow pruning.
- **Key Files:** `utils/ai_chat_service.py`, `utils/clinical_copilot.py`, `static/chatbot.js`.

</details>

<details>
<summary><b>🏥 3. Hospital Discovery &amp; Specialty Matching</b> — <code>/hospitals</code>, <code>/contact</code>, <code>/api/hospitals/*</code></summary>

- **Department Routing:** Routes each condition to its matching specialty (e.g., Pneumonia → Pulmonology, Kidney → Nephrology, Breast Cancer → Oncology).
- **7-Tier Progressive Geocoder:** Cleans addresses, resolves localities/districts/PIN codes, computes Haversine distances, and generates Google Maps driving links.
- **Key Files:** `utils/hospital_service.py`, `utils/verified_hospital_registry.py`, `templates/contact.html`.

</details>

<details>
<summary><b>📅 4. Appointment Booking &amp; Tracking</b> — <code>/appointments</code>, <code>/api/appointments/*</code></summary>

- **State Machine:** SQLite (`medinova_appointments.db`) in WAL mode — `Awaiting Hospital Confirmation` → `Confirmed by Hospital` → `Completed` / `Cancelled`.
- **Privacy Lookup:** Requires both **Reference ID** and matching **email or phone** to inspect records.
- **Calendar & Alerts:** Exports RFC 5545 `.ics` files, Google Calendar links, and optional SMTP notifications.
- **Key Files:** `utils/appointment_db.py`, `utils/calendar_service.py`, `utils/appointment_notifier.py`, `templates/appointments.html`.

</details>

<details>
<summary><b>🔐 5. Report Verification &amp; QR Workflow</b> — <code>/verify-report/&lt;report_id&gt;</code>, <code>/api/report-qr/&lt;report_id&gt;</code></summary>

- **Cryptographic Seal:** Signs screening outputs with `HMAC-SHA256` using `REPORT_SIGNING_SECRET` and logs records in `report_verifications.db`.
- **QR Integrity Check:** Generates a QR code pointing to `${PUBLIC_BASE_URL}/verify-report/<report_id>` for tamper-evident verification.
- **Key Files:** `utils/report_verifier.py`, `templates/verify_report.html`.

</details>

---

## 🔬 13 Screening Modules

All models are governed by [`models/model_registry.json`](models/model_registry.json) (v5.0.0) and verified against their SHA-256 checksums at runtime via [`utils/model_registry.py`](utils/model_registry.py).

| # | Module | Route | Modality | Model / Architecture | Core Inputs & Specs | Specialty |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Diabetes** | `/diabetes` | Tabular | `RandomForestClassifier` | 13 features (`age`, `bmi`, `HbA1c_level`, `blood_glucose_level`, hypertension, smoking) | Endocrinology |
| 2 | **Heart Disease** | `/heart` | Tabular | `RandomForestClassifier` | 13 cardiovascular features (`Age`, `BP`, `Cholesterol`, `EKG`, `Max HR`, `ST depression`, etc.) | Cardiology |
| 3 | **Kidney Disease** | `/kidney` | Tabular | `RandomForestClassifier` | 24 renal biomarkers (`bp`, `sg`, `al`, `su`, `bgr`, `bu`, `sc`, `sod`, `pot`, `hemo`, etc.) | Nephrology |
| 4 | **Liver Disease** | `/liver` | Tabular | `RandomForestClassifier` | 10 hepatic features (`Total/Direct Bilirubin`, `ALP`, `ALT`, `AST`, `Albumin`, `A/G Ratio`) | Gastroenterology / Hepatology |
| 5 | **Breast Cancer** | `/breast_cancer` | Tabular | `RandomForestClassifier` | 5 FNA nuclear features (`radius`, `texture`, `perimeter`, `area`, `smoothness`) | Oncology |
| 6 | **Thyroid** | `/thyroid` | Tabular | `CalibratedClassifierCV(RF)` | 8 features (`age`, `sex`, `on_thyroxine`, `TSH`, `T3`, `TT4`, `T4U`, `FTI`) · **Calibrated** | Endocrinology |
| 7 | **Anemia** | `/anemia` | Tabular | `Calibrated RF + StandardScaler` | 5 CBC features (`Gender`, `Hemoglobin`, `MCH`, `MCHC`, `MCV`) · **Calibrated** | Hematology |
| 8 | **ECG Arrhythmia** | `/arrhythmia` | Biosignal | `StandardScaler + RF` | Lead II / MLII 360 Hz ECG; Butterworth bandpass `0.5–40 Hz` (Order 3) | Cardiology |
| 9 | **Malaria** | `/malaria` | Image | Deep CNN (`.h5`, lazy-loaded) | `50 × 50 × 3` RGB Giemsa thin blood smear micrographs | Infectious Diseases |
| 10 | **Pneumonia** | `/pneumonia` | Image | Deep CNN (`.h5`, lazy-loaded) | `150 × 150 × 3` RGB anterior-posterior chest X-rays | Pulmonology / Respiratory |
| 11 | **Diabetic Retinopathy** | `/diabetic_retinopathy` | Image | `MobileNetV2 (α=0.35)` | `128 × 128 × 3` RGB retinal fundus scans | Ophthalmology |
| 12 | **Melanoma** | `/melanoma` | Image | `MobileNetV2 (α=0.35)` | `128 × 128 × 3` RGB dermoscopic lesion images | Dermatology |
| 13 | **Tuberculosis** | `/tuberculosis` | Image | `MobileNetV2 (α=0.35)` | `128 × 128 × 3` RGB chest radiographs | Pulmonology / Infectious Diseases |

<details>
<summary><b>📊 Recorded Registry Evaluation Metrics (Independent Test Cohorts)</b></summary>

| Module | Dataset Source | Test Accuracy | Sensitivity | Specificity | ROC-AUC | Brier |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Thyroid** | UCI Thyroid Disease (`n = 972`) | `99.79%` | `100.00%` | `99.78%` | `0.9997` | `0.0024` |
| **ECG Arrhythmia** | PhysioNet MIT-BIH DS2 (`n = 288` beats) | `99.65%` | `97.78%` | `100.00%` | `0.9887` | `0.0905` |
| **Anemia** | Kaggle Anemia CBC (`n = 285`) | `100.00%` | `100.00%` | `100.00%` | `1.0000` | `0.0001` |
| **Diabetic Retinopathy** | EyePACS / APTOS (`n = 344`) | `92.44%` | `89.95%` | `96.80%` | `0.9844` | — |
| **Melanoma** | Kaggle / ISIC (`n = 1,000`) | `88.70%` | `86.80%` | `90.60%` | `0.9607` | — |
| **Tuberculosis** | Kaggle TB CXR (`n = 263`) | `94.68%` | `84.09%` | `100.00%` | `0.9904` | — |

> **Calibration Policy:** Uncalibrated tree/CNN models transparently report raw decision fractions rather than clinical probabilities. Calibrated models (Thyroid, Anemia) explicitly expose calibration metadata in the registry.

</details>

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    User["Patient / Clinician Browser"] -->|"HTTPS • Dark UI + Three.js"| Flask["Flask Application Core (app.py)"]

    subgraph AuthSecurity["Authentication & Security Layer"]
        CSRF["Fail-Closed CSRF & Security Headers"]
        OAuth["Supabase Auth (Google PKCE) / OAuth 2.0"]
        Admin2FA["Admin Portal (/admin) & SMTP OTP 2FA"]
    end

    subgraph InferenceLayer["Multimodal Screening & Ingestion"]
        Tabular["Tabular ML (.pkl) + OOD Bounds"]
        Vision["Lazy-Loaded Keras CNNs / MobileNetV2 (.h5)"]
        ECG["ECG DSP (Butterworth + Pan-Tompkins)"]
        OCR["Report Scanner (pypdf + pytesseract + Unit Normalizer)"]
    end

    subgraph CareServices["Clinical Care & Verification Services"]
        Copilot["Streaming AI Copilot (google-genai)"]
        Hosp["Hospital Registry & 7-Tier Geocoder"]
        Appt["Appointment State Machine & .ics Export"]
        QR["HMAC-SHA256 Report Verifier & QR"]
    end

    subgraph Storage["Persistence & Isolation"]
        Priv["private_uploads/ (Token-Gated Preview)"]
        SQLite1[("medinova_appointments.db")]
        SQLite2[("report_verifications.db")]
        Manifest["models/model_registry.json (SHA-256)"]
    end

    Flask --> AuthSecurity
    Flask --> InferenceLayer
    Flask --> CareServices

    Tabular & Vision & ECG --> Manifest
    Vision & OCR --> Priv
    Appt --> SQLite1
    QR --> SQLite2
```

---

## ⚙️ Quick Start

### Prerequisites
- **Python** `3.10+`
- **Tesseract OCR** (`tesseract-ocr` & `tesseract-ocr-eng`) — required for scanned image OCR
- **Git**

### Local Setup

```bash
# 1. Clone the repository
git clone https://github.com/DHARSAN23014208/MediNova-Healthcare.git
cd MediNova-Healthcare

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env with your SECRET_KEY, REPORT_SIGNING_SECRET, GEMINI_API_KEY, etc.

# 5. Run the Flask server
python app.py
```

The application also exposes a health endpoint at `/healthz` for readiness checks.

### Running Tests

```bash
pytest
```

---

## 🚀 Deployment

### Docker

```bash
docker build -t medinova-clinical-ai .
docker run -p 10000:10000 --env-file .env medinova-clinical-ai
```

The [`Dockerfile`](Dockerfile) uses `python:3.10-slim`, installs `tesseract-ocr`, creates a dedicated non-root `medinova` user, locks down `private_uploads` (`chmod 700`), and serves via Gunicorn (`--workers 1 --threads 6 --worker-class gthread`).

### Render

One-click Blueprint deployment is pre-configured in [`render.yaml`](render.yaml):

| Environment Variable | Purpose |
| :--- | :--- |
| `SECRET_KEY` | Flask session & CSRF signing key (auto-generated on Render) |
| `REPORT_SIGNING_SECRET` | `HMAC-SHA256` secret for report verification seals |
| `DEV_ACCESS_KEY` | Developer/admin access gate key |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Google GenAI streaming copilot (`gemini-3.5-flash-lite`) |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | Supabase Auth & private medical report storage (`medical-reports`) |
| `PUBLIC_BASE_URL` | Base URL embedded inside verification QR codes |

---

## 📁 Project Structure

```text
MediNova-Healthcare/
├── app.py                      # Main Flask application, routes, & middleware
├── models/
│   └── model_registry.json     # SHA-256 governed manifest for all 13 models
├── utils/                      # OCR, biomarker normalizer, AI chat, hospital, QR, appointments
├── services/                   # Backend service modules
├── templates/                  # Jinja2 HTML views (workstations, booking, verification)
├── static/                     # CSS, JS (chatbot, Three.js scenes), & sample reports
├── private_uploads/            # Isolated medical uploads (non-public, chmod 700)
├── training/ & scripts/        # Model training & maintenance scripts
├── tests/                      # Automated pytest suite
├── Dockerfile                  # Production container (non-root + Tesseract + Gunicorn)
├── render.yaml                 # Render Blueprint configuration
├── Procfile                    # Process definition for PaaS hosting
└── requirements.txt            # Python runtime dependencies
```

---

## 📚 Additional Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — Deep technical architecture & subsystem diagrams
- [`MODEL_GOVERNANCE.md`](MODEL_GOVERNANCE.md) — Model lifecycle, calibration, and audit standards
- [`SECURITY.md`](SECURITY.md) — Security controls, CSRF/auth policy, and upload isolation
- [`DESIGN.md`](DESIGN.md) — Visual design system & UI tokens

---

## 🛡️ Security & Responsible AI

- **Not a Medical Diagnosis:** MediNova is a **preliminary screening and clinical decision support tool**, not a certified medical device or substitute for licensed physician judgment. Always consult a qualified healthcare professional; in an emergency, contact local emergency services (`112 / 911 / 102`).
- **Model Integrity:** All model artifacts are tracked with SHA-256 digests in [`models/model_registry.json`](models/model_registry.json).
- **Upload Isolation:** Uploaded clinical images and PDFs are stored outside `static/` inside `private_uploads/` with restricted permissions.
- **Tamper-Evident Reports:** Reports signed with `HMAC-SHA256` can be independently validated via their QR code at `/verify-report/<report_id>`.

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0D9488,50:0B1F2E,100:060914&height=110&section=footer" width="100%" alt="MediNova Footer"/>
  <sub>Built with Flask, TensorFlow, Scikit-Learn, Google Gemini & Supabase • <b>MediNova Healthcare</b></sub>
</div>
