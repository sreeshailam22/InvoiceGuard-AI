"""Secure file upload validation, hashing, storage, and path-safe retrieval."""

import hashlib
import re
import uuid
from pathlib import Path
from fastapi import HTTPException, status

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def sanitize_filename(filename: str) -> str:
    """Strip directory parts and unsafe characters from user-supplied filenames."""
    base = Path(filename or "invoice").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned[:180] or "invoice"


def detect_file_type_from_magic(content: bytes) -> str | None:
    """Inspect leading magic bytes so spoofed extensions cannot pass validation."""
    if content.startswith(b"%PDF-"):
        return ".pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return None


def validate_and_hash_upload(
    filename: str,
    content_type: str | None,
    content: bytes,
    max_size_bytes: int,
) -> tuple[str, str, str, str]:
    """Validate file size, extension, and magic bytes; return (safe_name, ext, mime_type, sha256)."""
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(content) > max_size_bytes:
        max_mb = round(max_size_bytes / (1024 * 1024), 1)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {max_mb} MB.",
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Only PDF, JPG, JPEG, and PNG files are allowed.",
        )

    detected_ext = detect_file_type_from_magic(content)
    if detected_ext is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File contents do not match a valid PDF, JPEG, or PNG signature.",
        )

    if (ext in {".jpg", ".jpeg"} and detected_ext != ".jpg") or (
        ext in {".pdf", ".png"} and detected_ext != ext
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension ({ext}) does not match actual file signature ({detected_ext}).",
        )

    canonical_mime = ALLOWED_MIME_TYPES[ext]
    if content_type and content_type.lower() not in {
        "application/pdf",
        "image/jpeg",
        "image/jpg",
        "image/png",
        "application/octet-stream",
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type: {content_type}.",
        )

    file_hash = hashlib.sha256(content).hexdigest()
    return safe_name, ext, canonical_mime, file_hash


def save_upload_safely(upload_dir: str, ext: str, content: bytes) -> tuple[str, Path]:
    """Save file using a UUID filename inside the confined upload directory."""
    root = Path(upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    target_path = (root / stored_name).resolve()

    if target_path.parent != root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage target path.",
        )

    target_path.write_bytes(content)
    return stored_name, target_path


def resolve_safe_upload_path(upload_dir: str, stored_file_name: str) -> Path:
    """Resolve stored file path strictly inside upload_dir, blocking path traversal."""
    root = Path(upload_dir).resolve()
    candidate = (root / Path(stored_file_name).name).resolve()
    if candidate.parent != root or not candidate.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice document file not found on storage.",
        )
    return candidate
