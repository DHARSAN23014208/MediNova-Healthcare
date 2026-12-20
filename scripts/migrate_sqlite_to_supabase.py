"""
MediNova SQLite -> Supabase Idempotent Migration & Reconciliation Script
========================================================================
- Defaults strictly to --dry-run (pass explicit --apply to write to Supabase).
- Opens local SQLite DBs strictly read-only (?mode=ro) and never deletes them.
- Filters out obvious synthetic/test rows.
- Computes SHA-256 digests for private_uploads/ files without modifying them.
- Never prints secrets, tokens, emails, or patient clinical payloads.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Optionally load .env silently without ever printing values.
try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv(REPO_ROOT / ".env", override=False)
except Exception:
    pass

from utils.supabase_service import (  # noqa: E402
    _auth_headers,
    get_supabase_url,
    is_supabase_admin_configured,
    save_appointment_record,
    save_medical_report_record,
    save_screening_record,
)

SYNTHETIC_EMAIL_SUFFIXES = (
    "@test.local",
    "@example.com",
    "@example.org",
    "@example.net",
    "@mock.local",
    "@invalid",
)

SYNTHETIC_NAME_MARKERS = (
    "test patient",
    "mock",
    "synthetic",
    "dummy patient",
    "smoke test",
    "pytest",
)

SYNTHETIC_REF_PREFIXES = (
    "TEST-",
    "MOCK-",
    "SYNTH-",
    "DUMMY-",
)


def _is_synthetic_email(email: str) -> bool:
    low = (email or "").strip().lower()
    return any(low.endswith(suffix) for suffix in SYNTHETIC_EMAIL_SUFFIXES)


def _has_synthetic_marker(text: str) -> bool:
    low = (text or "").strip().lower()
    return any(marker in low for marker in SYNTHETIC_NAME_MARKERS)


def _is_synthetic_appointment(row: Dict[str, Any]) -> bool:
    ref = str(row.get("reference_id") or "").strip().upper()
    if any(ref.startswith(p) for p in SYNTHETIC_REF_PREFIXES):
        return True
    if _is_synthetic_email(str(row.get("email") or "")):
        return True
    if _has_synthetic_marker(str(row.get("patient_name") or "")):
        return True
    return False


def _is_synthetic_report(row: Dict[str, Any]) -> bool:
    rep_id = str(row.get("report_id") or "").strip().upper()
    if any(rep_id.startswith(p) for p in SYNTHETIC_REF_PREFIXES):
        return True
    if _has_synthetic_marker(str(row.get("condition_title") or "")):
        return True
    if _has_synthetic_marker(str(row.get("prediction_text") or "")):
        return True
    return False


def _is_synthetic_scan_job(row: Dict[str, Any]) -> bool:
    job_id = str(row.get("job_id") or "").strip().upper()
    if any(job_id.startswith(p) for p in SYNTHETIC_REF_PREFIXES):
        return True
    if _has_synthetic_marker(str(row.get("filenames_json") or "")):
        return True
    return False


def _open_sqlite_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    )
    return cur.fetchone() is not None


def _read_table_rows(db_path: Path, table_name: str) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = _open_sqlite_readonly(db_path)
    try:
        if not _table_exists(conn, table_name):
            return []
        cur = conn.execute(f'SELECT * FROM "{table_name}"')
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fetch_existing_column_values(table: str, column: str, page_size: int = 1000) -> Tuple[Set[str], bool]:
    """
    Fetches all existing values for a single unique key column from Supabase PostgREST.
    Returns (values_set, queried_ok).
    """
    if not is_supabase_admin_configured():
        return set(), False

    found: Set[str] = set()
    base = get_supabase_url()
    headers = _auth_headers(use_service_role=True)
    offset = 0
    try:
        while True:
            resp = requests.get(
                f"{base}/rest/v1/{table}",
                headers=headers,
                params={
                    "select": column,
                    "limit": str(page_size),
                    "offset": str(offset),
                },
                timeout=10,
            )
            if resp.status_code != 200:
                return found, False
            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                val = item.get(column) if isinstance(item, dict) else None
                if val is not None and str(val).strip():
                    found.add(str(val).strip())
            if len(batch) < page_size:
                break
            offset += page_size
        return found, True
    except Exception:
        return found, False


def _fetch_existing_scan_job_ids(page_size: int = 1000) -> Tuple[Set[str], bool]:
    """Fetches `summary_json.job_id` values already migrated into `public.screening_records`."""
    if not is_supabase_admin_configured():
        return set(), False

    found: Set[str] = set()
    base = get_supabase_url()
    headers = _auth_headers(use_service_role=True)
    offset = 0
    try:
        while True:
            resp = requests.get(
                f"{base}/rest/v1/screening_records",
                headers=headers,
                params={
                    "select": "summary_json",
                    "is_scanner_extracted": "eq.true",
                    "limit": str(page_size),
                    "offset": str(offset),
                },
                timeout=10,
            )
            if resp.status_code != 200:
                return found, False
            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                summary = item.get("summary_json") if isinstance(item, dict) else None
                if isinstance(summary, dict) and summary.get("job_id"):
                    found.add(str(summary["job_id"]).strip())
            if len(batch) < page_size:
                break
            offset += page_size
        return found, True
    except Exception:
        return found, False


def _scan_private_uploads(uploads_dir: Path) -> List[Dict[str, Any]]:
    if not uploads_dir.exists():
        return []
    entries: List[Dict[str, Any]] = []
    for root_dir, _, filenames in os.walk(uploads_dir):
        for name in sorted(filenames):
            fp = Path(root_dir) / name
            if not fp.is_file():
                continue
            entries.append({
                "rel_path": fp.relative_to(uploads_dir).as_posix(),
                "size_bytes": fp.stat().st_size,
                "sha256": _sha256_file(fp),
                "is_synthetic": _has_synthetic_marker(name),
            })
    return entries


def _parse_json_dict(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except (TypeError, ValueError):
            pass
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotent SQLite-to-Supabase reconciliation & migration tool."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Read-only reconciliation report without writing to Supabase (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Explicitly write eligible non-existing records to Supabase.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root containing SQLite DBs and private_uploads/.",
    )
    args = parser.parse_args()
    apply_mode = bool(args.apply)
    root: Path = args.root.resolve()

    apt_db = root / "medinova_appointments.db"
    rep_db = root / "report_verifications.db"
    scan_db = root / "universal_scanner_jobs.db"
    uploads_dir = root / "private_uploads"

    admin_ready = is_supabase_admin_configured()
    print("=" * 72)
    print(f"MediNova SQLite -> Supabase Migration ({'APPLY' if apply_mode else 'DRY-RUN'})")
    print("=" * 72)
    print(f"Repository root       : {root}")
    print(f"Supabase admin ready  : {'YES' if admin_ready else 'NO (offline / key unset)'}")
    print("-" * 72)

    if apply_mode and not admin_ready:
        print("ERROR: --apply requires SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY.")
        return 2

    # 1. Read local SQLite data (read-only)
    raw_appointments = _read_table_rows(apt_db, "appointments")
    raw_reports_apt = _read_table_rows(apt_db, "report_verifications")
    raw_reports_main = _read_table_rows(rep_db, "report_verifications")
    raw_scan_jobs = _read_table_rows(scan_db, "universal_scan_jobs")
    upload_files = _scan_private_uploads(uploads_dir)

    # Deduplicate report_verifications across both SQLite DBs by report_id
    combined_reports_map: Dict[str, Dict[str, Any]] = {}
    dup_reports = 0
    for row in raw_reports_apt + raw_reports_main:
        rid = str(row.get("report_id") or "").strip()
        if not rid:
            continue
        key = rid.upper()
        if key in combined_reports_map:
            dup_reports += 1
            continue
        combined_reports_map[key] = row
    deduped_reports = list(combined_reports_map.values())

    # 2. Filter synthetic rows
    eligible_apts = [r for r in raw_appointments if not _is_synthetic_appointment(r)]
    skipped_apts = len(raw_appointments) - len(eligible_apts)

    eligible_reports = [r for r in deduped_reports if not _is_synthetic_report(r)]
    skipped_reports = len(deduped_reports) - len(eligible_reports)

    eligible_scans = [r for r in raw_scan_jobs if not _is_synthetic_scan_job(r)]
    skipped_scans = len(raw_scan_jobs) - len(eligible_scans)

    eligible_uploads = [u for u in upload_files if not u["is_synthetic"]]
    skipped_uploads = len(upload_files) - len(eligible_uploads)
    scan_hashes = {str(r.get("file_sha256") or "").strip().lower() for r in eligible_scans if r.get("file_sha256")}
    uploads_matched_to_scan = sum(1 for u in eligible_uploads if u["sha256"].lower() in scan_hashes)

    # 3. Query Supabase for already-migrated keys (read-only)
    existing_apt_refs, apt_queried = _fetch_existing_column_values("appointments", "reference_id")
    existing_rep_ids, rep_queried = _fetch_existing_column_values("medical_reports", "report_id")
    existing_scan_ids, scan_queried = _fetch_existing_scan_job_ids()

    already_apts = sum(1 for r in eligible_apts if str(r.get("reference_id") or "").strip() in existing_apt_refs)
    to_migrate_apts = [r for r in eligible_apts if str(r.get("reference_id") or "").strip() not in existing_apt_refs]

    existing_rep_ids_upper = {rid.upper() for rid in existing_rep_ids}
    already_reports = sum(
        1 for r in eligible_reports if str(r.get("report_id") or "").strip().upper() in existing_rep_ids_upper
    )
    to_migrate_reports = [
        r for r in eligible_reports if str(r.get("report_id") or "").strip().upper() not in existing_rep_ids_upper
    ]

    already_scans = sum(1 for r in eligible_scans if str(r.get("job_id") or "").strip() in existing_scan_ids)
    to_migrate_scans = [r for r in eligible_scans if str(r.get("job_id") or "").strip() not in existing_scan_ids]

    # 4. Optionally apply writes
    applied_apts = err_apts = 0
    applied_reports = err_reports = 0
    applied_scans = err_scans = 0

    if apply_mode:
        for row in to_migrate_apts:
            if save_appointment_record(row, user_id=None):
                applied_apts += 1
            else:
                err_apts += 1

        for row in to_migrate_reports:
            saved = save_medical_report_record(
                report_id=str(row.get("report_id") or ""),
                user_id=None,
                module_name=str(row.get("module_name") or "general"),
                condition_title=str(row.get("condition_title") or "Clinical Report"),
                prediction_text=str(row.get("prediction_text") or "Pending"),
                verification_hash=str(row.get("verification_hash") or ""),
                is_positive=bool(row.get("is_positive")),
                confidence_score=row.get("confidence_score"),
                is_scanner_extracted=bool(row.get("is_scanner_extracted")),
                summary_json=_parse_json_dict(row.get("summary_json")),
            )
            if saved:
                applied_reports += 1
            else:
                err_reports += 1

        for row in to_migrate_scans:
            result_data = _parse_json_dict(row.get("result_json"))
            summary = {
                "job_id": str(row.get("job_id") or ""),
                "file_sha256": str(row.get("file_sha256") or ""),
                "document_type": str(row.get("document_type") or ""),
                "routing_path": str(row.get("routing_path") or ""),
                "status": str(row.get("status") or ""),
                "result": result_data,
            }
            saved = save_screening_record(
                user_id=None,
                module_name=str(row.get("routing_path") or "universal_scanner"),
                condition_title=str(row.get("document_type") or "Scanned Document"),
                prediction_text=str(row.get("status") or "COMPLETED"),
                is_positive=False,
                confidence_score=None,
                is_scanner_extracted=True,
                summary_json=summary,
            )
            if saved:
                applied_scans += 1
            else:
                err_scans += 1

    # 5. Print reconciliation summary (NO PII, NO secrets)
    def _already_label(count: int, queried: bool) -> str:
        return str(count) if queried else f"{count} (remote check skipped)"

    print(f"appointments (medinova_appointments.db):")
    print(f"  total={len(raw_appointments)} | eligible={len(eligible_apts)} | skipped_synthetic={skipped_apts} | already_in_supabase={_already_label(already_apts, apt_queried)} | pending={len(to_migrate_apts)}")
    if apply_mode:
        print(f"  applied={applied_apts} | errors={err_apts}")

    print(f"report_verifications (merged report_verifications.db + medinova_appointments.db):")
    print(f"  raw_apt_db={len(raw_reports_apt)} | raw_main_db={len(raw_reports_main)} | duplicates_removed={dup_reports}")
    print(f"  total_unique={len(deduped_reports)} | eligible={len(eligible_reports)} | skipped_synthetic={skipped_reports} | already_in_supabase={_already_label(already_reports, rep_queried)} | pending={len(to_migrate_reports)}")
    if apply_mode:
        print(f"  applied={applied_reports} | errors={err_reports}")

    print(f"universal_scan_jobs (universal_scanner_jobs.db -> screening_records):")
    print(f"  total={len(raw_scan_jobs)} | eligible={len(eligible_scans)} | skipped_synthetic={skipped_scans} | already_in_supabase={_already_label(already_scans, scan_queried)} | pending={len(to_migrate_scans)}")
    if apply_mode:
        print(f"  applied={applied_scans} | errors={err_scans}")

    total_upload_bytes = sum(u["size_bytes"] for u in eligible_uploads)
    print(f"private_uploads/ (read-only SHA-256 inventory; owner UUID required before upload):")
    print(f"  total={len(upload_files)} | eligible={len(eligible_uploads)} | skipped_synthetic={skipped_uploads} | total_bytes={total_upload_bytes} | matched_scan_sha256={uploads_matched_to_scan}")
    for u in eligible_uploads:
        print(f"    - sha256={u['sha256'][:16]}... size={u['size_bytes']}B path={u['rel_path']}")

    print("-" * 72)
    if apply_mode:
        print(f"DONE (APPLY). Local SQLite DBs and private_uploads/ were NOT modified or deleted.")
    else:
        print("DONE (DRY-RUN). No data was written to Supabase. Re-run with --apply to migrate.")
    print("=" * 72)
    return 0 if (err_apts + err_reports + err_scans) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
