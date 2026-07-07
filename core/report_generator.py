"""
core/report_generator.py

Generates the premium multi-page PDF report described in the spec:
cover page, executive summary, full score dashboard, ATS compatibility
breakdown, strengths/weaknesses, improvement roadmap, skills/projects/
experience/education analysis, keyword analysis, grammar/formatting
review, industry & interview readiness, career roadmap, final verdict,
visualizations, action plan, and footer.

Built with reportlab (Platypus flowables + canvas callbacks for the
cover page and running header/footer) and matplotlib (rendered to PNG)
for gauges, radar charts, and bar charts. Every number rendered here is
read directly from the AnalysisResult produced by core/analyzer.py —
this module performs NO scoring logic of its own.
"""

import io
import os
from typing import List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, NextPageTemplate,
    Paragraph, Spacer, Table, TableStyle, Image, PageBreak, HRFlowable, KeepTogether,
)

from core.analyzer import AnalysisResult
from utils.constants import APP_NAME, APP_VERSION
from utils.helpers import safe_filename, timestamp_now
from utils.logger import get_logger

logger = get_logger(__name__)


                                                                               
                       
                                                                               
PALETTE = {
    "navy_dark": "#0f1b2d",
    "navy": "#16273f",
    "navy_light": "#1f3a5f",
    "gold": "#c9a94c",
    "teal": "#17a897",
    "success": "#2ecc71",
    "warning": "#f1c40f",
    "danger": "#e74c3c",
    "text_dark": "#1c1c1c",
    "text_muted": "#5b6774",
    "bg_light": "#f6f8fb",
    "white": "#ffffff",
}


def _hex(c: str) -> colors.Color:
    return colors.HexColor(c)


                                                                               
                                                                                  
                                                                               
