"""
core/ai_engine.py

Gemini-backed AI feedback engine.

This module is strictly a NARRATIVE and QUALITATIVE layer on top of the
deterministic numbers already computed by core/ats.py and core/parser.py.
It never invents its own score — every prompt sent to Gemini includes the
already-computed ATS sub-scores and explicitly instructs the model to stay
grounded in the provided resume text, and to justify (not override) the
numbers it is given.

Reliability features:
  - Structured JSON output (response_mime_type="application/json")
  - Retry with exponential backoff via tenacity (network/API failures)
  - Temperature pinned low (default 0.3) for consistent, non-erratic feedback
  - Graceful degradation: on repeated failure, returns a clearly-labeled
    fallback payload rather than crashing the Streamlit app.
"""

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.ats import ATSResult
from core.parser import ParsedResume
from utils.constants import GEMINI_SYSTEM_PERSONA
from utils.helpers import truncate
from utils.logger import get_logger

logger = get_logger(__name__)

try:
    import google.generativeai as genai
    _HAS_GENAI = True
except ImportError:                    
    _HAS_GENAI = False


class AIEngineError(Exception):
    """Raised when the Gemini API cannot produce a usable response after all retries."""


@dataclass
class AIFeedback:
    executive_summary: str = ""
    strengths: List[Dict[str, str]] = field(default_factory=list)
    weaknesses: List[Dict[str, str]] = field(default_factory=list)
    score_explanation: str = ""
    technical_review: str = ""
    project_review: str = ""
    experience_review: str = ""
    skills_review: str = ""
    ats_review: str = ""
    grammar_review: str = ""
    formatting_review: str = ""
    keyword_analysis: str = ""
    industry_readiness: Dict[str, str] = field(default_factory=dict)
    interview_readiness_score: int = 0
    improvement_suggestions: List[str] = field(default_factory=list)
    missing_technologies: List[str] = field(default_factory=list)
    missing_skills: List[str] = field(default_factory=list)
    career_advice: str = ""
    learning_roadmap: List[Dict[str, str]] = field(default_factory=list)
    is_fallback: bool = False
    fallback_reason: Optional[str] = None


@dataclass
class ProjectDeepDive:
    title: str
    complexity: str = ""
    business_impact: str = ""
    resume_value: str = ""
    technologies_used: List[str] = field(default_factory=list)
    missing_technologies: List[str] = field(default_factory=list)
    improved_description: str = ""
    achievement_oriented_rewrite: str = ""


@dataclass
class InterviewKit:
    hr_questions: List[Dict[str, str]] = field(default_factory=list)
    technical_questions: List[Dict[str, str]] = field(default_factory=list)
    project_questions: List[Dict[str, str]] = field(default_factory=list)
    behavioral_questions: List[Dict[str, str]] = field(default_factory=list)
    coding_questions: List[Dict[str, str]] = field(default_factory=list)
    system_design_questions: List[Dict[str, str]] = field(default_factory=list)
    is_fallback: bool = False


