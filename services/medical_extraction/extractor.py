"""Extracts structured biomarkers, qualitative results, findings, and recommendations."""

import re
from typing import Any, Dict, List, Optional

from utils.biomarker_normalizer import (
    BiomarkerNormalizer,
    REFERENCE_INTERVALS,
    clean_ocr_numeric,
    enrich_biomarker_patient_fields,
    build_patient_summary,
)
from utils.document_classifier import classify_medical_document

_normalizer = BiomarkerNormalizer()

# Additional common panels (Lipid, CBC, Electrolytes, Vitamins, Thyroid, Metabolic) for general extraction
_OCR_NUM = r"([+\-]?[0-9OoIl|]+(?:[ \t]*[.,][ \t]*[0-9OoIl|]+)?)"
GENERAL_ANALYTE_PATTERNS = [
    ("total_cholesterol", "Total Cholesterol", "mg/dL", rf"(?:total\s+cholesterol|cholesterol\s+total|\btc\b)\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mg/dL|mmol/L)?"),
    ("hdl", "HDL Cholesterol", "mg/dL", rf"\bhdl(?:\s+cholesterol|[\-\s]*c)?\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mg/dL|mmol/L)?"),
    ("ldl", "LDL Cholesterol", "mg/dL", rf"\bldl(?:\s+cholesterol|[\-\s]*c)?\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mg/dL|mmol/L)?"),
    ("triglycerides", "Triglycerides", "mg/dL", rf"\b(?:triglycerides?|tg)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mg/dL|mmol/L)?"),
    ("hemoglobin", "Hemoglobin", "g/dL", rf"\b(?:hemoglobin|haemoglobin|hgb|hb)\b(?!\s*a1c)\s*[:\-|\t]?\s*{_OCR_NUM}\s*(g/dL|g/L|mmol/L)?"),
    ("mcv", "MCV", "fL", rf"\bmcv\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(fL)?"),
    ("mch", "MCH", "pg", rf"\bmch\b(?!c)\s*[:\-|\t]?\s*{_OCR_NUM}\s*(pg)?"),
    ("mchc", "MCHC", "g/dL", rf"\bmchc\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(g/dL|%)?"),
    ("wbc", "White Blood Cell Count (WBC)", "cells/µL", rf"\b(?:wbc(?:\s+count)?|tlc|total\s+leukocyte\s+count)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(cells/[uµ]L|10\^3/[uµ]L|k/[uµ]L|/cumm)?"),
    ("platelet_count", "Platelet Count", "10^3/µL", rf"\b(?:platelets?(?:\s+count)?|plt)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(10\^3/[uµ]L|lakhs?/cumm|cells/[uµ]L)?"),
    ("total_t3", "Total Triiodothyronine (TT3)", "nmol/L", rf"(?<!free\s)\b(?:total\s*t3|tt3|t3\s*total)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(nmol/L|ng/dL)?"),
    ("total_t4", "Total Thyroxine (TT4)", "nmol/L", rf"(?<!free\s)\b(?:total\s*t4|tt4|t4\s*total)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(nmol/L|[uµ]g/dL|mcg/dL)?"),
    ("vitamin_d", "Vitamin D (25-OH)", "ng/mL", rf"\b(?:vitamin\s*d|25[\-\s]*oh\s*vitamin\s*d)\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(ng/mL|nmol/L)?"),
    ("vitamin_b12", "Vitamin B12", "pg/mL", rf"\bvitamin\s*b12\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(pg/mL|pmol/L)?"),
    ("sodium", "Serum Sodium (Na+)", "mEq/L", rf"\b(?:serum\s+)?sodium\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mEq/L|mmol/L)?"),
    ("potassium", "Serum Potassium (K+)", "mEq/L", rf"\b(?:serum\s+)?potassium\b\s*[:\-|\t]?\s*{_OCR_NUM}\s*(mEq/L|mmol/L)?"),
    ("bmi", "Body Mass Index (BMI)", "kg/m2", rf"(?:body\s+mass\s+index\s*(?:\(bmi\))?|\bbmi\b)\s*[:\-|\t]?\s*{_OCR_NUM}\s*(kg/m2|kg/m²)?"),
]

