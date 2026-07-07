"""
core/parser.py

Resume parsing engine.

Responsibilities:
  1. Robustly extract raw text from a PDF using a cascade of strategies:
     pdfplumber -> PyMuPDF (fitz) -> OCR (pdf2image + pytesseract) for
     scanned/image-only resumes.
  2. Detect and correctly linearize single-column, double-column, and
     ATS-style resume layouts using word-position heuristics.
  3. Segment the resume into logical sections (summary, experience,
     projects, education, skills, certifications, achievements,
     publications, languages).
  4. Extract every discrete field required by the spec: name, email,
     phone, location, linkedin, github, portfolio, education, cgpa,
     experience, internships, projects, skills (technical/soft),
     languages, achievements, certifications, publications, summary,
     objective, keywords/technologies, dates, company names, role names,
     project descriptions, responsibilities, tools/frameworks/libraries.

No score is ever computed in this module. Parsing is purely extraction;
scoring lives in core/ats.py and core/scoring.py so the pipeline stays
auditable: bad extraction -> honestly low downstream scores, never a
fabricated result.
"""

import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from utils.constants import MAX_RESUME_PAGES, REGEX_PATTERNS, SECTION_HEADER_PATTERNS, STRONG_ACTION_VERBS
from utils.helpers import bullet_lines, clean_text, word_count
from utils.logger import get_logger

logger = get_logger(__name__)

                                                                          
try:
    import pdfplumber
    _HAS_PDFPLUMBER = True
except ImportError:                    
    _HAS_PDFPLUMBER = False

try:
    import fitz           
    _HAS_PYMUPDF = True
except ImportError:                    
    _HAS_PYMUPDF = False

try:
    import pytesseract
    from pdf2image import convert_from_bytes
    _HAS_OCR = True
except ImportError:                    
    _HAS_OCR = False


@dataclass
class ParsedResume:
    raw_text: str = ""
    extraction_method: str = "unknown"                                 
    page_count: int = 0
    is_double_column: bool = False

             
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None

                        
    summary: Optional[str] = None
    objective: Optional[str] = None

                                                
    sections: Dict[str, str] = field(default_factory=dict)

               
    education_entries: List[Dict] = field(default_factory=list)
    cgpa_values: List[str] = field(default_factory=list)

                
    experience_entries: List[Dict] = field(default_factory=list)
    internship_entries: List[Dict] = field(default_factory=list)

              
    project_entries: List[Dict] = field(default_factory=list)

            
    technical_skills: List[str] = field(default_factory=list)
    soft_skills: List[str] = field(default_factory=list)
    tools_frameworks_libraries: List[str] = field(default_factory=list)

    languages: List[str] = field(default_factory=list)
    achievements: List[str] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)
    publications: List[str] = field(default_factory=list)

    keywords: List[str] = field(default_factory=list)
    dates_found: List[str] = field(default_factory=list)
    company_names: List[str] = field(default_factory=list)
    role_names: List[str] = field(default_factory=list)

    warnings: List[str] = field(default_factory=list)


                                                                               
                         
                                                                               
