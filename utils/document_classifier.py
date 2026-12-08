"""Universal Medical Document Type & Metadata Classifier."""

import re
from typing import Any, Dict, List, Tuple

DOCUMENT_CATEGORIES: List[Tuple[str, str, str, Tuple[str, ...]]] = [
    ("cbc", "Complete Blood Count (CBC)", "laboratory", ("complete blood count", "cbc", "hemogram", "hemoglobin", "mcv", "mch", "mchc", "platelet", "wbc", "rbc")),
    ("diabetes_report", "Diabetes & Glycemic Panel", "laboratory", ("hba1c", "glycated hemoglobin", "fasting blood sugar", "fasting plasma glucose", "oral glucose", "blood glucose", "ppbs", "rbs")),
    ("kidney_function_test", "Kidney Function Test (KFT / Renal)", "laboratory", ("kidney function", "renal function", "kft", "serum creatinine", "creatinine", "blood urea", "bun", "egfr", "uric acid")),
    ("liver_function_test", "Liver Function Test (LFT / Hepatic)", "laboratory", ("liver function", "hepatic", "lft", "bilirubin", "sgpt", "sgot", "alkaline phosphatase", "albumin", "alt", "ast")),
    ("lipid_profile", "Lipid Profile", "laboratory", ("lipid profile", "total cholesterol", "hdl", "ldl", "triglycerides", "vldl")),
    ("thyroid_function", "Thyroid Function Panel (TFT)", "laboratory", ("thyroid", "tsh", "triiodothyronine", "thyroxine", "t3", "t4", "fti", "free t4")),
    ("electrolyte_panel", "Electrolyte Panel", "laboratory", ("electrolyte", "sodium", "potassium", "chloride", "bicarbonate")),
    ("urine_analysis", "Urine Analysis (Urinalysis)", "laboratory", ("urine", "urinalysis", "urine routine", "urine culture", "specific gravity", "pus cells", "ketones")),
    ("vitamin_mineral", "Vitamin & Mineral Panel", "laboratory", ("vitamin d", "vitamin b12", "25-oh", "ferritin", "iron", "folate", "calcium")),
    ("hormone_panel", "Hormone Panel", "laboratory", ("hormone", "prolactin", "cortisol", "testosterone", "estradiol", "fsh", "lh", "amh")),
    ("imaging_xray", "X-Ray Radiology Report", "imaging", ("x-ray", "xray", "radiograph", "cxr", "chest pa", "ap view")),
    ("imaging_ct", "CT Scan Report", "imaging", ("ct scan", "computed tomography", "hrct", "cect", "ncct")),
    ("imaging_mri", "MRI Scan Report", "imaging", ("mri", "magnetic resonance", "t1 weighted", "t2 weighted", "flair")),
    ("imaging_ultrasound", "Ultrasound / Sonography Report", "imaging", ("ultrasound", "usg", "ultrasonography", "sonography", "doppler")),
    ("imaging_mammography", "Mammography Report", "imaging", ("mammography", "mammogram", "birads", "bi-rads")),
    ("ecg_report", "ECG / Electrocardiogram Report", "biosignal", ("ecg", "ekg", "electrocardiogram", "sinus rhythm", "qrs", "pr interval", "qt interval", "lead ii", "mlii")),
    ("pathology_biopsy", "Pathology / Biopsy Report", "pathology", ("pathology", "histopathology", "biopsy", "fine needle aspiration", "fna", "fnac", "cytology", "mean_radius", "malignant", "benign")),
    ("discharge_summary", "Hospital Discharge Summary", "clinical_document", ("discharge summary", "date of admission", "date of discharge", "hospital course", "condition at discharge")),
    ("prescription", "Medical Prescription (Rx)", "clinical_document", ("prescription", "rx", "sig:", "tablet", "capsule", "mg once daily", "bd", "od", "tds")),
    ("medical_certificate", "Medical Certificate", "clinical_document", ("medical certificate", "fit to resume", "unfit for duty", "certified that")),
    ("clinical_note", "Clinical Consultation Note", "clinical_document", ("chief complaint", "history of present illness", "physical examination", "assessment and plan", "follow-up")),
    ("general_health_checkup", "General Health Checkup / Blood Panel", "laboratory", ("health checkup", "master health", "comprehensive metabolic", "lab report", "pathology lab", "reference range", "specimen")),
]


def classify_medical_document(text: str, filename: str = "") -> Dict[str, Any]:
    """
    Identifies document category, broad group, and extracted header metadata
    (report title, lab name, report date, de-identified patient hints).
    """
    combined = f"{filename}\n{text or ''}".lower()
    scores: List[Tuple[int, str, str, str]] = []

    for cat_id, display, group, keywords in DOCUMENT_CATEGORIES:
        hits = sum(1 for kw in keywords if re.search(r"\b" + re.escape(kw) + r"\b", combined))
        if hits > 0:
            scores.append((hits, cat_id, display, group))

    scores.sort(key=lambda x: x[0], reverse=True)

    if scores:
        top_hits, cat_id, display, group = scores[0]
        # Multi-panel lab reports often mention both CBC, LFT, KFT, Diabetes
        lab_hits = [s for s in scores if s[3] == "laboratory" and s[0] >= 2]
        if len(lab_hits) >= 2 and cat_id != "general_health_checkup":
            display = f"Multi-Panel Lab Report ({display} + {lab_hits[1][2]})"
        confidence = round(min(0.98, 0.55 + 0.1 * top_hits), 2)
    else:
        cat_id = "unknown_medical_document"
        display = "General / Unclassified Medical Document"
        group = "unknown"
        confidence = 0.35 if (text or "").strip() else 0.0

    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    report_title = lines[0][:120] if lines else (filename or "Medical Document")

    lab_name = None
    for ln in lines[:10]:
        if any(tok in ln.lower() for tok in ("lab", "diagnostic", "hospital", "clinic", "medical centre", "pathology", "radiology")):
            lab_name = ln[:120]
            break

    report_date = None
    date_match = re.search(
        r"(?:date|reported|collected|dob\s+excluded)?[:\s]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})",
        text or "",
        re.IGNORECASE,
    )
    if date_match:
        report_date = date_match.group(1)

    patient_details: Dict[str, Any] = {}
    age_match = re.search(r"\bage\s*[:/\-]?\s*(\d{1,3})\s*(?:yrs?|years?|y)?", text or "", re.IGNORECASE)
    if age_match:
        age_val = int(age_match.group(1))
        if 1 <= age_val <= 120:
            patient_details["age"] = age_val
    sex_match = re.search(r"\b(?:sex|gender)\s*[:/\-]?\s*(male|female|m|f|other)\b", text or "", re.IGNORECASE)
    if sex_match:
        s = sex_match.group(1).lower()
        patient_details["gender"] = "Male" if s in ("male", "m") else ("Female" if s in ("female", "f") else "Other")

    return {
        "document_type": cat_id,
        "document_display_type": display,
        "document_group": group,
        "classification_confidence": confidence,
        "report_title": report_title,
        "laboratory_name": lab_name,
        "report_date": report_date,
        "patient_details": patient_details,
    }
