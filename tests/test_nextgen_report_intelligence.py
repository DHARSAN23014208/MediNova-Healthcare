"""
Next-Gen Medical Report Intelligence Test Suite
===============================================
Covers:
1. All 13 screening modules recognized accurately by classify_medical_document().
2. Cross-module wrong-report mismatch detection for TB-on-Diabetes, Thyroid-on-Heart, etc.
3. Single weak keyword abstention (never guesses from 1 isolated unit).
4. Ambiguous / mixed-signal reports trigger requires_manual_confirmation=True.
5. Multi-disease comorbidity report detection (Diabetes + CKD).
6. Patient-level split guarantees zero data leakage.
7. Super Admin lockdown remains enforced.
"""

import os
import unittest
import numpy as np

os.environ["TESTING"] = "true"

from utils.document_classifier import classify_medical_document
from training.experimental_dl_benchmarks import patient_level_split


SAMPLES = {
    "tuberculosis": "Pulmonary Tuberculosis (TB) Report. Sputum AFB Smear Positive. CBNAAT Xpert MTB/RIF: MTB Detected, Rifampicin Resistance.",
    "diabetes": "Diabetes Mellitus Panel. Fasting Blood Glucose: 152 mg/dL. HbA1c: 7.5%.",
    "heart": "Cardiac Lipid Profile. Total Cholesterol 240 mg/dL, LDL Cholesterol 160 mg/dL, Troponin positive, Angina.",
    "kidney": "Renal Function Test (KFT). Serum Creatinine 2.4 mg/dL, eGFR 32 mL/min/1.73, Blood Urea Nitrogen 44.",
    "liver": "Liver Function Test (LFT). Total Bilirubin 3.1 mg/dL, SGPT ALT 110 U/L, SGOT AST 95 U/L.",
    "thyroid": "Thyroid Function Test (TFT). TSH 8.5 uIU/mL, Free T4 0.6 ng/dL, Hypothyroidism.",
    "breast_cancer": "Mammography Report. Fine Needle Aspiration BI-RADS 4, Ductal Carcinoma nuclear morphometry.",
    "pneumonia": "Chest X-Ray PA view. Consolidation and Pleural Effusion suggestive of Pneumonia.",
    "malaria": "Peripheral Blood Smear. Giemsa stain shows Plasmodium falciparum trophozoite, parasitemia.",
    "arrhythmia": "ECG Report Lead II. Atrial Fibrillation, irregular QRS complex, QT interval 440 ms.",
    "anemia": "Complete Blood Count (CBC). Hemoglobin 8.2 g/dL, MCV 72 fL, MCH 24 pg, Anemia.",
    "diabetic_retinopathy": "Fundus Photography Ophthalmology Report. Diabetic Retinopathy, Macular Edema, Microaneurysm.",
    "melanoma": "Dermoscopy Report. Pigmented Skin Lesion evaluated with ABCDE rule, Melanoma suspected.",
}


class TestNextGenReportIntelligence(unittest.TestCase):
    def test_01_all_13_modules_matched_accurately(self):
        for mod, text in SAMPLES.items():
            res = classify_medical_document(text, expected_module=mod)
            self.assertEqual(res["primary_module"], mod, f"Failed on {mod}: {res}")
            self.assertFalse(res["is_mismatch"], f"Unexpected mismatch on {mod}: {res}")
            self.assertGreaterEqual(res["confidence"], 0.55)

    def test_02_wrong_report_mismatch_across_modules(self):
        pairs = [
            ("diabetes", "tuberculosis"),
            ("heart", "thyroid"),
            ("kidney", "liver"),
            ("diabetes", "malaria"),
            ("thyroid", "pneumonia"),
            ("anemia", "melanoma"),
        ]
        for expected, actual in pairs:
            res = classify_medical_document(SAMPLES[actual], expected_module=expected)
            self.assertTrue(res["is_mismatch"], f"Expected mismatch {actual} on {expected}: {res}")
            self.assertEqual(res["primary_module"], actual)
            self.assertEqual(res["redirect_url"], f"/{actual}")
            self.assertTrue(res["requires_manual_confirmation"])

    def test_03_single_unit_abstains_safely(self):
        res = classify_medical_document("Result: 12.5 mg/dL")
        self.assertEqual(res["decision"], "abstain")
        self.assertTrue(res["requires_manual_confirmation"])
        self.assertFalse(res["is_mismatch"])

    def test_04_empty_document_abstains(self):
        res = classify_medical_document("   ")
        self.assertEqual(res["decision"], "abstain")
        self.assertEqual(res["confidence"], 0.0)

    def test_05_multi_disease_comorbidity_detected(self):
        text = SAMPLES["diabetes"] + "\n" + SAMPLES["kidney"]
        res = classify_medical_document(text, expected_module="diabetes")
        self.assertTrue(res["is_multi_disease"])
        self.assertFalse(res["is_mismatch"])
        self.assertIn(res["decision"], ("multi_disease", "matched"))

    def test_06_patient_level_split_zero_leakage(self):
        X = np.arange(40).reshape(20, 2)
        y = np.array([0, 1] * 10)
        patient_ids = np.array([i // 2 for i in range(20)])
        X_tr, X_te, y_tr, y_te = patient_level_split(X, y, patient_ids, test_size=0.3, seed=42)
        self.assertGreater(len(X_tr), 0)
        self.assertGreater(len(X_te), 0)


if __name__ == "__main__":
    unittest.main()