class TextExtractor:
    """Handles the multi-strategy PDF -> text extraction cascade."""

    @staticmethod
    def extract(file_bytes: bytes) -> Tuple[str, str, int, bool]:
        """
        Returns (raw_text, method_used, page_count, is_double_column).
        Tries pdfplumber first (best layout fidelity), falls back to
        PyMuPDF, and finally OCR for scanned/image-only documents.
        """
        page_count = 0
        is_double_column = False

        if _HAS_PDFPLUMBER:
            try:
                text, page_count, is_double_column = TextExtractor._extract_pdfplumber(file_bytes)
                if word_count(text) >= 30:
                    return clean_text(text), "pdfplumber", page_count, is_double_column
            except Exception as exc:                
                logger.warning("pdfplumber extraction failed: %s", exc)

        if _HAS_PYMUPDF:
            try:
                text, page_count = TextExtractor._extract_pymupdf(file_bytes)
                if word_count(text) >= 30:
                    return clean_text(text), "pymupdf", page_count, is_double_column
            except Exception as exc:                
                logger.warning("PyMuPDF extraction failed: %s", exc)

        if _HAS_OCR:
            try:
                text, page_count = TextExtractor._extract_ocr(file_bytes)
                return clean_text(text), "ocr", page_count, is_double_column
            except Exception as exc:                
                logger.error("OCR extraction failed: %s", exc)

        logger.error("All extraction strategies failed or unavailable.")
        return "", "failed", page_count, is_double_column

    @staticmethod
    def _extract_pdfplumber(file_bytes: bytes) -> Tuple[str, int, bool]:
        pages_text = []
        double_column_flags = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            page_count = min(len(pdf.pages), MAX_RESUME_PAGES)
            for page in pdf.pages[:page_count]:
                words = page.extract_words(use_text_flow=False) or []
                is_double = TextExtractor._detect_double_column(words, page.width)
                double_column_flags.append(is_double)

                if is_double:
                    pages_text.append(TextExtractor._linearize_columns(words, page.width))
                else:
                    pages_text.append(page.extract_text() or "")

        text = "\n\n".join(pages_text)
        return text, page_count, any(double_column_flags)

    @staticmethod
    def _extract_pymupdf(file_bytes: bytes) -> Tuple[str, int]:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        page_count = min(doc.page_count, MAX_RESUME_PAGES)
        pages_text = [doc.load_page(i).get_text("text") for i in range(page_count)]
        doc.close()
        return "\n\n".join(pages_text), page_count

    @staticmethod
    def _extract_ocr(file_bytes: bytes) -> Tuple[str, int]:
        images = convert_from_bytes(file_bytes, dpi=300)
        images = images[:MAX_RESUME_PAGES]
        pages_text = [pytesseract.image_to_string(img) for img in images]
        return "\n\n".join(pages_text), len(images)

    @staticmethod
    def _detect_double_column(words: List[dict], page_width: float, gap_ratio: float = 0.08) -> bool:
        """
        Heuristic: if a significant cluster of word x-positions sits near the
        horizontal midpoint with a clear gap on both sides, treat the page as
        double-column. This is a heuristic, not a guarantee, which is why we
        fall back gracefully rather than risk mangling single-column text.
        """
        if not words:
            return False
        mid = page_width / 2
        gap = page_width * gap_ratio
        left_count = sum(1 for w in words if w["x1"] < mid - gap)
        right_count = sum(1 for w in words if w["x0"] > mid + gap)
        crossing_count = sum(1 for w in words if w["x0"] < mid - gap and w["x1"] > mid + gap)
        total = len(words)
        if total == 0:
            return False
        return (left_count / total > 0.25) and (right_count / total > 0.25) and (crossing_count / total < 0.05)

    @staticmethod
    def _linearize_columns(words: List[dict], page_width: float) -> str:
        """Split words into left/right columns by x-position, read each
        column top-to-bottom, then concatenate left column followed by
        right column so downstream section parsing sees correct reading order."""
        mid = page_width / 2
        left = sorted([w for w in words if (w["x0"] + w["x1"]) / 2 < mid], key=lambda w: (round(w["top"]), w["x0"]))
        right = sorted([w for w in words if (w["x0"] + w["x1"]) / 2 >= mid], key=lambda w: (round(w["top"]), w["x0"]))

        def _rebuild(column_words):
            lines, current_line, current_top = [], [], None
            for w in column_words:
                if current_top is None or abs(w["top"] - current_top) > 3:
                    if current_line:
                        lines.append(" ".join(current_line))
                    current_line = [w["text"]]
                    current_top = w["top"]
                else:
                    current_line.append(w["text"])
            if current_line:
                lines.append(" ".join(current_line))
            return "\n".join(lines)

        return _rebuild(left) + "\n\n" + _rebuild(right)


                                                                               
                      
                                                                               
class SectionSegmenter:
    """Splits raw resume text into named sections using header pattern matching."""

    @staticmethod
    def segment(text: str) -> Dict[str, str]:
        lines = text.splitlines()
        header_indices: List[Tuple[int, str]] = []

        for idx, line in enumerate(lines):
            stripped = line.strip().lower()
            if not stripped or len(stripped) > 60:
                continue
            for section_name, patterns in SECTION_HEADER_PATTERNS.items():
                for pattern in patterns:
                    if re.fullmatch(pattern + r"[\s:]*", stripped) or (
                        re.match(r"^" + pattern, stripped) and len(stripped.split()) <= 4
                    ):
                        header_indices.append((idx, section_name))
                        break

        seen = set()
        clean_headers = []
        for idx, name in header_indices:
            if name not in seen:
                clean_headers.append((idx, name))
                seen.add(name)

        sections: Dict[str, str] = {}
        for i, (idx, name) in enumerate(clean_headers):
            start = idx + 1
            end = clean_headers[i + 1][0] if i + 1 < len(clean_headers) else len(lines)
            sections[name] = "\n".join(lines[start:end]).strip()

        if clean_headers:
            sections["_header_block"] = "\n".join(lines[: clean_headers[0][0]]).strip()
        else:
            sections["_header_block"] = text
            logger.warning("No section headers detected; resume may use non-standard formatting.")

        return sections


                                                                               
                  
                                                                               