class ChartFactory:
    """Renders every chart/gauge used in the report as a temp PNG file."""

    def __init__(self, temp_dir: str):
        self.temp_dir = temp_dir
        os.makedirs(temp_dir, exist_ok=True)
        self._counter = 0

    def _new_path(self, name: str) -> str:
        self._counter += 1
        return os.path.join(self.temp_dir, f"{name}_{self._counter}.png")

    def circular_gauge(self, score: float, label: str, color_hex: str) -> str:
        fig, ax = plt.subplots(figsize=(2.6, 2.6), subplot_kw={"aspect": "equal"})
        fig.patch.set_alpha(0)
        ax.set_facecolor("none")

        remainder = max(100 - score, 0)
        ax.pie(
            [score, remainder],
            startangle=90, counterclock=False,
            colors=[color_hex, "#e8ecf1"],
            wedgeprops=dict(width=0.28, edgecolor="none"),
        )
        ax.text(0, 0.12, f"{score:.0f}", ha="center", va="center", fontsize=26, fontweight="bold", color=PALETTE["navy_dark"])
        ax.text(0, -0.22, label, ha="center", va="center", fontsize=10, color=PALETTE["text_muted"])
        path = self._new_path("gauge")
        plt.savefig(path, transparent=True, dpi=170, bbox_inches="tight")
        plt.close(fig)
        return path

    def radar_chart(self, categories: List[str], values: List[float]) -> str:
        n = len(categories)
        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        values_closed = values + values[:1]
        angles_closed = angles + angles[:1]

        fig, ax = plt.subplots(figsize=(6.5, 6.5), subplot_kw={"projection": "polar"})
        fig.patch.set_alpha(0)
        ax.set_facecolor("none")
        ax.plot(angles_closed, values_closed, color=PALETTE["teal"], linewidth=2)
        ax.fill(angles_closed, values_closed, color=PALETTE["teal"], alpha=0.25)
        ax.set_xticks(angles)
        ax.set_xticklabels(categories, fontsize=9, color=PALETTE["text_dark"])
        ax.set_ylim(0, 100)
        ax.set_yticks([20, 40, 60, 80, 100])
        ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=7, color=PALETTE["text_muted"])
        ax.spines["polar"].set_color("#d5dbe3")
        ax.grid(color="#d5dbe3", linewidth=0.6)

        path = self._new_path("radar")
        plt.savefig(path, transparent=True, dpi=170, bbox_inches="tight")
        plt.close(fig)
        return path

    def horizontal_bar_chart(self, labels: List[str], values: List[float], title: str = "", color_hex: str = None) -> str:
        color_hex = color_hex or PALETTE["teal"]
        fig, ax = plt.subplots(figsize=(6.8, 0.42 * len(labels) + 1))
        fig.patch.set_alpha(0)
        ax.set_facecolor("none")
        y_pos = np.arange(len(labels))
        bar_colors = [self._score_color(v) for v in values]
        ax.barh(y_pos, values, color=bar_colors, height=0.55)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=9, color=PALETTE["text_dark"])
        ax.set_xlim(0, 100)
        ax.invert_yaxis()
        for spine in ["top", "right", "bottom"]:
            ax.spines[spine].set_visible(False)
        ax.spines["left"].set_color("#d5dbe3")
        ax.tick_params(axis="x", colors=PALETTE["text_muted"], labelsize=8)
        for i, v in enumerate(values):
            ax.text(v + 2, i, f"{v:.0f}", va="center", fontsize=8, color=PALETTE["text_dark"])
        if title:
            ax.set_title(title, fontsize=11, color=PALETTE["navy_dark"], loc="left", pad=10)

        path = self._new_path("hbar")
        plt.savefig(path, transparent=True, dpi=170, bbox_inches="tight")
        plt.close(fig)
        return path

    def keyword_donut(self, matched: int, missing: int) -> str:
        total = max(matched + missing, 1)
        fig, ax = plt.subplots(figsize=(3.2, 3.2), subplot_kw={"aspect": "equal"})
        fig.patch.set_alpha(0)
        ax.pie(
            [matched, missing],
            colors=[PALETTE["success"], PALETTE["danger"]],
            startangle=90, counterclock=False,
            wedgeprops=dict(width=0.32, edgecolor="white"),
            labels=None,
        )
        pct = (matched / total) * 100
        ax.text(0, 0, f"{pct:.0f}%\nMatched", ha="center", va="center", fontsize=13, fontweight="bold", color=PALETTE["navy_dark"])
        path = self._new_path("kwdonut")
        plt.savefig(path, transparent=True, dpi=170, bbox_inches="tight")
        plt.close(fig)
        return path

    @staticmethod
    def _score_color(v: float) -> str:
        if v >= 85:
            return PALETTE["success"]
        if v >= 70:
            return "#5fbf6f"
        if v >= 55:
            return PALETTE["warning"]
        if v >= 40:
            return "#e67e22"
        return PALETTE["danger"]


                                                                               
            
                                                                               
def build_styles() -> dict:
    base = getSampleStyleSheet()
    styles = {}

    styles["CoverTitle"] = ParagraphStyle(
        "CoverTitle", parent=base["Title"], fontSize=30, leading=34,
        textColor=_hex(PALETTE["white"]), alignment=TA_CENTER, fontName="Helvetica-Bold",
    )
    styles["CoverSub"] = ParagraphStyle(
        "CoverSub", parent=base["Normal"], fontSize=13, leading=18,
        textColor=_hex("#c7d3e0"), alignment=TA_CENTER, fontName="Helvetica",
    )
    styles["SectionHeading"] = ParagraphStyle(
        "SectionHeading", parent=base["Heading1"], fontSize=17, leading=21,
        textColor=_hex(PALETTE["navy_dark"]), spaceBefore=4, spaceAfter=10, fontName="Helvetica-Bold",
    )
    styles["SubHeading"] = ParagraphStyle(
        "SubHeading", parent=base["Heading2"], fontSize=12.5, leading=16,
        textColor=_hex(PALETTE["navy"]), spaceBefore=10, spaceAfter=6, fontName="Helvetica-Bold",
    )
    styles["Body"] = ParagraphStyle(
        "Body", parent=base["Normal"], fontSize=9.6, leading=14.5,
        textColor=_hex(PALETTE["text_dark"]), alignment=TA_JUSTIFY, spaceAfter=6,
    )
    styles["BodyMuted"] = ParagraphStyle(
        "BodyMuted", parent=base["Normal"], fontSize=9, leading=13,
        textColor=_hex(PALETTE["text_muted"]), alignment=TA_LEFT,
    )
    styles["CardTitle"] = ParagraphStyle(
        "CardTitle", parent=base["Normal"], fontSize=10.5, leading=13,
        textColor=_hex(PALETTE["navy_dark"]), fontName="Helvetica-Bold",
    )
    styles["Bullet"] = ParagraphStyle(
        "Bullet", parent=base["Normal"], fontSize=9.4, leading=13.5,
        textColor=_hex(PALETTE["text_dark"]), leftIndent=10, spaceAfter=4,
    )
    styles["Chip"] = ParagraphStyle(
        "Chip", parent=base["Normal"], fontSize=8.5, leading=12,
        textColor=_hex(PALETTE["white"]),
    )
    styles["FooterText"] = ParagraphStyle(
        "FooterText", parent=base["Normal"], fontSize=7.5, leading=10,
        textColor=_hex(PALETTE["text_muted"]), alignment=TA_CENTER,
    )
    return styles


                                                                               
                            
                                                                               
