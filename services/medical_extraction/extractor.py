"""Extracts structured biomarkers, qualitative results, findings, and recommendations."""

import re
from typing import Any, Dict, List, Optional

from utils.biomarker_normalizer import BiomarkerNormalizer, REFERENCE_INTERVALS
from utils.document_classifier import classify_medical_document

_normalizer = BiomarkerNormalizer()

# Additional common panels (Lipid, CBC, Electrolytes, Vitamins, Urine) for general extraction
GENERAL_ANALYTE_PATTERNS = [
    ("total_cholesterol", "Total Cholesterol", "mg/dL", r"(?:total\s+cholesterol|cholesterol\s+total)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(mg/dL|mmol/L)?"),
    ("hdl", "HDL Cholesterol", "mg/dL", r"\bhdl(?:\s+cholesterol)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(mg/dL|mmol/L)?"),
    ("ldl", "LDL Cholesterol", "mg/dL", r"\bldl(?:\s+cholesterol)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(mg/dL|mmol/L)?"),
    ("triglycerides", "Triglycerides", "mg/dL", r"\btriglycerides?\b\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(mg/dL|mmol/L)?"),
    ("hemoglobin", "Hemoglobin", "g/dL", r"\b(?:hemoglobin|haemoglobin|hb)\b(?!\s*a1c)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(g/dL|g/L)?"),
    ("mcv", "MCV", "fL", r"\bmcv\b\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(fL)?"),
    ("mch", "MCH", "pg", r"\bmch\b(?!c)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(pg)?"),
    ("mchc", "MCHC", "g/dL", r"\bmchc\b\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(g/dL|%)?"),
    ("platelet_count", "Platelet Count", "10^3/uL", r"\bplatelets?(?:\s+count)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(10\^3/uL|lakhs?/cumm|cells/uL)?"),
    ("vitamin_d", "Vitamin D (25-OH)", "ng/mL", r"\b(?:vitamin\s*d|25[\-\s]*oh\s*vitamin\s*d)\b\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(ng/mL|nmol/L)?"),
    ("vitamin_b12", "Vitamin B12", "pg/mL", r"\bvitamin\s*b12\b\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(pg/mL|pmol/L)?"),
    ("bmi", "Body Mass Index (BMI)", "kg/m2", r"(?:body\s+mass\s+index\s*(?:\(bmi\))?|\bbmi\b)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(kg/m2|kg/m²)?"),
]


def _extract_section_lines(text: str, section_headers: tuple) -> List[str]:
    results: List[str] = []
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    capture = False
    for ln in lines:
        lower = ln.lower()
        if any(lower.startswith(h) or f"{h}:" in lower for h in section_headers):
            capture = True
            after_colon = ln.split(":", 1)[1].strip() if ":" in ln else ""
            if after_colon:
                results.append(after_colon)
            continue
        if capture:
            if re.match(r"^[A-Z][A-Za-z\s]{2,28}:$", ln):
                capture = False
            else:
                results.append(ln)
                if len(results) >= 6:
                    capture = False
    return results


def _find_source_page(snippet_key: str, pages: List[Dict[str, Any]]) -> int:
    if not pages:
        return 1
    key_l = snippet_key.lower()
    for p in pages:
        if key_l in (p.get("text") or "").lower():
            return int(p.get("page", 1))
    return 1


