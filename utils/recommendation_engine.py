"""General Medical Recommendation Engine (100% Free Deterministic + Optional Local LLM)."""

import os
from typing import Any, Dict, List, Optional


TERMINOLOGY_GLOSSARY = {
    "hba1c": "HbA1c reflects average blood glucose control over the preceding 2–3 months.",
    "creatinine": "Serum creatinine is a waste product filtered by the kidneys; elevated values can indicate reduced renal filtration.",
    "blood_urea": "Blood urea nitrogen (BUN) measures nitrogen from protein metabolism cleared by the kidneys.",
    "alt": "ALT (SGPT) is an enzyme predominantly found in liver cells; elevations often reflect hepatocellular stress.",
    "ast": "AST (SGOT) is an enzyme present in liver, heart, and muscle tissue.",
    "tsh": "TSH (Thyroid-Stimulating Hormone) regulates thyroid hormone production; high TSH often suggests hypothyroidism.",
    "hemoglobin": "Hemoglobin carries oxygen in red blood cells; low levels are associated with anemia.",
    "mcv": "MCV measures average red blood cell size (helps differentiate microcytic vs. macrocytic anemia).",
    "total_cholesterol": "Total cholesterol reflects combined circulating LDL, HDL, and triglyceride-rich lipoproteins.",
    "ldl": "LDL cholesterol is commonly termed 'bad cholesterol' due to vascular plaque association when elevated.",
    "hdl": "HDL cholesterol helps transport excess cholesterol back to the liver.",
    "vitamin_d": "25-OH Vitamin D supports bone mineralization, calcium absorption, and immune regulation.",
}

SPECIALIST_SUGGESTIONS = {
    "cbc": "Hematologist or General Physician",
    "diabetes_report": "Endocrinologist or Diabetologist",
    "kidney_function_test": "Nephrologist",
    "liver_function_test": "Gastroenterologist / Hepatologist",
    "lipid_profile": "Cardiologist or General Physician",
    "thyroid_function": "Endocrinologist",
    "imaging_xray": "Pulmonologist or Radiologist / Referring Physician",
    "imaging_ct": "Ordering Specialist & Radiologist",
    "imaging_mri": "Neurologist / Orthopedist & Radiologist",
    "imaging_ultrasound": "Referring Physician / Radiologist",
    "imaging_mammography": "Breast Specialist / Oncologist",
    "ecg_report": "Cardiologist",
    "pathology_biopsy": "Oncologist / Pathologist",
    "discharge_summary": "Primary Treating Physician",
    "prescription": "Prescribing Physician / Licensed Pharmacist",
}


def generate_general_recommendations(
    extraction: Dict[str, Any],
    compatibility: Dict[str, Any],
    ml_outputs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Produces safe, educational guidance clearly separating:
    1. Extracted findings & abnormal flags from the report
    2. Laboratory-printed reference ranges
    3. Validated terminology explanations
    4. General educational recommendations & specialist follow-up
    Never diagnoses, prescribes, or alters ML predictions.
    """
    doc_type = extraction.get("document_type", "unknown_medical_document")
    biomarkers = extraction.get("biomarkers") or []
    qual_findings = extraction.get("qualitative_findings") or []
    clinical_findings = extraction.get("clinical_findings") or []
    source_recs = extraction.get("recommendations_in_source") or []

    abnormal_flags: List[Dict[str, Any]] = []
    urgent_flags: List[str] = []
    terminology_notes: List[Dict[str, str]] = []
    seen_terms = set()

    for bm in biomarkers:
        canon = bm.get("canonical_name", "")
        flag = str(bm.get("flag") or "UNKNOWN").upper()
        if flag in ("HIGH", "LOW", "CRITICAL"):
            abnormal_flags.append(
                {
                    "biomarker": bm.get("name") or canon,
                    "value": bm.get("value"),
                    "unit": bm.get("unit", ""),
                    "flag": flag,
                    "reference_range": bm.get("reference_range") or "See lab sheet",
                    "source_page": bm.get("source_page", 1),
                }
            )
        if flag == "CRITICAL":
            urgent_flags.append(
                f"{bm.get('name', canon)} ({bm.get('value')} {bm.get('unit', '')}) is flagged outside critical bounds."
            )
        if canon in TERMINOLOGY_GLOSSARY and canon not in seen_terms:
            seen_terms.add(canon)
            terminology_notes.append({"term": bm.get("name") or canon, "explanation": TERMINOLOGY_GLOSSARY[canon]})

    for qf in qual_findings:
        res_l = str(qf.get("result", "")).lower()
        if res_l in ("positive", "reactive", "detected", "abnormal"):
            abnormal_flags.append(
                {
                    "biomarker": qf.get("test"),
                    "value": qf.get("result"),
                    "unit": "",
                    "flag": "ABNORMAL_QUALITATIVE",
                    "reference_range": "Qualitative",
                    "source_page": qf.get("source_page", 1),
                }
            )

    summary_parts = [
        f"Identified document category: {extraction.get('document_display_type', 'Medical Document')}."
    ]
    if biomarkers:
        summary_parts.append(f"Extracted {len(biomarkers)} structured biomarker measurement(s).")
    if abnormal_flags:
        summary_parts.append(f"Detected {len(abnormal_flags)} measurement(s) flagged outside standard intervals.")
    elif clinical_findings:
        summary_parts.append(f"Captured {len(clinical_findings)} documented clinical observation(s) from the report.")
    if compatibility.get("compatible_ready_count", 0) > 0:
        names = ", ".join(m["display_name"] for m in compatibility.get("compatible_models", []))
        summary_parts.append(f"Compatible MediNova ML model(s) ready after verification: {names}.")
    else:
        summary_parts.append(
            "No direct predictive disease model was executed because required structured model inputs are not present for this document type; general report summary provided below."
        )

    educational_guidance: List[str] = [
        "Review all extracted values directly against your original laboratory or radiology printout before making any health decisions.",
    ]
    if abnormal_flags:
        educational_guidance.append(
            "Share the flagged abnormal results and printed reference ranges with a qualified physician for clinical correlation."
        )
    if compatibility.get("partial_match_count", 0) > 0:
        educational_guidance.append(
            "Some MediNova screening models matched partially—provide the missing parameters in the verification table or dedicated module page if available."
        )
    if urgent_flags:
        educational_guidance.append(
            "URGENT ADVISORY: One or more values are near critical thresholds. Seek prompt clinical evaluation or emergency care (112 / 911 / 102) if experiencing acute symptoms."
        )

    return {
        "summary": " ".join(summary_parts),
        "extracted_findings_count": len(biomarkers) + len(qual_findings) + len(clinical_findings),
        "abnormal_flags": abnormal_flags,
        "urgent_flags": urgent_flags,
        "clinical_findings_from_source": clinical_findings,
        "recommendations_in_source": source_recs,
        "terminology_explanations": terminology_notes,
        "suggested_specialist": SPECIALIST_SUGGESTIONS.get(doc_type, "Primary Care / General Physician"),
        "educational_recommendations": educational_guidance,
        "llm_enrichment_used": False,
        "disclaimer": (
            "CLINICAL DECISION SUPPORT NOTICE: This automated OCR summary and educational guidance does not constitute "
            "a medical diagnosis, prescription, or treatment plan. Always consult a licensed clinician."
        ),
    }
