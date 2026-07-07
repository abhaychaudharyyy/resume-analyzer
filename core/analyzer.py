"""
core/analyzer.py

Top-level orchestrator. This is the single entry point app.py should call:
one file upload + job role/JD in, one fully-populated AnalysisResult out.

Pipeline:
  1. ResumeParser.parse()      -> ParsedResume  (pure extraction)
  2. ATSEngine.analyze()       -> ATSResult      (deterministic scoring)
  3. ScoringAggregator.build_dashboard() -> ScoreDashboard (recruiter-facing numbers)
  4. AIEngine.generate_*()     -> AIFeedback / InterviewKit / ProjectDeepDive (narrative layer)

Results are cached in-process keyed by a content hash of
(resume bytes + job role + job description), so re-rendering the same
Streamlit page (which reruns the whole script on every widget interaction)
does not burn extra Gemini API quota or re-run OCR unnecessarily.
"""

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from core.ai_engine import AIEngine, AIFeedback, InterviewKit, ProjectDeepDive
from core.ats import ATSEngine, ATSResult
from core.parser import ParsedResume, ResumeParser
from core.scoring import ScoreDashboard, ScoringAggregator
from utils.constants import JobRole
from utils.helpers import timestamp_now
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class AnalysisResult:
    parsed: ParsedResume
    ats: ATSResult
    dashboard: ScoreDashboard
    ai_feedback: AIFeedback
    interview_kit: InterviewKit
    project_deep_dives: List[ProjectDeepDive]
    job_role_label: str
    analyzed_at: str
    cache_key: str


class ResumeAnalyzer:
    """Facade used by app.py — coordinates parsing, scoring, and AI feedback."""

    def __init__(self):
        self.parser = ResumeParser()
        self.ats_engine = ATSEngine()
        self.scoring_aggregator = ScoringAggregator()
        self.ai_engine = AIEngine()
        self._cache: Dict[str, AnalysisResult] = {}

    @staticmethod
    def _cache_key(file_bytes: bytes, job_role: Optional[JobRole], jd_text: Optional[str]) -> str:
        hasher = hashlib.sha256()
        hasher.update(file_bytes)
        hasher.update((job_role.value if job_role else "none").encode())
        hasher.update((jd_text or "").encode())
        return hasher.hexdigest()[:24]

    def analyze(
        self,
        file_bytes: bytes,
        job_role: Optional[JobRole] = None,
        jd_text: Optional[str] = None,
        include_interview_kit: bool = True,
        include_project_deep_dives: bool = True,
        force_refresh: bool = False,
    ) -> AnalysisResult:
        key = self._cache_key(file_bytes, job_role, jd_text)

        if not force_refresh and key in self._cache:
            logger.info("Returning cached analysis for key=%s", key)
            return self._cache[key]

        logger.info("Starting fresh analysis (key=%s, role=%s)", key, job_role.value if job_role else None)

                                                                              
        parsed = self.parser.parse(file_bytes)

                                                                               
        ats = self.ats_engine.analyze(parsed, job_role=job_role, custom_jd_text=jd_text)

                                                                                
        dashboard = self.scoring_aggregator.build_dashboard(ats, parsed)

        role_label = ats.job_role

                                                                                
        ai_feedback = self.ai_engine.generate_resume_feedback(parsed, ats, role_label, jd_text)

                                                                          
        if not ai_feedback.is_fallback and ai_feedback.interview_readiness_score:
            dashboard = self.scoring_aggregator.build_dashboard(
                ats, parsed, ai_interview_readiness=ai_feedback.interview_readiness_score
            )

        interview_kit = (
            self.ai_engine.generate_interview_kit(parsed, ats, role_label)
            if include_interview_kit
            else InterviewKit(is_fallback=True)
        )

        project_deep_dives = (
            self.ai_engine.generate_project_deep_dives(parsed, role_label)
            if include_project_deep_dives
            else []
        )

        result = AnalysisResult(
            parsed=parsed,
            ats=ats,
            dashboard=dashboard,
            ai_feedback=ai_feedback,
            interview_kit=interview_kit,
            project_deep_dives=project_deep_dives,
            job_role_label=role_label,
            analyzed_at=timestamp_now(),
            cache_key=key,
        )

        self._cache[key] = result
        logger.info("Analysis complete (key=%s): overall_score=%.1f", key, ats.overall_score)
        return result

    def clear_cache(self) -> None:
        self._cache.clear()
        logger.info("Analyzer cache cleared.")
