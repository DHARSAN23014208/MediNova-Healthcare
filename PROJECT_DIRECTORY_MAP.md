# MediNova Clinical AI — Master Project Directory & File Guide

```
  __  __          _ _ _   _                     ____ _ _       _           _      _    ___ 
 |  \/  | ___  __| (_) \ | | _____   ____ _    / ___| (_)_ __ (_) ___ __ _| |    / \  |_ _|
 | |\/| |/ _ \/ _` | |  \| |/ _ \ \ / / _` |  | |   | | | '_ \| |/ __/ _` | |   / _ \  | | 
 | |  | |  __/ (_| | | |\  | (_) \ V / (_| |  | |___| | | | | | | (_| (_| | |  / ___ \ | | 
 |_|  |_|\___|\__,_|_|_| \_|\___/ \_/ \__,_|   \____|_|_|_| |_|_|\___\__,_|_| /_/   \_\___|
```

> **Lead Architect & Medical AI Engineering:** Developed by Dharsankumar  
> **Governance:** ISO/IEC 42001 Aligned • AAMI EC57 Benchmarked • HIPAA-Compliant In-Memory OCR  
> **Repository:** `https://github.com/DHARSAN23014208/MediNova-Healthcare.git`  
> **Production Live URL:** `https://medinova-healthcare.onrender.com/`

---

## 1. Master Project Directory Structure

```text
DHARSAN-MediNOVA-main/
├── .dockerignore                     # Docker build exclusion rules
├── .env                              # Active local runtime environment variables
├── .env.example                      # Production environment template & documentation
├── .gitignore                        # Git version-control ignore rules
├── ARCHITECTURE.md                   # Enterprise architecture and clinical safety specifications
├── Dockerfile                        # Multi-stage production container definition
├── MODEL_GOVERNANCE.md               # Clinical model validation and drift governance policies
├── P0_IMPLEMENTATION_REPORT.md       # Phase 1: P0 Clinical Safety & Critical Fixes verification report
├── P1_IMPLEMENTATION_REPORT.md       # Phase 2: P1 Architecture & Security Hardening verification report
├── P2_IMPLEMENTATION_REPORT.md       # Phase 3: P2 Quality, Boundaries & CDSS Polish verification report
├── P2_REGRESSION_TEST_REPORT.md      # Full 240-test automated regression report & performance metrics
├── PRIVACY_AND_DATA_FLOW.md          # HIPAA zero-retention data flow specifications
├── Procfile                          # Gunicorn WSGI process entrypoint for cloud hosting (Render)
├── PROJECT_DIRECTORY_MAP.md          # Complete master navigation and file index guide (this file)
├── README.md                         # Main repository readme and clinical documentation
├── SECURITY.md                       # Security vulnerability disclosure and encryption standards
├── WORKFLOW.md                       # Comprehensive clinician, patient, and developer workflow guide
├── render.yaml                       # Infrastructure-as-Code Blueprint for Render cloud deployment
├── requirements.txt                  # Production Python dependencies (pinned versions)
├── requirements-training.txt         # Offline training dependencies (scikit-learn, tensorflow, etc.)
│
├── app.py                            # Central Flask Web Application & Route Orchestrator (190KB+)
├── medinova_appointments.db          # SQLite relational database for appointments and audit logs
├── report_verifications.db           # SQLite database for cryptographic SHA-256 slip validation
│
├── datasets/                         # Benchmark clinical dataset samples and schemas
│   └── README.md                     # Dataset lineage (Cleveland, Pima, WDBC, MIT-BIH, NIH CXR)
│
├── docs/                             # In-depth clinical documentation & regulatory model cards
│   ├── CHANGELOG_PHASE1_STILLROOM.md # Historical UI milestone changelog
│   ├── CHANGELOG_PHASE2_FORMA.md     # Forma Design Studio milestone changelog
│   ├── CHANGELOG_PHASE3_CLINICAL_OS.md # Clinical OS transformation changelog
│   └── model_cards/                  # Standardized clinical AI model documentation
│       ├── ecg_arrhythmia_model_card.md
│       └── thyroid_model_card.md
│
├── models/                           # 9 Production Machine Learning & Deep Learning Model Weights
│   ├── breast_cancer_model.pkl       # WDBC SVM / Random Forest for cell nuclear morphometry
│   ├── diabetes_model.pkl            # Metabolic Gradient Boosting classifier (Pima Indian cohort)
│   ├── ecg_arrhythmia_model.pkl      # 360Hz MLII beat classifier (MIT-BIH Arrhythmia benchmark)
│   ├── heart_disease_model.pkl       # Cardiovascular risk ensemble (Cleveland Heart Disease cohort)
│   ├── kidney_model.pkl              # Chronic Kidney Disease multi-analyte classifier (UCI CKD)
│   ├── liver_model.pkl               # Hepatic disorder multivariate classifier (ILPD cohort)
│   ├── malaria_cnn_model_fast.h5     # Deep Vision CNN for Giemsa thin blood smear microphotographs
│   ├── pneumonia_model_new.h5        # Deep Vision CNN for chest radiography alveolar opacity
│   ├── thyroid_model.pkl             # Endocrine decision tree classifier (Garavan thyroid cohort)
│   └── model_registry.json           # Model cryptographic hashes, accuracy metrics, and metadata
│
├── static/                           # Client-side Static Assets (CSS, JavaScript, Images, Vendors)
│   ├── style.css                     # Foundational MediNova styling and global variables
│   ├── chatbot.js                    # Floating AI Clinical Copilot chat widget logic
│   ├── medical_report.js             # Client-side file dropzone and OCR upload handler
│   │
│   ├── css/                          # Modular Design System & Forma Studio Stylesheets
│   │   ├── tokens.css                # Color tokens (Obsidian, Electric Blue, Laser Crimson, Glass)
│   │   ├── base.css                  # Typography, CSS resets, and global tag defaults
│   │   ├── layout.css                # Grid systems, containers, and responsive breakpoint rules
│   │   ├── components.css            # Floating glass cards, buttons, badges, and status pills
│   │   ├── navigation.css            # Top bar, cycling wordmark, and menu overlay styling
│   │   ├── animations.css            # Smooth keyframe transitions, pulses, and glows
│   │   ├── responsive.css            # Handheld, tablet, and widescreen media queries
│   │   ├── stillroom.css             # Architectural layout framework
│   │   ├── report-scanner.css        # Interactive lab report ingestion workstation styling
│   │   └── medinova-ekon.css         # Forma Design Studio flagship design system (120KB+)
│   │
│   ├── js/                           # Client-side Interactive Application Logic
│   │   ├── anatomy-3d.js             # Procedural 3D WebGL Anatomical Visualization Engine (Three.js)
│   │   ├── animations.js             # GSAP & ScrollTrigger motion controllers
│   │   ├── biogen-hero-3d.js         # Interactive homepage hero 3D canvas
│   │   ├── ecg-widget.js             # Live HTML5 Canvas ECG biosignal rhythm generator
│   │   ├── medinova-ui.js            # Global UI behaviors, interactive pills, and modal toggles
│   │   ├── report-scanner.js         # Report scanner workstation orchestration
│   │   └── starfield.js              # Ambient background motion handler
│   │
│   ├── vendor/                       # Third-party Vendor Libraries (Locally Hosted for Reliability)
│   │   ├── gsap.min.js               # GreenSock Animation Platform v3
│   │   ├── ScrollTrigger.min.js      # GSAP scroll interaction plugin
│   │   ├── lenis.min.js              # Lenis smooth scrolling engine
│   │   └── three/                    # Three.js 3D WebGL Library
│   │       └── three.min.js          # Core Three.js runtime
│   │
│   ├── images/                       # UI Imagery, Icons, and Visual Showcase Elements
│   │   ├── founder_dharsan_kumar.jpg # Developer identity photograph
│   │   ├── hero_forma_avatar.webp    # Flagship hero aesthetic visual
│   │   ├── anatomy/                  # Anatomical organ reference illustrations
│   │   ├── disease_icons/            # Badges and icons for all 9 diagnostic conditions
│   │   └── hospital_logos/           # Logos of accredited care facilities
│   │
│   └── samples/                      # Standardized Test Laboratory Reports for Ingestion
│       ├── sample_positive.pdf       # Positive cardiovascular/metabolic blood chemistry report
│       ├── sample_negative.pdf       # Negative healthy baseline blood chemistry report
│       ├── thyroid_sample_positive.pdf # Positive thyroid pathology panel report
│       └── sample_lab_report.png     # Scanned lab requisition image for OCR verification
│
├── templates/                        # Jinja2 Dynamic HTML Presentation Templates
│   ├── base.html                     # Core master layout wrapper
│   ├── home.html                     # Flagship Cinematic 3D Homepage with Forma Stacking Cards
│   ├── dashboard.html                # Floating Glass Clinical Dashboard (Overview Conditions)
│   ├── features.html                 # Comprehensive 9-Engine Clinical Diagnostic Discovery Suite
│   ├── scan_report_workstation.html  # Dedicated Universal Multimodal Lab Report Ingestion Suite
│   ├── contact.html                  # Verified Specialist Network, Hospital Discovery, & Inquiry
│   ├── appointments.html             # Priority Telehealth & Clinical Appointment Booking Engine
│   ├── verify_report.html            # Cryptographic SHA-256 Health Slip & QR Code Verification
│   ├── login.html                    # Unified Patient/Clinician Google OAuth & Session Gateway
│   ├── dev_access.html               # Developer Console, Clinical Audit Logs, & Database Inspection
│   │
│   ├── [9 Diagnostic Prediction Pages]:
│   │   ├── heart.html                # Cardiovascular Risk Screening & 3D Pulsating Heart
│   │   ├── diabetes.html             # Diabetes Mellitus Screening & 3D Pancreas
│   │   ├── kidney.html               # Chronic Kidney Disease Screening & 3D Bilateral Kidneys
│   │   ├── liver.html                # Hepatic Disorder Screening & 3D Liver
│   │   ├── breast_cancer.html        # Breast Oncology FNA Screening & 3D Mammary Cellular Architecture
│   │   ├── malaria.html              # Malaria Parasitology Vision CNN & 3D Biconcave Erythrocyte
│   │   ├── pneumonia.html            # Pneumonia Chest Radiography Vision CNN & 3D Pulmonary Lungs
│   │   ├── thyroid.html              # Thyroid Dysfunction Screening & 3D Thyroid around Trachea
│   │   └── arrhythmia.html           # 360Hz ECG Arrhythmia Telemetry & 3D Conduction Heart
│   │
│   └── components/                   # Reusable Modular Jinja2 Partials
│       ├── ekon_navbar.html          # Global Forma top navigation bar with live IST clock & menu
│       ├── ekon_footer.html          # Global clinical footer with developer attribution & disclaimer
│       ├── anatomy_panel.html        # Reusable 3D anatomical stage with live ECG card
│       ├── scanner_panel.html        # In-line lab report upload dropzone for diagnostic forms
│       ├── _macros.html              # Jinja2 helper macros for clinical form inputs and alerts
│       └── starfield.html            # Ambient visual background partial
│
├── utils/                            # Core Clinical Intelligence, Services, & Backend Utilities
│   ├── diagnostic_predictor.py       # Deterministic ML/DL inference engine for all 9 conditions
│   ├── report_scanner.py             # Multimodal OCR (pdfplumber/pypdf/pytesseract) + LLM extraction
│   ├── report_verifier.py            # SHA-256 cryptographic verification token & QR slip generator
│   ├── appointment_db.py             # SQLite data access layer for appointments & priority bookings
│   ├── appointment_notifier.py       # Email & SMS notification dispatch service
│   ├── biomarker_normalizer.py       # Canonical units, SI conversions, & reference interval mapper
│   ├── clinical_copilot.py           # Clinical decision-support knowledgebase & AI copilot
│   ├── clinical_validation.py        # Strict input boundary checks & physiologic range validation
│   ├── disease_router.py             # Disease taxonomy classification & specialty routing
│   ├── firebase_service.py           # Cloud Firestore identity & session synchronization
│   ├── google_auth_service.py        # Google Identity Services OAuth 2.0 authentication provider
│   ├── google_sheets_logger.py       # Async non-blocking background audit logger with SQLite outbox
│   ├── hospital_service.py           # Geographic distance calculation & hospital recommendation
│   ├── verified_hospital_registry.py # Comprehensive registry of verified specialty hospital centers
│   ├── ai_chat_service.py            # Gemini 2.5 Flash clinical conversational gateway
│   ├── calendar_service.py           # Google Calendar & iCal appointment invitation generator
│   ├── auth_audit.py                 # Security audit logging for clinician logins and privilege escalations
│   ├── error_audit.py                # Telemetry error logging and exception auditing
│   ├── inference_service.py          # Unified model loader with memory-conservative lazy loading
│   ├── model_explanations.py         # SHAP/feature-importance clinical explainability provider
│   ├── model_monitoring.py           # Model latency and inference drift monitoring
│   ├── model_registry.py             # Model artifact integrity verification
│   ├── signal_processor.py           # Digital biosignal filtering and Pan-Tompkins QRS detection
│   └── upload_cleanup.py             # Automated temporary file scrubbing and HIPAA zero-retention
│
├── tests/                            # Comprehensive Automated Test Suite (240 Unit & Integration Tests)
│   ├── test_p0_fixes.py                    # Phase 0 critical clinical safety & verification suite (21 tests)
│   ├── test_p1_fixes.py                    # Phase 1 architecture & security hardening suite (11 tests)
│   ├── test_p2_fixes.py                    # Phase 2 boundary & CDSS quality polish suite (15 tests)
│   ├── test_admin_portal_and_auth_audit.py # Admin console, role-based access, and privilege tests
│   ├── test_audit_fixes.py                 # Regression verification for clinical safety audits
│   ├── test_care_network.py                # Specialist network, geolocation, and hospital search tests
│   ├── test_enterprise_scanner.py          # Multimodal OCR, PDF parsing, and unit conversion tests
│   ├── test_error_telemetry.py             # Error boundary, 404/500 handler, and fallback tests
│   ├── test_firebase_auth_and_firestore.py # Cloud Firestore user persistence and login tests
│   ├── test_gemini_chat_service.py         # Conversational AI safety boundaries and response tests
│   ├── test_google_auth.py                 # OAuth 2.0 handshake, token exchange, and session tests
│   ├── test_location_and_navigation.py     # Reverse geocoding, distance filters, and route tests
│   ├── test_nextgen_cdss.py                # Core ML inference deterministic reproducibility tests
│   └── test_scanner_pipeline.py            # End-to-end report upload, auto-fill, and verification tests
│
├── training/                         # Offline Model Training & Evaluation Scripts
│   ├── train_all_models.py           # Batch orchestrator to retrain all 9 clinical models
│   ├── train_breast_cancer.py        # WDBC SVM classifier training pipeline
│   ├── train_diabetes.py             # Pima diabetes metabolic gradient boosting pipeline
│   ├── train_heart_disease.py        # Cleveland cardiovascular risk classifier pipeline
│   ├── train_kidney.py               # UCI chronic kidney disease ensemble training pipeline
│   ├── train_liver.py                # ILPD liver disease classifier pipeline
│   ├── train_malaria_fast.py         # Giemsa smear vision CNN training pipeline
│   ├── train_pneumonia.py            # Chest X-ray alveolar vision CNN training pipeline
│   └── train_thyroid.py              # Garavan thyroid endocrine classifier pipeline
│
└── legacy_archive/                   # Archived historical UI templates (preserved for reference)
    ├── admin.html                    # Original admin dashboard template
    ├── index.html                    # Original initial landing page
    └── preview_medical_report.html   # Early report preview layout
```

---

## 2. The 9 Clinical Diagnostic Engines Matrix

| # | Engine Name | Route | ML Model File | Architecture / Algorithm | Clinical Biomarkers / Analytes | 3D Anatomical Visualization |
|---|---|---|---|---|---|---|
| **01** | **Diabetes Mellitus** | `/diabetes` | `models/diabetes_model.pkl` | Gradient Boosting | Fasting Glucose, HbA1c, Insulin, BMI, Blood Pressure, Pedigree | 3D Pancreas & Islets of Langerhans |
| **02** | **Cardiovascular Disease** | `/heart` | `models/heart_disease_model.pkl` | Random Forest Ensemble | 13 vitals: Resting BP, Serum Cholesterol, ST Depression, Fluoroscopy | 3D Pulsating Heart with Coronary Vessels |
| **03** | **Chronic Kidney Disease** | `/kidney` | `models/kidney_model.pkl` | ExtraTrees Ensemble | 24 biomarkers: Serum Creatinine, Blood Urea, Specific Gravity, Albumin | 3D Bilateral Kidneys with Renal Pelvis |
| **04** | **Hepatic Disorders** | `/liver` | `models/liver_model.pkl` | Multivariate GradientBoost | 10 enzyme assays: Total Bilirubin, ALT, AST, Albumin-Globulin Ratio | 3D Hepatic Liver with Gallbladder |
| **05** | **Breast Oncology FNA** | `/breast_cancer` | `models/breast_cancer_model.pkl` | Calibrated Linear SVM | 30 nuclear morphometric metrics: Radius, Texture, Concavity, Symmetry | 3D Mammary Glandular & Cellular Architecture |
| **06** | **Malaria Parasitology** | `/malaria` | `models/malaria_cnn_model_fast.h5` | Deep Vision CNN | 50×50 Giemsa thin blood smear microphotographs | 3D Biconcave Erythrocyte with Ring Trophozoite |
| **07** | **Pneumonia Radiography**| `/pneumonia` | `models/pneumonia_model_new.h5` | Deep Vision CNN | High-resolution chest radiography (CXR) for alveolar consolidation | 3D Pulmonary Lungs with Respiratory Expansion |
| **08** | **Thyroid Dysfunction** | `/thyroid` | `models/thyroid_model.pkl` | Decision Tree Classifier | 6 endocrine vitals: TSH, Free T3/T4, TT4, T4U, Clinical Presentation | 3D Thyroid Gland around Tracheal Cartilage |
| **09** | **ECG Arrhythmia** | `/arrhythmia` | `models/ecg_arrhythmia_model.pkl` | 1D-CNN + Random Forest | 360Hz Lead MLII waveform telemetry with Pan-Tompkins QRS detection | 3D Conduction Heart with Dynamic Rhythm Ribbon |

---

## 3. 3D WebGL Anatomical Visualization Engine

Located in `static/js/anatomy-3d.js` and styled in `static/css/components.css` & `static/css/medinova-ekon.css`:
- **Engine Technology:** Three.js WebGL (hardware-accelerated, transparent background, antialiased).
- **Procedural Organ Modeling:** Dedicated custom Three.js geometry and shader graphs for each organ:
  - **Heart:** Ventricular myocardium body, aortic arch with 3 brachiocephalic branch arteries, superior vena cava, pulmonary artery, and coronary vasculature. Pulsates with physiological systolic/diastolic volume changes at 72 bpm.
  - **Thyroid:** Bilateral thyroid lobes with central isthmus wrapping around 8 segmented tracheal cartilage rings with superior thyroid arteries.
  - **Kidneys:** Bilateral renal bodies with renal cortex, adrenal caps, abdominal aorta, inferior vena cava, and left/right ureters.
  - **Liver:** Convex diaphragmatic surface with asymmetrical left and right lobes, falciform ligament, and pear-shaped gallbladder.
  - **Pancreas:** Glandular head nestled in duodenal C-loop, elongated body, tapering tail, and scattered glowing Islets of Langerhans.
  - **Lungs:** Bilateral pulmonary lobes with cardiac notch, trachea, and primary bronchial bifurcations with rhythmic respiratory breathing cycle.
  - **Erythrocyte (Malaria):** Parametric biconcave disc with central pallor and intracellular Plasmodium ring trophozoite with chromatin dot.
  - **Mammary Tissue (Breast Cancer):** Cellular lobular sphere with lactiferous ductal tree and microcalcification/lesion focus.
  - **Arrhythmia:** Electro-anatomical heart with Sinoatrial (SA) node, Atrioventricular (AV) node, and revolving electric conduction ribbon.
- **Interactive Controls:** Smooth drag-to-rotate, touch-to-rotate, mouse-wheel zoom, and auto-rotation.
- **Anatomical Callout Layer:** 3D coordinate pins mapped to 2D screen positions with pulsing dots and translucent monospace glass labels.
- **Performance Optimization:** Built-in `IntersectionObserver` that automatically pauses the `requestAnimationFrame` render loop when an organ scrolls off-screen, conserving 100% of GPU/CPU resources.
- **Dynamic Resize Handling:** `ResizeObserver` monitors container dimensions to maintain perfect aspect ratios across mobile, tablet, and widescreen displays.

---

## 4. Forma Design Studio System

The visual language follows the **Forma Design Studio** design philosophy:
- **Color Palette:**
  - `Obsidian` (`#080B10`): Dominant deep background.
  - `Deep Charcoal` (`#11151D`): Secondary panel and structure surface.
  - `Glass Surface` (`#191F2A`): Translucent floating card backgrounds with `backdrop-filter: blur(28px)`.
  - `Electric Blue` (`#164CFF`): Primary interactive accent, navigation pills, and focus states.
  - `Laser Crimson` (`#D41514`): Critical clinical telemetry, anatomical accents, and emergency signals.
  - `Chrome Silver` (`#CDCBCA`): High-legibility technical labels, borders, and secondary text.
  - `Soft White` (`#F4F5F7`): High-contrast clinical titles and primary readings.
- **Typography:** Inter for clean body copy, Space Grotesk for bold headlines, and JetBrains Mono for clinical analytes and cryptographic tokens.
- **Glassmorphism:** Subtle gradients (`linear-gradient(135deg, rgba(255,255,255,0.05), rgba(255,255,255,0.01))`), fine 1px borders (`rgba(205,203,202,0.14)`), and multi-layered drop shadows (`0 24px 80px rgba(0,0,0,0.8)`).
- **Homepage Stacking Cards:** 9 interactive sticky cards (`module-01` to `module-09`) that smoothly stack on scroll, featuring real 3D anatomical organ models illuminated by individual radial glows (`--card-accent`).
- **Floating Glass Clinical Dashboard (`/dashboard`):** 1:1 implementation of the medical glassmorphism workspace with Overview Conditions, central 3D heart, "My Organ Condition" metrics, "My Schedule" doctor consultations, and "My Body Condition" real-time organ switcher.

---

## 5. Security, Database, & Audit Architecture

- **SQLite Databases:**
  - `medinova_appointments.db`: Stores patient appointments, telehealth reservations, cancellation tokens, user accounts, and authentication audit logs.
  - `report_verifications.db`: Stores cryptographic SHA-256 hashes of generated diagnostic slips, allowing patients and clinicians to verify report authenticity via `/verify-report` or QR code scanning.
- **Asynchronous Google Sheets Logging:** Background worker thread logging clinical screenings silently to Google Sheets without delaying inference responses. If offline or unconfigured, events queue in a resilient SQLite outbox.
- **Authentication & Role-Based Access Control:**
  - Google Identity Services (OAuth 2.0) with CSRF protection and secure session management.
  - Role validation gating `/admin` and `/dev-access` exclusively to authorized clinicians and lead developers (`dharsanverse@gmail.com`).
- **HIPAA-Compliant In-Memory OCR:** Lab reports uploaded to `/scan-report` are processed entirely in memory via `pdfplumber` and `pytesseract`. Files are instantly scrubbed from disk post-inference (zero data retention).

---

## 6. How to Run, Test, and Deploy

### Prerequisites
- Python 3.10, 3.11, 3.12, or 3.13
- Optional: Tesseract OCR (for scanned image OCR)

### Local Setup
```bash
# 1. Clone repository
git clone https://github.com/DHARSAN23014208/MediNova-Healthcare.git
cd MediNova-Healthcare

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: .\venv\Scripts\activate

# 3. Install production dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env to add session keys, OAuth credentials, or Gemini API key (optional)

# 5. Launch the application
python app.py
```
Application will start on `http://127.0.0.1:5000` (or `http://localhost:5000`).

### Automated Test Suite Execution
Run the full 193-test clinical verification suite:
```bash
python -m unittest discover -s tests -p "test_*.py"
```
*Expected result:* `Ran 193 tests in ~70s: OK` (100% pass rate).

### Docker Deployment
```bash
docker build -t medinova-healthcare .
docker run -p 5000:5000 --env-file .env medinova-healthcare
```

### Render Cloud Deployment
Configured via `render.yaml` and `Procfile`:
```yaml
services:
  - type: web
    name: medinova-healthcare
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: gunicorn app:app --workers 2 --threads 4 --timeout 120
```

---

## 7. License & Clinical Attribution

- **Lead Architect:** Dharsankumar
- **Copyright:** © 2026 MediNova Clinical AI Decision-Support System. All rights reserved.
- **Clinical Disclaimer:** MediNova provides AI-assisted decision support, preliminary triage, and risk assessment for healthcare professionals and patients. It does not replace independent licensed clinical diagnosis, surgical consultation, or prescription therapy.
