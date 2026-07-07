"""
utils/helpers.py

Generic, dependency-light utility functions shared across core modules:
text cleaning, date math, score-band lookups, fuzzy keyword matching,
and safe-formatting helpers. Nothing in here should import from core/
to avoid circular imports; this module sits below core/ in the dependency graph.
"""

import hashlib
import re
from datetime import datetime
from typing import Iterable, List, Tuple

from utils.constants import SCORE_BANDS, VERDICT_BANDS

try:
    from rapidfuzz import fuzz
    _HAS_RAPIDFUZZ = True
except ImportError:                                                   
    _HAS_RAPIDFUZZ = False


def clean_text(text: str) -> str:
    """Normalize whitespace and strip control characters from extracted PDF text."""
    if not text:
        return ""
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def word_count(text: str) -> int:
    return len(text.split()) if text else 0


def score_band_label(score: float) -> Tuple[str, str]:
    """Return (label, hex_color) for a given 0-100 score."""
    for low, high, label, color in SCORE_BANDS:
        if low <= score < high:
            return label, color
    return SCORE_BANDS[-1][2], SCORE_BANDS[-1][3]


def verdict_for_score(score: float) -> str:
    """Return the recruiter verdict category for a given overall score."""
    for low, high, verdict in VERDICT_BANDS:
        if low <= score < high:
            return verdict
    return VERDICT_BANDS[-1][2]


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def fuzzy_contains(haystack: str, needle: str, threshold: int = 82) -> bool:
    """
    Case-insensitive fuzzy substring check. Falls back to plain substring
    matching if rapidfuzz isn't installed (keeps the app runnable without
    every optional dependency present).
    """
    haystack_l = haystack.lower()
    needle_l = needle.lower()

    if needle_l in haystack_l:
        return True

    if not _HAS_RAPIDFUZZ:
        return False

                                                                       
                                                                   
    window = max(len(needle_l), 6)
    tokens = haystack_l.split()
    joined = " ".join(tokens)
    for i in range(0, max(len(joined) - window, 1), max(window // 2, 1)):
        segment = joined[i:i + window + 10]
        if fuzz.partial_ratio(needle_l, segment) >= threshold:
            return True
    return False


def extract_matched_and_missing_keywords(resume_text: str, keywords: Iterable[str]) -> Tuple[List[str], List[str]]:
    """Split a keyword list into (matched, missing) based on presence in resume text."""
    matched, missing = [], []
    for kw in keywords:
        if fuzzy_contains(resume_text, kw):
            matched.append(kw)
        else:
            missing.append(kw)
    return matched, missing


def keyword_density(text: str, keyword: str) -> float:
    """Return the frequency of a keyword as a percentage of total words."""
    total = word_count(text)
    if total == 0:
        return 0.0
    occurrences = len(re.findall(re.escape(keyword.lower()), text.lower()))
    return round((occurrences / total) * 100, 3)


def safe_filename(name: str) -> str:
    """Convert an arbitrary string (e.g. candidate name) into a safe filename fragment."""
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name.strip())
    return name.strip("_") or "candidate"


def content_hash(text: str) -> str:
    """Deterministic short hash of resume content, used for caching analysis results."""
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:16]


def timestamp_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def date_str_now_for_filename() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def truncate(text: str, max_chars: int = 4000) -> str:
    """Truncate text safely for prompt-size control, ending on a whitespace boundary."""
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    last_space = cut.rfind(" ")
    return (cut[:last_space] if last_space > 0 else cut) + " …"


def bullet_lines(text: str) -> List[str]:
    """Extract bullet-point-like lines from a text block (for grammar/impact analysis)."""
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r"^[•\-\*▪◦‣o]\s+", line) or re.match(r"^\d+[.)]\s+", line):
            lines.append(re.sub(r"^[•\-\*▪◦‣o\d.)\s]+", "", line).strip())
    return lines


def percentage(part: int, whole: int) -> float:
    if whole == 0:
        return 0.0
    return round((part / whole) * 100, 1)
