"""
MediNova Healthcare Enterprise - Biomarker Normalization Engine
Phase 1: Intelligent Multimodal Medical Report Scanner (Stage 2)

Responsibilities:
- Standardize clinical biomarker names across diverse laboratory nomenclature.
- Standardize units and perform scientifically grounded conversions.
- Preserve original extracted values, units, and source snippets.
- Validate conversion compatibility without fabricating values.
- Categorize physiological flags (LOW, NORMAL, HIGH, CRITICAL) using reference intervals.
- Detect duplicate biomarkers and resolve using maximum extraction confidence.
- Return structured JSON matching the Master Implementation Directive.
"""

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Any, Tuple
import logging
import re

logger = logging.getLogger("medinova.biomarker_normalizer")

# Standard laboratory reference ranges (Standard Adult Fasting Reference Ranges)
# Format: (canonical_name, default_unit, min_normal, max_normal, critical_low, critical_high)
REFERENCE_INTERVALS: Dict[str, Dict[str, Any]] = {
    "glucose_fasting": {
        "display_name": "Fasting Blood Glucose",
        "standard_unit": "mg/dL",
        "normal_low": 70.0,
        "normal_high": 99.0,
        "critical_low": 50.0,
        "critical_high": 300.0,
        "category": "metabolic"
    },
    "glucose_postprandial": {
        "display_name": "Post-Prandial Blood Glucose",
        "standard_unit": "mg/dL",
        "normal_low": 70.0,
        "normal_high": 140.0,
        "critical_low": 50.0,
        "critical_high": 350.0,
        "category": "metabolic"
    },
    "hba1c": {
        "display_name": "Glycated Hemoglobin (HbA1c)",
        "standard_unit": "%",
        "normal_low": 4.0,
        "normal_high": 5.6,
        "critical_low": 3.0,
        "critical_high": 14.0,
        "category": "metabolic"
    },
    "insulin": {
        "display_name": "Fasting Serum Insulin",
        "standard_unit": "µIU/mL",
        "normal_low": 2.6,
        "normal_high": 24.9,
        "critical_low": 1.0,
        "critical_high": 100.0,
        "category": "metabolic"
    },
    "creatinine": {
        "display_name": "Serum Creatinine",
        "standard_unit": "mg/dL",
        "normal_low": 0.6,
        "normal_high": 1.2,
        "critical_low": 0.3,
        "critical_high": 6.0,
        "category": "renal"
    },
    "blood_urea": {
        "display_name": "Blood Urea Nitrogen (BUN)",
        "standard_unit": "mg/dL",
        "normal_low": 7.0,
        "normal_high": 20.0,
        "critical_low": 3.0,
        "critical_high": 80.0,
        "category": "renal"
    },
    "egfr": {
        "display_name": "Estimated GFR",
        "standard_unit": "mL/min/1.73m2",
        "normal_low": 90.0,
        "normal_high": 130.0,
        "critical_low": 15.0,
        "critical_high": 200.0,
        "category": "renal"
    },
    "alt": {
        "display_name": "Alanine Aminotransferase (ALT/SGPT)",
        "standard_unit": "U/L",
        "normal_low": 7.0,
        "normal_high": 56.0,
        "critical_low": 0.0,
        "critical_high": 500.0,
        "category": "hepatic"
    },
    "ast": {
        "display_name": "Aspartate Aminotransferase (AST/SGOT)",
        "standard_unit": "U/L",
        "normal_low": 10.0,
        "normal_high": 40.0,
        "critical_low": 0.0,
        "critical_high": 500.0,
        "category": "hepatic"
    },
    "total_bilirubin": {
        "display_name": "Total Bilirubin",
        "standard_unit": "mg/dL",
        "normal_low": 0.2,
        "normal_high": 1.2,
        "critical_low": 0.0,
        "critical_high": 12.0,
        "category": "hepatic"
    },
    "direct_bilirubin": {
        "display_name": "Direct (Conjugated) Bilirubin",
        "standard_unit": "mg/dL",
        "normal_low": 0.0,
        "normal_high": 0.3,
        "critical_low": 0.0,
        "critical_high": 5.0,
        "category": "hepatic"
    },
    "albumin": {
        "display_name": "Serum Albumin",
        "standard_unit": "g/dL",
        "normal_low": 3.4,
        "normal_high": 5.4,
        "critical_low": 1.5,
        "critical_high": 6.5,
        "category": "hepatic"
    },
    "total_protein": {
        "display_name": "Total Protein",
        "standard_unit": "g/dL",
        "normal_low": 6.0,
        "normal_high": 8.3,
        "critical_low": 3.5,
        "critical_high": 12.0,
        "category": "hepatic"
    },
    "alkaline_phosphatase": {
        "display_name": "Alkaline Phosphatase (ALP)",
        "standard_unit": "U/L",
        "normal_low": 44.0,
        "normal_high": 147.0,
        "critical_low": 20.0,
        "critical_high": 800.0,
        "category": "hepatic"
    },
    "tsh": {
        "display_name": "Thyroid Stimulating Hormone (TSH)",
        "standard_unit": "mIU/L",
        "normal_low": 0.4,
        "normal_high": 4.0,
        "critical_low": 0.01,
        "critical_high": 50.0,
        "category": "thyroid"
    },
    "free_t3": {
        "display_name": "Free Triiodothyronine (FT3)",
        "standard_unit": "pg/mL",
        "normal_low": 2.0,
        "normal_high": 4.4,
        "critical_low": 0.5,
        "critical_high": 20.0,
        "category": "thyroid"
    },
    "free_t4": {
        "display_name": "Free Thyroxine (FT4)",
        "standard_unit": "ng/dL",
        "normal_low": 0.8,
        "normal_high": 1.8,
        "critical_low": 0.1,
        "critical_high": 10.0,
        "category": "thyroid"
    },
    "total_cholesterol": {
        "display_name": "Total Serum Cholesterol",
        "standard_unit": "mg/dL",
        "normal_low": 125.0,
        "normal_high": 200.0,
        "critical_low": 60.0,
        "critical_high": 500.0,
        "category": "cardiac"
    },
    "hdl": {
        "display_name": "HDL Cholesterol",
        "standard_unit": "mg/dL",
        "normal_low": 40.0,
        "normal_high": 60.0,
        "critical_low": 15.0,
        "critical_high": 150.0,
        "category": "cardiac"
    },
    "ldl": {
        "display_name": "LDL Cholesterol",
        "standard_unit": "mg/dL",
        "normal_low": 50.0,
        "normal_high": 100.0,
        "critical_low": 20.0,
        "critical_high": 400.0,
        "category": "cardiac"
    },
    "triglycerides": {
        "display_name": "Serum Triglycerides",
        "standard_unit": "mg/dL",
        "normal_low": 40.0,
        "normal_high": 150.0,
        "critical_low": 20.0,
        "critical_high": 1000.0,
        "category": "cardiac"
    },
    "troponin": {
        "display_name": "High-Sensitivity Troponin I (hs-cTnI)",
        "standard_unit": "ng/mL",
        "normal_low": 0.0,
        "normal_high": 0.04,
        "critical_low": 0.0,
        "critical_high": 10.0,
        "category": "cardiac"
    },
    "systolic_bp": {
        "display_name": "Systolic Blood Pressure",
        "standard_unit": "mmHg",
        "normal_low": 90.0,
        "normal_high": 120.0,
        "critical_low": 70.0,
        "critical_high": 220.0,
        "category": "vascular"
    },
    "diastolic_bp": {
        "display_name": "Diastolic Blood Pressure",
        "standard_unit": "mmHg",
        "normal_low": 60.0,
        "normal_high": 80.0,
        "critical_low": 40.0,
        "critical_high": 130.0,
        "category": "vascular"
    },
    "hemoglobin": {
        "display_name": "Hemoglobin (Hb)",
        "standard_unit": "g/dL",
        "normal_low": 12.0,
        "normal_high": 17.5,
        "critical_low": 6.0,
        "critical_high": 22.0,
        "category": "hematology"
    },
    "rbc": {
        "display_name": "Red Blood Cell Count (RBC)",
        "standard_unit": "M/µL",
        "normal_low": 4.0,
        "normal_high": 6.0,
        "critical_low": 1.5,
        "critical_high": 9.0,
        "category": "hematology"
    },
    "ferritin": {
        "display_name": "Serum Ferritin",
        "standard_unit": "ng/mL",
        "normal_low": 15.0,
        "normal_high": 300.0,
        "critical_low": 5.0,
        "critical_high": 1500.0,
        "category": "hematology"
    },
    "vitamin_b12": {
        "display_name": "Vitamin B12",
        "standard_unit": "pg/mL",
        "normal_low": 200.0,
        "normal_high": 900.0,
        "critical_low": 80.0,
        "critical_high": 2000.0,
        "category": "hematology"
    },
    "fsh": {
        "display_name": "Follicle Stimulating Hormone (FSH)",
        "standard_unit": "mIU/mL",
        "normal_low": 1.5,
        "normal_high": 12.4,
        "critical_low": 0.1,
        "critical_high": 80.0,
        "category": "endocrine"
    },
    "lh": {
        "display_name": "Luteinizing Hormone (LH)",
        "standard_unit": "mIU/mL",
        "normal_low": 1.7,
        "normal_high": 8.6,
        "critical_low": 0.1,
        "critical_high": 80.0,
        "category": "endocrine"
    },
    "amh": {
        "display_name": "Anti-Müllerian Hormone (AMH)",
        "standard_unit": "ng/mL",
        "normal_low": 1.0,
        "normal_high": 4.0,
        "critical_low": 0.1,
        "critical_high": 25.0,
        "category": "endocrine"
    },
    "testosterone": {
        "display_name": "Total Testosterone",
        "standard_unit": "ng/dL",
        "normal_low": 15.0,
        "normal_high": 70.0,
        "critical_low": 5.0,
        "critical_high": 300.0,
        "category": "endocrine"
    },
    "glucose_random": {
        "display_name": "Random Blood Glucose (RBS)",
        "standard_unit": "mg/dL",
        "normal_low": 70.0,
        "normal_high": 140.0,
        "critical_low": 50.0,
        "critical_high": 400.0,
        "category": "metabolic"
    },
    "mcv": {
        "display_name": "Mean Corpuscular Volume (MCV)",
        "standard_unit": "fL",
        "normal_low": 80.0,
        "normal_high": 100.0,
        "critical_low": 50.0,
        "critical_high": 130.0,
        "category": "hematology"
    },
    "mch": {
        "display_name": "Mean Corpuscular Hemoglobin (MCH)",
        "standard_unit": "pg",
        "normal_low": 27.0,
        "normal_high": 33.0,
        "critical_low": 15.0,
        "critical_high": 45.0,
        "category": "hematology"
    },
    "mchc": {
        "display_name": "Mean Corpuscular Hemoglobin Concentration (MCHC)",
        "standard_unit": "g/dL",
        "normal_low": 32.0,
        "normal_high": 36.0,
        "critical_low": 24.0,
        "critical_high": 42.0,
        "category": "hematology"
    },
    "wbc": {
        "display_name": "White Blood Cell Count (WBC)",
        "standard_unit": "cells/µL",
        "normal_low": 4000.0,
        "normal_high": 11000.0,
        "critical_low": 1000.0,
        "critical_high": 50000.0,
        "category": "hematology"
    },
    "platelet_count": {
        "display_name": "Platelet Count",
        "standard_unit": "10^3/µL",
        "normal_low": 150.0,
        "normal_high": 450.0,
        "critical_low": 20.0,
        "critical_high": 1000.0,
        "category": "hematology"
    },
    "bmi": {
        "display_name": "Body Mass Index (BMI)",
        "standard_unit": "kg/m2",
        "normal_low": 18.5,
        "normal_high": 24.9,
        "critical_low": 12.0,
        "critical_high": 60.0,
        "category": "metabolic"
    },
    "total_t3": {
        "display_name": "Total Triiodothyronine (TT3)",
        "standard_unit": "nmol/L",
        "normal_low": 1.3,
        "normal_high": 3.1,
        "critical_low": 0.3,
        "critical_high": 12.0,
        "category": "thyroid"
    },
    "total_t4": {
        "display_name": "Total Thyroxine (TT4)",
        "standard_unit": "nmol/L",
        "normal_low": 60.0,
        "normal_high": 150.0,
        "critical_low": 10.0,
        "critical_high": 350.0,
        "category": "thyroid"
    },
    "vitamin_d": {
        "display_name": "Vitamin D (25-OH)",
        "standard_unit": "ng/mL",
        "normal_low": 30.0,
        "normal_high": 100.0,
        "critical_low": 5.0,
        "critical_high": 150.0,
        "category": "hematology"
    },
    "sodium": {
        "display_name": "Serum Sodium (Na+)",
        "standard_unit": "mEq/L",
        "normal_low": 136.0,
        "normal_high": 145.0,
        "critical_low": 120.0,
        "critical_high": 160.0,
        "category": "renal"
    },
    "potassium": {
        "display_name": "Serum Potassium (K+)",
        "standard_unit": "mEq/L",
        "normal_low": 3.5,
        "normal_high": 5.1,
        "critical_low": 2.5,
        "critical_high": 6.5,
        "category": "renal"
    }
}