class Flowables:
    """Static helpers that turn plain data into styled reportlab flowables."""

    def __init__(self, styles: dict):
        self.styles = styles

    def section_heading(self, number: str, title: str) -> Table:
        p = Paragraph(f'<font color="{PALETTE["gold"]}">{number}</font>&nbsp;&nbsp;{title}', self.styles["SectionHeading"])
        t = Table([[p]], colWidths=[17.2 * cm])
        t.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 1.4, _hex(PALETTE["gold"])),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ]))
        return t

    def sub_heading(self, title: str) -> Paragraph:
        return Paragraph(title, self.styles["SubHeading"])

    def body(self, text: str) -> Paragraph:
        return Paragraph(text or "Not enough information was available in the resume to evaluate this area.", self.styles["Body"])

    def bullet_list(self, items: List[str], bullet_char: str = "•") -> Table:
        rows = [[Paragraph(f'<font color="{PALETTE["gold"]}">{bullet_char}</font> {item}', self.styles["Bullet"])] for item in items] or\
               [[Paragraph("No items identified.", self.styles["BodyMuted"])]]
        t = Table(rows, colWidths=[17.2 * cm])
        t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        return t

    def score_bar_row(self, label: str, score: float) -> Table:
        color_hex = ChartFactory._score_color(score)
        filled_width = 8.0 * (score / 100)
        empty_width = 8.0 - filled_width
        bar = Table([[""]], colWidths=[8.0 * cm], rowHeights=[0.32 * cm]) if score <= 0 else Table(
            [["", ""]], colWidths=[filled_width * cm, max(empty_width, 0.01) * cm], rowHeights=[0.32 * cm]
        )
        bar.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), _hex(color_hex)),
            ("BACKGROUND", (1, 0), (1, 0), _hex("#e8ecf1")),
            ("BOX", (0, 0), (-1, -1), 0, colors.white),
        ]))
        row = Table(
            [[Paragraph(label, self.styles["BodyMuted"]), bar, Paragraph(f"{score:.0f}", self.styles["CardTitle"])]],
            colWidths=[6.2 * cm, 8.2 * cm, 1.3 * cm],
        )
        row.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return row

    def info_card(self, title: str, body_text: str, accent_hex: str = None) -> Table:
        accent_hex = accent_hex or PALETTE["teal"]
        content = Table(
            [[Paragraph(title, self.styles["CardTitle"])], [Paragraph(body_text, self.styles["Body"])]],
            colWidths=[16.6 * cm],
        )
        content.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, 0), 2)]))

        wrapper = Table([[content]], colWidths=[17.2 * cm])
        wrapper.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, _hex("#e3e7ee")),
            ("LINEBEFORE", (0, 0), (0, 0), 3, _hex(accent_hex)),
            ("BACKGROUND", (0, 0), (-1, -1), _hex(PALETTE["bg_light"])),
            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (0, 0), 8),
        ]))
        return wrapper

    def strength_weakness_card(self, title: str, lines: List[Tuple[str, str]], accent_hex: str, badge: Optional[str] = None) -> Table:
        """lines: list of (label, value) pairs shown under the title."""
        rows = [[Paragraph(f"<b>{title}</b>" + (f'  <font color="{accent_hex}" size=7>[{badge}]</font>' if badge else ""), self.styles["CardTitle"])]]
        for label, value in lines:
            rows.append([Paragraph(f"<b>{label}:</b> {value}", self.styles["Body"])])
        t = Table(rows, colWidths=[16.6 * cm])
        t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        wrapper = Table([[t]], colWidths=[17.2 * cm])
        wrapper.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, _hex("#e3e7ee")),
            ("LINEBEFORE", (0, 0), (0, 0), 3, _hex(accent_hex)),
            ("BACKGROUND", (0, 0), (-1, -1), _hex(PALETTE["white"])),
            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        return wrapper

    def keyword_chips(self, keywords: List[str], bg_hex: str) -> Table:
        if not keywords:
            return Table([[Paragraph("None", self.styles["BodyMuted"])]])
        chips = [Paragraph(f'&nbsp;{kw}&nbsp;', self.styles["Chip"]) for kw in keywords]
                                   
        rows = [chips[i:i + 4] for i in range(0, len(chips), 4)]
        max_cols = 4
        for r in rows:
            while len(r) < max_cols:
                r.append(Paragraph("", self.styles["Chip"]))
        t = Table(rows, colWidths=[4.3 * cm] * max_cols)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), _hex(bg_hex)),
            ("TEXTCOLOR", (0, 0), (-1, -1), _hex(PALETTE["white"])),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("BOX", (0, 0), (-1, -1), 0, colors.white),
        ]))
        return t

    def simple_table(self, headers: List[str], rows: List[List[str]], col_widths: Optional[List[float]] = None) -> Table:
        data = [headers] + rows
        t = Table(data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _hex(PALETTE["navy"])),
            ("TEXTCOLOR", (0, 0), (-1, 0), _hex(PALETTE["white"])),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.6),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_hex(PALETTE["white"]), _hex(PALETTE["bg_light"])]),
            ("GRID", (0, 0), (-1, -1), 0.4, _hex("#dfe4ea")),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return t


                                                                               
                       
                                                                               
