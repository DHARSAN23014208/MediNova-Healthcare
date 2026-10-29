# MediNova Healthcare — Security Architecture & Threat Model

**Standard:** ISO/IEC 27001, HIPAA Security Rule (45 CFR Part 164, Subpart C), OWASP ASVS Level 2  
**Classification:** Restricted / Healthcare Software Specification  
**Version:** 5.0.0 (Hardened Production Baseline)  
**Last Audited:** October 2026  

---

## 1. Vulnerability Disclosure & Incident Response

MediNova maintains a responsible vulnerability disclosure program for security researchers, healthcare providers, and clinical stakeholders.

- **Security Contact:** `security@medinova.internal` / `dharshankumarkumar3@gmail.com`
- **Initial Response SLA:** Within 24 hours
- **Triage & Remediation Timeline:** Critical issues resolved within 72 hours; High issues within 7 days
- **Encrypted Reporting:** Secure PGP key available upon request
- **Safe Harbor Policy:** Activities conducted in good faith under this policy are exempt from legal action regarding unauthorized access or violation of anti-circumvention laws.

---

## 2. Authentication & Access Governance

### 2.1 Developer Master Gate Two-Factor Authentication (2FA)
- **Role Isolation:** Developer and administrative functionality (`/dev_access`, `/dev_dashboard`) is strictly segregated from clinical patient workflows.
- **Two-Factor OTP Challenge:** Access requires a primary static key combined with a cryptographically generated 6-digit numeric One-Time Password (OTP) dispatched exclusively to `AUTHORIZED_DEV_EMAIL`.
- **Lockout & Rate Limiting:**
  - Maximum 5 failed OTP verification attempts per cycle.
  - Exceeding attempts invalidates the active OTP immediately and initiates exponential cooldown.
  - Dispatched OTPs expire automatically after 300 seconds (5 minutes).
  - Sliding-window IP rate limiting (10 requests/minute) protects against brute-force automation.

### 2.2 Appointment Access & Clinical Record Isolation
- **High-Entropy Access Tokens:** Each booking generates a cryptographically random 192-bit access token (`secrets.token_hex(24)`).
- **Exact Phone & Identity Verification:** Lookup via phone number strictly requires exact E.164-normalized digit matching (`norm(submitted) == norm(stored)`). Substring and partial-match patterns are strictly forbidden.
- **Calendar (iCalendar/ICS) Download Authorization:** `GET /api/appointments/<ref_id>/ics` requires either a valid session-bound appointment token or verified patient contact details. Unauthenticated queries fail closed with HTTP 403 Forbidden.
- **RFC 5545 Escaping:** All calendar export properties (summary, description, location) enforce strict escaping of backslashes, semicolons, commas, and newlines to prevent calendar injection attacks.

---

## 3. Cryptographic Seals & Integrity Architecture

### 3.1 Clinical Report HMAC-SHA256 Seal (v2 Specification)
To prevent unauthorized modification or forgery of diagnostic outputs, MediNova issues a canonical cryptographic verification seal for every generated clinical report:

$$\text{Seal} = \text{HMAC-SHA256}\Big(K_{\text{seal}}, \text{CanonicalJSON}\big(\text{report\_id}, \text{module}, \text{timestamp}, \text{prediction}, \text{is\_positive}, \text{confidence}, \text{extracted}, \text{summary}\big)\Big)$$

1. **Canonical JSON Serialization:** Keys are sorted deterministically, whitespace stripped, and timestamps formatted in UTC ISO-8601.
2. **Clinical Result Binding:** The cryptographic signature encompasses:
   - `report_id` (e.g. `MNV-HEAR-20261029-XXXX`)
   - `module_name` (e.g. `heart_disease`)
   - `condition_title` (e.g. `Cardiovascular Disease Screening`)
   - `prediction_text` (e.g. `Presence of Cardiovascular Risk`)
   - `is_positive` (boolean)
   - `confidence_score` (normalized float or null)
   - `is_scanner_extracted` (boolean)
   - `summary_json` (patient summary markers)