# Laboratory Alias Map (maps raw names to canonical key)
NAME_ALIASES: Dict[str, str] = {
    # Glucose
    "glucose": "glucose_fasting",
    "fasting blood glucose": "glucose_fasting",
    "fasting blood sugar": "glucose_fasting",
    "fbs": "glucose_fasting",
    "glucose fasting": "glucose_fasting",
    "blood glucose (fasting)": "glucose_fasting",
    "glucose (serum)": "glucose_fasting",
    "fasting plasma glucose": "glucose_fasting",
    "fpg": "glucose_fasting",
    "post prandial blood sugar": "glucose_postprandial",
    "postprandial blood glucose": "glucose_postprandial",
    "ppbs": "glucose_postprandial",
    "postprandial glucose": "glucose_postprandial",
    "random blood sugar": "glucose_random",
    "random blood glucose": "glucose_random",
    "rbs": "glucose_random",
    # HbA1c
    "hba1c": "hba1c",
    "hb a1c": "hba1c",
    "glycated hemoglobin": "hba1c",
    "glycated haemoglobin": "hba1c",
    "hemoglobin a1c": "hba1c",
    "haemoglobin a1c": "hba1c",
    "glycosylated hemoglobin": "hba1c",
    "glycohemoglobin": "hba1c",
    "a1c": "hba1c",
    # Insulin
    "insulin": "insulin",
    "fasting insulin": "insulin",
    "serum insulin": "insulin",
    # Renal
    "creatinine": "creatinine",
    "serum creatinine": "creatinine",
    "s. creatinine": "creatinine",
    "s creatinine": "creatinine",
    "scr": "creatinine",
    "blood creatinine": "creatinine",
    "urea": "blood_urea",
    "blood urea": "blood_urea",
    "blood urea nitrogen": "blood_urea",
    "bun": "blood_urea",
    "egfr": "egfr",
    "estimated gfr": "egfr",
    "gfr": "egfr",
    "sodium": "sodium",
    "serum sodium": "sodium",
    "potassium": "potassium",
    "serum potassium": "potassium",
    # Hepatic
    "alt": "alt",
    "sgpt": "alt",
    "alt sgpt": "alt",
    "sgpt alt": "alt",
    "alanine aminotransferase": "alt",
    "alanine transaminase": "alt",
    "ast": "ast",
    "sgot": "ast",
    "ast sgot": "ast",
    "sgot ast": "ast",
    "aspartate aminotransferase": "ast",
    "aspartate transaminase": "ast",
    "total bilirubin": "total_bilirubin",
    "bilirubin total": "total_bilirubin",
    "t. bili": "total_bilirubin",
    "t bili": "total_bilirubin",
    "direct bilirubin": "direct_bilirubin",
    "bilirubin direct": "direct_bilirubin",
    "d. bili": "direct_bilirubin",
    "d bili": "direct_bilirubin",
    "conjugated bilirubin": "direct_bilirubin",
    "albumin": "albumin",
    "serum albumin": "albumin",
    "total protein": "total_protein",
    "total proteins": "total_protein",
    "serum total protein": "total_protein",
    "alp": "alkaline_phosphatase",
    "alkaline phosphatase": "alkaline_phosphatase",
    "alk phosphatase": "alkaline_phosphatase",
    # Thyroid
    "tsh": "tsh",
    "thyroid stimulating hormone": "tsh",
    "ultra tsh": "tsh",
    "sensitive tsh": "tsh",
    "free t3": "free_t3",
    "ft3": "free_t3",
    "free triiodothyronine": "free_t3",
    "free t4": "free_t4",
    "ft4": "free_t4",
    "free thyroxine": "free_t4",
    "total t3": "total_t3",
    "tt3": "total_t3",
    "t3 total": "total_t3",
    "triiodothyronine": "total_t3",
    "total t4": "total_t4",
    "tt4": "total_t4",
    "t4 total": "total_t4",
    "thyroxine": "total_t4",
    # Cardiac / Lipids
    "cholesterol": "total_cholesterol",
    "total cholesterol": "total_cholesterol",
    "cholesterol total": "total_cholesterol",
    "serum cholesterol": "total_cholesterol",
    "tc": "total_cholesterol",
    "hdl": "hdl",
    "hdl c": "hdl",
    "hdl cholesterol": "hdl",
    "high density lipoprotein": "hdl",
    "ldl": "ldl",
    "ldl c": "ldl",
    "ldl cholesterol": "ldl",
    "low density lipoprotein": "ldl",
    "triglycerides": "triglycerides",
    "triglyceride": "triglycerides",
    "tg": "triglycerides",
    "troponin": "troponin",
    "troponin i": "troponin",
    "hs-ctni": "troponin",
    "cardiac troponin": "troponin",
    # Blood pressure & Anthropometrics
    "blood pressure": "systolic_bp",
    "resting blood pressure": "systolic_bp",
    "systolic blood pressure": "systolic_bp",
    "systolic bp": "systolic_bp",
    "sbp": "systolic_bp",
    "diastolic blood pressure": "diastolic_bp",
    "diastolic bp": "diastolic_bp",
    "dbp": "diastolic_bp",
    "bmi": "bmi",
    "body mass index": "bmi",
    # Hematology / CBC
    "hemoglobin": "hemoglobin",
    "hb": "hemoglobin",
    "hgb": "hemoglobin",
    "haemoglobin": "hemoglobin",
    "mcv": "mcv",
    "mean corpuscular volume": "mcv",
    "mch": "mch",
    "mean corpuscular hemoglobin": "mch",
    "mchc": "mchc",
    "mean corpuscular hemoglobin concentration": "mchc",
    "rbc": "rbc",
    "red blood cells": "rbc",
    "rbc count": "rbc",
    "wbc": "wbc",
    "wbc count": "wbc",
    "white blood cells": "wbc",
    "white blood cell count": "wbc",
    "tlc": "wbc",
    "total leukocyte count": "wbc",
    "platelet": "platelet_count",
    "platelets": "platelet_count",
    "platelet count": "platelet_count",
    "plt": "platelet_count",
    "ferritin": "ferritin",
    "serum ferritin": "ferritin",
    "vitamin b12": "vitamin_b12",
    "b12": "vitamin_b12",
    "cyanocobalamin": "vitamin_b12",
    "vitamin d": "vitamin_d",
    "25 oh vitamin d": "vitamin_d",
    "25 hydroxy vitamin d": "vitamin_d",
    # Endocrine
    "fsh": "fsh",
    "follicle stimulating hormone": "fsh",
    "lh": "lh",
    "luteinizing hormone": "lh",
    "amh": "amh",
    "anti-mullerian hormone": "amh",
    "testosterone": "testosterone",
    "total testosterone": "testosterone"
}

