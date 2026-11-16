# MediNova Healthcare AI Decision-Support System
## Phase 1: P0 Clinical Safety Validation

**Audited Baseline Commit:** `519cdab`  
**Target Repository:** `DHARSAN-MediNOVA-main`  
**Audit Reference:** `medinova_specialized_architecture_audit.md` (P0-1, P0-2)  
**Safety Classification:** Clinical Decision-Support System (CDSS) / Class II Medical Software Pre-Certification  

---

### Clinical Rationale & Objective

Machine Learning models deployed in clinical decision-support settings must adhere to rigorous deterministic standards. Inversion of diagnostic labels or shifts in categorical feature representations can yield false negatives (failing to identify acute cardiovascular ischemia or plasmodium falciparum infection) or unnecessary invasive interventions. 

Phase 1 established end-to-end alignment between clinical training cohorts, mathematical feature representations, and diagnostic output interpretations.

---

### Clinical Module 1: Malaria Parasite Deep Vision CNN

#### 1. Training Cohort & Output Semantics
* **Dataset:** NIH Giemsa-stained thin blood smear slide image collection (27,558 single-cell images: 13,779 parasitized, 13,779 uninfected).
* **Architecture:** Custom 5-layer Convolutional Neural Network with Batch Normalization, MaxPooling, Dropout, and Sigmoid classification layer (`models/malaria_cnn_model_fast.h5`).
* **Binary Encoding Convention:**
  - `0`: Uninfected Erythrocyte (Normal, healthy red blood cell)
  - `1`: Parasitized Erythrocyte (*Plasmodium* ring-stage / trophozoite detected)
* **Threshold Rule:**
  $$\text{Diagnosis} = \begin{cases} \text{Parasitized (Infected)}, & \text{if } p \ge 0.50 \\ \text{Uninfected (Healthy)}, & \text{if } p < 0.50 \end{cases}$$

#### 2. Resolution of Registry Mapping
* **Previous Flaw:** `models/model_registry.json` had `"0": "Parasitized"`, `"1": "Uninfected"`. Any clinical metadata consumer, external API, or audit slip reading the registry directly diagnosed infected patients as healthy.
* **Remediation:** Updated `models/model_registry.json` classes to:
  ```json
  "classes": {
    "0": "Uninfected Erythrocytes (Healthy)",
    "1": "Parasitized Erythrocytes (Plasmodium Detected)"
  }
  ```
* **Safety Verification:** Validated via `tests/test_p0_fixes.py`:
  - Synthetic uninfected tensor ($p = 0.05$) -> Returns "Uninfected Erythrocytes (Healthy)" with high negative confidence.
  - Synthetic infected tensor ($p = 0.95$) -> Returns "Parasitized Erythrocytes (Plasmodium Detected)" with clinical escalation notice.

---

### Clinical Module 2: Cardiovascular Disease Ensemble Classifier

#### 1. Training Cohort & Categorical Splits
* **Cohort:** Cleveland Heart Disease cohort (UCI Machine Learning Repository, 303 patient records, 13 clinical vitals).
* **Model:** Gradient Boosting & Random Forest ensemble (`models/heart_disease_model.pkl`).
* **Feature Schema Analysis:**
  Tree split inspection confirmed decision boundaries:
  - **Chest Pain Type (`cp`):** Splits occur at `1.5`, `2.0`, `2.5`, `3.0`, `3.5`.
    - `1`: Typical Angina (Substernal pressure induced by exertion, relieved by rest or nitroglycerin)
    - `2`: Atypical Angina (Pain meeting two of three classical criteria)
    - `3`: Non-Anginal Pain (Meeting <= one criterion)
    - `4`: Asymptomatic (Silent ischemia / non-exertional)
  - **Peak Exercise ST Segment Slope (`slope`):** Splits occur at `1.5`, `2.0`, `2.5`.
    - `1`: Upsloping (Physiologically typical during tachycardia)
    - `2`: Flat (High sensitivity for subendocardial ischemia)
    - `3`: Downsloping (High specificity for severe multi-vessel CAD)

