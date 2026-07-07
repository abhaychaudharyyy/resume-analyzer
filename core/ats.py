"""
core/ats.py

Deterministic ATS (Applicant Tracking System) scoring engine.

Design principle (per spec): scores must NEVER be random or inflated.
Every sub-score is computed from concrete, inspectable signals extracted
by core/parser.py, using fixed weights defined in utils/constants.py
(ATS_WEIGHTS, summing to 100). The final overall_score is the weighted
sum of sub-scores, then adjusted downward (never upward) by hard
penalties for critical failures (e.g. unparsable PDF, no contact email).

This module has ZERO dependency on the Gemini API — it must produce a
complete, explainable score even if the AI engine is unavailable or
rate-limited. AI-generated narrative feedback (core/ai_engine.py) is
layered on top of these numbers, never a replacement for them.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from core.parser import ParsedResume
from utils.constants import (
    ATS_WEIGHTS,
    FILLER_WORDS,
    IDEAL_SECTION_ORDER,
    JobRole,
    ROLE_KEYWORDS,
    STRONG_ACTION_VERBS,
    WEAK_WORDS,
)
from utils.helpers import clamp, extract_matched_and_missing_keywords, percentage, score_band_label, word_count
from utils.logger import get_logger

logger = get_logger(__name__)

try:
    import textstat
    _HAS_TEXTSTAT = True
except ImportError:                    
    _HAS_TEXTSTAT = False


                                                                               
                                                                      
                                                                          
                                                                               
_MASTER_KEYWORD_BANK: List[str] = sorted({kw for kws in ROLE_KEYWORDS.values() for kw in kws})


@dataclass
class SubScore:
    name: str
    score: float                       
    weight: float                                                          
    weighted_points: float                           
    explanation: str
    passed_checks: List[str] = field(default_factory=list)
    failed_checks: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ATSResult:
    overall_score: float
    label: str
    color: str
    sub_scores: Dict[str, SubScore]
    matched_keywords: List[str]
    missing_keywords: List[str]
    keyword_match_percent: float
    job_role: str
    critical_penalties_applied: List[str]
    all_passed_checks: List[str]
    all_failed_checks: List[str]
    all_warnings: List[str]


class JDKeywordExtractor:
    """Extracts a relevant keyword set either from a curated role bank or a pasted JD."""

    @staticmethod
    def keywords_for_role(role: JobRole) -> List[str]:
        return ROLE_KEYWORDS.get(role, [])

    @staticmethod
    def keywords_from_jd(jd_text: str, max_keywords: int = 35) -> List[str]:
        """
        Extract relevant keywords from a free-text job description by:
          1. Matching against the master curated tech/soft-skill keyword bank.
          2. Extracting capitalized multi-word phrases (likely tool/tech names
             or proper nouns like "Google Cloud Platform").
          3. Frequency-ranking the union and returning the top N, preserving
             first-seen order for ties (keeps extraction deterministic).
        """
        jd_lower = jd_text.lower()
        found = [kw for kw in _MASTER_KEYWORD_BANK if kw in jd_lower]

                                                                                  
        proper_noun_phrases = re.findall(r"\b([A-Z][a-zA-Z0-9]+(?:\s[A-Z][a-zA-Z0-9]+){0,3})\b", jd_text)
        cleaned_phrases = [
            p.strip() for p in proper_noun_phrases
            if 2 <= len(p) <= 40 and p.lower() not in {"the", "and", "for", "with"}
        ]

        combined = found + [p.lower() for p in cleaned_phrases]
        seen, ordered_unique = set(), []
        for kw in combined:
            if kw not in seen:
                ordered_unique.append(kw)
                seen.add(kw)

        return ordered_unique[:max_keywords]


class ATSEngine:
    """Computes a fully deterministic, weighted, explainable ATS score."""

    def analyze(
        self,
        parsed: ParsedResume,
        job_role: Optional[JobRole] = None,
        custom_jd_text: Optional[str] = None,
    ) -> ATSResult:
        critical_penalties: List[str] = []

                                                                              
        if not parsed.raw_text or word_count(parsed.raw_text) < 20:
            zero_sub = SubScore(
                name="extraction_failure", score=0, weight=100, weighted_points=0,
                explanation="Resume text could not be extracted or is effectively empty.",
                failed_checks=["PDF text extraction produced insufficient content."],
            )
            return ATSResult(
                overall_score=0, label="Poor", color="#e74c3c",
                sub_scores={"extraction_failure": zero_sub},
                matched_keywords=[], missing_keywords=[], keyword_match_percent=0.0,
                job_role=(job_role.value if job_role else "N/A"),
                critical_penalties_applied=["Unparsable / empty resume content."],
                all_passed_checks=[], all_failed_checks=zero_sub.failed_checks, all_warnings=[],
            )

                                                          
        if custom_jd_text and custom_jd_text.strip():
            keywords = JDKeywordExtractor.keywords_from_jd(custom_jd_text)
            role_label = "Custom Job Description"
        elif job_role:
            keywords = JDKeywordExtractor.keywords_for_role(job_role)
            role_label = job_role.value
        else:
            keywords = []
            role_label = "General ATS Analysis"

        resume_text = parsed.raw_text
        matched, missing = extract_matched_and_missing_keywords(resume_text, keywords) if keywords else ([], [])
        keyword_match_pct = percentage(len(matched), len(keywords)) if keywords else 0.0

        sub_scores: Dict[str, SubScore] = {}
        sub_scores["contact_info"] = self._score_contact_info(parsed)
        sub_scores["section_structure"] = self._score_section_structure(parsed)
        sub_scores["keyword_match"] = self._score_keyword_match(matched, missing, keyword_match_pct, keywords)
        sub_scores["experience_quality"] = self._score_experience(parsed)
        sub_scores["projects_quality"] = self._score_projects(parsed)
        sub_scores["skills_relevance"] = self._score_skills(parsed, keywords)
        sub_scores["achievements_impact"] = self._score_achievements(parsed)
        sub_scores["grammar_quality"] = self._score_grammar(parsed)
        sub_scores["formatting"] = self._score_formatting(parsed)
        sub_scores["length_appropriateness"] = self._score_length(parsed)

        overall = sum(s.weighted_points for s in sub_scores.values())

                                                                    
        if not parsed.email:
            overall -= 8
            critical_penalties.append("Missing email address (-8 points).")
        if not parsed.experience_entries and not parsed.project_entries:
            overall -= 15
            critical_penalties.append("No verifiable Experience or Projects section (-15 points).")
        if parsed.page_count > 3:
            overall -= 5
            critical_penalties.append("Resume exceeds 3 pages, hurting ATS/recruiter readability (-5 points).")
        if parsed.is_double_column:
            overall -= 4
            critical_penalties.append("Double-column layout detected — many ATS parsers misread these (-4 points).")

        overall = clamp(overall, 0, 100)

                                                                            
                                                                              
        truly_exceptional = all(s.score >= 85 for s in sub_scores.values()) and not critical_penalties
        if overall >= 95 and not truly_exceptional:
            overall = 94.0

        label, color = score_band_label(overall)

        all_passed = [c for s in sub_scores.values() for c in s.passed_checks]
        all_failed = [c for s in sub_scores.values() for c in s.failed_checks]
        all_warnings = [c for s in sub_scores.values() for c in s.warnings] + parsed.warnings

        logger.info("ATS analysis complete: overall=%.1f label=%s role=%s", overall, label, role_label)

        return ATSResult(
            overall_score=round(overall, 1),
            label=label,
            color=color,
            sub_scores=sub_scores,
            matched_keywords=matched,
            missing_keywords=missing,
            keyword_match_percent=keyword_match_pct,
            job_role=role_label,
            critical_penalties_applied=critical_penalties,
            all_passed_checks=all_passed,
            all_failed_checks=all_failed,
            all_warnings=all_warnings,
        )

                                                                               
                                  
                                                                               
    def _score_contact_info(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["contact_info"]
        fields = {
            "Name": parsed.name, "Email": parsed.email, "Phone": parsed.phone,
            "LinkedIn": parsed.linkedin, "Location/GitHub/Portfolio": parsed.location or parsed.github or parsed.portfolio,
        }
        present = [k for k, v in fields.items() if v]
        missing = [k for k, v in fields.items() if not v]
        score = percentage(len(present), len(fields))
        return SubScore(
            "contact_info", score, weight, weight * score / 100,
            explanation=f"{len(present)}/{len(fields)} key contact fields detected.",
            passed_checks=[f"{f} present" for f in present],
            failed_checks=[f"{f} missing" for f in missing],
        )

    def _score_section_structure(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["section_structure"]
        present_sections = [s for s in IDEAL_SECTION_ORDER if parsed.sections.get(s)]
        coverage = percentage(len(present_sections), len(IDEAL_SECTION_ORDER))

                                                                      
                                                                               
                                                                              
                                                 
        order_matches = sum(
            1 for a, b in zip(present_sections, present_sections[1:])
            if IDEAL_SECTION_ORDER.index(a) < IDEAL_SECTION_ORDER.index(b)
        )
        order_pairs = max(len(present_sections) - 1, 1)
        order_fidelity = percentage(order_matches, order_pairs)

        score = clamp(0.7 * coverage + 0.3 * order_fidelity)
        missing = [s for s in IDEAL_SECTION_ORDER if s not in present_sections]
        return SubScore(
            "section_structure", score, weight, weight * score / 100,
            explanation=f"{len(present_sections)}/{len(IDEAL_SECTION_ORDER)} standard sections found; order fidelity {order_fidelity:.0f}%.",
            passed_checks=[f"Section present: {s}" for s in present_sections],
            failed_checks=[f"Section missing: {s}" for s in missing],
        )

    def _score_keyword_match(self, matched, missing, pct, keywords) -> SubScore:
        weight = ATS_WEIGHTS["keyword_match"]
        if not keywords:
            return SubScore(
                "keyword_match", 50, weight, weight * 0.5,
                explanation="No job role or job description selected — keyword matching skipped (neutral baseline score).",
                warnings=["Select a job role or paste a job description for real keyword matching."],
            )
        score = pct
        return SubScore(
            "keyword_match", score, weight, weight * score / 100,
            explanation=f"Matched {len(matched)}/{len(keywords)} relevant keywords ({pct:.0f}%).",
            passed_checks=[f"Keyword matched: {k}" for k in matched],
            failed_checks=[f"Keyword missing: {k}" for k in missing],
        )

    def _score_experience(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["experience_quality"]
        entries = parsed.experience_entries + parsed.internship_entries
        if not entries:
            return SubScore(
                "experience_quality", 20, weight, weight * 0.2,
                explanation="No work experience or internships detected.",
                failed_checks=["No Experience/Internship entries found."],
            )

        total_resp = sum(len(e["responsibilities"]) for e in entries) or 1
        action_verb_ratio = percentage(sum(e["action_verb_count"] for e in entries), total_resp)
        metrics_ratio = percentage(sum(1 for e in entries if e["has_metrics"]), len(entries))
        depth_score = clamp(percentage(min(total_resp, 12), 12))                                                

        score = clamp(0.4 * action_verb_ratio + 0.35 * metrics_ratio + 0.25 * depth_score)
        checks_passed, checks_failed = [], []
        if action_verb_ratio >= 50:
            checks_passed.append("Majority of bullet points start with strong action verbs.")
        else:
            checks_failed.append("Fewer than half of bullet points start with strong action verbs.")
        if metrics_ratio >= 40:
            checks_passed.append("Experience entries include quantifiable metrics.")
        else:
            checks_failed.append("Most experience entries lack quantifiable impact (numbers, %, $).")

        return SubScore(
            "experience_quality", score, weight, weight * score / 100,
            explanation=f"{len(entries)} entries; {action_verb_ratio:.0f}% action-verb bullets, {metrics_ratio:.0f}% with metrics.",
            passed_checks=checks_passed, failed_checks=checks_failed,
        )

    def _score_projects(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["projects_quality"]
        entries = parsed.project_entries
        if not entries:
            return SubScore(
                "projects_quality", 25, weight, weight * 0.25,
                explanation="No projects section detected.",
                failed_checks=["No Projects entries found."],
            )

        metrics_ratio = percentage(sum(1 for e in entries if e["has_metrics"]), len(entries))
        tech_diversity = len({t for e in entries for t in e["technologies"]})
        diversity_score = clamp(percentage(min(tech_diversity, 8), 8))
        depth_score = clamp(percentage(min(sum(len(e["description_lines"]) for e in entries), 15), 15))

        score = clamp(0.4 * metrics_ratio + 0.3 * diversity_score + 0.3 * depth_score)
        return SubScore(
            "projects_quality", score, weight, weight * score / 100,
            explanation=f"{len(entries)} projects; {tech_diversity} distinct technologies; {metrics_ratio:.0f}% show measurable impact.",
            passed_checks=[f"Project documented: {e['title']}" for e in entries[:5]],
            failed_checks=[] if metrics_ratio >= 40 else ["Most projects lack measurable outcomes (users, %, latency, etc.)."],
        )

    def _score_skills(self, parsed: ParsedResume, keywords: List[str]) -> SubScore:
        weight = ATS_WEIGHTS["skills_relevance"]
        skill_count = len(parsed.technical_skills)
        breadth_score = clamp(percentage(min(skill_count, 15), 15))

        if keywords:
            resume_skills_text = " ".join(parsed.technical_skills).lower()
            relevant = [k for k in keywords if k in resume_skills_text]
            relevance_score = percentage(len(relevant), len(keywords))
            score = clamp(0.5 * breadth_score + 0.5 * relevance_score)
            explanation = f"{skill_count} technical skills listed; {len(relevant)}/{len(keywords)} align with target role."
        else:
            score = breadth_score
            explanation = f"{skill_count} technical skills listed (no target role selected for relevance check)."

        return SubScore(
            "skills_relevance", score, weight, weight * score / 100, explanation=explanation,
            failed_checks=[] if skill_count >= 6 else ["Fewer than 6 technical skills listed — consider expanding this section."],
        )

    def _score_achievements(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["achievements_impact"]
        count = len(parsed.achievements) + len(parsed.certifications) + len(parsed.publications)
        score = clamp(percentage(min(count, 6), 6))
        return SubScore(
            "achievements_impact", score, weight, weight * score / 100,
            explanation=f"{len(parsed.achievements)} achievements, {len(parsed.certifications)} certifications, {len(parsed.publications)} publications.",
            failed_checks=[] if count >= 2 else ["Few or no achievements/certifications listed."],
        )

    def _score_grammar(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["grammar_quality"]
        text = parsed.raw_text
        words = text.split()
        total_words = max(len(words), 1)

        weak_hits = sum(1 for phrase in WEAK_WORDS if phrase in text.lower())
        filler_hits = sum(text.lower().split().count(w) for w in FILLER_WORDS)
        passive_hits = len(re.findall(r"\b(is|was|were|are|been|being)\s+\w+ed\b", text.lower()))

        weak_penalty = clamp(percentage(weak_hits, 10)) * 0.4
        filler_penalty = clamp(percentage(filler_hits, 10)) * 0.3
        passive_penalty = clamp(percentage(passive_hits, 15)) * 0.3

        if _HAS_TEXTSTAT:
            try:
                readability = clamp(textstat.flesch_reading_ease(text))
            except Exception:                
                readability = 65.0
        else:
            avg_word_len = sum(len(w) for w in words) / total_words
            readability = clamp(100 - (avg_word_len - 4) * 15)

        score = clamp(0.55 * readability + 0.45 * (100 - (weak_penalty + filler_penalty + passive_penalty)))

        failed = []
        if weak_hits > 3:
            failed.append(f"Overuse of weak phrases (e.g. 'responsible for') — found {weak_hits} instances.")
        if passive_hits > 5:
            failed.append(f"Heavy passive voice usage detected ({passive_hits} instances).")

        return SubScore(
            "grammar_quality", score, weight, weight * score / 100,
            explanation=f"Readability score {readability:.0f}/100; {weak_hits} weak phrases; {passive_hits} passive constructions.",
            failed_checks=failed,
        )

    def _score_formatting(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["formatting"]
        score = 100.0
        failed, passed = [], []

        if parsed.is_double_column:
            score -= 25
            failed.append("Double-column layout can break ATS text parsing order.")
        else:
            passed.append("Single-column layout — ATS-friendly.")

        if parsed.extraction_method == "ocr":
            score -= 30
            failed.append("Resume is image-based/scanned — most ATS systems cannot parse this at all.")
        else:
            passed.append(f"Text layer extractable via {parsed.extraction_method}.")

        section_count = len([s for s in IDEAL_SECTION_ORDER if parsed.sections.get(s)])
        if section_count < 4:
            score -= 15
            failed.append("Fewer than 4 clearly labeled sections detected — may confuse ATS parsers.")
        else:
            passed.append("Clear, labeled section headers detected.")

        score = clamp(score)
        return SubScore(
            "formatting", score, weight, weight * score / 100,
            explanation="Formatting evaluated for ATS-parseability (columns, scanned images, section headers).",
            passed_checks=passed, failed_checks=failed,
        )

    def _score_length(self, parsed: ParsedResume) -> SubScore:
        weight = ATS_WEIGHTS["length_appropriateness"]
        wc = word_count(parsed.raw_text)
        pages = parsed.page_count or 1

        if pages <= 2 and 300 <= wc <= 900:
            score = 100
        elif pages <= 2:
            score = 75
        elif pages == 3:
            score = 55
        else:
            score = 30

        return SubScore(
            "length_appropriateness", score, weight, weight * score / 100,
            explanation=f"{pages} page(s), {wc} words. Ideal range is 1-2 pages, 300-900 words.",
            failed_checks=[] if score >= 75 else [f"Resume length ({pages} pages, {wc} words) is outside the ideal range."],
        )
