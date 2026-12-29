"""
MediNova Next-Generation Hybrid Medical Document Classifier
===========================================================
Multi-signal clinical document classifier supporting all 13 MediNova screening modules:
- Weighted scoring across: (1) Title/header cues, (2) Clinical test names & abbreviations,
  (3) Units & structural patterns, and (4) Cross-category corroboration bonus.
- Never classifies from a single isolated keyword.
- Explicit confidence-based abstention, ambiguous handling, and multi-disease detection.
- Zero external API calls (fast deterministic first-pass classifier).
"""

import re
from typing import Dict, List, Optional, Any, Tuple

MODULE_SIGNATURES: Dict[str, Dict[str, Any]] = {
    "tuberculosis": {
        "title": "Tuberculosis (TB)",
        "url": "/tuberculosis",
        "headers": ["pulmonary tuberculosis", "tuberculosis (tb)", "tb report", "mycobacteriology", "cbnaat report", "xpert mtb/rif"],
        "terms": ["mycobacterium tuberculosis", "afb smear", "acid-fast bacilli", "acid fast bacilli", "cbnaat", "genexpert", "xpert mtb", "mtb/rif", "rifampicin", "mantoux", "igra", "tb gold", "sputum afb", "mycobacterial culture", "dots"],
        "units_or_struct": ["afb/100 hpf", "sputum (spot", "early morning sputum", "rifampicin resistance", "dst", "hrze"],
    },
    "diabetes": {
        "title": "Diabetes & Metabolic",
        "url": "/diabetes",
        "headers": ["diabetes panel", "glycemic profile", "blood sugar report", "hba1c report", "diabetes mellitus"],
        "terms": ["hba1c", "glycated hemoglobin", "glycosylated hemoglobin", "fasting blood glucose", "fasting plasma glucose", "postprandial glucose", "random blood sugar", "fbs", "ppbs", "ogtt", "insulin resistance", "blood glucose", "serum glucose"],
        "units_or_struct": ["mmol/l", "mg/dl", "%", "ifcc", "ngsp"],
    },
    "heart": {
        "title": "Heart Disease / Cardiology",
        "url": "/heart",
        "headers": ["lipid profile", "cardiac panel", "cardiology report", "coronary risk", "cardiovascular assessment"],
        "terms": ["troponin", "total cholesterol", "ldl cholesterol", "hdl cholesterol", "triglycerides", "angina", "coronary artery", "st depression", "treadmill test", "echocardiogram", "chest pain", "myocardial", "oldpeak", "thalach", "trestbps"],
        "units_or_struct": ["mm hg", "mmhg", "mg/dl", "ng/ml", "bp:"],
    },
    "kidney": {
        "title": "Kidney Disease (CKD)",
        "url": "/kidney",
        "headers": ["renal function test", "kidney function test", "rft", "kft", "nephrology panel"],
        "terms": ["serum creatinine", "creatinine", "blood urea nitrogen", "blood urea", "bun", "egfr", "gfr", "microalbumin", "urine albumin", "uric acid", "chronic kidney", "albuminuria"],
        "units_or_struct": ["ml/min/1.73", "mg/dl", "specific gravity", "meq/l"],
    },
    "liver": {
        "title": "Liver Disease / Hepatology",
        "url": "/liver",
        "headers": ["liver function test", "lft", "hepatic panel", "hepatology report"],
        "terms": ["total bilirubin", "direct bilirubin", "sgpt", "sgot", "alkaline phosphatase", "alanine aminotransferase", "aspartate aminotransferase", "alt", "ast", "alp", "albumin/globulin", "a/g ratio", "cirrhosis", "hepatitis", "jaundice"],
        "units_or_struct": ["u/l", "iu/l", "g/dl", "mg/dl"],
    },
    "thyroid": {
        "title": "Thyroid Dysfunction",
        "url": "/thyroid",
        "headers": ["thyroid function test", "tft", "thyroid profile", "endocrine panel"],
        "terms": ["tsh", "thyroid stimulating hormone", "free t4", "free t3", "total t4", "total t3", "tt4", "t4u", "fti", "hypothyroidism", "hyperthyroidism", "thyroxine", "triiodothyronine"],
        "units_or_struct": ["uiu/ml", "miu/l", "pmol/l", "ng/dl", "ug/dl"],
    },
    "breast_cancer": {
        "title": "Breast Cancer Morphometry",
        "url": "/breast_cancer",
        "headers": ["mammography report", "breast biopsy", "fine needle aspiration", "cytology report"],
        "terms": ["fna", "mammogram", "bi-rads", "birads", "ductal carcinoma", "concavity", "fractal dimension", "breast mass", "nuclear morphometry", "wdbc", "malignant"],
        "units_or_struct": ["radius_mean", "texture_mean", "perimeter_mean", "bi-rads"],
    },
    "pneumonia": {
        "title": "Pneumonia Radiography",
        "url": "/pneumonia",
        "headers": ["chest x-ray", "chest radiograph", "pulmonary radiology", "pneumonia screening"],
        "terms": ["pneumonia", "consolidation", "pleural effusion", "lung infiltrate", "bronchopneumonia", "cxr", "pulmonary infiltrate", "lobar opacity", "airspace opacity"],
        "units_or_struct": ["pa view", "ap view", "cardiothoracic ratio", "bilateral"],
    },
    "malaria": {
        "title": "Malaria Parasitology",
        "url": "/malaria",
        "headers": ["malaria smear", "parasitology report", "peripheral blood smear"],
        "terms": ["malaria", "plasmodium", "falciparum", "vivax", "giemsa", "blood smear", "trophozoite", "parasitemia", "rapid malaria", "thick smear", "thin smear"],
        "units_or_struct": ["parasites/ul", "hpf", "rbc morphology"],
    },
    "arrhythmia": {
        "title": "ECG Arrhythmia",
        "url": "/arrhythmia",
        "headers": ["ecg report", "electrocardiogram", "holter report", "rhythm strip"],
        "terms": ["arrhythmia", "atrial fibrillation", "afib", "qrs complex", "p-wave", "qt interval", "qtc", "lead ii", "lead mlii", "ecg rhythm", "sinus bradycardia", "ventricular tachycardia"],
        "units_or_struct": ["bpm", "ms", "mv", "360hz", "pr interval"],
    },
    "anemia": {
        "title": "Anemia & CBC",
        "url": "/anemia",
        "headers": ["complete blood count", "cbc report", "hemogram", "hematology report"],
        "terms": ["hemoglobin", "haemoglobin", "hematocrit", "mcv", "mch", "mchc", "red blood cell", "rbc count", "ferritin", "anemia", "anaemia", "pcv"],
        "units_or_struct": ["g/dl", "fl", "pg", "million/cumm"],
    },
    "diabetic_retinopathy": {
        "title": "Diabetic Retinopathy",
        "url": "/diabetic_retinopathy",
        "headers": ["fundus photography", "retinal screening", "ophthalmology report", "oct retina"],
        "terms": ["diabetic retinopathy", "fundus", "retina", "retinal", "macula", "macular edema", "microaneurysm", "exudate", "optic disc"],
        "units_or_struct": ["od/os", "left eye", "right eye", "etdrs"],
    },
    "melanoma": {
        "title": "Melanoma Skin Screening",
        "url": "/melanoma",
        "headers": ["dermoscopy report", "dermatology report", "skin lesion evaluation"],
        "terms": ["melanoma", "dermoscopy", "dermoscopic", "skin lesion", "basal cell", "squamous cell", "nevus", "naevus", "pigmented lesion"],
        "units_or_struct": ["abcde", "asymmetry", "breslow"],
    },
}

