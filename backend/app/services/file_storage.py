import hashlib
import re
from pathlib import Path
from typing import Tuple

from app.core.config import get_settings

ALLOWED_EXTENSIONS = {".json", ".xlsx", ".csv", ".zip"}


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "upload.bin"


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def save_client_file(
    *,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    original_filename: str,
    content: bytes,
) -> Tuple[str, str, str]:
    """
    Persist original uploaded bytes unmodified inside client- and GSTIN-scoped vault.
    Returns (stored_path_str, sha256_hash, file_format).
    """
    settings = get_settings()
    if len(content) > settings.max_upload_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB")

    safe_name = sanitize_filename(original_filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format '{ext}'. Supported formats: JSON, XLSX, CSV, ZIP."
        )

    sha = compute_sha256(content)
    target_dir = (
        settings.storage_path
        / "clients"
        / str(client_id)
        / "gstins"
        / str(gstin_id)
        / "uploads"
        / tax_period
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{sha[:12]}_{safe_name}"
    if not target_path.exists():
        target_path.write_bytes(content)

    fmt_map = {".json": "JSON", ".xlsx": "XLSX", ".csv": "CSV", ".zip": "ZIP"}
    return str(target_path), sha, fmt_map[ext]
