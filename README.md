# Resume Analyzer

AI-powered resume analysis and ATS optimization platform. Upload a PDF resume,
pick a target role (or paste a job description), and get a deterministic ATS
score, Gemini-powered narrative feedback, a full interview-prep kit, and a
premium 20+ page PDF report — all explainable and grounded in your actual
resume content. **Scores are never random or inflated**: a weak resume gets a
low score, a strong one earns a high score, and every number traces back to a
concrete signal extracted from the PDF.

---

## 1. Architecture

```
app.py                     Streamlit UI (landing, dashboard, history, settings)

core/
  parser.py                PDF text extraction (pdfplumber → PyMuPDF → OCR),
                            column detection, section segmentation, field extraction
  ats.py                    Deterministic, weighted ATS scoring engine (0 AI dependency)
  ai_engine.py              Gemini wrapper — narrative feedback, interview kit, project deep-dives
  scoring.py                Aggregates ATS sub-scores into the recruiter-facing dashboard
  analyzer.py               Orchestrator: parser → ats → scoring → ai_engine, with caching
  report_generator.py       Premium PDF report (reportlab + matplotlib charts)
  email_service.py          SMTP delivery of the PDF report as an HTML email

utils/
  constants.py              Roles, keyword banks, weights, regex patterns, score bands
  logger.py                 Centralized logging (console + rotating file)
  validators.py             Upload / email / job-description validation
  helpers.py                Text cleaning, fuzzy matching, score-band lookups

css/style.css                Glassmorphism styling with dark/light theme variables
requirements.txt
.env.example
```

**Design principle:** `core/ats.py` never calls Gemini and never introduces
randomness — it is a pure function of the extracted resume data. `core/ai_engine.py`
is a narrative layer that receives the already-computed numbers and is
explicitly instructed to explain them, not override them. If the Gemini API
is unavailable, misconfigured, or rate-limited, the app still returns a
complete, honest ATS score — only the AI narrative sections show a clear
fallback notice instead of crashing.

---

## 2. Prerequisites

### Python
Python 3.11+ is required.

### System-level dependencies (not installable via pip)
OCR support for scanned/image-based resumes requires two system packages:

| Package | Purpose | Install (Debian/Ubuntu) | Install (macOS) |
|---|---|---|---|
| **Tesseract OCR** | Text recognition for scanned PDFs | `sudo apt-get install tesseract-ocr` | `brew install tesseract` |
| **Poppler** | PDF → image rendering for `pdf2image` | `sudo apt-get install poppler-utils` | `brew install poppler` |

On Windows, install Tesseract from the [UB-Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki) and Poppler from a prebuilt binary, then add both to your `PATH`.

> If these aren't installed, the app still works for standard (non-scanned)
> PDFs via `pdfplumber`/`PyMuPDF`. Only the OCR fallback path is affected,
> and the parser will report the extraction failure honestly rather than
> silently producing an empty result.

---

## 3. Setup

```bash
# 1. Clone/extract the project, then from the project root:
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
# then edit .env and set at minimum:
#   GEMINI_API_KEY=...
# and, if you want email delivery:
#   SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD

# 4. Run the app
streamlit run app.py
```

The app opens at `http://localhost:8501`.

### Getting a Gemini API key
Create one at [Google AI Studio](https://aistudio.google.com/app/apikey) and
place it in `.env` as `GEMINI_API_KEY`. Without it, the app still runs and
produces full deterministic ATS scores — the AI narrative sections (executive
summary, strengths/weaknesses, interview kit, project deep-dives) will show a
"Gemini not configured" fallback instead.

### Gmail SMTP setup (for email delivery)
Gmail requires an **App Password**, not your normal password:
1. Enable 2-Step Verification on your Google account.
2. Generate an App Password at `myaccount.google.com/apppasswords`.
3. Set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME=you@gmail.com`,
   `SMTP_PASSWORD=<the app password>`.

---

## 4. How scoring works

Every resume is scored out of 100 across ten weighted categories defined in
`utils/constants.py::ATS_WEIGHTS` (they sum to exactly 100):

| Category | Weight |
|---|---|
| Contact Info | 5 |
| Section Structure & Order | 10 |
| Keyword Match (role or pasted JD) | 20 |
| Experience Quality | 15 |
| Projects Quality | 12 |
| Skills Relevance | 10 |
| Achievements / Certifications | 8 |
| Grammar & Readability | 8 |
| Formatting (ATS-parseability) | 7 |
| Length Appropriateness | 5 |

On top of the weighted sum, hard penalties apply for critical issues (missing
email, no experience/projects section, resumes over 3 pages, double-column
layouts that risk ATS misparsing) — these can only ever **reduce** the score,
never inflate it. A score of 95+ additionally requires every single
sub-score to be at least 85 with zero penalties, so "exceptional" really
means exceptional.

Every number shown in the app and the PDF report links back to an
`explanation` string generated from the actual extracted data — nothing is a
black box.

---

## 5. Known limitations

- **Role/company parsing** uses heuristics (regex + line-position patterns).
  Unusual resume formats (e.g. company name on its own line above the role,
  or non-English date formats) may need manual review.
- **Double-column detection** is a heuristic based on word x-position
  clustering; extremely creative multi-column layouts may not linearize
  perfectly.
- **OCR accuracy** depends on scan quality; heavily stylized scanned resumes
  may extract poorly. The app surfaces this as a warning rather than
  pretending the extraction succeeded.
- **Gemini output** is grounded via prompting (given the exact ATS numbers
  and resume text, and instructed not to contradict them), but like any LLM
  it can occasionally phrase things imprecisely — always give the AI
  narrative sections a human read before sending to a candidate.

---

## 6. Project status

This is a complete, runnable implementation of every module in the spec:
parsing (with OCR/double-column support), a fully deterministic ATS engine,
Gemini-backed narrative feedback with retries, a 22-section premium PDF
report generator, SMTP email delivery, and a full Streamlit dashboard with
dark/light mode, history, and settings.

Built and smoke-tested end-to-end (parser → ATS → scoring → PDF generation)
against a synthetic resume during development, including a real bug found
and fixed in experience-entry boundary detection. Real-world resumes across
different formats/templates should still be spot-checked, since resume
layouts vary enormously and heuristic parsers always have edge cases.
