# MediNova Healthcare — Privacy Architecture & Clinical Data Flows

**Standard:** HIPAA Privacy Rule (45 CFR Part 164, Subpart E), GDPR (Regulation (EU) 2016/679) Articles 5, 6, 9, 25, 32  
**Classification:** Confidential / Healthcare Compliance Specification  
**Version:** 5.0.0 (Hardened Production Baseline)  
**Last Audited:** October 2026  

---

## 1. Executive Summary & Privacy Principles

MediNova operates as a Clinical Decision Support System (CDSS). In healthcare environments, trust depends on absolute transparency regarding where patient data originates, how it is transformed, where it is transmitted, and when it is purged.

### Core Data Principles:
1. **Explicit, Affirmative Consent:** No medical record, appointment request, or audit telemetry is transmitted or logged without verifiable user consent (`consent_given=True`).
2. **Ephemeral Document Processing:** Medical lab reports, scans, and PDFs uploaded for OCR/vision analysis are retained temporarily solely for diagnostic extraction and automatically purged after 30 minutes via scheduled TTL workers.
3. **Data Minimization (PHI Segregation):** Inferences and audit logs use pseudonymized reference tokens (`Record_ID` / `Reference_ID`). Protected Health Information (PHI) such as patient names and direct contact details are isolated in encrypted databases and never forwarded to external AI models or public audit sheets.
4. **Zero URL Credential Leakage:** Sensitive API keys (e.g. Gemini API) are strictly passed via secure HTTP request headers (`x-goog-api-key`), eliminating exposure in server access logs, web proxies, and browser histories.

---

## 2. End-to-End Clinical Data Flows

```
[Patient / Clinician]
        |
        +---> Direct Clinical Telemetry (Form / JSON)
        |           |
        |           v
        |     [Flask Diagnostic Route (/heart, /diabetes, etc.)]
        |           |
        |           +---> Physiological Range & OOD Validation (utils.clinical_validation)
        |           |
        |           +---> Governed Inference Engine (utils.inference_service)
        |           |           |
        |           |           v
        |           |     [Verified Scikit-Learn / Keras Model Artifact]
        |           |
        |           +---> HMAC-SHA256 Report Signing (utils.report_verifier)
        |           |           |
        |           |           v
        |           |     [SQLite: report_verifications.db]
        |           |
        |           +---> Asynchronous Outbox Enqueue (utils.google_sheets_logger)
        |                       |
        |                       v
        |                 [SQLite: medinova_appointments.db (sheets_outbox)]
        |                       |
        |                       v (Background Daemon)
        |                 [Google Sheets Healthcare Audit Log (Encrypted TLS)]
        |
        +---> Document / Lab Report Upload (PDF, PNG, JPG)
        |           |
        |           v
        |     [Ephemeral Storage: static/private_uploads/ (30-min TTL)]
        |           |
        |           +---> Local Rule-Based Regex / PyPDF / PyTesseract OCR
        |           |
        |           +---> Fallback: Google Gemini 3.8 Vision OCR (x-goog-api-key header)
        |           |
        |           v
        |     [Extracted Clinical Features] ---> (Routed to Diagnostic Engine above)
        |           |
        |           v
        |     [TTL Cleanup Daemon: utils.upload_cleanup (Immediate / 30m Prune)]
        |
        +---> AI Copilot Interactive Consultation
        |           |
        |           v
        |     [Client Browser (Optional localStorage history, Clear button)]
        |           |
        |           v (Sanitized prompt, bounded 20 turns, stripped PII)
        |     [Google Gemini Streaming API (Server-Sent Events)]
        |
        +---> Specialist Appointment Scheduling
                    |
                    v
              [Exact Phone Validation & Affirmative Consent Guard]
                    |
                    v
              [Isolated SQLite DB: medinova_appointments.db (192-bit access token)]
                    |
                    +---> Optional Authorized iCalendar Download (RFC 5545 Escaped)
```

---

## 3. Storage Architecture & Retention Schedules

| Data Store | Purpose | Data Classification | Encryption & Access Controls | Retention Period |
| :--- | :--- | :--- | :--- | :--- |
| `static/private_uploads/` | Staging area for patient uploaded lab reports | Ephemeral PHI / Diagnostic Images | Local filesystem (`chmod 700`), non-root user execution | **30 minutes maximum** (automatic TTL pruning) |
| `report_verifications.db` | Canonical cryptographic seals for generated reports | Pseudonymized Clinical Diagnostic Outputs | SQLite with HMAC-SHA256 signature verification | Indefinite (clinical verification reference) |
| `medinova_appointments.db` | Clinic bookings & appointments registry | Identifiable PHI (Name, Phone, Facility) | SQLite; access restricted by 192-bit token or exact phone match | Until appointment completion or patient cancellation |
| `medinova_appointments.db` (`sheets_outbox`) | Durable buffer for Google Sheets synchronization | Pseudonymized Biomarkers & Diagnostic Outcomes | SQLite; internal system daemon access | Purged upon successful sync (`SYNCHRONIZED`) |
| Client `localStorage` | Chatbot session memory and conversation cache | Local Consultation Transcript | Client-side only; never transmitted in cookies; cleared on user demand | Persistent client-side until "Clear History" clicked |
| Flask Session Cookie | Session state & authentication tokens | Ephemeral Session State (`_csrf_token`, `last_diagnosis`) | Signed with high-entropy `SECRET_KEY`, `HttpOnly`, `SameSite=Lax` | Browser session |

---

## 4. Third-Party Service Integrations

### 4.1 Google Gemini AI (Vision OCR & Copilot Streaming)
- **Role:** Fallback document optical character recognition for complex multi-page blood panels, and conversational clinical copilot.
- **Data Transmitted:** Anonymized document image bytes or sanitized text queries. Patient names, addresses, and national IDs are omitted or scrubbed.
- **Security Boundary:** All requests authenticate using the `x-goog-api-key` HTTP header. URL query string credentials (`?key=...`) are strictly prohibited to prevent logging in intermediary proxies.
- **Streaming:** Delivered via Server-Sent Events (SSE) with streaming chunks passed directly to the client without persistent intermediate caching.

### 4.2 Google Sheets API (Audit Trail)
- **Role:** Administrative and operational audit log for authorized clinical supervisors.
- **Data Transmitted:** Structured records containing Record ID (`MNV-XXXX-...`), timestamp, disease module, extracted laboratory values, model prediction, and confidence score. Direct patient identifiers (names, phone numbers) are omitted.
- **Resilience Architecture:** Employs an offline-first SQLite outbox (`sheets_outbox`). Records are queued locally, replayed automatically on server restarts, and retried with exponential backoff.
- **Failure Isolation:** Unavailability of Google Sheets never blocks, delays, or fails patient diagnostic evaluations.

---

## 5. Patient Rights & Data Subject Controls

1. **Right to Verification:** Any patient or clinician possessing a valid MediNova report ID can verify the authenticity and unaltered integrity of their report at `/verify_report/<id>`.
2. **Right to Erasure & Chat Clearing:** Users can wipe client-side chat logs instantaneously using the "Clear Chat History" control in the AI copilot interface.
3. **Appointment Data Isolation:** Appointment details cannot be enumerated. Access requires both the exact reference ID and the exact E.164 phone number, or the cryptographically generated access token.