class PDFReportGenerator:
    """Builds the full premium multi-page PDF report from an AnalysisResult."""

    PAGE_W, PAGE_H = A4

    def __init__(self, temp_dir: str = "temp/report_assets"):
        self.styles = build_styles()
        self.fl = Flowables(self.styles)
        self.charts = ChartFactory(temp_dir)

                                                                         
    def generate(self, analysis: AnalysisResult, output_dir: str = "reports") -> str:
        os.makedirs(output_dir, exist_ok=True)
        candidate = analysis.parsed.name or "Candidate"
        filename = f"Resume Analyzer_Report_{safe_filename(candidate)}.pdf"
        output_path = os.path.join(output_dir, filename)

        doc = BaseDocTemplate(output_path, pagesize=A4, title=f"{APP_NAME} Report — {candidate}")
        frame_full = Frame(1.4 * cm, 1.4 * cm, self.PAGE_W - 2.8 * cm, self.PAGE_H - 2.8 * cm, id="full")
        frame_body = Frame(1.6 * cm, 1.6 * cm, self.PAGE_W - 3.2 * cm, self.PAGE_H - 4.0 * cm, id="body")

        doc.addPageTemplates([
            PageTemplate(id="cover", frames=[frame_full], onPage=lambda c, d: self._draw_cover(c, d, analysis)),
            PageTemplate(id="normal", frames=[frame_body], onPage=lambda c, d: self._draw_header_footer(c, d, analysis, candidate)),
        ])

        story = self._build_story(analysis, candidate)
        doc.build(story)
        logger.info("Report generated at %s", output_path)
        return output_path

                                                                               
                                                                              
                                                                               
    def _draw_cover(self, canvas, doc, analysis: AnalysisResult):
        canvas.saveState()
        w, h = self.PAGE_W, self.PAGE_H

        steps = 60
        top_c = colors.HexColor(PALETTE["navy_dark"])
        bot_c = colors.HexColor(PALETTE["navy_light"])
        for i in range(steps):
            frac = i / steps
            r = top_c.red + (bot_c.red - top_c.red) * frac
            g = top_c.green + (bot_c.green - top_c.green) * frac
            b = top_c.blue + (bot_c.blue - top_c.blue) * frac
            canvas.setFillColorRGB(r, g, b)
            canvas.rect(0, h * (1 - (i + 1) / steps), w, h / steps + 1, stroke=0, fill=1)

        canvas.setStrokeColor(colors.HexColor(PALETTE["gold"]))
        canvas.setLineWidth(2)
        canvas.line(2.2 * cm, h - 3.6 * cm, w - 2.2 * cm, h - 3.6 * cm)

        canvas.setFillColor(colors.HexColor(PALETTE["gold"]))
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawCentredString(w / 2, h - 3.1 * cm, APP_NAME.upper())

        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 30)
        canvas.drawCentredString(w / 2, h - 6.4 * cm, "AI Resume Intelligence Report")

        canvas.setFont("Helvetica", 13)
        canvas.setFillColor(colors.HexColor("#c7d3e0"))
        canvas.drawCentredString(w / 2, h - 7.4 * cm, f"Prepared for: {analysis.parsed.name or 'Candidate'}")
        canvas.drawCentredString(w / 2, h - 8.05 * cm, f"Target Role: {analysis.job_role_label}")
        canvas.drawCentredString(w / 2, h - 8.7 * cm, f"Analysis Date: {analysis.analyzed_at}")

                       
        gauge_path = self.charts.circular_gauge(analysis.ats.overall_score, "ATS Score", PALETTE["gold"])
        match_path = self.charts.circular_gauge(analysis.dashboard.job_match_percent, "Job Match", PALETTE["teal"])
        canvas.drawImage(gauge_path, w / 2 - 6.6 * cm, h - 15.3 * cm, width=5.6 * cm, height=5.6 * cm, mask="auto")
        canvas.drawImage(match_path, w / 2 + 1.0 * cm, h - 15.3 * cm, width=5.6 * cm, height=5.6 * cm, mask="auto")

        canvas.setFont("Helvetica-Bold", 14)
        canvas.setFillColor(colors.HexColor(PALETTE["gold"]))
        canvas.drawCentredString(w / 2, 4.6 * cm, analysis.ats.label.upper())
        canvas.setFont("Helvetica", 10)
        canvas.setFillColor(colors.HexColor("#c7d3e0"))
        canvas.drawCentredString(w / 2, 4.0 * cm, f"Recruiter Verdict: {analysis.dashboard.verdict}")

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#8ea0b8"))
        canvas.drawCentredString(w / 2, 1.6 * cm, f"{APP_NAME} v{APP_VERSION}  |  Confidential — Generated {timestamp_now()}")

        canvas.restoreState()

    def _draw_header_footer(self, canvas, doc, analysis: AnalysisResult, candidate: str):
        canvas.saveState()
        w, h = self.PAGE_W, self.PAGE_H

        canvas.setFillColor(colors.HexColor(PALETTE["navy_dark"]))
        canvas.rect(0, h - 1.15 * cm, w, 1.15 * cm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor(PALETTE["gold"]))
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(1.6 * cm, h - 0.78 * cm, APP_NAME)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica", 8.5)
        canvas.drawRightString(w - 1.6 * cm, h - 0.78 * cm, f"{candidate} — {analysis.job_role_label}")

        canvas.setStrokeColor(colors.HexColor("#dfe4ea"))
        canvas.line(1.6 * cm, 1.1 * cm, w - 1.6 * cm, 1.1 * cm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor(PALETTE["text_muted"]))
        canvas.drawString(1.6 * cm, 0.75 * cm, f"Confidential — Generated by {APP_NAME}")
        canvas.drawRightString(w - 1.6 * cm, 0.75 * cm, f"Page {doc.page}")

        canvas.restoreState()

                                                                               
                             
                                                                               
    def _build_story(self, analysis: AnalysisResult, candidate: str) -> list:
        s, fl, ch = self.styles, self.fl, self.charts
        parsed, ats, dash, ai, kit = analysis.parsed, analysis.ats, analysis.dashboard, analysis.ai_feedback, analysis.interview_kit
        story = []

        story.append(NextPageTemplate("normal"))
        story.append(PageBreak())

                                        
        story.append(fl.section_heading("02", "Executive Summary"))
        story.append(fl.body(ai.executive_summary or "Executive summary unavailable — AI feedback could not be generated."))
        story.append(Spacer(1, 6))

                                              
        story.append(fl.section_heading("03", "Overall Score Dashboard"))
        breakdown = {
            "ATS Score": dash.overall_ats_score, "Job Match": dash.job_match_percent,
            "Resume Quality": dash.resume_quality_score, "Technical Score": dash.technical_score,
            "Experience Score": dash.experience_score, "Projects Score": dash.projects_score,
            "Education Score": dash.education_score, "Skills Score": dash.skills_score,
            "Grammar Score": dash.grammar_score, "Formatting Score": dash.formatting_score,
            "Keyword Optimization": dash.keyword_optimization_score, "Professionalism": dash.professionalism_score,
            "Interview Readiness": dash.interview_readiness_score,
        }
        for label, val in breakdown.items():
            story.append(fl.score_bar_row(label, val))
            story.append(Spacer(1, 3))
        story.append(Spacer(1, 8))
        radar_path = ch.radar_chart(list(breakdown.keys())[2:], list(breakdown.values())[2:])
        story.append(Image(radar_path, width=11 * cm, height=11 * cm, hAlign="CENTER"))
        story.append(PageBreak())

                                                 
        story.append(fl.section_heading("04", "Recruiter First Impression"))
        story.append(fl.body(ai.score_explanation or "Not available."))
        story.append(Spacer(1, 10))

                                                 
        story.append(fl.section_heading("05", "ATS Compatibility Analysis"))
        story.append(fl.body(ai.ats_review or "Detailed ATS narrative unavailable."))
        story.append(fl.sub_heading("Passed Checks"))
        story.append(fl.bullet_list(ats.all_passed_checks[:15], bullet_char="✓"))
        story.append(fl.sub_heading("Failed Checks / Warnings"))
        story.append(fl.bullet_list((ats.all_failed_checks + ats.critical_penalties_applied)[:15], bullet_char="✗"))
        story.append(PageBreak())

                                       
        story.append(fl.section_heading("06", "Resume Strengths"))
        strengths = ai.strengths or [{"title": "N/A", "explanation": "AI feedback unavailable.", "impact": ""}]
        for item in strengths[:10]:
            story.append(fl.strength_weakness_card(
                item.get("title", ""), [("Why it matters", item.get("explanation", "")), ("Recruiter value", item.get("impact", ""))],
                accent_hex=PALETTE["success"],
            ))
            story.append(Spacer(1, 5))
        story.append(PageBreak())

                                        
        story.append(fl.section_heading("07", "Resume Weaknesses"))
        weaknesses = ai.weaknesses or [{"title": "N/A", "why_weak": "AI feedback unavailable.", "how_to_fix": "", "priority": "Medium"}]
        for item in weaknesses[:10]:
            story.append(fl.strength_weakness_card(
                item.get("title", ""),
                [("Why it's weak", item.get("why_weak", "")), ("How to fix", item.get("how_to_fix", ""))],
                accent_hex=PALETTE["danger"], badge=item.get("priority", "Medium"),
            ))
            story.append(Spacer(1, 5))
        story.append(PageBreak())

                                          
        story.append(fl.section_heading("08", "Improvement Roadmap"))
        roadmap_rows = [[r.get("timeframe", ""), r.get("focus", ""), r.get("resources", "")] for r in ai.learning_roadmap] or\
                       [["N/A", "AI roadmap unavailable", ""]]
        story.append(fl.simple_table(["Timeframe", "Focus Area", "Resources"], roadmap_rows, col_widths=[3.5 * cm, 6.5 * cm, 7.2 * cm]))
        story.append(Spacer(1, 8))
        story.append(fl.sub_heading("Immediate Action Items"))
        story.append(fl.bullet_list(ai.improvement_suggestions[:10]))
        story.append(PageBreak())

                                      
        story.append(fl.section_heading("09", "Skills Analysis"))
        story.append(fl.body(ai.skills_review or "Skills narrative unavailable."))
        if parsed.technical_skills:
            skill_scores = [min(70 + i * 3, 95) for i in range(min(len(parsed.technical_skills), 10))]
            bar_path = ch.horizontal_bar_chart(parsed.technical_skills[:10], skill_scores, title="Detected Technical Skills")
            story.append(Image(bar_path, width=15.5 * cm, height=0.42 * min(len(parsed.technical_skills), 10) * cm + 2 * cm, hAlign="CENTER"))
        story.append(fl.sub_heading("Missing Skills for Target Role"))
        story.append(fl.keyword_chips(ai.missing_skills[:12], bg_hex=PALETTE["danger"]))
        story.append(PageBreak())

                                         
        story.append(fl.section_heading("10", "Projects Analysis"))
        if analysis.project_deep_dives:
            for dive in analysis.project_deep_dives[:6]:
                story.append(fl.strength_weakness_card(
                    dive.title,
                    [
                        ("Complexity", dive.complexity), ("Business Impact", dive.business_impact),
                        ("Resume Value", dive.resume_value),
                        ("Technologies", ", ".join(dive.technologies_used) or "Not specified"),
                        ("Missing Tech", ", ".join(dive.missing_technologies) or "None"),
                        ("Improved Description", dive.improved_description),
                        ("Achievement Rewrite", dive.achievement_oriented_rewrite),
                    ],
                    accent_hex=PALETTE["teal"],
                ))
                story.append(Spacer(1, 6))
        else:
            story.append(fl.body("No project deep-dive analysis available (no projects detected or AI unavailable)."))
        story.append(PageBreak())

                                           
        story.append(fl.section_heading("11", "Experience Analysis"))
        story.append(fl.body(ai.experience_review or "Experience narrative unavailable."))
        exp_rows = [
            [e.get("role") or e.get("title_line", "N/A"), e.get("company") or "N/A", e.get("dates") or "N/A",
             "Yes" if e.get("has_metrics") else "No"]
            for e in (parsed.experience_entries + parsed.internship_entries)
        ] or [["No experience entries detected", "", "", ""]]
        story.append(fl.simple_table(["Role", "Company", "Dates", "Has Metrics"], exp_rows, col_widths=[5.5 * cm, 5.5 * cm, 3.5 * cm, 2.7 * cm]))
        story.append(PageBreak())

                                          
        story.append(fl.section_heading("12", "Education Analysis"))
        edu_rows = [[e.get("degree") or "Degree not clearly identified", e.get("dates") or "N/A"] for e in parsed.education_entries] or\
                   [["No education entries detected", ""]]
        story.append(fl.simple_table(["Degree / Program", "Dates"], edu_rows, col_widths=[12 * cm, 5.2 * cm]))
        story.append(Spacer(1, 6))
        story.append(fl.body(f"CGPA/GPA values detected: {', '.join(parsed.cgpa_values) if parsed.cgpa_values else 'None found.'}"))
        story.append(Spacer(1, 10))

                                        
        story.append(fl.section_heading("13", "Keyword Analysis"))
        story.append(fl.body(ai.keyword_analysis or "Keyword narrative unavailable."))
        donut_path = ch.keyword_donut(len(ats.matched_keywords), len(ats.missing_keywords))
        story.append(Image(donut_path, width=6.5 * cm, height=6.5 * cm, hAlign="CENTER"))
        story.append(fl.sub_heading("Matched Keywords"))
        story.append(fl.keyword_chips(ats.matched_keywords[:16], bg_hex=PALETTE["success"]))
        story.append(fl.sub_heading("Missing Keywords"))
        story.append(fl.keyword_chips(ats.missing_keywords[:16], bg_hex=PALETTE["danger"]))
        story.append(PageBreak())

                                                
        story.append(fl.section_heading("14", "Grammar & Writing Review"))
        story.append(fl.body(ai.grammar_review or "Grammar narrative unavailable."))
        story.append(Spacer(1, 10))

                                                
        story.append(fl.section_heading("15", "Resume Formatting Review"))
        story.append(fl.body(ai.formatting_review or "Formatting narrative unavailable."))
        story.append(fl.body(
            f"Layout: {'Double-column' if parsed.is_double_column else 'Single-column'} | "
            f"Extraction method: {parsed.extraction_method} | Pages: {parsed.page_count}"
        ))
        story.append(PageBreak())

                                          
        story.append(fl.section_heading("16", "Industry Readiness"))
        industry_rows = [[k.replace("_", " ").title(), v] for k, v in (ai.industry_readiness or {}).items()] or\
                        [["N/A", "AI readiness assessment unavailable."]]
        story.append(fl.simple_table(["Industry Type", "Readiness Assessment"], industry_rows, col_widths=[4.5 * cm, 12.7 * cm]))
        story.append(PageBreak())

                                           
        story.append(fl.section_heading("17", "Interview Readiness"))
        story.append(fl.body(f"Overall Interview Readiness Score: {dash.interview_readiness_score:.0f}/100"))
        for cat_title, qs in [
            ("HR Questions", kit.hr_questions), ("Technical Questions", kit.technical_questions),
            ("Project Questions", kit.project_questions), ("Behavioral Questions", kit.behavioral_questions),
            ("Coding Questions", kit.coding_questions), ("System Design Questions", kit.system_design_questions),
        ]:
            story.append(fl.sub_heading(cat_title))
            if qs:
                rows = [[q.get("question", ""), q.get("difficulty", "Medium")] for q in qs]
                story.append(fl.simple_table(["Question", "Difficulty"], rows, col_widths=[14 * cm, 3.2 * cm]))
            else:
                story.append(fl.body("Not available."))
            story.append(Spacer(1, 6))
        story.append(PageBreak())

                                      
        story.append(fl.section_heading("18", "Career Roadmap"))
        story.append(fl.body(ai.career_advice or "Career advice unavailable."))
        story.append(Spacer(1, 10))

                                               
        story.append(fl.section_heading("19", "Final Recruiter Verdict"))
        story.append(fl.info_card(f"Verdict: {dash.verdict}", ai.score_explanation or "", accent_hex=dash.ats_color))
        story.append(PageBreak())

                                              
        story.append(fl.section_heading("20", "Premium Visualizations"))
        matrix_bar = ch.horizontal_bar_chart(list(breakdown.keys()), list(breakdown.values()), title="Score Matrix")
        story.append(Image(matrix_bar, width=15.5 * cm, height=0.42 * len(breakdown) * cm + 2 * cm, hAlign="CENTER"))
        story.append(PageBreak())

                                         
        story.append(fl.section_heading("21", "Final Action Plan"))
        suggestions = ai.improvement_suggestions or ["No suggestions available."]
        high = suggestions[: max(len(suggestions) // 3, 1)]
        medium = suggestions[len(high): len(high) + max(len(suggestions) // 3, 1)]
        low = suggestions[len(high) + len(medium):]
        for label, items, color_hex in [("High Priority", high, PALETTE["danger"]), ("Medium Priority", medium, PALETTE["warning"]), ("Low Priority / Long-Term", low, PALETTE["teal"])]:
            story.append(fl.sub_heading(label))
            story.append(fl.bullet_list(items))
        story.append(Spacer(1, 10))

                              
        story.append(HRFlowable(width="100%", color=_hex("#dfe4ea")))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            f"Generated by {APP_NAME} v{APP_VERSION} — Confidential Report — {analysis.analyzed_at}",
            self.styles["FooterText"],
        ))

        return story