# Value token regex allowing OCR-damaged digits (O/o/l/I/|), stray spaces around decimals/commas, or spaced digits
_VAL_TOKEN_RE = r"([0-9OoIl|]+(?:[ \t]*[.,][ \t]*[0-9OoIl|]+|[ \t]+[0-9OoIl|](?=[ \t]+[0-9OoIl|]|\b))*)"
_UNIT_TOKEN_RE = r"([a-zA-Z%µ/0-9\^\*]+)"
_REF_OPT_RE = r"(?:\s*(?:\(|\[)?(?:ref|normal|range)?[:\s]*(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)\)?)?"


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

        # Parse candidate "Name: Value Unit (Ref: ...)", pipe/tab/colon-less rows, combined BP, AND multi-line PDF table rows
        p_lines = [ln.strip() for ln in p_text.splitlines() if ln.strip()]
        for idx, line_s in enumerate(p_lines):
            # Special combined blood pressure pattern: e.g. "Blood Pressure: 138/86 mmHg" or "BP 138/86"
            bp_m = re.search(
                r"\b(?:blood\s+pressure|bp)\b\s*[:\-|\t]?\s*(\d{2,3})\s*/\s*(\d{2,3})\s*(mmhg)?",
                line_s,
                re.IGNORECASE,
            )
            if bp_m:
                sys_v, dia_v = float(bp_m.group(1)), float(bp_m.group(2))
                if 50 <= sys_v <= 280 and 30 <= dia_v <= 180:
                    for bp_canon, bp_label, bp_val in (
                        ("systolic_bp", "Systolic Blood Pressure", sys_v),
                        ("diastolic_bp", "Diastolic Blood Pressure", dia_v),
                    ):
                        if bp_canon not in seen_canonical:
                            bp_norm = _normalizer.normalize_biomarker(
                                bp_label, bp_val, "mmHg", source_text=line_s, confidence=p_conf
                            )
                            if bp_norm:
                                seen_canonical.add(bp_canon)
                                b_item = bp_norm.to_dict()
                                b_item["original_name"] = bp_label
                                b_item["source_page"] = p_num
                                b_item["verification_status"] = "needs_review" if p_conf < 0.85 else "extracted"
                                biomarkers.append(enrich_biomarker_patient_fields(b_item))
                    continue

            raw_name = raw_val_str = raw_unit = ref_range = None
            # (a) Pipe/tab delimited table row: "HbA1c | 6.2 | % | 4.0-5.6"
            if "|" in line_s or "\t" in line_s:
                cols = [c.strip() for c in re.split(r"\s*[|\t]+\s*", line_s) if c.strip()]
                if len(cols) >= 2:
                    c_val, _, _ = clean_ocr_numeric(cols[1])
                    if c_val is not None and _normalizer.resolve_canonical_name(cols[0]):
                        raw_name, raw_val_str = cols[0], cols[1]
                        if len(cols) >= 3 and re.match(r"^[a-zA-Z%µ/0-9\^\*\-]{1,18}$", cols[2]) and not re.match(r"^\d", cols[2]):
                            raw_unit = cols[2]
                            if len(cols) >= 4:
                                rm = re.search(r"(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)", cols[3])
                                if rm:
                                    ref_range = rm.group(1)
                        elif len(cols) >= 3:
                            rm = re.search(r"(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)", cols[2])
                            if rm:
                                ref_range = rm.group(1)

            # (b) Standard "Name: Value Unit (Ref: ...)" or colon-less "Name   Value Unit"
            if not raw_name:
                m = re.match(
                    rf"^([A-Za-z][A-Za-z0-9\s/\-\(\)\.]+?)\s*[:\-]\s*{_VAL_TOKEN_RE}\s*{_UNIT_TOKEN_RE}?{_REF_OPT_RE}",
                    line_s,
                    re.IGNORECASE,
                )
                if m and _normalizer.resolve_canonical_name(m.group(1).strip()):
                    raw_name, raw_val_str, raw_unit, ref_range = m.groups()
                else:
                    # Colon-less tabular spacing (2+ spaces, or label followed directly by numeric + optional unit)
                    m2 = re.match(
                        rf"^([A-Za-z][A-Za-z0-9\s/\-\(\)\.]{{1,48}}?)\s{{1,}}{_VAL_TOKEN_RE}\s*{_UNIT_TOKEN_RE}?{_REF_OPT_RE}",
                        line_s,
                        re.IGNORECASE,
                    )
                    if m2 and _normalizer.resolve_canonical_name(m2.group(1).strip()):
                        raw_name, raw_val_str, raw_unit, ref_range = m2.groups()

            # (c) Multi-line table layout: line[i]=Biomarker, line[i+1]=Value, line[i+2]=Unit?, line[i+3]=Ref?
            if not raw_name and idx + 1 < len(p_lines):
                next_val, _, _ = clean_ocr_numeric(p_lines[idx + 1])
                if next_val is not None:
                    cand_name = re.sub(r"\([^)]*\)", "", line_s).strip()
                    if _normalizer.resolve_canonical_name(line_s) or _normalizer.resolve_canonical_name(cand_name):
                        raw_name = line_s if _normalizer.resolve_canonical_name(line_s) else cand_name
                        raw_val_str = p_lines[idx + 1]
                        if idx + 2 < len(p_lines) and re.match(r"^[a-zA-Z%µ/0-9\^\*\-]{1,18}$", p_lines[idx + 2]) and not p_lines[idx + 2].lower().startswith("ref"):
                            raw_unit = p_lines[idx + 2]
                        if idx + 3 < len(p_lines) and ("ref" in p_lines[idx + 3].lower() or re.match(r"^\(?\d+(?:\.\d+)?\s*[\-\–]\s*\d+", p_lines[idx + 3])):
                            rm = re.search(r"(\d+(?:\.\d+)?\s*[\-\–]\s*\d+(?:\.\d+)?)", p_lines[idx + 3])
                            if rm:
                                ref_range = rm.group(1)

            if not raw_name or not raw_val_str:
                continue
            canon = _normalizer.resolve_canonical_name(raw_name.strip())
            if not canon or canon in seen_canonical:
                continue
            # Avoid extracting "(ref" etc. as unit
            if raw_unit and raw_unit.lower() in ("ref", "normal", "range", "high", "low", "h", "l"):
                raw_unit = None

            cleaned_val, ocr_fixed, _ = clean_ocr_numeric(raw_val_str)
            if cleaned_val is None:
                continue

            norm_res = _normalizer.normalize_biomarker(
                raw_name.strip(),
                raw_val_str,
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
                if ocr_fixed:
                    item["ocr_corrected"] = True
                    item["original_value_raw"] = raw_val_str.strip()
                item["verification_status"] = (
                    "needs_review"
                    if p_conf < 0.85 or ocr_fixed or item.get("conversion_note")
                    else "extracted"
                )
                biomarkers.append(enrich_biomarker_patient_fields(item))

    # Stage B: Scan general panels for additional analytes not matched line-by-line
    for canon, display_name, default_unit, pat in GENERAL_ANALYTE_PATTERNS:
        if canon in seen_canonical:
            continue
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            raw_num_str = m.group(1)
            val, ocr_fixed, _ = clean_ocr_numeric(raw_num_str)
            if val is None:
                continue
            unit = (m.group(2) or default_unit).strip()
            src_page = _find_source_page(m.group(0), pages_list)
            ref_meta = REFERENCE_INTERVALS.get(canon, {})
            norm_val = val
            norm_unit = unit
            abnormal_flag = "UNKNOWN"
            conv_warning = None
            conv_applied = False
            eff_conf = round(min(ocr_confidence, 0.78) if ocr_fixed else ocr_confidence, 3)

            if ref_meta:
                res_obj = _normalizer.normalize_biomarker(
                    display_name, raw_num_str, unit, source_text=m.group(0), confidence=ocr_confidence
                )
                if res_obj:
                    norm_val = res_obj.value
                    norm_unit = res_obj.unit
                    abnormal_flag = res_obj.flag
                    conv_warning = res_obj.conversion_note
                    conv_applied = res_obj.conversion_applied
                    eff_conf = res_obj.confidence

            seen_canonical.add(canon)
            b_item = {
                "canonical_name": canon,
                "name": display_name,
                "original_name": re.split(r"[:\-|\t]", m.group(0), maxsplit=1)[0].strip(),
                "value": norm_val,
                "unit": norm_unit,
                "original_value": val,
                "original_value_raw": raw_num_str.strip(),
                "original_unit": unit,
                "flag": abnormal_flag,
                "reference_range": f"{ref_meta['normal_low']}–{ref_meta['normal_high']} {ref_meta['standard_unit']}" if ref_meta else None,
                "source_page": src_page,
                "source_text": m.group(0).strip(),
                "confidence": eff_conf,
                "conversion_applied": conv_applied,
                "conversion_warning": conv_warning,
                "ocr_corrected": ocr_fixed,
                "verification_status": "needs_review" if eff_conf < 0.85 or ocr_fixed or conv_warning else "extracted",
            }
            biomarkers.append(enrich_biomarker_patient_fields(b_item))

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

    patient_summary = build_patient_summary(
        biomarkers,
        doc_type=classification.get("document_type"),
    )

    return {
        **classification,
        "patient_details": patient_details,
        "biomarkers": biomarkers,
        "qualitative_findings": qualitative_findings,
        "clinical_findings": clinical_findings,
        "recommendations_in_source": recommendations_in_source,
        "missing_information": missing_info,
        "extraction_warnings": warnings,
        "patient_summary": patient_summary,
    }