def extract_medical_document(
    text: str,
    filename: str = "",
    pages: Optional[List[Dict[str, Any]]] = None,
    ocr_confidence: float = 0.95,
) -> Dict[str, Any]:
    """
    Produces the canonical structured JSON schema for Universal Scanner 2.0
    without fabricating missing measurements or silently guessing units.
    """
    pages_list = pages or [{"page": 1, "text": text, "confidence": ocr_confidence}]
    classification = classify_medical_document(text, filename)
    warnings: List[str] = []

    if not (text or "").strip():
        warnings.append("Document produced empty text after extraction; verify scan legibility or OCR engine availability.")

    biomarkers: List[Dict[str, Any]] = []
    seen_canonical = set()

    # Stage A: Run MediNova BiomarkerNormalizer on page text
    for page_info in pages_list:
        p_num = int(page_info.get("page", 1))
        p_text = page_info.get("text") or ""
        p_conf = float(page_info.get("confidence", ocr_confidence) or ocr_confidence)
        if not p_text.strip():
            continue

        # Parse candidate "Name: Value Unit (Ref: ...)" lines AND multi-line PDF table rows
        p_lines = [ln.strip() for ln in p_text.splitlines() if ln.strip()]
        for idx, line_s in enumerate(p_lines):
            raw_name = raw_val_str = raw_unit = ref_range = None
            m = re.match(
                r"^([A-Za-z][A-Za-z0-9\s/\-\(\)\.]{1,50}?)\s*[:\-]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z%µ/0-9\^\*]+)?(?:\s*(?:\(|\[)?(?:ref|normal|range)?[:\s]*(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)\)?)?",
                line_s,
                re.IGNORECASE,
            )
            if m:
                raw_name, raw_val_str, raw_unit, ref_range = m.groups()
            elif idx + 1 < len(p_lines) and re.match(r"^\d+(?:\.\d+)?$", p_lines[idx + 1]):
                # Multi-line table layout: line[i]=Biomarker, line[i+1]=Value, line[i+2]=Unit?, line[i+3]=Ref?
                cand_name = re.sub(r"\([^)]*\)", "", line_s).strip()
                if _normalizer.resolve_canonical_name(line_s) or _normalizer.resolve_canonical_name(cand_name):
                    raw_name = line_s if _normalizer.resolve_canonical_name(line_s) else cand_name
                    raw_val_str = p_lines[idx + 1]
                    if idx + 2 < len(p_lines) and re.match(r"^[a-zA-Z%µ/0-9\^\*\-]{1,15}$", p_lines[idx + 2]) and not p_lines[idx + 2].lower().startswith("ref"):
                        raw_unit = p_lines[idx + 2]
                    if idx + 3 < len(p_lines) and "ref" in p_lines[idx + 3].lower():
                        rm = re.search(r"(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)", p_lines[idx + 3])
                        if rm:
                            ref_range = rm.group(1)

            if not raw_name or not raw_val_str:
                continue
            canon = _normalizer.resolve_canonical_name(raw_name.strip())
            if not canon or canon in seen_canonical:
                continue
            try:
                raw_val = float(raw_val_str)
            except ValueError:
                continue

            norm_res = _normalizer.normalize_biomarker(
                raw_name.strip(),
                raw_val,
                raw_unit or "",
                raw_reference=ref_range,
                source_text=line_s,
                confidence=p_conf,
            )
            if norm_res:
                seen_canonical.add(canon)
                item = norm_res.to_dict()
                item["original_name"] = raw_name.strip()
                item["source_page"] = p_num
                item["verification_status"] = "needs_review" if p_conf < 0.85 or item.get("conversion_note") else "extracted"
                biomarkers.append(item)

    # Stage B: Scan general panels for additional analytes not matched line-by-line
    for canon, display_name, default_unit, pat in GENERAL_ANALYTE_PATTERNS:
        if canon in seen_canonical:
            continue
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1))
            except ValueError:
                continue
            unit = (m.group(2) or default_unit).strip()
            src_page = _find_source_page(m.group(0), pages_list)
            ref_meta = REFERENCE_INTERVALS.get(canon, {})
            norm_val = val
            norm_unit = unit
            abnormal_flag = "UNKNOWN"
            conv_warning = None

            if ref_meta:
                res_obj = _normalizer.normalize_biomarker(
                    display_name, val, unit, source_text=m.group(0), confidence=ocr_confidence
                )
                if res_obj:
                    norm_val = res_obj.value
                    norm_unit = res_obj.unit
                    abnormal_flag = res_obj.flag
                    conv_warning = res_obj.conversion_note

            seen_canonical.add(canon)
            biomarkers.append(
                {
                    "canonical_name": canon,
                    "name": display_name,
                    "original_name": m.group(0).split(":")[0].strip(),
                    "value": norm_val,
                    "unit": norm_unit,
                    "original_value": val,
                    "original_unit": unit,
                    "flag": abnormal_flag,
                    "reference_range": f"{ref_meta['normal_low']}–{ref_meta['normal_high']} {ref_meta['standard_unit']}" if ref_meta else None,
                    "source_page": src_page,
                    "confidence": round(ocr_confidence, 3),
                    "conversion_warning": conv_warning,
                    "verification_status": "needs_review" if ocr_confidence < 0.85 or conv_warning else "extracted",
                }
            )

    # Qualitative findings (Positive/Negative/Reactive/Trace)
    qualitative_findings: List[Dict[str, Any]] = []
    for qm in re.finditer(
        r"\b([A-Za-z][A-Za-z0-9\s/\-]{2,40})\s*[:\-]\s*(positive|negative|reactive|non-reactive|trace|detected|not detected|normal|abnormal)\b",
        text or "",
        re.IGNORECASE,
    ):
        qualitative_findings.append(
            {
                "test": qm.group(1).strip(),
                "result": qm.group(2).strip(),
                "source_page": _find_source_page(qm.group(0), pages_list),
            }
        )

    clinical_findings = _extract_section_lines(text, ("findings", "observations", "clinical findings", "impression", "conclusion"))
    recommendations_in_source = _extract_section_lines(text, ("recommendation", "recommendations", "advice", "plan", "follow up", "follow-up"))

    # Extract basic demographics (age, gender) from report header when present
    patient_details = dict(classification.get("patient_details") or {})
    age_m = re.search(r"\b(?:age|demographics)\s*[:\-]?\s*(\d{1,3})\s*(?:yrs?|years?)?\b", text or "", re.IGNORECASE)
    if age_m and not patient_details.get("age"):
        try:
            age_v = int(age_m.group(1))
            if 1 <= age_v <= 120:
                patient_details["age"] = age_v
        except ValueError:
            pass
    sex_m = re.search(r"\b(male|female)\b", text or "", re.IGNORECASE)
    if sex_m and not patient_details.get("gender"):
        patient_details["gender"] = sex_m.group(1).capitalize()

    missing_info: List[str] = []
    if not classification.get("report_date"):
        missing_info.append("Report date not detected")
    if not biomarkers and not clinical_findings and not qualitative_findings:
        missing_info.append("No structured quantitative biomarkers or labeled clinical findings detected")

    return {
        **classification,
        "patient_details": patient_details,
        "biomarkers": biomarkers,
        "qualitative_findings": qualitative_findings,
        "clinical_findings": clinical_findings,
        "recommendations_in_source": recommendations_in_source,
        "missing_information": missing_info,
        "extraction_warnings": warnings,
    }
