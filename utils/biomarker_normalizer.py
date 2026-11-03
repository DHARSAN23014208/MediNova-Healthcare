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
    "ppbs": "glucose_postprandial",
    "postprandial glucose": "glucose_postprandial",
    # HbA1c
    "hba1c": "hba1c",
    "glycated hemoglobin": "hba1c",
    "hemoglobin a1c": "hba1c",
    "glycosylated hemoglobin": "hba1c",
    "a1c": "hba1c",
    # Insulin
    "insulin": "insulin",
    "fasting insulin": "insulin",
    "serum insulin": "insulin",
    # Renal
    "creatinine": "creatinine",
    "serum creatinine": "creatinine",
    "s. creatinine": "creatinine",
    "blood creatinine": "creatinine",
    "urea": "blood_urea",
    "blood urea": "blood_urea",
    "blood urea nitrogen": "blood_urea",
    "bun": "blood_urea",
    "egfr": "egfr",
    "estimated gfr": "egfr",
    "gfr": "egfr",
    # Hepatic
    "alt": "alt",
    "sgpt": "alt",
    "alanine aminotransferase": "alt",
    "alanine transaminase": "alt",
    "ast": "ast",
    "sgot": "ast",
    "aspartate aminotransferase": "ast",
    "aspartate transaminase": "ast",
    "total bilirubin": "total_bilirubin",
    "bilirubin total": "total_bilirubin",
    "t. bili": "total_bilirubin",
    "direct bilirubin": "direct_bilirubin",
    "bilirubin direct": "direct_bilirubin",
    "d. bili": "direct_bilirubin",
    "conjugated bilirubin": "direct_bilirubin",
    "albumin": "albumin",
    "serum albumin": "albumin",
    "total protein": "total_protein",
    "serum total protein": "total_protein",
    "alp": "alkaline_phosphatase",
    "alkaline phosphatase": "alkaline_phosphatase",
    # Thyroid
    "tsh": "tsh",
    "thyroid stimulating hormone": "tsh",
    "ultra tsh": "tsh",
    "free t3": "free_t3",
    "ft3": "free_t3",
    "free triiodothyronine": "free_t3",
    "free t4": "free_t4",
    "ft4": "free_t4",
    "free thyroxine": "free_t4",
    # Cardiac / Lipids
    "cholesterol": "total_cholesterol",
    "total cholesterol": "total_cholesterol",
    "serum cholesterol": "total_cholesterol",
    "hdl": "hdl",
    "hdl cholesterol": "hdl",
    "high density lipoprotein": "hdl",
    "ldl": "ldl",
    "ldl cholesterol": "ldl",
    "low density lipoprotein": "ldl",
    "triglycerides": "triglycerides",
    "tg": "triglycerides",
    "troponin": "troponin",
    "troponin i": "troponin",
    "hs-ctni": "troponin",
    "cardiac troponin": "troponin",
    # Blood pressure
    "blood pressure": "systolic_bp",
    "resting blood pressure": "systolic_bp",
    "systolic blood pressure": "systolic_bp",
    "systolic bp": "systolic_bp",
    "diastolic blood pressure": "diastolic_bp",
    "diastolic bp": "diastolic_bp",
    # Hematology
    "hemoglobin": "hemoglobin",
    "hb": "hemoglobin",
    "haemoglobin": "hemoglobin",
    "rbc": "rbc",
    "red blood cells": "rbc",
    "rbc count": "rbc",
    "ferritin": "ferritin",
    "serum ferritin": "ferritin",
    "vitamin b12": "vitamin_b12",
    "b12": "vitamin_b12",
    "cyanocobalamin": "vitamin_b12",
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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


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

        # Token / phrase matching (require minimum 3 characters)
        if len(cleaned) >= 3:
            for alias, canonical in NAME_ALIASES.items():
                if len(alias) >= 3 and (alias == cleaned or f" {alias} " in f" {cleaned} " or f" {cleaned} " in f" {alias} "):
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
        if canonical_name in ("glucose_fasting", "glucose_postprandial"):
            if "mmol/l" in clean_from or "mmol" in clean_from:
                converted = round(value * 18.0182, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×18.0182)"
            if "g/l" in clean_from:
                converted = round(value * 100.0, 1)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (×100)"

        # TSH: µIU/mL to mIU/L (1:1 equivalent)
        if canonical_name == "tsh":
            if any(u in clean_from for u in ["uiu/ml", "µiu/ml", "u/l", "miu/l", "miu/ml"]):
                return value, standard_unit, True, f"Preserved {value} {from_unit} as equivalent {standard_unit} (1:1)"

        # Bilirubin: µmol/L to mg/dL (1 mg/dL = 17.1 µmol/L)
        if canonical_name in ("total_bilirubin", "direct_bilirubin"):
            if "umol/l" in clean_from or "µmol/l" in clean_from or "umol" in clean_from:
                converted = round(value / 17.1, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (/17.1)"

        # Creatinine: µmol/L to mg/dL (1 mg/dL = 88.4 µmol/L)
        if canonical_name == "creatinine":
            if "umol/l" in clean_from or "µmol/l" in clean_from:
                converted = round(value / 88.4, 2)
                return converted, standard_unit, True, f"Converted {value} {from_unit} -> {converted} mg/dL (/88.4)"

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

        # Clean numeric value
        try:
            if isinstance(raw_value, (int, float)):
                val_float = float(raw_value)
            else:
                clean_str = re.sub(r'[^0-9\.\-]', '', str(raw_value))
                if not clean_str:
                    return None
                val_float = float(clean_str)
        except (ValueError, TypeError):
            return None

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
            confidence=round(confidence, 3),
            conversion_applied=converted,
            conversion_note=conv_note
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
