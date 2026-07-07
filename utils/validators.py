"""
utils/validators.py

Input validation helpers. These guard every external input boundary:
uploaded files, pasted job descriptions, and email addresses for report
delivery. Centralizing validation keeps security checks consistent and
auditable rather than scattered inline through the app.
"""

import os
import re
from dataclasses import dataclass
from typing import Optional

from utils.constants import ALLOWED_EXTENSIONS, DEFAULT_MAX_UPLOAD_SIZE_MB, REGEX_PATTERNS
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    is_valid: bool
    error_message: Optional[str] = None


def validate_uploaded_file(file_bytes: bytes, filename: str, max_size_mb: Optional[int] = None) -> ValidationResult:
    """
    Validate an uploaded resume file before it ever reaches the parser.

    Checks:
      - Extension is an allowed type (.pdf only, per spec).
      - File size does not exceed the configured limit.
      - File is not empty / zero bytes.
      - File begins with a valid PDF magic number (%PDF-) to reject
        disguised or corrupted uploads.
    """
    if not filename:
        return ValidationResult(False, "No filename provided.")

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return ValidationResult(False, f"Unsupported file type '{ext}'. Only PDF files are accepted.")

    if not file_bytes:
        return ValidationResult(False, "The uploaded file is empty.")

    size_mb = len(file_bytes) / (1024 * 1024)
    limit_mb = max_size_mb or int(os.getenv("MAX_UPLOAD_SIZE_MB", DEFAULT_MAX_UPLOAD_SIZE_MB))
    if size_mb > limit_mb:
        return ValidationResult(False, f"File size ({size_mb:.1f} MB) exceeds the {limit_mb} MB limit.")

    if not file_bytes.startswith(b"%PDF-"):
        return ValidationResult(False, "File does not appear to be a valid PDF (missing PDF header).")

    logger.info("Uploaded file '%s' passed validation (%.2f MB).", filename, size_mb)
    return ValidationResult(True)


def validate_email_address(email: str) -> ValidationResult:
    """Validate an email address format for report delivery."""
    if not email or not email.strip():
        return ValidationResult(False, "Email address is required.")

    email = email.strip()
    if not re.fullmatch(REGEX_PATTERNS["email"], email):
        return ValidationResult(False, "Please enter a valid email address.")

    return ValidationResult(True)


def validate_job_description(text: str, min_words: int = 15) -> ValidationResult:
    """Validate a pasted custom job description has enough content to be useful."""
    if not text or not text.strip():
        return ValidationResult(False, "Job description cannot be empty.")

    word_count = len(text.split())
    if word_count < min_words:
        return ValidationResult(
            False,
            f"Job description seems too short ({word_count} words). "
            f"Please paste at least {min_words} words for accurate matching.",
        )

    return ValidationResult(True)


def validate_resume_text(extracted_text: str, min_words: int = 50) -> ValidationResult:
    """
    Validate that text extraction actually produced usable content.
    This prevents the app from ever scoring an empty/garbled extraction,
    which is a common source of "fake" scores in naive implementations.
    """
    if not extracted_text or not extracted_text.strip():
        return ValidationResult(
            False,
            "No text could be extracted from this PDF. It may be a scanned image; "
            "OCR will be attempted automatically.",
        )

    word_count = len(extracted_text.split())
    if word_count < min_words:
        return ValidationResult(
            False,
            f"Extracted text is too short ({word_count} words) to reliably analyze. "
            "The PDF may be corrupted, mostly images, or nearly empty.",
        )

    return ValidationResult(True)