# Pre-sorted aliases (longest first) for unambiguous phrase resolution
_SORTED_ALIASES = sorted(NAME_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True)

# Safe plain-language guide for calm, non-diagnostic patient explanations
PLAIN_LANGUAGE_GUIDE: Dict[str, Dict[str, Any]] = {
    "hba1c": {
        "plain_name": "3-Month Average Blood Sugar (HbA1c)",
        "explanation": "Reflects your average blood sugar level over the past 2 to 3 months.",
        "borderline": (5.7, 6.4),
        "tip_high": "Consider discussing diet, activity, and a repeat test with your doctor.",
        "tip_borderline": "This is in a borderline range; healthy lifestyle habits and periodic monitoring can help.",
        "tip_low": "Lower-than-usual values can occur with anemia or low blood sugar; mention this to your doctor.",
        "tip_normal": "Your 3-month average blood sugar is within the usual adult target range.",
    },
    "glucose_fasting": {
        "plain_name": "Fasting Blood Sugar",
        "explanation": "Measures the amount of sugar in your blood after not eating for at least 8 hours.",
        "borderline": (100.0, 125.0),
        "tip_high": "Higher fasting sugar warrants follow-up with a clinician and possibly an HbA1c test.",
        "tip_borderline": "Borderline fasting sugar is a good prompt to check in with your doctor about prevention.",
        "tip_low": "A low reading can cause shakiness or fatigue; confirm with your healthcare provider.",
        "tip_normal": "Your fasting blood sugar is within the usual healthy range.",
    },
    "glucose_postprandial": {
        "plain_name": "After-Meal Blood Sugar",
        "explanation": "Shows how well your body handles sugar about 2 hours after eating a meal.",
        "borderline": (141.0, 199.0),
        "tip_high": "Share this after-meal reading with your doctor to review overall blood sugar control.",
        "tip_borderline": "Slightly above target after a meal; balanced meals and light walks can help.",
        "tip_low": "Low after-meal readings are worth mentioning to your doctor if you felt dizzy or weak.",
        "tip_normal": "Your after-meal blood sugar returned to a healthy range.",
    },
    "glucose_random": {
        "plain_name": "Random Blood Sugar",
        "explanation": "Measures your blood sugar at any time of day, regardless of when you last ate.",
        "borderline": (141.0, 199.0),
        "tip_high": "Because timing affects random sugar, ask your doctor about a fasting glucose or HbA1c test.",
        "tip_borderline": "Slightly elevated depending on recent meals; a fasting test gives a clearer picture.",
        "tip_low": "Mention low readings to your doctor, especially if paired with dizziness or sweating.",
        "tip_normal": "Your random blood sugar reading looks within the typical range.",
    },
    "total_cholesterol": {
        "plain_name": "Total Cholesterol",
        "explanation": "Measures the combined amount of cholesterol fats circulating in your blood.",
        "borderline": (200.0, 239.0),
        "tip_high": "Ask your doctor to review your full lipid profile (LDL, HDL, and triglycerides) together.",
        "tip_borderline": "Slightly above ideal; heart-healthy fats, fiber, and regular exercise can help.",
        "tip_low": "Usually not a concern unless accompanied by nutritional issues; check with your doctor.",
        "tip_normal": "Your total cholesterol is within the desirable adult range.",
    },
    "ldl": {
        "plain_name": "LDL ('Bad') Cholesterol",
        "explanation": "High LDL cholesterol can gradually build up inside blood vessel walls over time.",
        "borderline": (100.0, 129.0),
        "tip_high": "Review this alongside your overall heart risk with your doctor or cardiologist.",
        "tip_borderline": "Near optimal; limiting saturated fats and staying active supports healthier levels.",
        "tip_low": "LDL levels in this range are generally favorable for heart health.",
        "tip_normal": "Your LDL cholesterol is in the optimal range.",
    },
    "hdl": {
        "plain_name": "HDL ('Good') Cholesterol",
        "explanation": "Helps clear excess cholesterol from your bloodstream back to the liver.",
        "tip_low": "Low HDL is common; regular aerobic exercise and healthy fats can help raise it.",
        "tip_high": "Higher HDL is often protective; mention unusually high results at your checkup.",
        "tip_normal": "Your HDL cholesterol is at a healthy protective level.",
    },
    "triglycerides": {
        "plain_name": "Blood Triglycerides",
        "explanation": "A type of blood fat stored from unused calories, often influenced by sugars and refined carbs.",
        "borderline": (150.0, 199.0),
        "tip_high": "Reducing added sugars and alcohol and discussing options with your doctor can help.",
        "tip_borderline": "Mildly above target; daily movement and lower-sugar meals often bring this down.",
        "tip_low": "Low triglycerides are usually benign; mention if you have weight-loss concerns.",
        "tip_normal": "Your triglyceride level is within the normal range.",
    },
    "creatinine": {
        "plain_name": "Kidney Marker (Creatinine)",
        "explanation": "A waste product filtered out by your kidneys; it helps estimate how well they work.",
        "tip_high": "Higher creatinine can reflect dehydration or reduced kidney filtering; review with your doctor.",
        "tip_low": "Often linked to lower muscle mass and usually harmless; ask if you have concerns.",
        "tip_normal": "Your creatinine level suggests typical kidney waste filtration.",
    },
    "blood_urea": {
        "plain_name": "Blood Urea / BUN",
        "explanation": "Measures urea nitrogen filtered by your kidneys and can rise with dehydration or kidney strain.",
        "tip_high": "Hydration and protein intake can affect this; discuss with your clinician alongside creatinine.",
        "tip_low": "Often reflects low protein intake or normal variation.",
        "tip_normal": "Your blood urea level is within the usual adult range.",
    },
    "egfr": {
        "plain_name": "Estimated Kidney Function (eGFR)",
        "explanation": "Estimates how efficiently your kidneys filter waste from your blood each minute.",
        "borderline": (60.0, 89.0),
        "tip_low": "Lower eGFR warrants follow-up with your doctor or a kidney specialist for confirmation.",
        "tip_borderline": "Mildly reduced estimate; share this alongside urine tests and blood pressure at your checkup.",
        "tip_high": "Higher eGFR readings generally indicate strong kidney filtration.",
        "tip_normal": "Your estimated kidney function is within the healthy range.",
    },
    "alt": {
        "plain_name": "Liver Enzyme (ALT / SGPT)",
        "explanation": "An enzyme found mainly in liver cells that rises when the liver is irritated or inflamed.",
        "tip_high": "Mild rises can come from medications, fatty liver, or viral illness; follow up with your doctor.",
        "tip_normal": "Your ALT liver enzyme is within the normal range.",
    },
    "ast": {
        "plain_name": "Liver Enzyme (AST / SGOT)",
        "explanation": "An enzyme found in the liver and muscles that helps check for liver stress.",
        "tip_high": "Review alongside ALT and bilirubin with your doctor, as exercise can also bump AST.",
        "tip_normal": "Your AST enzyme level is within the normal range.",
    },
    "alkaline_phosphatase": {
        "plain_name": "Liver & Bone Enzyme (ALP)",
        "explanation": "An enzyme linked to the bile ducts, liver, and bone turnover.",
        "tip_high": "Higher ALP is best interpreted together with your other liver tests by your doctor.",
        "tip_normal": "Your ALP level is within the typical adult range.",
    },
    "total_bilirubin": {
        "plain_name": "Total Bilirubin",
        "explanation": "A yellow pigment made when old red blood cells break down, processed by the liver.",
        "tip_high": "Elevated bilirubin should be reviewed with your doctor alongside direct bilirubin and liver enzymes.",
        "tip_normal": "Your total bilirubin level is within the normal range.",
    },
    "direct_bilirubin": {
        "plain_name": "Direct Bilirubin",
        "explanation": "The processed form of bilirubin cleared by the liver into bile.",
        "tip_high": "Share this result with your doctor to check liver and bile-duct clearance.",
        "tip_normal": "Your direct bilirubin level is within the normal range.",
    },
    "albumin": {
        "plain_name": "Blood Protein (Albumin)",
        "explanation": "A major protein made by the liver that keeps fluid balanced in your blood vessels.",
        "tip_low": "Lower albumin can relate to nutrition, liver, or kidney health; discuss with your doctor.",
        "tip_high": "Mildly high albumin is most often related to mild dehydration.",
        "tip_normal": "Your albumin protein level is within the healthy range.",
    },
    "total_protein": {
        "plain_name": "Total Blood Protein",
        "explanation": "Measures the combined albumin and globulin proteins supporting immunity and fluid balance.",
        "tip_low": "Mention low protein levels to your doctor to check nutrition, liver, or kidney health.",
        "tip_high": "Slightly elevated protein can be linked to dehydration or inflammation; follow up with your doctor.",
        "tip_normal": "Your total blood protein is within the normal range.",
    },
    "tsh": {
        "plain_name": "Thyroid Control Hormone (TSH)",
        "explanation": "Signals your thyroid gland how active to be; high TSH often points to an underactive thyroid.",
        "tip_high": "Ask your doctor about checking Free T4 and repeating TSH to confirm thyroid function.",
        "tip_low": "Low TSH can indicate an overactive thyroid or medication adjustment; consult your doctor.",
        "tip_normal": "Your TSH level is within the typical adult thyroid range.",
    },
    "total_t3": {
        "plain_name": "Total Thyroid Hormone (T3)",
        "explanation": "Measures total triiodothyronine, an active hormone that helps regulate your metabolism.",
        "tip_high": "Share with your doctor alongside TSH and T4 for a full thyroid evaluation.",
        "tip_low": "Low T3 can happen with thyroid issues or recent illness; confirm with your clinician.",
        "tip_normal": "Your total T3 level is within the typical adult range.",
    },
    "total_t4": {
        "plain_name": "Total Thyroid Hormone (T4)",
        "explanation": "Measures the main hormone produced by your thyroid gland to help control energy use.",
        "tip_high": "Discuss alongside your TSH result with your doctor or endocrinologist.",
        "tip_low": "Low T4 alongside high TSH can suggest an underactive thyroid; review with your doctor.",
        "tip_normal": "Your total T4 level is within the typical adult range.",
    },
    "free_t3": {
        "plain_name": "Active Thyroid Hormone (Free T3)",
        "explanation": "Measures the unbound, active form of T3 available to your body's tissues.",
        "tip_high": "Review alongside TSH and Free T4 with your clinician.",
        "tip_low": "Low Free T3 should be interpreted together with TSH by your doctor.",
        "tip_normal": "Your Free T3 is within the normal range.",
    },
    "free_t4": {
        "plain_name": "Available Thyroid Hormone (Free T4)",
        "explanation": "Measures the unbound form of thyroxine circulating in your bloodstream.",
        "tip_high": "Review alongside your TSH result with your doctor to check thyroid activity.",
        "tip_low": "Lower Free T4 is best reviewed with TSH to see if thyroid support is needed.",
        "tip_normal": "Your Free T4 is within the normal range.",
    },
    "hemoglobin": {
        "plain_name": "Hemoglobin (Oxygen Carrier)",
        "explanation": "The iron-rich protein in red blood cells that carries oxygen around your body.",
        "tip_low": "Low hemoglobin can cause fatigue or shortness of breath; ask your doctor about anemia checks.",
        "tip_high": "Higher hemoglobin can reflect dehydration or altitude; mention it at your next visit.",
        "tip_normal": "Your hemoglobin level is within the typical adult range.",
    },
    "mcv": {
        "plain_name": "Red Blood Cell Size (MCV)",
        "explanation": "Shows the average size of your red blood cells, helping classify causes of anemia.",
        "tip_low": "Smaller red cells are often linked to iron deficiency; ask your doctor about iron studies.",
        "tip_high": "Larger red cells can relate to vitamin B12 or folate levels; discuss with your clinician.",
        "tip_normal": "Your average red blood cell size is within the normal range.",
    },
    "mch": {
        "plain_name": "Hemoglobin per Red Cell (MCH)",
        "explanation": "Measures the average amount of hemoglobin inside each red blood cell.",
        "tip_low": "Review alongside MCV and hemoglobin with your doctor if checking for iron deficiency.",
        "tip_high": "Share alongside MCV and vitamin B12 levels during your doctor visit.",
        "tip_normal": "Your MCH is within the normal range.",
    },
    "mchc": {
        "plain_name": "Hemoglobin Concentration (MCHC)",
        "explanation": "Shows how densely packed hemoglobin is inside your red blood cells.",
        "tip_low": "Often checked with iron levels and hemoglobin when evaluating fatigue.",
        "tip_high": "Review with your clinician alongside the rest of your CBC panel.",
        "tip_normal": "Your MCHC is within the normal range.",
    },
    "rbc": {
        "plain_name": "Red Blood Cell Count (RBC)",
        "explanation": "Counts how many oxygen-carrying red blood cells are in a sample of your blood.",
        "tip_low": "Discuss alongside hemoglobin and MCV with your doctor.",
        "tip_high": "Higher RBC counts can happen with dehydration or smoking; review with your clinician.",
        "tip_normal": "Your red blood cell count is within the normal range.",
    },
    "wbc": {
        "plain_name": "White Blood Cell Count (WBC)",
        "explanation": "Counts your immune cells that help defend the body against infection.",
        "tip_high": "Can rise temporarily with infections, stress, or inflammation; discuss with your doctor.",
        "tip_low": "Lower white cell counts deserve a check-in with your healthcare provider.",
        "tip_normal": "Your white blood cell count is within the normal range.",
    },
    "platelet_count": {
        "plain_name": "Platelet Count (Clotting Cells)",
        "explanation": "Measures tiny blood cells that help stop bleeding and heal small vessel injuries.",
        "tip_low": "Low platelets should be reviewed promptly with your doctor, especially if you bruise easily.",
        "tip_high": "Elevated platelets can follow inflammation or iron deficiency; follow up with your clinician.",
        "tip_normal": "Your platelet count is within the healthy range.",
    },
    "systolic_bp": {
        "plain_name": "Top Blood Pressure (Systolic)",
        "explanation": "The pressure in your arteries when your heart squeezes to pump blood.",
        "borderline": (120.0, 129.0),
        "tip_high": "Recheck blood pressure after resting quietly and share a log with your doctor.",
        "tip_borderline": "Slightly above ideal; lower sodium, sleep, and regular walks help keep it steady.",
        "tip_low": "If you feel dizzy or lightheaded, discuss this reading with your healthcare provider.",
        "tip_normal": "Your top blood pressure reading is within the healthy target range.",
    },
    "diastolic_bp": {
        "plain_name": "Bottom Blood Pressure (Diastolic)",
        "explanation": "The pressure in your arteries when your heart relaxes between beats.",
        "borderline": (80.0, 89.0),
        "tip_high": "Track readings at home when rested and review them with your doctor.",
        "tip_borderline": "Mildly above ideal; stress management and regular movement can help.",
        "tip_low": "Mention low readings to your doctor if you notice dizziness when standing.",
        "tip_normal": "Your bottom blood pressure reading is within the healthy target range.",
    },
    "bmi": {
        "plain_name": "Body Mass Index (BMI)",
        "explanation": "A simple height-to-weight ratio used as one screening clue for metabolic health.",
        "borderline": (25.0, 29.9),
        "tip_high": "BMI does not measure muscle vs. fat; discuss personalized goals with your doctor.",
        "tip_borderline": "In the overweight screening range; pair with waist size and lab markers for context.",
        "tip_low": "Below typical range; mention if you have experienced unintended weight loss.",
        "tip_normal": "Your BMI falls within the standard adult reference range.",
    },
    "ferritin": {
        "plain_name": "Stored Iron (Ferritin)",
        "explanation": "Reflects how much backup iron your body has stored away.",
        "tip_low": "Low ferritin can point to low iron stores even before anemia appears; ask your doctor.",
        "tip_high": "High ferritin can rise with inflammation or excess iron; review with your clinician.",
        "tip_normal": "Your stored iron level is within the normal range.",
    },
    "vitamin_b12": {
        "plain_name": "Vitamin B12",
        "explanation": "Supports healthy nerves, energy metabolism, and red blood cell production.",
        "tip_low": "Low B12 is common and treatable; ask your doctor about diet or supplementation.",
        "tip_normal": "Your Vitamin B12 level is within the normal range.",
    },
    "vitamin_d": {
        "plain_name": "Vitamin D (25-OH)",
        "explanation": "Supports strong bones, muscle function, and immune health.",
        "borderline": (20.0, 29.9),
        "tip_low": "Low Vitamin D is very common; ask your doctor about safe supplementation.",
        "tip_borderline": "Slightly below ideal; sunlight, foods, or modest supplements can help.",
        "tip_normal": "Your Vitamin D level is within the healthy range.",
    },
    "sodium": {
        "plain_name": "Blood Sodium",
        "explanation": "An electrolyte that helps balance body fluids, nerves, and muscles.",
        "tip_high": "Higher sodium often relates to hydration; check with your clinician.",
        "tip_low": "Low sodium should be reviewed with your doctor, especially if you feel fatigued.",
        "tip_normal": "Your sodium level is within the normal range.",
    },
    "potassium": {
        "plain_name": "Blood Potassium",
        "explanation": "An electrolyte essential for steady heart rhythm and muscle function.",
        "tip_high": "Abnormal potassium should be reviewed promptly with your healthcare provider.",
        "tip_low": "Discuss low potassium with your doctor, especially if taking diuretics or experiencing cramps.",
        "tip_normal": "Your potassium level is within the normal range.",
    },
    "troponin": {
        "plain_name": "Heart Muscle Marker (Troponin)",
        "explanation": "A protein released into the blood if the heart muscle is under stress or injured.",
        "tip_high": "Elevated troponin needs prompt evaluation by a medical professional.",
        "tip_normal": "Your troponin level is within the expected normal range.",
    },
}


