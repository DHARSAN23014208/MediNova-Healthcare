"""
MediNova Upload Retention & TTL Cleanup Service
===============================================
Enforces strict retention policy for temporary diagnostic image uploads.
Automatically prunes temporary medical scans exceeding their retention window (default 30 mins)
to satisfy healthcare data minimization and prevent disk exhaustion.
"""

import os
import time
import logging

logger = logging.getLogger("medinova.upload_cleanup")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PRIVATE_UPLOADS_DIR = os.path.join(BASE_DIR, "private_uploads")
DEFAULT_RETENTION_SECONDS = 1800  # 30 minutes (matches preview token lifetime)


def cleanup_expired_uploads(upload_dir: str = PRIVATE_UPLOADS_DIR, max_age_seconds: int = DEFAULT_RETENTION_SECONDS) -> int:
    """
    Deletes files in upload_dir older than max_age_seconds.
    Returns count of pruned files.
    """
    if not os.path.isdir(upload_dir):
        return 0

    now = time.time()
    pruned_count = 0

    try:
        for fname in os.listdir(upload_dir):
            if fname.startswith("."):
                continue  # skip .gitkeep or hidden files
            fpath = os.path.join(upload_dir, fname)
            if os.path.isfile(fpath):
                try:
                    mtime = os.path.getmtime(fpath)
                    if (now - mtime) > max_age_seconds:
                        os.remove(fpath)
                        pruned_count += 1
                        logger.info(f"[TTL CLEANUP] Pruned expired temporary upload: {fname}")
                except OSError as e:
                    logger.warning(f"[TTL CLEANUP] Could not remove {fname}: {e}")
    except Exception as e:
        logger.error(f"[TTL CLEANUP ERROR] Directory sweep failed: {e}")

    return pruned_count