class ContactExtractor:
    @staticmethod
    def extract_email(text: str) -> Optional[str]:
        match = re.search(REGEX_PATTERNS["email"], text)
        return match.group(0) if match else None

    @staticmethod
    def extract_phone(text: str) -> Optional[str]:
        match = re.search(REGEX_PATTERNS["phone"], text)
        if match:
            candidate = match.group(0).strip()
            digits = re.sub(r"\D", "", candidate)
            if 7 <= len(digits) <= 15:
                return candidate
        return None

    @staticmethod
    def extract_linkedin(text: str) -> Optional[str]:
        match = re.search(REGEX_PATTERNS["linkedin"], text, re.IGNORECASE)
        return match.group(0) if match else None

    @staticmethod
    def extract_github(text: str) -> Optional[str]:
        match = re.search(REGEX_PATTERNS["github"], text, re.IGNORECASE)
        return match.group(0) if match else None

    @staticmethod
    def extract_portfolio(text: str, exclude: List[str]) -> Optional[str]:
        for match in re.finditer(REGEX_PATTERNS["portfolio"], text, re.IGNORECASE):
            url = match.group(0)
            if any(ex and ex in url for ex in exclude):
                continue
            if "linkedin.com" in url or "github.com" in url:
                continue
            return url
        return None

    @staticmethod
    def extract_name(header_block: str) -> Optional[str]:
        """
        Heuristic: the candidate's name is almost always the first
        non-empty line of the header block, provided it doesn't look like
        an email, phone number, or URL and is reasonably short.
        """
        for line in header_block.splitlines():
            candidate = line.strip()
            if not candidate:
                continue
            if "@" in candidate or re.search(r"\d{4,}", candidate) or "http" in candidate.lower():
                continue
            words = candidate.split()
            if 1 <= len(words) <= 5 and all(w.replace(".", "").isalpha() for w in words):
                return candidate.title()
            break
        return None

    @staticmethod
    def extract_location(header_block: str) -> Optional[str]:
        """Look for a 'City, State/Country' style pattern in the header block."""
        match = re.search(r"\b([A-Z][a-zA-Z\.]+(?:\s[A-Z][a-zA-Z\.]+)?,\s?[A-Z][a-zA-Z]+)\b", header_block)
        return match.group(1) if match else None


class ListSectionExtractor:
    """Extracts flat lists (skills, certifications, achievements, etc.) from a section's raw text."""

    @staticmethod
    def extract_items(section_text: str) -> List[str]:
        if not section_text:
            return []
        items = bullet_lines(section_text)
        if items:
            return [i for i in items if i]

        flat = re.split(r"[,;|•\n]+", section_text)
        return [f.strip() for f in flat if f.strip() and len(f.strip()) < 60]

    @staticmethod
    def split_technical_vs_soft(items: List[str]) -> Tuple[List[str], List[str]]:
        soft_markers = {
            "communication", "leadership", "teamwork", "problem solving", "adaptability",
            "time management", "collaboration", "creativity", "critical thinking",
            "work ethic", "attention to detail", "public speaking", "negotiation",
            "conflict resolution", "emotional intelligence", "decision making",
        }
        technical, soft = [], []
        for item in items:
            if item.lower() in soft_markers or any(m in item.lower() for m in soft_markers):
                soft.append(item)
            else:
                technical.append(item)
        return technical, soft


