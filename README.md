<div align="center">

<!-- Animated Hero Banner -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:060914,50:0B1F2E,100:0D9488&height=210&section=header&text=MediNova%20Healthcare&fontSize=50&fontColor=E2F8FF&fontAlignY=38&desc=AI-Powered%20Clinical%20Decision%20Support%20%E2%80%A2%20Multimodal%20Screening%20%26%20Care%20Coordination&descSize=16&descAlignY=60&descColor=67E8F9" width="100%" alt="MediNova Healthcare Banner"/>

<!-- Animated Typing SVG Headline -->
<a href="https://medinova-healthcare.onrender.com/">
  <img src="https://readme-typing-svg.demolab.com?font=Plus+Jakarta+Sans&weight=700&size=22&duration=3200&pause=900&color=06B6D4&center=true&vCenter=true&width=780&lines=Multimodal+AI+Disease+Screening+%26+Clinical+Triage;Automated+PDF+%26+OCR+Biomarker+Normalization;ECG+Biosignal+DSP+%2B+CNN+Medical+Imaging;HMAC-SHA256+Report+Verification+%26+Care+Routing" alt="MediNova Capabilities" />
</a>

<br/>

<!-- Technology & Deployment Badges -->
<p>
  <a href="https://medinova-healthcare.onrender.com/"><img src="https://img.shields.io/badge/Live%20Demo-Render%20Cloud-0D9488?style=for-the-badge&logo=render&logoColor=white" alt="Live Demo"/></a>
  <img src="https://img.shields.io/badge/Python-3.10%20--%203.13-0F172A?style=for-the-badge&logo=python&logoColor=38BDF8" alt="Python"/>
  <img src="https://img.shields.io/badge/Flask-3.0+-0F172A?style=for-the-badge&logo=flask&logoColor=06B6D4" alt="Flask"/>
  <img src="https://img.shields.io/badge/TensorFlow-2.15+-0F172A?style=for-the-badge&logo=tensorflow&logoColor=FF6F00" alt="TensorFlow"/>
  <img src="https://img.shields.io/badge/Scikit--Learn-1.3+-0F172A?style=for-the-badge&logo=scikitlearn&logoColor=F7931E" alt="Scikit-Learn"/>
  <img src="https://img.shields.io/badge/Gemini%20AI-Google%20GenAI-0F172A?style=for-the-badge&logo=googlegemini&logoColor=38BDF8" alt="Google Gemini"/>
  <img src="https://img.shields.io/badge/Docker-Containerized-0F172A?style=for-the-badge&logo=docker&logoColor=2496ED" alt="Docker"/>
  <img src="https://img.shields.io/badge/Security-HMAC--SHA256%20%E2%80%A2%20CSRF-0F172A?style=for-the-badge&logo=shield&logoColor=10B981" alt="Security"/>
</p>

<!-- Interactive Quick-Jump Navigation -->
<p>
  <a href="#-interactive-explorer">⚡ Interactive Explorer</a> •
  <a href="#-nine-core-disease-analysis-modules">🔬 Disease Modules</a> •
  <a href="#-system-architecture">🏗️ Architecture</a> •
  <a href="#️-quick-start--local-setup">⚙️ Local Setup</a> •
  <a href="#-render-deployment">🚀 Deployment</a> •
  <a href="#-security--responsible-ai-disclaimer">🛡️ Safety & Security</a>
</p>

</div>

---

## 🌐 Live Demo & Overview