class GeminiClient:
    """Thin, retry-hardened wrapper around the google-generativeai SDK."""

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", "")
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.temperature = float(os.getenv("GEMINI_TEMPERATURE", "0.3"))
        self.max_output_tokens = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
        self.max_retries = int(os.getenv("GEMINI_MAX_RETRIES", "3"))

        self._configured = False
        if _HAS_GENAI and self.api_key:
            genai.configure(api_key=self.api_key)
            self._configured = True
        else:
            logger.warning("Gemini API not configured (missing SDK or GEMINI_API_KEY).")

    @property
    def is_available(self) -> bool:
        return self._configured

    def generate_json(self, prompt: str) -> Dict[str, Any]:
        """Call Gemini and parse a JSON object from the response, with retries."""
        if not self._configured:
            raise AIEngineError("Gemini API is not configured. Set GEMINI_API_KEY in your .env file.")

        @retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(multiplier=int(os.getenv("GEMINI_RETRY_BACKOFF_SECONDS", "2")), min=2, max=20),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        def _call() -> str:
            model = genai.GenerativeModel(
                model_name=self.model_name,
                system_instruction=GEMINI_SYSTEM_PERSONA,
            )
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=self.temperature,
                    max_output_tokens=self.max_output_tokens,
                    response_mime_type="application/json",
                ),
            )
            if not response.candidates or not response.text:
                raise AIEngineError("Empty response from Gemini.")
            return response.text

        raw_text = _call()
        return self._safe_parse_json(raw_text)

    @staticmethod
    def _safe_parse_json(raw_text: str) -> Dict[str, Any]:
        cleaned = raw_text.strip()

                                
        cleaned = re.sub(r"^```json", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"^```", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()

                                  
        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start != -1 and end != -1:
            cleaned = cleaned[start:end + 1]

        try:
            return json.loads(cleaned)
        except Exception as e:
            logger.error(f"Gemini returned invalid JSON: {e}")
            logger.error(cleaned)

            raise AIEngineError(
                "Gemini returned malformed JSON. Please try again."
            )

class AIEngine:
    """High-level orchestrator that builds prompts and returns typed feedback objects."""

    def __init__(self):
        self.client = GeminiClient()

                                                                         
    def generate_resume_feedback(
        self,
        parsed: ParsedResume,
        ats: ATSResult,
        job_role: str,
        jd_text: Optional[str] = None,
    ) -> AIFeedback:
        if not self.client.is_available:
            return self._fallback_feedback("Gemini API key not configured.")

        prompt = self._build_feedback_prompt(parsed, ats, job_role, jd_text)
        try:
            data = self.client.generate_json(prompt)
            return AIFeedback(
                executive_summary=data.get("executive_summary", ""),
                strengths=data.get("strengths", []),
                weaknesses=data.get("weaknesses", []),
                score_explanation=data.get("score_explanation", ""),
                technical_review=data.get("technical_review", ""),
                project_review=data.get("project_review", ""),
                experience_review=data.get("experience_review", ""),
                skills_review=data.get("skills_review", ""),
                ats_review=data.get("ats_review", ""),
                grammar_review=data.get("grammar_review", ""),
                formatting_review=data.get("formatting_review", ""),
                keyword_analysis=data.get("keyword_analysis", ""),
                industry_readiness=data.get("industry_readiness", {}),
                interview_readiness_score=int(data.get("interview_readiness_score", 0)),
                improvement_suggestions=data.get("improvement_suggestions", []),
                missing_technologies=data.get("missing_technologies", []),
                missing_skills=data.get("missing_skills", []),
                career_advice=data.get("career_advice", ""),
                learning_roadmap=data.get("learning_roadmap", []),
            )
        except Exception as exc:                
            logger.error("Gemini feedback generation failed after retries: %s", exc)
            return self._fallback_feedback(str(exc))

                                                                         
    def generate_interview_kit(self, parsed: ParsedResume, ats: ATSResult, job_role: str) -> InterviewKit:
        if not self.client.is_available:
            return InterviewKit(is_fallback=True)

        prompt = self._build_interview_prompt(parsed, ats, job_role)
        try:
            data = self.client.generate_json(prompt)
            return InterviewKit(
                hr_questions=data.get("hr_questions", []),
                technical_questions=data.get("technical_questions", []),
                project_questions=data.get("project_questions", []),
                behavioral_questions=data.get("behavioral_questions", []),
                coding_questions=data.get("coding_questions", []),
                system_design_questions=data.get("system_design_questions", []),
            )
        except Exception as exc:                
            logger.error("Gemini interview kit generation failed: %s", exc)
            return InterviewKit(is_fallback=True)

                                                                         
    def generate_project_deep_dives(self, parsed: ParsedResume, job_role: str) -> List[ProjectDeepDive]:
        if not self.client.is_available or not parsed.project_entries:
            return []

        prompt = self._build_project_prompt(parsed, job_role)
        try:
            data = self.client.generate_json(prompt)
            dives = []
            for item in data.get("projects", []):
                dives.append(ProjectDeepDive(
                    title=item.get("title", "Untitled Project"),
                    complexity=item.get("complexity", ""),
                    business_impact=item.get("business_impact", ""),
                    resume_value=item.get("resume_value", ""),
                    technologies_used=item.get("technologies_used", []),
                    missing_technologies=item.get("missing_technologies", []),
                    improved_description=item.get("improved_description", ""),
                    achievement_oriented_rewrite=item.get("achievement_oriented_rewrite", ""),
                ))
            return dives
        except Exception as exc:                
            logger.error("Gemini project deep-dive generation failed: %s", exc)
            return []

                                                                               
                     
                                                                               
    def _resume_context_block(self, parsed: ParsedResume, ats: ATSResult) -> str:
        sub_score_lines = "\n".join(
            f"- {name}: {s.score:.0f}/100 (weight {s.weight}) — {s.explanation}"
            for name, s in ats.sub_scores.items()
        )
        return f"""
RESUME TEXT (verbatim, extracted from PDF):
\"\"\"
{truncate(parsed.raw_text, 6000)}
\"\"\"

DETERMINISTIC ATS ANALYSIS ALREADY COMPUTED (ground truth — do not contradict, only explain/build on it):
Overall ATS Score: {ats.overall_score}/100 ({ats.label})
Job Role Target: {ats.job_role}
Keyword Match: {ats.keyword_match_percent:.0f}% ({len(ats.matched_keywords)}/{len(ats.matched_keywords) + len(ats.missing_keywords)})
Sub-scores:
{sub_score_lines}

Structured extraction summary:
- Name: {parsed.name or "Not found"}
- Email present: {bool(parsed.email)}
- Experience entries: {len(parsed.experience_entries)}
- Internship entries: {len(parsed.internship_entries)}
- Project entries: {len(parsed.project_entries)}
- Technical skills: {", ".join(parsed.technical_skills[:20]) or "None detected"}
- Certifications: {len(parsed.certifications)}
- Page count: {parsed.page_count}
"""

    def _build_feedback_prompt(self, parsed: ParsedResume, ats: ATSResult, job_role: str, jd_text: Optional[str]) -> str:
        jd_block = f"\nTARGET JOB DESCRIPTION:\n\"\"\"\n{truncate(jd_text, 2000)}\n\"\"\"\n" if jd_text else f"\nTARGET ROLE: {job_role}\n"

        return f"""
{self._resume_context_block(parsed, ats)}
{jd_block}

Analyze this candidate for the target role/JD above. Respond with ONLY a single valid JSON object
(no markdown fences, no commentary) with EXACTLY this schema:

{{
  "executive_summary": "string, 3-5 sentences, recruiter perspective",
  "strengths": [{{"title": "string", "explanation": "string", "impact": "string"}}, ... at least 6 items],
  "weaknesses": [{{"title": "string", "why_weak": "string", "how_to_fix": "string", "priority": "High|Medium|Low"}}, ... at least 6 items],
  "score_explanation": "string explaining WHY the {ats.overall_score} score was earned, referencing specific sub-scores above",
  "technical_review": "string",
  "project_review": "string",
  "experience_review": "string",
  "skills_review": "string",
  "ats_review": "string",
  "grammar_review": "string",
  "formatting_review": "string",
  "keyword_analysis": "string summarizing matched/missing keyword impact",
  "industry_readiness": {{"startup": "string", "product_company": "string", "mnc": "string", "faang": "string", "remote": "string"}},
  "interview_readiness_score": integer 0-100,
  "improvement_suggestions": ["string", ... at least 8 items, specific and actionable],
  "missing_technologies": ["string", ...],
  "missing_skills": ["string", ...],
  "career_advice": "string, 3-4 sentences",
  "learning_roadmap": [{{"timeframe": "1 Week|1 Month|3 Months|6 Months", "focus": "string", "resources": "string"}}, ... at least 4 items]
}}

Ground every claim in the resume text and ATS analysis above. Do not invent facts not present in the resume.
Be direct and specific, not generic. If something is genuinely strong, say so; if weak, say so plainly.
"""

    def _build_interview_prompt(self, parsed: ParsedResume, ats: ATSResult, job_role: str) -> str:
        return f"""
{self._resume_context_block(parsed, ats)}

TARGET ROLE: {job_role}

Generate a complete interview preparation kit tailored to this specific candidate's resume and target role.
Respond with ONLY a single valid JSON object (no markdown fences) with EXACTLY this schema:

{{
  "hr_questions": [{{"question": "string", "answer": "string", "difficulty": "Easy|Medium|Hard"}}, ... 5 items],
  "technical_questions": [{{"question": "string", "answer": "string", "difficulty": "Easy|Medium|Hard"}}, ... 8 items],
  "project_questions": [{{"question": "string referencing a specific project from the resume", "answer": "string", "difficulty": "Easy|Medium|Hard"}}, ... 5 items],
  "behavioral_questions": [{{"question": "string", "answer": "string using STAR method", "difficulty": "Easy|Medium|Hard"}}, ... 5 items],
  "coding_questions": [{{"question": "string", "answer": "string with approach and complexity", "difficulty": "Easy|Medium|Hard"}}, ... 5 items],
  "system_design_questions": [{{"question": "string", "answer": "string high-level approach", "difficulty": "Easy|Medium|Hard"}}, ... 3 items]
}}

Project questions must reference actual project titles/technologies from the resume text above, not generic placeholders.
"""

    def _build_project_prompt(self, parsed: ParsedResume, job_role: str) -> str:
        projects_block = "\n\n".join(
            f"PROJECT {i+1}: {p['title']}\nDescription lines: {p['description_lines']}\nDetected technologies: {p['technologies']}"
            for i, p in enumerate(parsed.project_entries[:8])
        )
        return f"""
TARGET ROLE: {job_role}

CANDIDATE PROJECTS (verbatim from resume):
{projects_block}

For EACH project above, provide a deep-dive analysis. Respond with ONLY a single valid JSON object
(no markdown fences) with EXACTLY this schema:

{{
  "projects": [
    {{
      "title": "string (must match the project title given)",
      "complexity": "Low|Medium|High|Very High, with one sentence justification",
      "business_impact": "string",
      "resume_value": "string, how strongly this helps the resume for the target role",
      "technologies_used": ["string", ...],
      "missing_technologies": ["string technologies that would strengthen this project for the target role"],
      "improved_description": "string, a rewritten 2-3 sentence description that is more impactful",
      "achievement_oriented_rewrite": "string, one rewritten bullet point using a strong action verb and a plausible quantified outcome, clearly framed as a SUGGESTED improvement"
    }}
  ]
}}
"""

                                                                               
    def _fallback_feedback(self, reason: str) -> AIFeedback:
        return AIFeedback(
            executive_summary=(
                "AI-generated narrative feedback is temporarily unavailable, so this section "
                "shows deterministic ATS analysis only. Please check your GEMINI_API_KEY "
                "configuration or try again shortly."
            ),
            is_fallback=True,
            fallback_reason=reason,
        )