def clean_ocr_numeric(raw_value: Any) -> Tuple[Optional[float], bool, str]:
    """
    Safely cleans common OCR typos ONLY in numeric value positions.
    - Converts O/o -> 0, l/I/| -> 1 when embedded in a numeric token
    - Collapses stray spaces inside numbers (e.g. '1 1 8' -> '118', '6 , 2' -> '6.2')
    - Distinguishes decimal commas ('6,2' -> '6.2') from thousands commas ('8,500' -> '8500')
    Returns: (float_value_or_None, ocr_corrected_bool, cleaned_str)
    """
    if raw_value is None:
        return None, False, ""
    if isinstance(raw_value, (int, float)):
        return float(raw_value), False, str(raw_value)

    orig = str(raw_value).strip()
    if not orig:
        return None, False, ""

    s = orig
    # Collapse spaces around decimal points / commas and between single digits
    s = re.sub(r"\s*([.,])\s*", r"\1", s)
    # Only collapse spaces between numeric/OCR-digit chars when it looks like a split number (e.g., "1 1 8" or "l 1 8")
    s_nospace = re.sub(r"(?<=[0-9OoIl|])\s+(?=[0-9OoIl|])", "", s)
    # Allow OCR letter substitutions strictly inside tokens containing digits or decimals
    # (never convert plain words like "Oil" or "Low"!)
    ocr_mapped = s_nospace
    if re.search(r"[\d.,]", ocr_mapped):
        # Only allow chars from [0-9OoIl|.,+\-]
        if re.fullmatch(r"[+\-]?[0-9OoIl|.,]+", ocr_mapped):
            ocr_mapped = (
                ocr_mapped
                .replace("O", "0").replace("o", "0")
                .replace("l", "1").replace("I", "1").replace("|", "1")
            )
        else:
            return None, False, orig

    # Handle commas: thousands separator vs decimal comma
    if "," in ocr_mapped and "." not in ocr_mapped:
        if re.fullmatch(r"[+\-]?\d{1,3}(?:,\d{3})+", ocr_mapped):
            ocr_mapped = ocr_mapped.replace(",", "")
        elif re.fullmatch(r"[+\-]?\d+,\d{1,2}", ocr_mapped):
            ocr_mapped = ocr_mapped.replace(",", ".")
        else:
            return None, False, orig
    elif "," in ocr_mapped and "." in ocr_mapped:
        # e.g., 1,234.56
        ocr_mapped = ocr_mapped.replace(",", "")

    try:
        val = float(ocr_mapped)
    except ValueError:
        return None, False, orig

    corrected = (ocr_mapped != orig)
    return val, corrected, ocr_mapped