#### 2. Elimination of 0-Based Encoding Mismatch
* **Previous Flaw:** The HTML form sent `0` for Typical Angina and `0` for Upsloping. When `cp=0` was ingested by the ensemble, it fell into the lowest partition ($< 1.5$), fundamentally misclassifying acute exertion-induced typical angina as lower risk.
* **Remediation:**
  1. Updated `templates/heart.html`: Select dropdowns now submit valid 1-based values:
     - Typical Angina = `1`
     - Atypical Angina = `2`
     - Non-Anginal Pain = `3`
     - Asymptomatic = `4`
     - Upsloping = `1`
     - Flat = `2`
     - Downsloping = `3`
  2. In `utils/diagnostic_predictor.py`: Implemented robust normalization:
     - Clamped `cp` to `[1.0, 4.0]`. If legacy data or historical bookmarks submit `0`, it is safely promoted to `1.0` (Typical Angina) rather than producing undefined tree paths.
     - Clamped `slope` to `[1.0, 3.0]`. If legacy data submits `0`, it is safely promoted to `1.0` (Upsloping).
     - Adjusted narrative report array lookups: `cp_idx = max(0, min(3, int(raw_data['cp']) - 1))` avoiding array out-of-bounds exceptions while preserving detailed clinical narratives.
  3. In `utils/report_scanner.py`: Updated OCR parser schema constraints to enforce `(1, 4)` and `(1, 3)` ranges for automated extraction from laboratory slips and ECG printouts.

---

### Automated Clinical Regression Matrix

| Clinical Cohort | Test Scenario | Input Data | Clinical Expectation | Verified Result |
|---|---|---|---|---|
| NIH Giemsa Smear | Acute Parasitemia | Sigmoid Output $p = 0.98$ | Parasitized Erythrocyte Alert | **VERIFIED (PASS)** |
| NIH Giemsa Smear | Clear Peripheral Smear | Sigmoid Output $p = 0.02$ | Uninfected Normal Red Blood Cell | **VERIFIED (PASS)** |
| Cleveland CAD | Typical Angina ($cp=1$) | $cp=1, \text{age}=62, \text{chol}=280, \text{thalach}=120$ | High Risk Coronary Alert | **VERIFIED (PASS)** |
| Cleveland CAD | Atypical Angina ($cp=2$) | $cp=2, \text{age}=54, \text{chol}=220, \text{thalach}=150$ | Intermediate Evaluation | **VERIFIED (PASS)** |
| Cleveland CAD | Non-Anginal Pain ($cp=3$) | $cp=3, \text{age}=45, \text{chol}=190, \text{thalach}=165$ | Moderate Evaluation | **VERIFIED (PASS)** |
| Cleveland CAD | Asymptomatic ($cp=4$) | $cp=4, \text{age}=58, \text{chol}=260, \text{slope}=2$ | Flat Slope Ischemia Alert | **VERIFIED (PASS)** |
| Cleveland CAD | ST Slope Normal ($slope=1$)| $slope=1, cp=3$ | Physiologic Upslope | **VERIFIED (PASS)** |
| Cleveland CAD | ST Slope Ischemia ($slope=2$)| $slope=2, cp=1$ | Planar ST Depression Alert | **VERIFIED (PASS)** |
| Cleveland CAD | ST Slope Severe ($slope=3$)| $slope=3, cp=4$ | Downsloping Ischemia Warning | **VERIFIED (PASS)** |

---

### Clinical Decision Support Disclaimers & Governance
MediNova operates as an assistive Clinical Decision Support System (CDSS) intended to support—not supersede—qualified healthcare practitioners. All model outputs include standardized clinical triage disclaimers and recommendations for confirmatory testing (e.g., 12-lead resting ECG, standard coronary angiography, and manual thick/thin blood smear microscopy).