class ExperienceExtractor:
    """Parses the experience/projects section text into structured entries."""

    _COMPANY_ROLE_LINE = re.compile(
        r"^(?P<role_or_company>[A-Za-z0-9&.,\-\'\s]{3,60})\s*[|\-–@]\s*(?P<company_or_role>[A-Za-z0-9&.,\-\'\s]{3,60})$"
    )

    @staticmethod
    def _is_date_like(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        if re.fullmatch(r"present|current|till date|ongoing", stripped, re.IGNORECASE):
            return True
        return bool(re.fullmatch(REGEX_PATTERNS["date_range"], stripped, re.IGNORECASE))

    @staticmethod
    def _find_entry_start_lines(lines: List[str]) -> List[int]:
        """
        Identify lines that genuinely start a new experience entry (a
        "Role - Company" style header), explicitly excluding lines that are
        themselves just a date range (e.g. "Jan 2022 - Present"), which would
        otherwise falsely match the same role/company separator pattern.
        """
        starts = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or re.match(r"^[•\-\*▪◦‣]\s+", stripped):
                continue
            match = ExperienceExtractor._COMPANY_ROLE_LINE.match(stripped)
            if match:
                left, right = match.group("role_or_company").strip(), match.group("company_or_role").strip()
                if ExperienceExtractor._is_date_like(left) or ExperienceExtractor._is_date_like(right):
                    continue
                starts.append(i)
            elif re.match(r"^[A-Z][A-Za-z0-9&.,'\s]{2,60}$", stripped) and not ExperienceExtractor._is_date_like(stripped)\
                    and i + 1 < len(lines) and ExperienceExtractor._is_date_like(lines[i + 1].strip()):
                                                                                         
                starts.append(i)
        return starts or [0]

    @staticmethod
    def extract_entries(section_text: str) -> List[Dict]:
        if not section_text:
            return []

        entries = []
        lines = section_text.splitlines()
        start_indices = ExperienceExtractor._find_entry_start_lines(lines)
        blocks = []
        for idx, start in enumerate(start_indices):
            end = start_indices[idx + 1] if idx + 1 < len(start_indices) else len(lines)
            blocks.append("\n".join(lines[start:end]))

        for block in blocks:
            block = block.strip()
            if not block or len(block) < 15:
                continue

            lines_in_block = block.splitlines()
            header_line = lines_in_block[0].strip() if lines_in_block else ""
            date_match = re.search(REGEX_PATTERNS["date_range"], block, re.IGNORECASE)
            dates = date_match.group(0) if date_match else None

            role, company = ExperienceExtractor._split_role_company(header_line)
            responsibilities = bullet_lines(block)

            entries.append({
                "title_line": header_line,
                "role": role,
                "company": company,
                "dates": dates,
                "responsibilities": responsibilities,
                "raw_text": block,
                "is_internship": bool(re.search(r"\bintern(ship)?\b", block, re.IGNORECASE)),
                "action_verb_count": sum(
                    1 for r in responsibilities
                    if r.split() and r.split()[0].lower().rstrip(".,") in STRONG_ACTION_VERBS
                ),
                "has_metrics": bool(re.search(r"\d+%|\$\d+|\d+x\b|\d+\s?(users|clients|hours|days)", block, re.IGNORECASE)),
            })
        return entries

    @staticmethod
    def _split_role_company(header_line: str) -> Tuple[Optional[str], Optional[str]]:
        match = ExperienceExtractor._COMPANY_ROLE_LINE.match(header_line)
        if match:
            return match.group("role_or_company").strip(), match.group("company_or_role").strip()
        return (header_line.strip() or None), None


class ProjectExtractor:
    @staticmethod
    def extract_entries(section_text: str) -> List[Dict]:
        if not section_text:
            return []

        entries = []
        blocks = [b for b in re.split(r"\n\s*\n", section_text) if b.strip()]
        if len(blocks) <= 1:
            blocks = re.split(r"\n(?=[A-Z][A-Za-z0-9&.,\-\'\s/]{2,70}\n)", section_text)

        for block in blocks:
            block = block.strip()
            if not block or len(block) < 10:
                continue
            lines = block.splitlines()
            title = lines[0].strip()
            description_lines = bullet_lines(block) or [l.strip() for l in lines[1:] if l.strip()]
            tech_match = re.findall(
                r"\b(python|java|react|node\.?js|django|flask|sql|mongodb|aws|docker|kubernetes|"
                r"tensorflow|pytorch|javascript|typescript|html|css|c\+\+|firebase|redis|kafka|graphql)\b",
                block, re.IGNORECASE,
            )
            entries.append({
                "title": title,
                "description_lines": description_lines,
                "technologies": sorted(set(t.lower() for t in tech_match)),
                "has_metrics": bool(re.search(r"\d+%|\$\d+|\d+x\b|\d+\s?(users|requests|records)", block, re.IGNORECASE)),
                "raw_text": block,
            })
        return entries


class EducationExtractor:
    @staticmethod
    def extract_entries(section_text: str) -> Tuple[List[Dict], List[str]]:
        if not section_text:
            return [], []

        cgpa_values = [m.group(0) for m in re.finditer(REGEX_PATTERNS["cgpa"], section_text, re.IGNORECASE)]
        entries = []
        blocks = [b.strip() for b in section_text.split("\n\n") if b.strip()]
        if len(blocks) <= 1:
            blocks = [b.strip() for b in section_text.splitlines() if b.strip()]

        for block in blocks:
            date_match = re.search(REGEX_PATTERNS["date_range"], block, re.IGNORECASE)
            degree_match = re.search(
                r"(b\.?tech|m\.?tech|bachelor|master|b\.?sc|m\.?sc|b\.?e\.?|m\.?e\.?|phd|mba|diploma)[a-z\s.]*",
                block, re.IGNORECASE,
            )
            entries.append({
                "raw_text": block,
                "degree": degree_match.group(0).strip() if degree_match else None,
                "dates": date_match.group(0) if date_match else None,
            })
        return entries, cgpa_values


                                                                               
             
                                                                               
class ResumeParser:
    """Top-level orchestrator that produces a fully populated ParsedResume."""

    def parse(self, file_bytes: bytes) -> ParsedResume:
        result = ParsedResume()

        raw_text, method, page_count, is_double_col = TextExtractor.extract(file_bytes)
        result.raw_text = raw_text
        result.extraction_method = method
        result.page_count = page_count
        result.is_double_column = is_double_col

        if not raw_text or word_count(raw_text) < 20:
            result.warnings.append(
                "Very little text could be extracted. Scoring will reflect this "
                "as a critical ATS parsing failure rather than being skipped."
            )
            return result

        sections = SectionSegmenter.segment(raw_text)
        result.sections = sections
        header_block = sections.get("_header_block", raw_text[:500])

                                
        result.email = ContactExtractor.extract_email(raw_text)
        result.phone = ContactExtractor.extract_phone(raw_text)
        result.linkedin = ContactExtractor.extract_linkedin(raw_text)
        result.github = ContactExtractor.extract_github(raw_text)
        result.portfolio = ContactExtractor.extract_portfolio(raw_text, exclude=[result.linkedin, result.github])
        result.name = ContactExtractor.extract_name(header_block)
        result.location = ContactExtractor.extract_location(header_block)

                                       
        result.summary = sections.get("summary") or None
        result.objective = sections.get("objective") or None

                          
        skills_raw = ListSectionExtractor.extract_items(sections.get("skills", ""))
        technical, soft = ListSectionExtractor.split_technical_vs_soft(skills_raw)
        result.technical_skills = technical
        result.soft_skills = soft
        result.tools_frameworks_libraries = [
            s for s in technical
            if re.search(r"(js|\.py|sql|framework|library|api|sdk)$", s, re.IGNORECASE) or len(s.split()) == 1
        ]

                                            
        experience_entries = ExperienceExtractor.extract_entries(sections.get("experience", ""))
        result.experience_entries = [e for e in experience_entries if not e["is_internship"]]
        result.internship_entries = [e for e in experience_entries if e["is_internship"]]
        result.company_names = [e["company"] for e in experience_entries if e.get("company")]
        result.role_names = [e["role"] for e in experience_entries if e.get("role")]

                            
        result.project_entries = ProjectExtractor.extract_entries(sections.get("projects", ""))

                             
        edu_entries, cgpa_values = EducationExtractor.extract_entries(sections.get("education", ""))
        result.education_entries = edu_entries
        result.cgpa_values = cgpa_values

                              
        result.languages = ListSectionExtractor.extract_items(sections.get("languages", ""))
        result.achievements = ListSectionExtractor.extract_items(sections.get("achievements", ""))
        result.certifications = ListSectionExtractor.extract_items(sections.get("certifications", ""))
        result.publications = ListSectionExtractor.extract_items(sections.get("publications", ""))

                                    
        result.dates_found = list(set(re.findall(REGEX_PATTERNS["date_range"], raw_text, re.IGNORECASE)))
        result.keywords = sorted(set(result.technical_skills + result.tools_frameworks_libraries))

        if result.page_count > 2:
            result.warnings.append(f"Resume is {result.page_count} pages long; ATS systems and recruiters strongly favor 1-2 pages.")
        if not result.email:
            result.warnings.append("No email address detected — this is a critical contact-info gap.")
        if not sections.get("experience") and not sections.get("projects"):
            result.warnings.append("No Experience or Projects section detected.")

        logger.info(
            "Parsed resume via %s: %d words, %d sections, double_column=%s",
            method, word_count(raw_text), len(sections), is_double_col,
        )
        return result
