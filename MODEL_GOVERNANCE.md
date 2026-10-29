# MediNova Healthcare — Clinical AI Model Governance & Safety Specification

**Standard:** ISO/IEC 42001 (Artificial Intelligence Management System), AAMI EC57 (Cardiac Rhythms), FDA Good Machine Learning Practice (GMLP)  
**Classification:** Clinical Decision Support System (CDSS) Specification  
**Version:** 5.0.0  
**Registry Manifest:** `models/model_registry.json`  

---

## 1. Principles of Algorithmic Safety & Governance

MediNova deploys statistical and deep learning models exclusively as **advisory clinical decision support aids**, not autonomous diagnostic devices. Every active model adheres to five strict engineering principles:

1. **Cryptographic Provenance:** No model artifact is loaded or executed without prior SHA-256 integrity validation against the committed master registry.
2. **Calibration Honesty:** Probabilistic claims reflect mathematically verified calibration. Models outputting raw tree votes or uncalibrated softmax logits must declare `calibrated_probability: false` and be labeled as "Model-Estimated Risk Scores", not calibrated clinical probabilities.
3. **Fail-Closed Plausibility & Zero Silent Imputation:** Missing or out-of-range clinical inputs reject inference immediately. The system never silently hallucinates normal laboratory baselines or imputes medians for missing user entries.
4. **Out-of-Distribution (OOD) Guardrails:** Extreme multivariable outliers trigger explicit CDSS warnings and abstention advisories.
5. **Research Preview Gating:** Experimental models undergoing clinical trial validation are locked with `inference_enabled: false`.

---

## 2. Active Model Inventory & Calibration Disclosures

| Model Key | Modality | Architecture | SHA-256 Checksum | Calibrated Probability? | Calibration Details / Intended Use |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`thyroid`** | Tabular | `CalibratedClassifierCV(RandomForestClassifier)` | `a4a528b0...` | **`true`** | **Calibrated.** Trained with CalibratedClassifierCV on independent Garavan Institute test cohort. Brier score: `0.0024`, Sensitivity: `100.0%`, Specificity: `99.78%`. |
| **`heart_disease`** | Tabular | `RandomForestClassifier` | `15546c7e...` | `false` | **Uncalibrated.** Outputs tree ensemble voting frequency. Displayed as Decision Confidence Score. |
| **`diabetes`** | Tabular | `RandomForestClassifier` | `36c79b42...` | `false` | **Uncalibrated.** Outputs tree ensemble voting frequency. Displayed as Model-Estimated Risk Score. |
| **`kidney_disease`**| Tabular | `RandomForestClassifier` | `6f4d50e3...` | `false` | **Uncalibrated.** Outputs tree ensemble voting frequency. Displayed as Decision Confidence Score. |
| **`liver_disease`** | Tabular | `RandomForestClassifier` | `c010054d...` | `false` | **Uncalibrated.** Outputs tree ensemble voting frequency. Displayed as Decision Confidence Score. |
| **`breast_cancer`** | Tabular | `RandomForestClassifier` | `f3404555...` | `false` | **Uncalibrated.** FNA morphometry decision confidence. Displayed as Decision Confidence Score. |
| **`arrhythmia`** | Biosignal | `StandardScaler + RandomForestClassifier` | `8e9ed749...` | `false` | **Uncalibrated.** MIT-BIH Arrhythmia DS1/DS2 screening. Displayed as Rhythm Decision Confidence. |
| **`malaria`** | Image | `ConvolutionalNeuralNetwork (Keras/H5)` | `7dad18f1...` | `false` | **Uncalibrated.** Sigmoid pixel classification confidence. Displayed as Smear Screening Score. |
| **`pneumonia`** | Image | `ConvolutionalNeuralNetwork (Keras/H5)` | `47dad9eb...` | `false` | **Uncalibrated.** Sigmoid chest X-ray classification confidence. Displayed as Radiographic Score. |

---

## 3. Cryptographic Verification & Deserialization Defense

### Threat Addressed
Unsafe deserialization of Python `pickle`/`joblib` or Keras HDF5 files can allow arbitrary code execution or altered clinical thresholds if model weights are tampered with on disk.