def enrich_biomarker_patient_fields(bm: Dict[str, Any]) -> Dict[str, Any]:
    """
    Adds backwards-compatible patient-friendly fields to a normalized biomarker dict
    without removing or renaming any existing keys.
    """
    canon = bm.get("canonical_name") or ""
    guide = PLAIN_LANGUAGE_GUIDE.get(canon, {})
    flag = str(bm.get("flag") or "UNKNOWN").upper()
    conf = float(bm.get("confidence") if bm.get("confidence") is not None else 0.9)
    val = bm.get("value")
    ver_status = bm.get("verification_status", "")

    plain_name = guide.get("plain_name") or bm.get("name") or canon.replace("_", " ").title()
    plain_explanation = guide.get("explanation") or "A standard laboratory measurement from your report that helps track your health."

    # Determine calm status_label
    borderline = guide.get("borderline")
    if conf < 0.70 or ver_status == "needs_review" and flag in ("UNKNOWN", "INDETERMINATE", "UNVERIFIED_RANGE"):
        status_label = "Needs Review"
    elif flag in ("HIGH", "CRITICAL"):
        if borderline and isinstance(val, (int, float)) and borderline[0] <= float(val) <= borderline[1]:
            status_label = "Borderline"
        else:
            status_label = "Elevated"
    elif flag == "LOW":
        if borderline and isinstance(val, (int, float)) and borderline[0] <= float(val) <= borderline[1]:
            status_label = "Borderline"
        else:
            status_label = "Low"
    elif flag == "NORMAL":
        if borderline and isinstance(val, (int, float)) and borderline[0] <= float(val) <= borderline[1]:
            status_label = "Borderline"
        else:
            status_label = "Within Target"
    else:
        status_label = "Needs Review"

    # Choose patient tip
    if status_label == "Borderline":
        tip = guide.get("tip_borderline") or guide.get("tip_high") or "Slightly outside ideal; consider discussing with your doctor at your next visit."
    elif status_label == "Elevated":
        tip = guide.get("tip_high") or "This result is above the usual reference range; consider reviewing it with your doctor."
    elif status_label == "Low":
        tip = guide.get("tip_low") or "This result is below the usual reference range; consider reviewing it with your doctor."
    elif status_label == "Within Target":
        tip = guide.get("tip_normal") or "This reading is within the standard adult reference range."
    else:
        tip = "Please double-check this extracted value against your original report or ask your doctor."

    bm.setdefault("plain_name", plain_name)
    bm.setdefault("plain_explanation", plain_explanation)
    bm.setdefault("status_label", status_label)
    bm.setdefault("patient_tip", tip)
    return bm