- **Live Application:** [https://medinova-healthcare.onrender.com/](https://medinova-healthcare.onrender.com/)
- **Source Repository:** [https://github.com/DHARSAN23014208/MediNova-Healthcare](https://github.com/DHARSAN23014208/MediNova-Healthcare)

**MediNova Healthcare** is a full-stack Flask **Clinical Decision Support System (CDSS)** combining tabular machine learning, deep convolutional neural networks (CNNs), single-lead ECG digital signal processing, OCR report parsing, specialty hospital discovery, appointment tracking, and `HMAC-SHA256` report verification.

Styled with the **Forma Design Studio** dark obsidian interface (`#000000` canvas, `✳ MEDINOVA` mark, interactive Three.js 3D anatomical views, and glassmorphism), it pairs multi-modal preliminary screening with structured care routing.

---

## ⚡ Interactive Explorer

Click any section below to inspect how each subsystem works and which routes or files power it:

<details>
<summary><b>📄 1. Lab Report OCR & Biomarker Normalization</b> — <code>/scan-report</code>, <code>/api/scan-report</code></summary>

- **Supported Inputs:** Digital PDFs (`pypdf`) and scanned report images (`PDF`, `PNG`, `JPG`, `JPEG`, `WebP`) up to **16 MB**.
- **OCR Engine:** Extracts text via `pypdf` or runs `pytesseract` OCR on image/scanned documents.
- **Normalization:** Maps synonym lab names and converts units (such as `mmol/L` to `mg/dL` or `µmol/L` to `mg/dL`) into canonical model features.
- **Benchmark Samples:** Built-in sample reports under `static/samples/` via `/api/sample-report/<module_name>/<sample_type>`.
- **Key Files:** `utils/report_scanner.py`, `utils/biomarker_normalizer.py`, `templates/scan_report_workstation.html`.

</details>

<details>
<summary><b>🤖 2. Streaming AI Healthcare Assistant</b> — <code>/api/chat/stream</code>, <code>/api/chat</code></summary>

- **Streaming Responses:** Built with `google-genai` using Server-Sent Events (SSE) for real-time token streaming, plus `/api/chat/reset` and `/api/chat/status`.
- **Clinical Guardrails:** Explains extracted biomarkers and screening outputs while enforcing non-diagnostic boundaries and emergency escalation (`112 / 911 / 102`).
- **Stability Controls:** Per-IP rate limiting, concurrency semaphores, and 4 KB cookie overflow pruning.
- **Key Files:** `utils/ai_chat_service.py`, `utils/clinical_copilot.py`, `static/chatbot.js`.

</details>

<details>
<summary><b>🏥 3. Hospital Discovery & Specialty Matching</b> — <code>/hospitals</code>, <code>/contact</code>, <code>/api/hospitals/*</code></summary>

- **Department Routing:** Routes each condition to its matching specialty (e.g., Pneumonia → Pulmonology, Kidney → Nephrology, Breast Cancer → Oncology).
- **7-Tier Progressive Geocoder:** Cleans addresses, resolves localities/districts/PIN codes, calculates Haversine distances, and generates Google Maps driving links.
- **Key Files:** `utils/hospital_service.py`, `utils/verified_hospital_registry.py`, `templates/contact.html`.

</details>

<details>
<summary><b>📅 4. Appointment Booking & Tracking</b> — <code>/appointments</code>, <code>/api/appointments/*</code></summary>

- **State Machine & Storage:** Backed by SQLite (`medinova_appointments.db`) in WAL mode with states `Awaiting Hospital Confirmation` → `Confirmed by Hospital` → `Completed` / `Cancelled`.
- **Privacy Lookup:** Requires both **Reference ID** and matching **email or phone** to inspect records.
- **Calendar & Alerts:** Exports RFC 5545 `.ics` files, Google Calendar links, and optional SMTP alerts.
- **Key Files:** `utils/appointment_db.py`, `utils/calendar_service.py`, `utils/appointment_notifier.py`, `templates/appointments.html`.

</details>

<details>
<summary><b>🔐 5. Report Verification & QR Workflow</b> — <code>/verify-report/&lt;report_id&gt;</code>, <code>/api/report-qr/&lt;report_id&gt;</code></summary>

- **Cryptographic Seal:** Signs screening outputs with `HMAC-SHA256` using `REPORT_SIGNING_SECRET` and logs records in `report_verifications.db`.
- **QR & Audit Check:** Generates a QR code pointing to `${PUBLIC_BASE_URL}/verify-report/<report_id>` to verify report integrity.
- **Key Files:** `utils/report_verifier.py`, `templates/verify_report.html`.

</details>

---

## 🔬 Nine Core Disease-Analysis Modules

Governed by [`models/model_registry.json`](models/model_registry.json) (SHA-256 checksums & schemas) and verified at runtime via [`utils/model_registry.py`](utils/model_registry.py).

| # | Module | Route | Modality | Model / Pipeline | Core Inputs & Signal Specs | Specialty Routing |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Diabetes** | `/diabetes` | Tabular | `RandomForestClassifier` | 13 features (`age`, `bmi`, `HbA1c_level`, `blood_glucose_level`, `hypertension`, `heart_disease`, gender & smoking history) | Endocrinology |
| 2 | **Heart Disease** | `/heart` | Tabular | `RandomForestClassifier` | 13 cardiovascular features (`Age`, `Sex`, `Chest pain type`, `BP`, `Cholesterol`, `FBS > 120`, `EKG`, `Max HR`, `ST depression`, etc.) | Cardiology |
| 3 | **Kidney Disease** | `/kidney` | Tabular | `RandomForestClassifier` | 24 renal biomarkers (`bp`, `sg`, `al`, `su`, `bgr`, `bu`, `sc`, `sod`, `pot`, `hemo`, `pcv`, `wc`, `rc`, etc.) | Nephrology |
| 4 | **Liver Disease** | `/liver` | Tabular | `RandomForestClassifier` | 10 hepatic features (`Total_Bilirubin`, `Direct_Bilirubin`, `Alkaline_Phosphotase`, `ALT`, `AST`, `Total_Protiens`, `Albumin`, `A/G Ratio`) | Gastroenterology / Hepatology |
| 5 | **Breast Cancer Morphometry** | `/breast_cancer` | Tabular | `RandomForestClassifier` | 5 FNA nuclear features (`mean_radius`, `mean_texture`, `mean_perimeter`, `mean_area`, `mean_smoothness`) | Oncology |
| 6 | **Thyroid** | `/thyroid` | Tabular | `CalibratedClassifierCV` (`RandomForestClassifier`) | 8 thyroid features (`age`, `sex`, `on_thyroxine`, `TSH`, `T3`, `TT4`, `T4U`, `FTI`) with calibrated probabilities | Endocrinology |
| 7 | **ECG Arrhythmia** | `/arrhythmia` | Biosignal | `StandardScaler` + `RandomForestClassifier` | Lead II / MLII 360 Hz ECG; Butterworth bandpass (`0.5–40 Hz`, Order 3) + Pan-Tompkins QRS features | Cardiology |
| 8 | **Malaria** | `/malaria` | Image | Deep CNN (`.h5`, lazy-loaded) | `50 × 50 × 3` RGB thin blood smear images | Infectious Diseases |
| 9 | **Pneumonia** | `/pneumonia` | Image | Deep CNN (`.h5`, lazy-loaded) | `150 × 150 × 3` RGB anterior-posterior chest X-rays (CXR) | Pulmonology / Respiratory |

<details>
<summary><b>➕ Extended Registry Modules & Confidence Policy</b></summary>

- **Additional Registry Routes:** Diabetic Retinopathy (`/diabetic_retinopathy`), Cutaneous Melanoma (`/melanoma`), Pulmonary Tuberculosis (`/tuberculosis`), and Hematologic Anemia (`/anemia`) in [`models/model_registry.json`](models/model_registry.json).
- **Confidence Policy:** Uncalibrated tree models report raw decision fractions transparently; calibrated models (such as Thyroid) explicitly report `calibrated_probability: true` and Brier calibration metadata.

</details>

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    User["Patient / Clinician Browser"] -->|"HTTPS / Forma UI + Three.js"| Flask["Flask Application Core (app.py)"]

    subgraph AuthSecurity["Authentication & Security Layer"]
        CSRF["Fail-Closed CSRF & Security Headers"]
        OAuth["Google OAuth 2.0 / Firebase Auth"]
        Admin2FA["Admin Portal (/admin) & SMTP OTP 2FA"]
    end

    subgraph InferenceLayer["Multimodal Screening & Ingestion"]
        Tabular["Tabular ML (.pkl) + OOD Bounds"]
        Vision["Lazy-Loaded Keras CNNs (.h5)"]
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
        Priv["private_uploads/ (30-min Token Preview)"]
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
