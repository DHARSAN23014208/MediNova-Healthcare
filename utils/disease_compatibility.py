"""Universal 13-Disease Compatibility & Path A/B Routing Engine."""

from typing import Any, Dict, List, Optional
from utils.model_registry import load_registry_manifest

# Metadata mapping each of the 13 registered MediNova models to required inputs & compatible report types
MODEL_COMPATIBILITY_RULES: Dict[str, Dict[str, Any]] = {
    "diabetes": {
        "supported_report_categories": {"diabetes_report", "general_health_checkup", "cbc"},
        "required_biomarkers": ["hba1c", "glucose_fasting"],
        "feature_map": {
            "HbA1c_level": ("hba1c", "%"),
            "blood_glucose_level": ("glucose_fasting", "mg/dL"),
            "bmi": ("bmi", "kg/m2"),
        },
        "additional_required_inputs": ["age", "bmi"],
        "requires_image_upload": False,
    },
    "heart_disease": {
        "supported_report_categories": {"lipid_profile", "general_health_checkup", "ecg_report"},
        "required_biomarkers": ["total_cholesterol", "systolic_bp"],
        "feature_map": {
            "chol": ("total_cholesterol", "mg/dL"),
            "bp": ("systolic_bp", "mmHg"),
        },
        "additional_required_inputs": ["age", "sex", "cp", "ekg", "max_hr", "exang", "oldpeak", "slope", "ca", "thal"],
        "requires_image_upload": False,
    },
    "kidney_disease": {
        "supported_report_categories": {"kidney_function_test", "urine_analysis", "general_health_checkup"},
        "required_biomarkers": ["creatinine", "blood_urea"],
        "feature_map": {
            "sc": ("creatinine", "mg/dL"),
            "bu": ("blood_urea", "mg/dL"),
            "hemo": ("hemoglobin", "g/dL"),
        },
        "additional_required_inputs": ["age", "bp", "sg", "al", "su", "sod", "pot", "pcv", "wc", "rc"],
        "requires_image_upload": False,
    },
    "liver_disease": {
        "supported_report_categories": {"liver_function_test", "general_health_checkup"},
        "required_biomarkers": ["total_bilirubin", "alt"],
        "feature_map": {
            "Total_Bilirubin": ("total_bilirubin", "mg/dL"),
            "Direct_Bilirubin": ("direct_bilirubin", "mg/dL"),
            "Alkaline_Phosphotase": ("alkaline_phosphatase", "U/L"),
            "Alamine_Aminotransferase": ("alt", "U/L"),
            "Aspartate_Aminotransferase": ("ast", "U/L"),
            "Total_Protiens": ("total_protein", "g/dL"),
            "Albumin": ("albumin", "g/dL"),
        },
        "additional_required_inputs": ["Age", "Gender", "Albumin_and_Globulin_Ratio"],
        "requires_image_upload": False,
    },
    "breast_cancer": {
        "supported_report_categories": {"pathology_biopsy"},
        "required_biomarkers": ["mean_radius", "mean_texture", "mean_perimeter", "mean_area", "mean_smoothness"],
        "feature_map": {},
        "additional_required_inputs": ["mean_radius", "mean_texture", "mean_perimeter", "mean_area", "mean_smoothness"],
        "requires_image_upload": False,
    },
    "thyroid": {
        "supported_report_categories": {"thyroid_function", "general_health_checkup"},
        "required_biomarkers": ["tsh"],
        "feature_map": {
            "TSH": ("tsh", "mIU/L"),
            "T3": ("total_t3", "nmol/L"),
            "TT4": ("total_t4", "nmol/L"),
        },
        "additional_required_inputs": ["age", "T4U", "FTI"],
        "requires_image_upload": False,
    },
    "anemia": {
        "supported_report_categories": {"cbc", "general_health_checkup"},
        "required_biomarkers": ["hemoglobin", "mch", "mchc", "mcv"],
        "feature_map": {
            "Hemoglobin": ("hemoglobin", "g/dL"),
            "MCH": ("mch", "pg"),
            "MCHC": ("mchc", "g/dL"),
            "MCV": ("mcv", "fL"),
        },
        "additional_required_inputs": ["Gender"],
        "requires_image_upload": False,
    },
    "arrhythmia": {
        "supported_report_categories": {"ecg_report"},
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["360Hz_Lead_II_ECG_Waveform"],
        "requires_image_upload": False,
        "requires_biosignal": True,
    },
    "malaria": {
        "supported_report_categories": set(),
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["Thin_Blood_Smear_Microscopy_Image"],
        "requires_image_upload": True,
    },
    "pneumonia": {
        "supported_report_categories": set(),
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["Chest_Radiograph_Image_CXR"],
        "requires_image_upload": True,
    },
    "diabetic_retinopathy": {
        "supported_report_categories": set(),
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["Retinal_Fundus_Image"],
        "requires_image_upload": True,
    },
    "melanoma": {
        "supported_report_categories": set(),
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["Dermoscopic_Skin_Lesion_Image"],
        "requires_image_upload": True,
    },
    "tuberculosis": {
        "supported_report_categories": set(),
        "required_biomarkers": [],
        "feature_map": {},
        "additional_required_inputs": ["Chest_Radiograph_Image_CXR"],
        "requires_image_upload": True,
    },
}


