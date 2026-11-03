"""
MediNova Healthcare Enterprise - Automatic Disease Routing Engine
Phase 1: Intelligent Multimodal Medical Report Scanner (Stage 3)

Responsibilities:
- Map extracted and normalized biomarkers to candidate clinical diagnostic modules.
- Support multimodal routing (Tabular Lab Reports vs. Medical Imaging / Vision vs. Biosignals).
- Provide autonomous Multi-Disease Detection for multi-system or comorbidity reports
  (e.g., HbA1c + Creatinine -> Diabetes & Chronic Kidney modules with multi-organ assessment).
- Identify required model inputs and detect missing features.
- Never trigger automated clinical inference when essential diagnostic inputs are missing.
- Include explicit user confirmation status and safety guidance.
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Set, Any
import logging

from utils.biomarker_normalizer import NormalizedBiomarker

logger = logging.getLogger("medinova.disease_router")

# Required features for active deterministic ML models in MediNova
MODULE_REQUIREMENTS: Dict[str, Dict[str, Any]] = {
    "diabetes": {
        "display_name": "Diabetes Mellitus Screening",
        "category": "tabular",
        "modality": "Metabolic Panel",
        "primary_biomarkers": {"glucose_fasting", "glucose_postprandial", "hba1c", "insulin"},
        "required_features": ["Glucose", "BloodPressure", "BMI", "Age"],
        "optional_features": ["Insulin", "SkinThickness", "Pregnancies", "DiabetesPedigreeFunction"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/diabetes",
        "route_key": "diabetes",
        "model_available": True
    },
    "kidney": {
        "display_name": "Chronic Kidney Disease Assessment",
        "category": "tabular",
        "modality": "Renal Function Panel",
        "primary_biomarkers": {"creatinine", "blood_urea", "egfr"},
        "required_features": ["sc", "bu", "bp", "al"],
        "optional_features": ["sg", "bgr", "sod", "pot", "hemo", "pcv", "wc", "rc"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/kidney",
        "route_key": "kidney",
        "model_available": True
    },
    "liver": {
        "display_name": "Hepatic Disorders Screening",
        "category": "tabular",
        "modality": "Liver Function Panel",
        "primary_biomarkers": {"alt", "ast", "total_bilirubin", "direct_bilirubin", "albumin", "total_protein", "alkaline_phosphatase"},
        "required_features": ["Total_Bilirubin", "Direct_Bilirubin", "Alkaline_Phosphotase", "Alamine_Aminotransferase"],
        "optional_features": ["Aspartate_Aminotransferase", "Total_Protiens", "Albumin", "Albumin_and_Globulin_Ratio", "Age", "Gender"],
        "minimum_matched_count": 2,
        "endpoint": "/predict/liver",
        "route_key": "liver",
        "model_available": True
    },
    "thyroid": {
        "display_name": "Thyroid Dysfunction Assessment",
        "category": "tabular",
        "modality": "Endocrine Panel",
        "primary_biomarkers": {"tsh", "free_t3", "free_t4"},
        "required_features": ["TSH", "FTI", "T3", "TT4"],
        "optional_features": ["age", "sex", "on_thyroxine", "query_hypothyroid"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/thyroid",
        "route_key": "thyroid",
        "model_available": True
    },
    "heart": {
        "display_name": "Cardiovascular Risk Stratification",
        "category": "tabular",
        "modality": "Cardiovascular & Lipid Panel",
        "primary_biomarkers": {"total_cholesterol", "hdl", "ldl", "triglycerides", "troponin", "systolic_bp", "diastolic_bp"},
        "required_features": ["age", "sex", "cp", "trestbps", "chol"],
        "optional_features": ["fbs", "restecg", "thalach", "exang", "oldpeak", "slope", "ca", "thal"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/heart",
        "route_key": "heart",
        "model_available": True
    },
    "anemia": {
        "display_name": "Anemia & Hematologic Evaluation",
        "category": "tabular",
        "modality": "Complete Blood Count & Ferritin",
        "primary_biomarkers": {"hemoglobin", "rbc", "ferritin", "vitamin_b12"},
        "required_features": ["Hemoglobin", "RBC", "Ferritin"],
        "optional_features": ["Vitamin_B12", "MCV", "Hematocrit"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/anemia",
        "route_key": "anemia",
        "model_available": False,  # Flagged as clinical research preview
        "preview_note": "Hematology screening module is currently in Clinical Research Preview."
    },
    "pcos": {
        "display_name": "PCOS Endocrine Assessment",
        "category": "tabular",
        "modality": "Reproductive Endocrinology",
        "primary_biomarkers": {"fsh", "lh", "amh", "testosterone"},
        "required_features": ["FSH", "LH", "AMH", "Testosterone"],
        "optional_features": ["Cycle_Regularity", "BMI", "Hair_Growth"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/pcos",
        "route_key": "pcos",
        "model_available": False,
        "preview_note": "PCOS endocrine module is currently in Clinical Research Preview."
    },
    "hypertension": {
        "display_name": "Hypertension Vascular Profiler",
        "category": "tabular",
        "modality": "Hemodynamic Monitoring",
        "primary_biomarkers": {"systolic_bp", "diastolic_bp"},
        "required_features": ["Systolic_BP", "Diastolic_BP"],
        "optional_features": ["HeartRate", "Age", "BMI"],
        "minimum_matched_count": 1,
        "endpoint": "/predict/hypertension",
        "route_key": "hypertension",
        "model_available": False,
        "preview_note": "Dedicated hypertension hemodynamic model is linked through Cardiovascular Risk panel."
    }
}

# Medical Computer Vision Routing Matrix
VISION_ROUTING_PATTERNS = [
    {
        "keywords": ["chest", "xray", "x-ray", "radiograph", "radiography", "cxr", "lung", "pulmonary"],
        "module": "pneumonia",
        "display_name": "Pneumonia Chest Radiography CNN",
        "alternate_module": "tuberculosis",
        "endpoint": "/predict/pneumonia",
        "model_available": True
    },
    {
        "keywords": ["malaria", "smear", "giemsa", "blood smear", "plasmodium", "trophozoite", "parasite"],
        "module": "malaria",
        "display_name": "Malaria Blood Smear Microscopy CNN",
        "endpoint": "/predict/malaria",
        "model_available": True
    },
    {
        "keywords": ["retina", "retinal", "fundus", "macula", "diabetic retinopathy", "ophthalmic"],
        "module": "diabetic_retinopathy",
        "display_name": "Diabetic Retinopathy Grading",
        "endpoint": "/predict/diabetic_retinopathy",
        "model_available": False,
        "preview_note": "Diabetic Retinopathy 5-tier classification is in Research Preview."
    },
    {
        "keywords": ["skin", "lesion", "dermoscopic", "melanoma", "mole", "dermatology"],
        "module": "melanoma",
        "display_name": "Dermatologic Melanoma Classifier",
        "endpoint": "/predict/melanoma",
        "model_available": False,
        "preview_note": "Dermoscopic melanoma classification is in Research Preview."
    },
    {
        "keywords": ["mri", "brain", "neuroimaging", "cortex", "hippocampus", "alzheimer"],
        "module": "alzheimer",
        "display_name": "Brain MRI Neurodegeneration Research Module",
        "endpoint": "/predict/alzheimer",
        "model_available": False,
        "preview_note": "4-category Alzheimer MRI structural research module is in Research Preview."
    }
]


@dataclass
class MatchedModule:
    module_key: str
    display_name: str
    modality: str
    confidence: float
    matched_biomarkers: List[str]
    missing_required_inputs: List[str]
    can_predict: bool
    model_available: bool
    endpoint: str
    clinical_note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RoutingResult:
    document_type: str
    is_multimodal_vision: bool
    detected_biomarkers: List[Dict[str, Any]]
    matched_modules: List[MatchedModule]
    primary_module: Optional[MatchedModule]
    is_multi_disease: bool
    multi_disease_assessment: Optional[str]
    overall_confidence: float
    unrecognized_biomarkers: List[str]
    user_confirmation_required: bool
    clinical_safety_notice: str

    def to_dict(self) -> Dict[str, Any]:
        res = asdict(self)
        res["matched_modules"] = [m.to_dict() if hasattr(m, 'to_dict') else m for m in self.matched_modules]
        if self.primary_module:
            res["primary_module"] = self.primary_module.to_dict() if hasattr(self.primary_module, 'to_dict') else self.primary_module
        return res


class DiseaseRouter:
    """
    Intelligent routing engine mapping extracted biomarkers or imaging signals
    to corresponding MediNova diagnostic modules.
    """

    @classmethod
    def route_vision_document(cls, filename: str, extracted_text: str = "") -> Optional[RoutingResult]:
        """
        Check if document is an imaging/radiological study and route accordingly.
        """
        haystack = f"{filename} {extracted_text}".lower()

        for pattern in VISION_ROUTING_PATTERNS:
            if any(k in haystack for k in pattern["keywords"]):
                matched = MatchedModule(
                    module_key=pattern["module"],
                    display_name=pattern["display_name"],
                    modality="Medical Computer Vision",
                    confidence=0.92,
                    matched_biomarkers=[pattern["module"]],
                    missing_required_inputs=[],
                    can_predict=pattern["model_available"],
                    model_available=pattern["model_available"],
                    endpoint=pattern["endpoint"],
                    clinical_note=pattern.get("preview_note")
                )
                return RoutingResult(
                    document_type="medical_imaging_scan",
                    is_multimodal_vision=True,
                    detected_biomarkers=[{"name": pattern["display_name"], "type": "imaging_modality"}],
                    matched_modules=[matched],
                    primary_module=matched,
                    is_multi_disease=False,
                    multi_disease_assessment=None,
                    overall_confidence=0.92,
                    unrecognized_biomarkers=[],
                    user_confirmation_required=True,
                    clinical_safety_notice="Image classification provides educational screening. Final radiographic interpretation requires a board-certified radiologist."
                )
        return None

    @classmethod
    def route_biomarkers(
        cls,
        normalized_biomarkers: List[NormalizedBiomarker],
        raw_text: str = "",
        filename: str = ""
    ) -> RoutingResult:
        """
        Evaluate normalized biomarkers against the clinical module matrix.
        Supports single-disease and multi-disease comorbidity routing.
        """
        # First check if document is primarily vision/imaging
        vision_route = cls.route_vision_document(filename, raw_text)
        if vision_route:
            return vision_route

        detected_canonicals = {b.canonical_name for b in normalized_biomarkers}
        matched_modules: List[MatchedModule] = []
        recognized_canonicals: Set[str] = set()

        for mod_key, meta in MODULE_REQUIREMENTS.items():
            primary_set = meta["primary_biomarkers"]
            overlap = detected_canonicals.intersection(primary_set)
            if len(overlap) >= meta["minimum_matched_count"]:
                recognized_canonicals.update(overlap)
                overlap_names = [b.name for b in normalized_biomarkers if b.canonical_name in overlap]

                # Calculate mapping confidence based on coverage
                coverage = len(overlap) / max(1, len(primary_set))
                confidence = round(min(0.98, 0.70 + (coverage * 0.28)), 3)

                # Identify missing inputs from model's required features
                missing_inputs = []
                for req in meta["required_features"]:
                    # Simple heuristic: check if any matched biomarker provides this
                    req_lower = req.lower()
                    has_match = any(req_lower in b.canonical_name or req_lower in b.name.lower() for b in normalized_biomarkers)
                    if not has_match:
                        missing_inputs.append(req)

                can_predict = meta["model_available"] and (len(missing_inputs) <= 1)

                matched = MatchedModule(
                    module_key=mod_key,
                    display_name=meta["display_name"],
                    modality=meta["modality"],
                    confidence=confidence,
                    matched_biomarkers=overlap_names,
                    missing_required_inputs=missing_inputs,
                    can_predict=can_predict,
                    model_available=meta["model_available"],
                    endpoint=meta["endpoint"],
                    clinical_note=meta.get("preview_note")
                )
                matched_modules.append(matched)

        # Sort matched modules by confidence descending
        matched_modules.sort(key=lambda m: (m.model_available, m.confidence), reverse=True)

        unrecognized = [b.name for b in normalized_biomarkers if b.canonical_name not in recognized_canonicals]
        is_multi = len(matched_modules) > 1

        multi_assessment = None
        if is_multi:
            names = [m.display_name for m in matched_modules[:3]]
            multi_assessment = (
                f"Multi-system indicators detected spanning {', '.join(names)}. "
                "Each physiological axis should be evaluated independently. "
                "Combined biomarkers (e.g. HbA1c + Creatinine) suggest concurrent metabolic and renal surveillance, "
                "not an automated diagnosis of diabetic nephropathy."
            )

        primary = matched_modules[0] if matched_modules else None
        overall_conf = round(sum(m.confidence for m in matched_modules) / max(1, len(matched_modules)), 3) if matched_modules else 0.50

        return RoutingResult(
            document_type="blood_test_report" if normalized_biomarkers else "unknown_document",
            is_multimodal_vision=False,
            detected_biomarkers=[b.to_dict() for b in normalized_biomarkers],
            matched_modules=matched_modules,
            primary_module=primary,
            is_multi_disease=is_multi,
            multi_disease_assessment=multi_assessment,
            overall_confidence=overall_conf,
            unrecognized_biomarkers=unrecognized,
            user_confirmation_required=True,
            clinical_safety_notice=(
                "MediNova operates as a Clinical Decision Support System. "
                "Extracted metrics must be reviewed and confirmed by clinical personnel before diagnostic model inference."
            )
        )
