"""
core/scoring.py

Aggregates the raw ATSResult sub-scores (from core/ats.py) into the
named, recruiter-facing "dashboard" scores used throughout the UI and
the premium PDF report (Resume Quality, Technical Score, Experience
Score, Projects Score, Education Score, Skills Score, Grammar Score,
Formatting Score, Keyword Optimization, Professionalism Score,
Interview Readiness).

Every dashboard score here is a deterministic function of ATSResult /
ParsedResume data — nothing in this module calls the AI engine or
introduces randomness. This keeps the numbers on-screen fully
reproducible for the same resume + role input.
"""

from dataclasses import dataclass
from typing import Dict, Optional

from core.ats import ATSResult
from core.parser import ParsedResume
from utils.helpers import clamp, percentage, score_band_label, verdict_for_score
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ScoreDashboard:
    overall_ats_score: float
    ats_label: str
    ats_color: str

    job_match_percent: float

    resume_quality_score: float
    technical_score: float
    experience_score: float
    projects_score: float
    education_score: float
    skills_score: float
    grammar_score: float
    formatting_score: float
    keyword_optimization_score: float
    professionalism_score: float
    interview_readiness_score: float

    verdict: str


class ScoringAggregator:
    """Derives the full recruiter-facing dashboard from ATSResult + ParsedResume."""

    def build_dashboard(
        self,
        ats: ATSResult,
        parsed: ParsedResume,
        ai_interview_readiness: Optional[int] = None,
    ) -> ScoreDashboard:
        sub = ats.sub_scores

        def s(name: str, default: float = 50.0) -> float:
            return sub[name].score if name in sub else default

        technical_score = clamp(0.6 * s("skills_relevance") + 0.4 * s("keyword_match"))
        experience_score = s("experience_quality")
        projects_score = s("projects_quality")
        skills_score = s("skills_relevance")
        grammar_score = s("grammar_quality")
        formatting_score = s("formatting")
        keyword_optimization_score = s("keyword_match")

        education_score = self._score_education(parsed)
        professionalism_score = clamp(
            0.4 * s("formatting") + 0.3 * s("grammar_quality") + 0.3 * s("contact_info")
        )

        resume_quality_score = clamp(
            0.25 * experience_score
            + 0.20 * projects_score
            + 0.15 * skills_score
            + 0.15 * s("section_structure")
            + 0.10 * grammar_score
            + 0.10 * formatting_score
            + 0.05 * s("contact_info")
        )

        interview_readiness = (
            float(ai_interview_readiness)
            if ai_interview_readiness is not None
            else clamp(0.5 * experience_score + 0.3 * projects_score + 0.2 * technical_score)
        )

        label, color = score_band_label(ats.overall_score)

        dashboard = ScoreDashboard(
            overall_ats_score=ats.overall_score,
            ats_label=label,
            ats_color=color,
            job_match_percent=ats.keyword_match_percent,
            resume_quality_score=round(resume_quality_score, 1),
            technical_score=round(technical_score, 1),
            experience_score=round(experience_score, 1),
            projects_score=round(projects_score, 1),
            education_score=round(education_score, 1),
            skills_score=round(skills_score, 1),
            grammar_score=round(grammar_score, 1),
            formatting_score=round(formatting_score, 1),
            keyword_optimization_score=round(keyword_optimization_score, 1),
            professionalism_score=round(professionalism_score, 1),
            interview_readiness_score=round(interview_readiness, 1),
            verdict=verdict_for_score(ats.overall_score),
        )

        logger.info(
            "Dashboard built: overall=%.1f quality=%.1f verdict=%s",
            dashboard.overall_ats_score, dashboard.resume_quality_score, dashboard.verdict,
        )
        return dashboard

    @staticmethod
    def _score_education(parsed: ParsedResume) -> float:
        if not parsed.education_entries:
            return 30.0

        score = 50.0
        score += min(len(parsed.education_entries) * 10, 20)

        if parsed.cgpa_values:
            score += 15
            for cgpa_str in parsed.cgpa_values:
                digits = [c for c in cgpa_str if c.isdigit() or c == "."]
                try:
                    value_str = "".join(digits).split(".")
                    value = float(f"{value_str[0]}.{value_str[1]}") if len(value_str) > 1 else float(value_str[0])
                    if value <= 4.0:
                        normalized = (value / 4.0) * 100
                    else:
                        normalized = (value / 10.0) * 100
                    if normalized >= 85:
                        score += 15
                    elif normalized >= 70:
                        score += 8
                except (ValueError, IndexError):
                    continue

        return clamp(score)

    @staticmethod
    def category_breakdown_table(dashboard: ScoreDashboard) -> Dict[str, float]:
        """Convenience accessor used by the report generator for the score-matrix table."""
        return {
            "ATS Score": dashboard.overall_ats_score,
            "Job Match": dashboard.job_match_percent,
            "Resume Quality": dashboard.resume_quality_score,
            "Technical Score": dashboard.technical_score,
            "Experience Score": dashboard.experience_score,
            "Projects Score": dashboard.projects_score,
            "Education Score": dashboard.education_score,
            "Skills Score": dashboard.skills_score,
            "Grammar Score": dashboard.grammar_score,
            "Formatting Score": dashboard.formatting_score,
            "Keyword Optimization": dashboard.keyword_optimization_score,
            "Professionalism Score": dashboard.professionalism_score,
            "Interview Readiness": dashboard.interview_readiness_score,
        }