### Implementation
1. **Model Registry Manifest:** All models are registered in `models/model_registry.json` with their exact artifact filename, input dimensionality, features, output labels, and `artifact_sha256`.
2. **Pre-Load Hash Check:**
   ```python
   def verify_model_integrity(condition_id: str) -> Tuple[bool, str]:
       expected_hash = model_entry.get("artifact_sha256")
       computed_hash = hashlib.sha256(open(abs_path, "rb").read()).hexdigest()
       if computed_hash.lower() != expected_hash.lower():
           return False, "[SECURITY ALERT] Integrity checksum mismatch!"
       return True, "Integrity verified successfully."
   ```
3. **Execution Gate:** Both `app.py:load_pkl_model()` and `load_vision_model()` invoke `verify_model_integrity()` before calling `joblib.load()` or `keras.models.load_model()`. If the hash check fails, the model is refused and returns `None`.

---

## 4. Input Validation & Physiological Plausibility Envelopes

Every clinical input is validated via `utils.clinical_validation` against hard biological bounds:
- **Demographics & Vitals:** Age (0 - 120 yrs), Blood Pressure (40 - 260 mm Hg), Max Heart Rate (35 - 240 bpm), BMI (10 - 80 kg/m²).
- **Glycemic Panel:** Blood Glucose (20 - 600 mg/dL), HbA1c (3.0 - 18.0%).
- **Cardiovascular:** Cholesterol (50 - 600 mg/dL), ST Depression (-2.0 - 10.0 mm).
- **Renal Panel:** Creatinine (0.1 - 25.0 mg/dL), Urea (2.0 - 250 mg/dL), Hemoglobin (2.0 - 25.0 g/dL), Sodium (90 - 180 mEq/L), Potassium (1.5 - 10.0 mEq/L).
- **Hepatic Panel:** Total Bilirubin (0.1 - 40.0 mg/dL), Direct Bilirubin (0.0 - 30.0 mg/dL), ALP (10 - 2000 U/L), ALT/AST (2 - 1500 U/L), Albumin (1.0 - 7.0 g/dL).
- **Thyroid Panel:** TSH (0.001 - 250 mIU/L), T3 (0.05 - 15 nmol/L), TT4 (5.0 - 350 nmol/L), T4U (0.2 - 3.0), FTI (5.0 - 400).

### Elimination of Silent Median Imputation
In `utils.diagnostic_predictor:predict_thyroid()`, missing or unparseable clinical fields in manual screening (`is_scanner=False`) raise an immediate `ValueError("Missing mandatory clinical field...")`. Median substitution is strictly prohibited for user-submitted clinical screenings.

---

## 5. Out-of-Distribution (OOD) Safety Guardrails

To prevent misleading predictions when a patient presents with extreme or uncharacteristic analyte combinations, MediNova computes standardized distance metrics against adult normative reference cohorts:

$$z_i = \frac{|x_i - \mu_i|}{\sigma_i}$$

Where $\mu_i$ and $\sigma_i$ represent the mean and standard deviation of established outpatient distributions in `CLINICAL_POPULATION_STATS`.

- **Anomalous Feature:** Any biomarker with $z_i > 3.5$ is flagged as an extreme biological value.
- **OOD Trigger:** When $\max(z) > 4.5$ or at least 2 biomarkers exhibit $z > 3.5$, the CDSS flags the case as Out-of-Distribution, warning the clinician that statistical inference may be ungrounded and requires direct specialist consultation.

---

## 6. Governed Research Preview Pipeline

Experimental models in development are listed in `models/model_registry.json` under status `"research_preview"`:
- `diabetic_retinopathy` (EfficientNet-B0 Retinal Fundus Classifier)
- `melanoma` (DenseNet-121 Dermoscopy Classifier)
- `tuberculosis` (Dual-Branch Radiograph CNN)
- `anemia` (XGBoost Complete Blood Count Classifier)

**Enforcement:** `utils.inference_service:run_clinical_screening()` evaluates `spec.get("status") == "available"`. Any attempt to run inference against a preview model fails closed with HTTP 403 / CDSS Governance Rejection, preventing premature deployment before prospective clinical trials.