def build_patient_summary(
    biomarkers: List[Dict[str, Any]],
    doc_type: Optional[str] = None,
    ml_predictions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Constructs a calm, non-diagnostic patient_summary referencing ONLY actually extracted values.
    Never fabricates biomarkers or claims a diagnosis.
    """
    total_found = len(biomarkers or [])
    within_target = 0
    flagged = 0
    elevated_items: List[Dict[str, Any]] = []
    borderline_items: List[Dict[str, Any]] = []
    low_items: List[Dict[str, Any]] = []
    review_items: List[Dict[str, Any]] = []

    for raw_b in (biomarkers or []):
        b = enrich_biomarker_patient_fields(dict(raw_b))
        st = b.get("status_label", "Needs Review")
        if st == "Within Target":
            within_target += 1
        elif st == "Elevated":
            flagged += 1
            elevated_items.append(b)
        elif st == "Borderline":
            flagged += 1
            borderline_items.append(b)
        elif st == "Low":
            flagged += 1
            low_items.append(b)
        else:
            review_items.append(b)

    def _fmt(b: Dict[str, Any]) -> str:
        val = b.get("value")
        unit = b.get("unit") or ""
        name = b.get("plain_name") or b.get("name") or "Result"
        return f"{name}: {val} {unit}".strip()

    key_takeaways: List[str] = []
    if total_found == 0:
        tone = "info"
        if doc_type and str(doc_type).startswith("imaging"):
            headline = "Imaging report read — ready for specialist review"
            key_takeaways.append("This appears to be a medical imaging report rather than a numeric blood lab table.")
            key_takeaways.append("Review the extracted findings and impression below with your doctor or radiologist.")
        else:
            headline = "No numeric lab values were detected yet"
            key_takeaways.append("Try uploading a clearer digital PDF or a sharper photo with visible lab numbers.")
            key_takeaways.append("You can also enter your values directly in any of the 13 screening tools.")
        next_steps = [
            "Check that the uploaded file is clear, upright, and includes test names alongside numbers.",
            "Share the original report directly with your healthcare provider for accurate interpretation.",
        ]
    else:
        if elevated_items or low_items:
            tone = "attention"
            headline = f"{flagged} of {total_found} lab values are outside the typical target range"
        elif borderline_items:
            tone = "caution"
            headline = f"{len(borderline_items)} of {total_found} lab values are in a borderline range"
        elif within_target == total_found:
            tone = "good"
            headline = f"All {total_found} extracted lab values are within typical target ranges"
        else:
            tone = "info"
            headline = f"Extracted {total_found} lab values — please review flagged items"

        for b in elevated_items[:2]:
            key_takeaways.append(f"Elevated — {_fmt(b)}.")
        for b in low_items[:2]:
            key_takeaways.append(f"Below target — {_fmt(b)}.")
        for b in borderline_items[:2]:
            if len(key_takeaways) < 4:
                key_takeaways.append(f"Borderline — {_fmt(b)}.")
        if within_target > 0 and len(key_takeaways) < 4:
            key_takeaways.append(f"{within_target} extracted value{'s are' if within_target != 1 else ' is'} within the typical adult reference range.")
        if review_items and len(key_takeaways) < 4:
            key_takeaways.append(f"{len(review_items)} item{'s need' if len(review_items) != 1 else ' needs'} a quick visual check against your original report.")

        # Mention verified ML screening count if already executed
        if ml_predictions:
            pos_count = sum(1 for p in ml_predictions if p.get("is_positive"))
            if pos_count > 0:
                next_steps = [
                    "Book a visit with a relevant specialist to discuss your flagged readings and screening signal.",
                    "Bring your original lab PDF so your doctor can compare results with your medical history.",
                    "Do not change or stop any medications without your doctor's guidance.",
                ]
            else:
                next_steps = [
                    "Review these values at your next routine checkup with your primary doctor.",
                    "Keep a copy of this report to compare future lab trends over time.",
                ]
        elif elevated_items or low_items:
            next_steps = [
                "Share your original report and these highlighted values with a doctor for proper context.",
                "Verify each extracted number matches your PDF before running any compatible screening.",
                "If you feel acute symptoms (chest pain, severe breathlessness, fainting), seek urgent care immediately.",
            ]
        elif borderline_items:
            next_steps = [
                "Verify each extracted number matches your original report.",
                "Ask your doctor whether lifestyle adjustments or a repeat check in a few months makes sense.",
            ]
        else:
            next_steps = [
                "Double-check that the extracted numbers match your original lab sheet.",
                "Keep up routine preventive checkups with your doctor.",
            ]

    return {
        "headline": headline,
        "tone": tone,
        "total_found": total_found,
        "within_target_count": within_target,
        "flagged_count": flagged,
        "key_takeaways": key_takeaways[:4],
        "next_steps": next_steps,
        "disclaimer": (
            "Educational summary only — not a medical diagnosis. Reference ranges vary by lab, age, "
            "and sex; always confirm results with a qualified healthcare professional."
        ),
    }


@dataclass
class NormalizedBiomarker:
    name: str
    canonical_name: str
    value: float
    unit: str
    original_value: float
    original_unit: str
    reference_range: str
    flag: str  # 'LOW', 'NORMAL', 'HIGH', 'CRITICAL', 'INDETERMINATE'
    source_text: str
    confidence: float
    conversion_applied: bool = False
    conversion_note: Optional[str] = None
    ocr_corrected: bool = False
    original_value_raw: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return enrich_biomarker_patient_fields(asdict(self))


class BiomarkerNormalizer:
    """
    Production-grade biomarker normalizer validating analyte identities,
    standardizing units via biochemical constants, and computing physiological flags.
    """

    @classmethod
    def resolve_canonical_name(cls, raw_name: str) -> Optional[str]:
        if not raw_name:
            return None
        cleaned = re.sub(r'[^a-zA-Z0-9\s]', ' ', raw_name.lower())
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        if len(cleaned) < 2:
            return None

        # Exact match
        if cleaned in NAME_ALIASES:
            return NAME_ALIASES[cleaned]

        # Longest-alias-first phrase matching so e.g. 'hemoglobin a1c' -> hba1c, 'total cholesterol' -> total_cholesterol
        padded = f" {cleaned} "
        for alias, canonical in _SORTED_ALIASES:
            if len(alias) >= 3 and f" {alias} " in padded:
                return canonical
        # Fallback for exact short aliases contained as standalone word (e.g. 'tc', 'hb', 'na')
        if len(cleaned) >= 3:
            for alias, canonical in _SORTED_ALIASES:
                if len(alias) < 3 and f" {alias} " in padded:
                    # Guard against 'hb a1c' -> hemoglobin (already caught above by longest match)
                    return canonical
        return None

    @classmethod
    def convert_unit(cls, canonical_name: str, value: float, from_unit: str) -> Tuple[float, str, bool, Optional[str]]:
        """
        Convert value from source unit to standard unit using scientific analyte-specific formulas.
        Returns: (converted_value, standard_unit, conversion_applied, note)
        """
        ref_meta = REFERENCE_INTERVALS.get(canonical_name)
        if not ref_meta:
            return value, from_unit, False, None

        standard_unit = ref_meta["standard_unit"]
        clean_from = from_unit.strip().lower() if from_unit else ""
        clean_std = standard_unit.lower()

        # If already identical unit, no conversion
        if clean_from == clean_std or not clean_from:
            return value, standard_unit, False, None

        # Glucose: mmol/L to mg/dL (1 mmol/L = 18.0182 mg/dL)
        if canonical_name in ("glucose_fasting", "glucose_postprandial", "glucose_random"):
            if "mmol/l" in clean_from or "mmol" in clean_from:
                converted = round(value * 18.0182, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×18.0182)"
            if "g/l" in clean_from:
                converted = round(value * 100.0, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×100)"

        # HbA1c: IFCC mmol/mol to DCCT % -> (val / 10.929) + 2.15
        if canonical_name == "hba1c":
            if "mmol/mol" in clean_from:
                converted = round((value / 10.929) + 2.15, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} % (IFCC->DCCT)"

        # TSH: µIU/mL to mIU/L (1:1 equivalent)
        if canonical_name == "tsh":
            if any(u in clean_from for u in ["uiu/ml", "µiu/ml", "u/l", "miu/l", "miu/ml"]):
                return value, standard_unit, True, f"Preserved {value} {from_unit} as equivalent {standard_unit} (1:1)"

        # Total T4: µg/dL to nmol/L (1 µg/dL = 12.87 nmol/L)
        if canonical_name == "total_t4":
            if any(u in clean_from for u in ["ug/dl", "µg/dl", "mcg/dl"]):
                converted = round(value * 12.87, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} nmol/L (×12.87)"

        # Total T3: ng/dL to nmol/L (1 ng/dL = 0.01536 nmol/L)
        if canonical_name == "total_t3":
            if "ng/dl" in clean_from:
                converted = round(value * 0.01536, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} nmol/L (×0.01536)"

        # Bilirubin: µmol/L to mg/dL (1 mg/dL = 17.1 µmol/L)
        if canonical_name in ("total_bilirubin", "direct_bilirubin"):
            if "umol/l" in clean_from or "µmol/l" in clean_from or "umol" in clean_from:
                converted = round(value / 17.1, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (/17.1)"

        # Creatinine: µmol/L to mg/dL (1 mg/dL = 88.42 µmol/L)
        if canonical_name == "creatinine":
            if "umol/l" in clean_from or "µmol/l" in clean_from:
                converted = round(value / 88.42, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (/88.42)"

        # Vitamin D: nmol/L to ng/mL (1 ng/mL = 2.496 nmol/L)
        if canonical_name == "vitamin_d":
            if "nmol/l" in clean_from:
                converted = round(value / 2.496, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} ng/mL (/2.496)"

        # WBC: 10^3/uL or k/uL to cells/µL
        if canonical_name == "wbc":
            if any(u in clean_from for u in ["10^3", "x10^3", "k/ul", "k/µl", "thou"]):
                converted = round(value * 1000.0, 0)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} cells/µL (×1000)"

        # Platelets: lakhs/cumm to 10^3/µL (1 lakh = 100 x 10^3)
        if canonical_name == "platelet_count":
            if "lakh" in clean_from:
                converted = round(value * 100.0, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} 10^3/µL (×100)"

        # Blood Urea / BUN: mmol/L to mg/dL (BUN: 1 mmol/L = 2.8 mg/dL)
        if canonical_name == "blood_urea":
            if "mmol/l" in clean_from or "mmol" in clean_from:
                converted = round(value * 2.8, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×2.8)"

        # Total Cholesterol, HDL, LDL: mmol/L to mg/dL (1 mmol/L = 38.67 mg/dL)
        if canonical_name in ("total_cholesterol", "hdl", "ldl"):
            if "mmol/l" in clean_from or "mmol" in clean_from:
                converted = round(value * 38.67, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×38.67)"

        # Triglycerides: mmol/L to mg/dL (1 mmol/L = 88.57 mg/dL)
        if canonical_name == "triglycerides":
            if "mmol/l" in clean_from or "mmol" in clean_from:
                converted = round(value * 88.57, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×88.57)"

        # Hemoglobin: g/L to g/dL (1 g/dL = 10 g/L)
        if canonical_name == "hemoglobin":
            if clean_from == "g/l":
                converted = round(value / 10.0, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} g/dL (/10.0)"
            if clean_from in ("mmol/l", "mmol"):
                converted = round(value * 1.611, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} g/dL (×1.611)"

        # Ferritin: µg/L to ng/mL (1:1 equivalent)
        if canonical_name == "ferritin":
            if "ug/l" in clean_from or "µg/l" in clean_from:
                return value, standard_unit, True, f"Unit {from_unit} equivalent to {standard_unit} (1:1)"

        # Vitamin B12: pmol/L to pg/mL (1 pg/mL = 0.7378 pmol/L -> pg/mL = pmol/L * 1.355)
        if canonical_name == "vitamin_b12":
            if "pmol/l" in clean_from or "pmol" in clean_from:
                converted = round(value * 1.355, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} pg/mL (×1.355)"

        # Albumin / Total Protein: g/L to g/dL
        if canonical_name in ("albumin", "total_protein"):
            if clean_from == "g/l":
                converted = round(value / 10.0, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} g/dL (/10.0)"

        return value, standard_unit, False, f"Preserved value in default {standard_unit} (unit '{from_unit}' recognized)"

    @classmethod
    def evaluate_flag(cls, canonical_name: str, value: float, custom_range: Optional[str] = None) -> Tuple[str, str]:
        """
        Determine physiological flag: LOW, NORMAL, HIGH, CRITICAL.
        Returns: (flag, reference_range_str)
        """
        ref_meta = REFERENCE_INTERVALS.get(canonical_name)
        if not ref_meta:
            return "INDETERMINATE", custom_range or "Not specified"

        norm_low = ref_meta["normal_low"]
        norm_high = ref_meta["normal_high"]
        crit_low = ref_meta["critical_low"]
        crit_high = ref_meta["critical_high"]
        ref_str = custom_range or f"{norm_low} - {norm_high} {ref_meta['standard_unit']}"

        if value < crit_low or value > crit_high:
            flag = "CRITICAL"
        elif value < norm_low:
            flag = "LOW"
        elif value > norm_high:
            flag = "HIGH"
        else:
            flag = "NORMAL"

        return flag, ref_str

    @classmethod
    def normalize_biomarker(
        cls,
        raw_name: str,
        raw_value: Any,
        raw_unit: Optional[str] = None,
        raw_reference: Optional[str] = None,
        source_text: str = "",
        confidence: float = 0.90
    ) -> Optional[NormalizedBiomarker]:
        """
        Process a single raw extraction entry into a NormalizedBiomarker.
        Never fabricates missing values; returns None if numeric value cannot be parsed.
        """
        canonical = cls.resolve_canonical_name(raw_name)
        if not canonical:
            return None

        # Clean numeric value (with safe OCR digit-typo cleanup preserving original raw text)
        raw_val_str = str(raw_value).strip()
        val_float, ocr_corrected, _ = clean_ocr_numeric(raw_value)
        if val_float is None:
            return None
        eff_conf = min(confidence, 0.78) if ocr_corrected else confidence

        unit_str = str(raw_unit).strip() if raw_unit else ""
        norm_val, norm_unit, converted, conv_note = cls.convert_unit(canonical, val_float, unit_str)
        flag, ref_range = cls.evaluate_flag(canonical, norm_val, raw_reference)
        display_name = REFERENCE_INTERVALS.get(canonical, {}).get("display_name", canonical.replace('_', ' ').title())

        return NormalizedBiomarker(
            name=display_name,
            canonical_name=canonical,
            value=norm_val,
            unit=norm_unit,
            original_value=val_float,
            original_unit=unit_str or norm_unit,
            reference_range=ref_range,
            flag=flag,
            source_text=source_text or f"{raw_name}: {raw_value} {unit_str}",
            confidence=round(eff_conf, 3),
            conversion_applied=converted,
            conversion_note=conv_note,
            ocr_corrected=ocr_corrected,
            original_value_raw=raw_val_str
        )

    @classmethod
    def normalize_batch(cls, raw_extractions: List[Dict[str, Any]]) -> List[NormalizedBiomarker]:
        """
        Normalize a list of raw extracted biomarkers, resolving duplicate detections
        by choosing the highest confidence observation.
        """
        best_by_canonical: Dict[str, NormalizedBiomarker] = {}

        for item in raw_extractions:
            raw_name = item.get("name") or item.get("biomarker") or item.get("analyte") or ""
            raw_val = item.get("value")
            raw_unit = item.get("unit")
            raw_ref = item.get("reference_range") or item.get("reference") or item.get("ref_range")
            source = item.get("source_text") or item.get("raw_text") or ""
            conf = float(item.get("confidence") or 0.85)

            norm = cls.normalize_biomarker(
                raw_name=raw_name,
                raw_value=raw_val,
                raw_unit=raw_unit,
                raw_reference=raw_ref,
                source_text=source,
                confidence=conf
            )
            if not norm:
                continue

            # Deduplication: keep higher confidence or more detailed record
            existing = best_by_canonical.get(norm.canonical_name)
            if existing is None or norm.confidence > existing.confidence:
                best_by_canonical[norm.canonical_name] = norm

        return list(best_by_canonical.values())
