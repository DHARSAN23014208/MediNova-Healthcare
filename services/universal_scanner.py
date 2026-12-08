"""Universal Medical Intelligence Scanner 2.0 Orchestrator & Job Persistence."""

import datetime
import hashlib
import io
import json
import os
import sqlite3
import threading
import uuid
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image

from services.ocr.adapters import get_best_ocr_adapter
from services.pdf_processing.pdf_extractor import extract_pdf_pages
from services.medical_extraction.extractor import extract_medical_document
from utils.disease_compatibility import evaluate_13_disease_compatibility
from utils.recommendation_engine import generate_general_recommendations

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JOBS_DB_PATH = os.environ.get("UNIVERSAL_SCANNER_DB", os.path.join(BASE_DIR, "universal_scanner_jobs.db"))
_DB_LOCK = threading.Lock()


def _init_jobs_db() -> None:
    with _DB_LOCK:
        conn = sqlite3.connect(JOBS_DB_PATH, timeout=5.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS universal_scan_jobs (
                    job_id TEXT PRIMARY KEY,
                    owner_hash TEXT NOT NULL,
                    file_sha256 TEXT NOT NULL,
                    filenames_json TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    routing_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


_init_jobs_db()


def _hash_owner(owner_id: str) -> str:
    return hashlib.sha256((owner_id or "anonymous").encode("utf-8")).hexdigest()[:24]


def _extract_single_file(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    _, ext = os.path.splitext(filename.lower())
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    if ext == ".pdf":
        pdf_res = extract_pdf_pages(file_bytes)
        return {
            "filename": filename,
            "file_sha256": file_hash,
            "format": "pdf",
            "page_count": pdf_res["page_count"],
            "processed_pages": pdf_res["processed_pages"],
            "pages": pdf_res["pages"],
            "text": pdf_res["text"],
            "ocr_confidence": pdf_res["confidence"],
            "warnings": pdf_res["warnings"],
        }

    # Image file (.jpg, .jpeg, .png, .webp)
    img = Image.open(io.BytesIO(file_bytes))
    img.verify()
    img = Image.open(io.BytesIO(file_bytes))
    adapter = get_best_ocr_adapter()
    ocr_res = adapter.extract_page(img, page_num=1)
    return {
        "filename": filename,
        "file_sha256": file_hash,
        "format": ext.lstrip("."),
        "page_count": 1,
        "processed_pages": 1,
        "pages": [
            {
                "page": 1,
                "method": f"ocr_{ocr_res.engine}",
                "text": ocr_res.text,
                "confidence": ocr_res.confidence,
                "blocks": [b.__dict__ for b in ocr_res.blocks[:200]],
                "warnings": ocr_res.warnings,
            }
        ],
        "text": ocr_res.text,
        "ocr_confidence": ocr_res.confidence,
        "warnings": ocr_res.warnings,
    }


def run_universal_scan_job(
    files_payload: List[Tuple[bytes, str]],
    owner_id: str,
) -> Dict[str, Any]:
    """
    Processes one or multiple uploaded medical documents, detects duplicates,
    extracts structured biomarkers & findings, evaluates 13-disease compatibility,
    and generates safe recommendations without executing ML until user verification.
    """
    job_id = f"USCAN-{uuid.uuid4().hex[:12].upper()}"
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    owner_hash = _hash_owner(owner_id)

    seen_hashes = set()
    file_results: List[Dict[str, Any]] = []
    duplicate_files: List[str] = []
    all_pages: List[Dict[str, Any]] = []
    all_texts: List[str] = []
    confs: List[float] = []
    warnings: List[str] = []

    page_offset = 0
    for f_bytes, fname in files_payload:
        f_hash = hashlib.sha256(f_bytes).hexdigest()
        if f_hash in seen_hashes:
            duplicate_files.append(fname)
            continue
        seen_hashes.add(f_hash)

        parsed = _extract_single_file(f_bytes, fname)
        file_results.append(
            {
                "filename": fname,
                "file_sha256": f_hash,
                "format": parsed["format"],
                "page_count": parsed["page_count"],
                "ocr_confidence": parsed["ocr_confidence"],
            }
        )
        for p in parsed["pages"]:
            p_copy = dict(p)
            p_copy["source_file"] = fname
            p_copy["page"] = p["page"] + page_offset
            all_pages.append(p_copy)
        page_offset += parsed["processed_pages"]
        if parsed["text"]:
            all_texts.append(parsed["text"])
        if parsed["ocr_confidence"] > 0:
            confs.append(parsed["ocr_confidence"])
        warnings.extend(parsed["warnings"])

    if duplicate_files:
        warnings.append(f"Skipped duplicate upload(s): {', '.join(duplicate_files)}")

    combined_text = "\n\n".join(all_texts)
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
    primary_name = files_payload[0][1] if files_payload else "report"

    extraction = extract_medical_document(
        text=combined_text,
        filename=primary_name,
        pages=all_pages,
        ocr_confidence=avg_conf or 0.9,
    )
    extraction["extraction_warnings"] = list(dict.fromkeys(extraction.get("extraction_warnings", []) + warnings))

    compatibility = evaluate_13_disease_compatibility(extraction)
    recommendations = generate_general_recommendations(extraction, compatibility)

    combined_hash = hashlib.sha256("".join(sorted(seen_hashes)).encode("utf-8")).hexdigest()
    result_payload = {
        "job_id": job_id,
        "status": "awaiting_verification" if compatibility["compatible_ready_count"] > 0 else "completed_general_guidance",
        "files": file_results,
        "duplicate_files": duplicate_files,
        "page_count": sum(f["page_count"] for f in file_results),
        "ocr_confidence": avg_conf,
        "raw_text_preview": combined_text[:4000],
        "extraction": extraction,
        "compatibility": compatibility,
        "recommendations": recommendations,
        "ml_predictions": [],
        "verified": False,
        "created_at": now,
    }

    with _DB_LOCK:
        conn = sqlite3.connect(JOBS_DB_PATH, timeout=5.0)
        try:
            conn.execute(
                """
                INSERT INTO universal_scan_jobs
                (job_id, owner_hash, file_sha256, filenames_json, document_type, routing_path, status, result_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    owner_hash,
                    combined_hash,
                    json.dumps([f["filename"] for f in file_results]),
                    extraction.get("document_type", "unknown"),
                    compatibility["routing_path"],
                    result_payload["status"],
                    json.dumps(result_payload),
                    now,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    return result_payload


def get_scan_job(job_id: str, owner_id: str, is_admin: bool = False) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    owner_hash = _hash_owner(owner_id)
    with _DB_LOCK:
        conn = sqlite3.connect(JOBS_DB_PATH, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute("SELECT * FROM universal_scan_jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                return False, None, "Scan job not found."
            if not is_admin and row["owner_hash"] != owner_hash:
                return False, None, "Forbidden: scan job belongs to another patient session."
            return True, json.loads(row["result_json"]), ""
        finally:
            conn.close()


def verify_and_execute_compatible_models(
    job_id: str,
    owner_id: str,
    edited_biomarkers: List[Dict[str, Any]],
    disease_insights: Dict[str, Any],
    patient_context: Optional[Dict[str, Any]] = None,
    is_admin: bool = False,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """
    Re-evaluates compatibility on user-verified biomarkers and executes compatible
    Engine A ML models independently without fabricating missing values.
    """
    ok, job_data, err = get_scan_job(job_id, owner_id, is_admin=is_admin)
    if not ok or job_data is None:
        return False, None, err

    from utils.biomarker_normalizer import BiomarkerNormalizer
    from utils.inference_service import run_clinical_screening

    normalizer = BiomarkerNormalizer()
    verified_bms: List[Dict[str, Any]] = []
    for item in edited_biomarkers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("canonical_name") or "").strip()
        val_raw = item.get("value")
        unit = str(item.get("unit") or "").strip()
        if not name or val_raw in (None, ""):
            continue
        try:
            val_num = float(val_raw)
        except (TypeError, ValueError):
            continue
        canon = normalizer.resolve_canonical_name(name) or str(item.get("canonical_name") or name.lower())
        norm_obj = normalizer.normalize_biomarker(name, val_num, unit, confidence=1.0)
        if norm_obj:
            b_dict = norm_obj.to_dict()
            b_dict["canonical_name"] = canon
            b_dict["verification_status"] = "verified_by_user"
            verified_bms.append(b_dict)
        else:
            verified_bms.append(
                {
                    "canonical_name": canon,
                    "name": name,
                    "value": val_num,
                    "unit": unit,
                    "flag": "UNVERIFIED_RANGE",
                    "verification_status": "verified_by_user",
                }
            )

    extraction = dict(job_data.get("extraction", {}))
    extraction["biomarkers"] = verified_bms
    if patient_context:
        merged_ctx = dict(extraction.get("patient_details") or {})
        merged_ctx.update(patient_context)
        extraction["patient_details"] = merged_ctx

    compatibility = evaluate_13_disease_compatibility(extraction, patient_context=extraction.get("patient_details"))
    ml_predictions: List[Dict[str, Any]] = []

    for mod in compatibility.get("compatible_models", []):
        did = mod["disease_id"]
        payload = {k: v["value"] for k, v in mod.get("matched_features", {}).items()}
        ok_inf, res_inf, inf_err = run_clinical_screening(did, payload, disease_insights, is_scanner=True)
        if ok_inf:
            ml_predictions.append(
                {
                    "disease_id": did,
                    "display_name": mod["display_name"],
                    "prediction": res_inf.get("prediction"),
                    "is_positive": res_inf.get("is_positive"),
                    "confidence_score": res_inf.get("confidence_score"),
                    "calibrated_probability": res_inf.get("calibrated_probability", False),
                    "specialty_routing": res_inf.get("specialty_routing"),
                }
            )
        else:
            ml_predictions.append(
                {
                    "disease_id": did,
                    "display_name": mod["display_name"],
                    "error": inf_err,
                }
            )

    recommendations = generate_general_recommendations(extraction, compatibility, ml_predictions)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    job_data["extraction"] = extraction
    job_data["compatibility"] = compatibility
    job_data["ml_predictions"] = ml_predictions
    job_data["recommendations"] = recommendations
    job_data["verified"] = True
    job_data["status"] = "completed_verified"
    job_data["updated_at"] = now

    with _DB_LOCK:
        conn = sqlite3.connect(JOBS_DB_PATH, timeout=5.0)
        try:
            conn.execute(
                """
                UPDATE universal_scan_jobs
                SET routing_path = ?, status = ?, result_json = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    compatibility["routing_path"],
                    job_data["status"],
                    json.dumps(job_data),
                    now,
                    job_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    return True, job_data, ""


def list_owner_scan_history(owner_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    owner_hash = _hash_owner(owner_id)
    with _DB_LOCK:
        conn = sqlite3.connect(JOBS_DB_PATH, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT job_id, filenames_json, document_type, routing_path, status, created_at, updated_at
                FROM universal_scan_jobs
                WHERE owner_hash = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (owner_hash, max(1, min(limit, 50))),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["filenames"] = json.loads(d.pop("filenames_json", "[]"))
                out.append(d)
            return out
        finally:
            conn.close()