3. **Constant-Time Verification:** Seal checks use `secrets.compare_digest()` to eliminate timing side-channel attacks.
4. **Tamper Alerting:** Any deviation between the database record and recalculation triggers an immediate status transition to `Tampered / Seal Mismatch` and renders a prominent warning banner on public verification queries (`/verify_report/<id>`).

### 3.2 Machine Learning Model Integrity Checks
- **Pre-Deserialization SHA-256 Validation:** Before loading any `.pkl` (scikit-learn/joblib) or `.h5` (Keras/TensorFlow) artifact from disk, the application computes its SHA-256 hash and compares it against the committed checksum in `models/model_registry.json`.
- **Fail-Closed Deserialization:** If a model file is missing, modified, or has an unregistered checksum, `load_pkl_model()` and `load_vision_model()` refuse deserialization, log a `[SECURITY ALERT]`, and fail closed.

---

## 4. Network, Transport & Browser Security

### 4.1 Cross-Site Request Forgery (CSRF) Hardening
- **Strict Fail-Closed Middleware:** All state-changing requests (`POST`, `PUT`, `DELETE`, `PATCH`) must supply a valid CSRF token bound to the current encrypted session.
- **Multi-Vector Transmission:** Accepts token via `X-CSRF-Token` HTTP header, HTML form field `csrf_token`, or JSON payload attribute `csrf_token`.
- **No Broad Prefix Exemptions:** Exemptions are strictly limited to stateless, public verification endpoints with individual origin validation.

### 4.2 Defense-in-Depth HTTP Response Headers
Applied to every HTTP response via `@app.after_request`:
```http
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(self)
Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://accounts.google.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://fonts.googleapis.com https://accounts.google.com; font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; img-src 'self' data: blob: https://lh3.googleusercontent.com https://*.googleusercontent.com; connect-src 'self' https://accounts.google.com; frame-src 'self' https://accounts.google.com;
```

### 4.3 Chatbot Markdown XSS Prevention
- Safe scheme allowlist: `http://`, `https://`, and same-origin relative paths `/...`.
- Malicious schemes such as `javascript:`, `data:`, `vbscript:`, and unapproved URI schemes are automatically stripped and replaced with safe text representations.
- All rendered external anchor tags include `target="_blank" rel="noopener noreferrer"`.

---

## 5. Secrets Management & Environment Isolation

| Secret Name | Purpose | Minimum Entropy | Production Policy |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | Flask session cookie signing | $\ge 32$ chars (256-bit) | Must be provided in environment; default blocked when `APP_ENV=production`. |
| `REPORT_SEAL_SECRET` | HMAC-SHA256 report verification | $\ge 32$ chars (256-bit) | Independent key; forbidden to match `SECRET_KEY`. |
| `AUTHORIZED_DEV_ACCESS_KEY` | Developer Master Gate access | $\ge 32$ chars | Blocked defaults in production. |
| `GEMINI_API_KEY` | Real-time AI chat & vision OCR | Valid Google AI Key | Transmitted exclusively via `x-goog-api-key` header; never in URL queries. |

---

## 6. Ephemeral Storage & Infrastructure Security

- **Temporary Upload Retention:** Private upload directory (`static/private_uploads/`) enforces a 30-minute Time-To-Live (TTL). Expired scans, OCR images, and PDFs are pruned continuously upon subsequent requests via `utils.upload_cleanup`.
- **Container Least-Privilege Execution:** Docker containers run under an unprivileged `medinova` system user (`UID 10001`), with restricted directory permissions (`chmod 700`). Root execution and unrestricted `chmod 777` permissions are prohibited.
- **Rate Limiting:** Sliding-window per-IP rate limiting protects chat streaming (60 req/min), document scanning (15 req/min), appointment booking (10 req/min), and developer access (10 req/min).