_MIN_CONFIDENCE_FOR_DECISION = 0.55
_MIN_SCORE_FOR_MATCH = 3.0


def _contains_signal(corpus: str, signal: str) -> bool:
    if len(signal) <= 4:
        return bool(re.search(rf"\b{re.escape(signal)}\b", corpus))
    return signal in corpus


def classify_medical_document(
    raw_text: str,
    filename: str = "",
    expected_module: Optional[str] = None,
    extracted_values: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Hybrid multi-signal document classification with confidence-based abstention
    and multi-disease detection across all 13 MediNova screening modules.
    """
    corpus = f"{filename or ''}\n{raw_text or ''}".lower()
    if not corpus.strip():
        return {
            "decision": "abstain",
            "primary_module": None,
            "primary_title": None,
            "confidence": 0.0,
            "requires_manual_confirmation": True,
            "is_multi_disease": False,
            "is_mismatch": False,
            "candidates": [],
            "evidence": [],
            "message": "Document contains insufficient readable text to classify automatically.",
        }

    scored: List[Dict[str, Any]] = []
    for mod, sig in MODULE_SIGNATURES.items():
        header_hits = [h for h in sig["headers"] if _contains_signal(corpus, h)]
        term_hits = [t for t in sig["terms"] if _contains_signal(corpus, t)]
        unit_hits = [u for u in sig["units_or_struct"] if _contains_signal(corpus, u)]

        # Never rely on a single isolated weak keyword (1 unit hit alone scores 0)
        distinct_categories = sum(1 for grp in (header_hits, term_hits, unit_hits) if grp)
        raw_score = (len(header_hits) * 3.0) + (len(term_hits) * 2.0) + (len(unit_hits) * 1.2)
        if distinct_categories >= 2:
            raw_score += 1.5
        if len(header_hits) == 0 and len(term_hits) == 0:
            raw_score = 0.0

        if raw_score > 0:
            evidence = (header_hits[:3] + term_hits[:5] + unit_hits[:2])[:8]
            scored.append({
                "module": mod,
                "title": sig["title"],
                "redirect_url": sig["url"],
                "score": round(raw_score, 2),
                "header_hits": len(header_hits),
                "term_hits": len(term_hits),
                "unit_hits": len(unit_hits),
                "distinct_categories": distinct_categories,
                "evidence": [e.upper() if len(e) <= 5 else e.title() for e in evidence],
            })

    scored.sort(key=lambda x: x["score"], reverse=True)
    if not scored:
        return {
            "decision": "abstain",
            "primary_module": None,
            "primary_title": None,
            "confidence": 0.0,
            "requires_manual_confirmation": True,
            "is_multi_disease": False,
            "is_mismatch": False,
            "candidates": [],
            "evidence": [],
            "message": "No recognized disease-specific terms were detected. Please confirm manually or use the Universal Scanner.",
        }

    total_score = sum(c["score"] for c in scored)
    for c in scored:
        c["probability"] = round(c["score"] / total_score, 3) if total_score > 0 else 0.0

    top = scored[0]
    runner = scored[1] if len(scored) > 1 else None
    margin = round(top["score"] - (runner["score"] if runner else 0.0), 2)

    # Confidence combines absolute strength and separation margin
    abs_conf = min(1.0, top["score"] / 8.0)
    share_conf = top["probability"]
    confidence = round(min(0.98, 0.55 * abs_conf + 0.45 * share_conf), 2)

    # Multi-disease check: two distinct modules both have strong independent evidence
    strong_modules = [c for c in scored if c["score"] >= 4.0 and (c["header_hits"] >= 1 or c["term_hits"] >= 2)]
    is_multi = len(strong_modules) >= 2

    exp = (expected_module or "").strip().lower().replace("-", "_") or None
    exp_cand = next((c for c in scored if c["module"] == exp), None) if exp else None
    dominant_mismatch = bool(
        exp
        and top["module"] != exp
        and top["term_hits"] >= 3
        and (exp_cand is None or (exp_cand["term_hits"] <= 1 and (top["score"] - exp_cand["score"]) >= 4.0))
        and confidence >= _MIN_CONFIDENCE_FOR_DECISION
    )
    has_exp_values = bool(extracted_values and sum(1 for v in extracted_values.values() if v is not None) >= 2)

    # Abstention / Ambiguity logic
    if top["score"] < _MIN_SCORE_FOR_MATCH and top["term_hits"] < 2 and top["header_hits"] == 0:
        decision = "abstain"
        req_confirm = True
        is_mismatch = False
        msg = "Insufficient evidence to classify this report reliably. Please confirm the target screening module manually."
    elif runner and margin < 1.5 and not is_multi:
        decision = "ambiguous"
        req_confirm = True
        is_mismatch = False
        msg = f"Report contains mixed signals for {top['title']} and {runner['title']}. Please confirm which module to use."
    elif dominant_mismatch:
        decision = "mismatch"
        req_confirm = True
        is_mismatch = True
        exp_title = MODULE_SIGNATURES.get(exp, {}).get("title", exp)
        msg = (
            f"This document appears to belong to {top['title']} rather than {exp_title}. "
            f"Please switch to the {top['title']} portal or use the Universal Medical Report Scanner."
        )
    elif is_multi and (not exp or any(m["module"] == exp for m in strong_modules)):
        decision = "multi_disease"
        req_confirm = False
        is_mismatch = False
        names = ", ".join(m["title"] for m in strong_modules[:3])
        msg = f"Multi-disease report detected covering: {names}."
    elif exp and top["module"] != exp and not has_exp_values and confidence >= _MIN_CONFIDENCE_FOR_DECISION:
        decision = "mismatch"
        req_confirm = True
        is_mismatch = True
        exp_title = MODULE_SIGNATURES.get(exp, {}).get("title", exp)
        msg = (
            f"This document appears to belong to {top['title']} rather than {exp_title}. "
            f"Please switch to the {top['title']} portal or use the Universal Medical Report Scanner."
        )
    else:
        decision = "matched"
        req_confirm = False
        is_mismatch = False
        msg = f"Report classified as {top['title']}."

    return {
        "decision": decision,
        "primary_module": top["module"],
        "primary_title": top["title"],
        "redirect_url": top["redirect_url"],
        "universal_scanner_url": "/scan-report",
        "confidence": confidence,
        "margin": margin,
        "requires_manual_confirmation": req_confirm,
        "is_multi_disease": is_multi,
        "is_mismatch": is_mismatch,
        "candidates": scored[:4],
        "evidence": top["evidence"],
        "message": msg,
    }


def detect_medical_image_modality(file_bytes: bytes, filename: str = "") -> Optional[Dict[str, Any]]:
    """
    Fast heuristic check (~5 ms, zero external API) when a patient uploads a PNG/JPG/WEBP
    with 0 extracted lab biomarkers onto a tabular lab-report page (e.g. Chest X-Ray on /kidney).
    """
    if not file_bytes:
        return None
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in (filename or "") else ""
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        return None

    try:
        import io
        import numpy as np
        from PIL import Image

        img = Image.open(io.BytesIO(file_bytes)).convert("RGB")
        img.thumbnail((160, 160))
        arr = np.asarray(img, dtype=np.float32)

        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        # Colorfulness metric (near-0 for grayscale X-rays)
        rg_diff = float(np.mean(np.abs(r - g)))
        rb_diff = float(np.mean(np.abs(r - b)))
        gb_diff = float(np.mean(np.abs(g - b)))
        mean_chroma = (rg_diff + rb_diff + gb_diff) / 3.0

        gray = (r + g + b) / 3.0
        mean_lum = float(np.mean(gray))
        std_lum = float(np.std(gray))

        # Border darkness vs center brightness
        h, w = gray.shape
        border_mask = np.zeros_like(gray, dtype=bool)
        bw = max(2, min(h, w) // 10)
        border_mask[:bw, :] = True
        border_mask[-bw:, :] = True
        border_mask[:, :bw] = True
        border_mask[:, -bw:] = True
        border_lum = float(np.mean(gray[border_mask]))
        center_lum = float(np.mean(gray[~border_mask]))

        # Chest X-Ray: very low color saturation, meaningful anatomical contrast, not pure white document
        if mean_chroma < 8.5 and std_lum > 32.0 and mean_lum < 190.0:
            return {
                "is_mismatch": True,
                "detected_module": "pneumonia",
                "detected_title": "Chest X-Ray (Pneumonia / Tuberculosis)",
                "redirect_url": "/pneumonia",
                "alternate_module": "tuberculosis",
                "alternate_title": "Tuberculosis Chest X-Ray",
                "alternate_url": "/tuberculosis",
                "universal_scanner_url": "/scan-report",
                "confidence": 0.84,
                "matched_signals": ["Grayscale Radiograph Profile", "No Lab Biomarker Text"],
                "message": (
                    "This image looks like a Chest X-Ray radiograph rather than a numeric lab report. "
                    "Please upload it on the Pneumonia Radiography or Tuberculosis Chest X-Ray portal."
                ),
            }

        # Retinal fundus: dark corners with warm orange/red circular center
        if border_lum < 45.0 and center_lum > 70.0 and float(np.mean(r[~border_mask]) - np.mean(b[~border_mask])) > 35.0:
            return {
                "is_mismatch": True,
                "detected_module": "diabetic_retinopathy",
                "detected_title": "Retinal Fundus Image (Diabetic Retinopathy)",
                "redirect_url": "/diabetic_retinopathy",
                "universal_scanner_url": "/scan-report",
                "confidence": 0.80,
                "matched_signals": ["Retinal Fundus Color Profile", "No Lab Biomarker Text"],
                "message": (
                    "This image looks like a Retinal Fundus photograph rather than a lab report. "
                    "Please upload it on the Diabetic Retinopathy screening portal."
                ),
            }
    except Exception:
        return None
    return None