def evaluate_13_disease_compatibility(
    extraction: Dict[str, Any],
    patient_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Evaluates all 13 registered MediNova models against the extracted report.
    Never fabricates missing features or runs models with incomplete required inputs.
    """
    manifest = load_registry_manifest()
    models = manifest.get("models", {})
    doc_type = extraction.get("document_type", "unknown_medical_document")
    biomarkers = extraction.get("biomarkers") or []
    ctx = patient_context or extraction.get("patient_details") or {}

    bm_by_canon = {b.get("canonical_name"): b for b in biomarkers if b.get("canonical_name")}
    compatibility_matrix: List[Dict[str, Any]] = []
    compatible_ready: List[Dict[str, Any]] = []
    partial_matches: List[Dict[str, Any]] = []

    for disease_id, spec in models.items():
        rules = MODEL_COMPATIBILITY_RULES.get(disease_id, {})
        avail = spec.get("status") == "available"
        modality = spec.get("modality", "tabular")
        req_bms = rules.get("required_biomarkers", [])
        fmap = rules.get("feature_map", {})

        matched_features: Dict[str, Any] = {}
        missing_features: List[str] = []

        # Map available normalized biomarkers
        for model_feat, (canon_key, expected_unit) in fmap.items():
            chosen_bm = bm_by_canon.get(canon_key)
            source_note = None
            # For diabetes glucose, fall back safely to random or post-prandial glucose if fasting is absent
            if not chosen_bm and disease_id == "diabetes" and model_feat == "blood_glucose_level":
                for alt_key in ("glucose_random", "glucose_postprandial"):
                    if alt_key in bm_by_canon:
                        chosen_bm = bm_by_canon[alt_key]
                        source_note = f"Mapped from {alt_key}"
                        break
            if chosen_bm:
                entry_feat = {
                    "value": chosen_bm.get("value"),
                    "unit": chosen_bm.get("unit"),
                    "expected_unit": expected_unit,
                    "source_page": chosen_bm.get("source_page", 1),
                    "confidence": chosen_bm.get("confidence", 0.0),
                }
                if source_note:
                    entry_feat["source_note"] = source_note
                matched_features[model_feat] = entry_feat
            else:
                missing_features.append(f"{model_feat} ({canon_key})")

        # Map patient context (Age, Gender) if available
        for add_feat in rules.get("additional_required_inputs", []):
            if add_feat in matched_features:
                continue
            low = add_feat.lower()
            if low == "age" and "age" in ctx:
                matched_features[add_feat] = {"value": ctx["age"], "unit": "years", "source": "document_header"}
            elif low == "gender" and "gender" in ctx:
                # predict_liver encodes Male=1, Female=0; Anemia CBC dataset encodes Female=1, Male=0
                if disease_id == "liver_disease":
                    g_val = 1 if str(ctx["gender"]).lower().startswith("m") else 0
                else:
                    g_val = 1 if str(ctx["gender"]).lower().startswith("f") else 0
                matched_features[add_feat] = {"value": g_val, "unit": "encoded", "source": "document_header"}
            elif low == "sex" and "gender" in ctx:
                s_val = 1 if str(ctx["gender"]).lower().startswith("m") else 0
                matched_features[add_feat] = {"value": s_val, "unit": "encoded", "source": "document_header"}
            else:
                missing_features.append(add_feat)

        req_bm_hits = sum(1 for k in req_bms if k in bm_by_canon)
        if disease_id == "diabetes" and req_bm_hits == 0:
            if "glucose_random" in bm_by_canon or "glucose_postprandial" in bm_by_canon:
                req_bm_hits = 1
        cat_match = doc_type in rules.get("supported_report_categories", set())

        if not avail:
            status = "inactive_model"
        elif rules.get("requires_image_upload"):
            status = "requires_direct_image_upload"
        elif rules.get("requires_biosignal"):
            status = "requires_360hz_ecg_signal"
        elif len(missing_features) == 0 and (req_bm_hits > 0 or cat_match):
            status = "compatible_ready"
        elif req_bm_hits > 0:
            status = "partial_match_missing_inputs"
        else:
            status = "not_applicable"

        entry = {
            "disease_id": disease_id,
            "display_name": spec.get("condition_name", disease_id),
            "model_available": avail,
            "version": spec.get("version", "1.0.0"),
            "modality": modality,
            "compatibility_status": status,
            "matched_features": matched_features,
            "missing_features": missing_features,
            "specialty_routing": spec.get("specialty_routing", "General Medicine"),
            "route": f"/{disease_id}" if disease_id not in ("heart_disease", "kidney_disease", "liver_disease") else f"/{disease_id.split('_')[0]}",
        }
        compatibility_matrix.append(entry)
        if status == "compatible_ready":
            compatible_ready.append(entry)
        elif status == "partial_match_missing_inputs":
            partial_matches.append(entry)

    routing_path = "PATH_A_COMPATIBLE" if compatible_ready else "PATH_B_GENERAL_GUIDANCE"
    return {
        "routing_path": routing_path,
        "compatible_ready_count": len(compatible_ready),
        "partial_match_count": len(partial_matches),
        "compatible_models": compatible_ready,
        "partial_matches": partial_matches,
        "all_13_models": compatibility_matrix,
    }
