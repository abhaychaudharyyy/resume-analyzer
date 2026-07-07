"""
app.py

Resume Analyzer — Streamlit entry point.

Run with:
    streamlit run app.py
"""

import json
import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from core.analyzer import ResumeAnalyzer
from core.email_service import EmailService
from core.report_generator import PDFReportGenerator
from utils.constants import APP_NAME, APP_TAGLINE, APP_VERSION, JOB_ROLE_LIST, JobRole
from utils.helpers import safe_filename, timestamp_now
from utils.logger import get_logger
from utils.validators import validate_job_description, validate_uploaded_file

logger = get_logger(__name__)

HISTORY_FILE = "data/history.json"
os.makedirs("data", exist_ok=True)
os.makedirs("reports", exist_ok=True)


                                                                               
             
                                                                               
st.set_page_config(
    page_title=f"{APP_NAME}",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)


                                                                               
                              
                                                                               
def init_session_state():
    defaults = {
        "theme": "light",
        "analysis_result": None,
        "uploaded_file_bytes": None,
        "uploaded_file_name": None,
        "view": "landing",                               
        "job_role": JobRole.SOFTWARE_ENGINEER.value,
        "jd_text": "",
        "history": [],
        "email_recipient": "",
        "settings_include_interview_kit": False,
        "settings_include_project_dives": True,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def load_history() -> list:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return []
    return []


def save_history_entry(entry: dict):
    if "history" not in st.session_state:
        st.session_state["history"] = []

    st.session_state["history"].insert(0, entry)
    st.session_state["history"] = st.session_state["history"][:25]


                                                                               
         
                                                                               
DARK_OVERRIDES = """
<style>
:root {
  --bg-main: #0b1220;
  --bg-card: rgba(22, 32, 51, 0.65);
  --bg-glass-border: rgba(255, 255, 255, 0.08);
  --text-primary: #eef2f7;
  --text-muted: #9aa8bc;
  --navy: #16273f;
  --shadow: 0 8px 32px rgba(0, 0, 0, 0.35);
}
.stApp { background: radial-gradient(circle at 20% 0%, #14203a 0%, var(--bg-main) 55%) !important; }
</style>
"""


def inject_css():
    css_path = os.path.join(os.path.dirname(__file__), "css", "style.css")
    with open(css_path, "r", encoding="utf-8") as f:
        base_css = f.read()
    st.markdown(f"<style>{base_css}</style>", unsafe_allow_html=True)
    if st.session_state["theme"] == "dark":
        st.markdown(DARK_OVERRIDES, unsafe_allow_html=True)


                                                                               
                                                                         
                                                                               
@st.cache_resource(show_spinner=False)
def get_analyzer() -> ResumeAnalyzer:
    return ResumeAnalyzer()


@st.cache_resource(show_spinner=False)
def get_report_generator() -> PDFReportGenerator:
    return PDFReportGenerator()


@st.cache_resource(show_spinner=False)
def get_email_service() -> EmailService:
    return EmailService()


                                                                               
                    
                                                                               
def render_sidebar():
    with st.sidebar:
        st.markdown(f"### 📄 {APP_NAME}")
        st.caption(APP_TAGLINE)
        st.divider()

        nav = st.radio(
            "Navigate",
            ["🏠 Home / Analyze", "🕘 History", "⚙️ Settings"],
            label_visibility="collapsed",
        )

        st.divider()
        theme_choice = st.toggle("🌙 Dark Mode", value=(st.session_state["theme"] == "dark"))
        st.session_state["theme"] = "dark" if theme_choice else "light"

        st.divider()
        analyzer = get_analyzer()
        gemini_ok = analyzer.ai_engine.client.is_available
        st.markdown(
            f"**Gemini AI:** {'🟢 Connected' if gemini_ok else '🔴 Not configured'}"
        )
        email_ok = get_email_service().is_configured
        st.markdown(f"**Email Delivery:** {'🟢 Configured' if email_ok else '🔴 Not configured'}")

        st.divider()
        st.caption(f"v{APP_VERSION} · Built with Streamlit + Gemini")

    if nav.startswith("🏠"):
        return "home"
    if nav.startswith("🕘"):
        return "history"
    return "settings"


                                                                               
                        
                                                                               
def render_hero():
    st.markdown(
        f"""
        <div class="hero-container">
          <div class="hero-badge">AI-POWERED RESUME INTELLIGENCE</div>
          <div class="hero-title">Land More Interviews with<br>Data-Driven Resume Analysis</div>
          <div class="hero-subtitle">{APP_TAGLINE} — real ATS scoring, keyword matching,
          project & experience analysis, and a personalized improvement roadmap. No fake scores. Ever.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cols = st.columns(4)
    features = [
        ("🎯", "Real ATS Scoring", "Deterministic scoring engine — never random, never inflated."),
        ("🧠", "Gemini AI Feedback", "Executive summaries, strengths, weaknesses, and career advice."),
        ("🔍", "Keyword Matching", "Compare your resume against any job description instantly."),
        ("📊", "Premium PDF Report", "20+ page recruiter-grade report with charts and roadmaps."),
    ]
    for col, (icon, title, desc) in zip(cols, features):
        with col:
            st.markdown(
                f"""<div class="glass-card feature-card fade-in">
                        <div class="feature-icon">{icon}</div>
                        <div class="feature-title">{title}</div>
                        <div class="feature-desc">{desc}</div>
                    </div>""",
                unsafe_allow_html=True,
            )


                                                                               
                             
                                                                               
def render_upload_form():
    st.markdown('<div class="section-title">Upload Your Resume</div>', unsafe_allow_html=True)

    with st.container():
        st.markdown('<div class="glass-card fade-in">', unsafe_allow_html=True)
        uploaded = st.file_uploader("Upload your resume (PDF only)", type=["pdf"], label_visibility="visible")

        col1, col2 = st.columns([1, 1])
        with col1:
            role_choice = st.selectbox("Target Job Role", JOB_ROLE_LIST, index=JOB_ROLE_LIST.index(st.session_state["job_role"]))
            st.session_state["job_role"] = role_choice
        with col2:
            st.write("")
            st.write("")
            analyze_clicked = st.button("🚀 Analyze Resume", use_container_width=True)

        jd_text = ""
        if role_choice == JobRole.CUSTOM.value:
            jd_text = st.text_area(
                "Paste the Job Description",
                height=160,
                placeholder="Paste the full job description here for precise keyword matching...",
            )
            st.session_state["jd_text"] = jd_text

        st.markdown("</div>", unsafe_allow_html=True)

    if analyze_clicked:
        _handle_analyze_click(uploaded, role_choice, jd_text)


def _handle_analyze_click(uploaded, role_choice: str, jd_text: str):
    if uploaded is None:
        st.error("Please upload a PDF resume before analyzing.")
        return

    file_bytes = uploaded.getvalue()
    file_validation = validate_uploaded_file(file_bytes, uploaded.name)
    if not file_validation.is_valid:
        st.error(file_validation.error_message)
        return

    role_enum = None
    custom_jd = None
    if role_choice == JobRole.CUSTOM.value:
        jd_validation = validate_job_description(jd_text)
        if not jd_validation.is_valid:
            st.error(jd_validation.error_message)
            return
        custom_jd = jd_text
    else:
        role_enum = next((r for r in JobRole if r.value == role_choice), None)

    progress_placeholder = st.empty()
    steps = [
        "📄 Extracting text from your PDF...",
        "🧩 Segmenting resume sections...",
        "🎯 Running deterministic ATS scoring engine...",
        "🤖 Generating AI-powered feedback with Gemini...",
        "✅ Finalizing your dashboard...",
    ]
    progress_bar = progress_placeholder.progress(0, text=steps[0])
    for i, step_text in enumerate(steps[:-1]):
        progress_bar.progress(int((i + 1) / len(steps) * 100), text=step_text)

    try:
        analyzer = get_analyzer()
        result = analyzer.analyze(
            file_bytes,
            job_role=role_enum,
            jd_text=custom_jd,
            include_interview_kit=False,
            include_project_deep_dives=st.session_state["settings_include_project_dives"],
        )
        progress_bar.progress(100, text=steps[-1])
        progress_placeholder.empty()

        st.session_state["analysis_result"] = result
        st.session_state["uploaded_file_bytes"] = file_bytes
        st.session_state["uploaded_file_name"] = uploaded.name
        st.session_state["view"] = "dashboard"

        save_history_entry({
            "candidate": result.parsed.name or "Candidate",
            "role": result.job_role_label,
            "score": result.ats.overall_score,
            "label": result.ats.label,
            "timestamp": timestamp_now(),
            "cache_key": result.cache_key,
        })
        st.rerun()

    except Exception as exc:                
        progress_placeholder.empty()
        logger.exception("Analysis failed")
        st.error(f"Something went wrong during analysis: {exc}")


                                                                               
                     
                                                                               
def render_score_cards(dash):
    cards = [
        ("Overall ATS", f"{dash.overall_ats_score:.0f}", dash.ats_label),
        ("Job Match", f"{dash.job_match_percent:.0f}%", ""),
        ("Resume Quality", f"{dash.resume_quality_score:.0f}", ""),
        ("Interview Readiness", f"{dash.interview_readiness_score:.0f}", ""),
    ]
    cols = st.columns(len(cards))
    for col, (label, value, sub) in zip(cols, cards):
        with col:
            st.markdown(
                f"""<div class="score-card fade-in">
                        <div class="score-value">{value}</div>
                        <div class="score-label">{label}{f' · {sub}' if sub else ''}</div>
                    </div>""",
                unsafe_allow_html=True,
            )


def _plotly_gauge(value: float, title: str, color: str):
    import plotly.graph_objects as go
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        title={"text": title, "font": {"size": 14}},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": color},
            "steps": [
                {"range": [0, 40], "color": "#fbe1de"},
                {"range": [40, 70], "color": "#fdf3d0"},
                {"range": [70, 100], "color": "#d9f2e3"},
            ],
        },
    ))
    fig.update_layout(height=220, margin=dict(l=20, r=20, t=40, b=10))
    st.plotly_chart(fig, use_container_width=True)


def render_dashboard():
    result = st.session_state["analysis_result"]
    parsed, ats, dash, ai, kit = result.parsed, result.ats, result.dashboard, result.ai_feedback, result.interview_kit

    col_a, col_b = st.columns([3, 1])
    with col_a:
        st.markdown(f"## 📋 Analysis for {parsed.name or 'Candidate'}")
        st.caption(f"Target Role: {result.job_role_label} · Analyzed {result.analyzed_at}")
    with col_b:
        if st.button("⬅ New Analysis", use_container_width=True):
            st.session_state["view"] = "landing"
            st.session_state["analysis_result"] = None
            st.rerun()

    if ai.is_fallback:
        st.warning(f"AI narrative feedback unavailable ({ai.fallback_reason}). Showing deterministic ATS scores only.")

    render_score_cards(dash)
    st.divider()

    tabs = st.tabs([
    "📊 Overview",
    "🎯 ATS Breakdown",
    "💪 Strengths & Weaknesses",
    "🛠 Skills",
    "🚀 Projects",
    "💼 Experience & Education",
    "🔑 Keywords",
    "🧭 Career Roadmap",
    "📥 Report & Email",
])
    with tabs[0]:
        st.markdown('<div class="section-title">Executive Summary</div>', unsafe_allow_html=True)
        st.write(ai.executive_summary or "AI feedback unavailable.")
        gcols = st.columns(4)
        gauge_data = [
            ("ATS Score", dash.overall_ats_score, "#17a897"),
            ("Job Match", dash.job_match_percent, "#c9a94c"),
            ("Resume Quality", dash.resume_quality_score, "#2ecc71"),
            ("Professionalism", dash.professionalism_score, "#16273f"),
        ]
        for col, (title, val, color) in zip(gcols, gauge_data):
            with col:
                _plotly_gauge(val, title, color)
        st.markdown(f"**Recruiter Verdict:** `{dash.verdict}`")

    with tabs[1]:
        st.markdown('<div class="section-title">ATS Compatibility Breakdown</div>', unsafe_allow_html=True)
        for name, sub in ats.sub_scores.items():
            st.markdown(f"**{name.replace('_', ' ').title()}** — {sub.score:.0f}/100")
            st.progress(min(int(sub.score), 100))
            st.caption(sub.explanation)
        if ats.critical_penalties_applied:
            st.error("Critical Penalties Applied:\n" + "\n".join(f"- {p}" for p in ats.critical_penalties_applied))

    with tabs[2]:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("#### ✅ Strengths")
            for item in (ai.strengths or []):
                with st.container():
                    st.markdown(f"**{item.get('title')}**")
                    st.caption(item.get("explanation", ""))
        with col2:
            st.markdown("#### ⚠️ Weaknesses")
            for item in (ai.weaknesses or []):
                with st.container():
                    priority = item.get("priority", "Medium")
                    badge_class = {"High": "badge-danger", "Medium": "badge-warning", "Low": "badge-success"}.get(priority, "badge-warning")
                    st.markdown(f"**{item.get('title')}** <span class='badge {badge_class}'>{priority}</span>", unsafe_allow_html=True)
                    st.caption(item.get("how_to_fix", ""))

    with tabs[3]:
        st.markdown('<div class="section-title">Skills Analysis</div>', unsafe_allow_html=True)
        st.write(ai.skills_review or "")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Technical Skills Detected**")
            st.write(", ".join(parsed.technical_skills) or "None detected.")
        with c2:
            st.markdown("**Missing Skills for Target Role**")
            st.write(", ".join(ai.missing_skills) or "None — great coverage!")

    with tabs[4]:
        st.markdown('<div class="section-title">Projects Deep-Dive</div>', unsafe_allow_html=True)
        if result.project_deep_dives:
            for dive in result.project_deep_dives:
                with st.expander(f"🔹 {dive.title}"):
                    st.markdown(f"**Complexity:** {dive.complexity}")
                    st.markdown(f"**Business Impact:** {dive.business_impact}")
                    st.markdown(f"**Resume Value:** {dive.resume_value}")
                    st.markdown(f"**Technologies Used:** {', '.join(dive.technologies_used) or 'N/A'}")
                    st.markdown(f"**Missing Technologies:** {', '.join(dive.missing_technologies) or 'None'}")
                    st.info(f"**Improved Description:** {dive.improved_description}")
                    st.success(f"**Achievement Rewrite:** {dive.achievement_oriented_rewrite}")
        else:
            st.write("No project analysis available.")

    with tabs[5]:
        st.markdown('<div class="section-title">Experience</div>', unsafe_allow_html=True)
        st.write(ai.experience_review or "")
        for e in parsed.experience_entries + parsed.internship_entries:
            with st.expander(e.get("title_line", "Experience Entry")):
                st.write(f"Role: {e.get('role') or 'N/A'} | Company: {e.get('company') or 'N/A'} | Dates: {e.get('dates') or 'N/A'}")
                for r in e.get("responsibilities", []):
                    st.markdown(f"- {r}")

        st.markdown('<div class="section-title">Education</div>', unsafe_allow_html=True)
        for e in parsed.education_entries:
            st.markdown(f"- **{e.get('degree') or 'Degree'}** ({e.get('dates') or 'N/A'})")
        if parsed.cgpa_values:
            st.caption(f"CGPA/GPA detected: {', '.join(parsed.cgpa_values)}")

    with tabs[6]:
        st.markdown('<div class="section-title">Keyword Analysis</div>', unsafe_allow_html=True)
        st.write(ai.keyword_analysis or "")
        st.metric("Keyword Match", f"{ats.keyword_match_percent:.0f}%")
        st.markdown("**Matched Keywords**")
        st.markdown("".join(f'<span class="chip chip-matched">{k}</span>' for k in ats.matched_keywords) or "None", unsafe_allow_html=True)
        st.markdown("**Missing Keywords**")
        st.markdown("".join(f'<span class="chip chip-missing">{k}</span>' for k in ats.missing_keywords) or "None", unsafe_allow_html=True)


    with tabs[7]:
        st.markdown('<div class="section-title">Career Roadmap</div>', unsafe_allow_html=True)
        st.write(ai.career_advice or "")
        for item in ai.learning_roadmap:
            st.markdown(f"**{item.get('timeframe', '')}** — {item.get('focus', '')}")
            st.caption(item.get("resources", ""))
        st.markdown("#### Improvement Suggestions")
        for s in ai.improvement_suggestions:
            st.markdown(f"- {s}")

    with tabs[8]:
        render_report_and_email_tab(result)


def render_report_and_email_tab(result):
    st.markdown('<div class="section-title">Download Your Premium Report</div>', unsafe_allow_html=True)
    st.write("Generate a complete 20+ page PDF report with charts, breakdowns, and a personalized action plan.")

    if st.button("📄 Generate PDF Report"):
        with st.spinner("Building your premium PDF report..."):
            try:
                generator = get_report_generator()
                pdf_path = generator.generate(result)
                st.session_state["last_report_path"] = pdf_path
                st.success("Report generated successfully!")
            except Exception as exc:                
                logger.exception("Report generation failed")
                st.error(f"Report generation failed: {exc}")

    pdf_path = st.session_state.get("last_report_path")
    if pdf_path and os.path.exists(pdf_path):
        with open(pdf_path, "rb") as f:
            st.download_button(
                "⬇️ Download PDF Report", data=f.read(),
                file_name=os.path.basename(pdf_path), mime="application/pdf",
                use_container_width=True,
            )

        st.divider()
        st.markdown('<div class="section-title">Email This Report</div>', unsafe_allow_html=True)
        email_input = st.text_input("Recipient email address", value=st.session_state.get("email_recipient", ""))
        if st.button("📧 Send Report via Email"):
            st.session_state["email_recipient"] = email_input
            with st.spinner("Sending email..."):
                email_service = get_email_service()
                send_result = email_service.send_report(
                    recipient_email=email_input,
                    candidate_name=result.parsed.name or "Candidate",
                    overall_score=result.ats.overall_score,
                    score_label=result.ats.label,
                    job_role=result.job_role_label,
                    pdf_path=pdf_path,
                )
            if send_result.success:
                st.success(send_result.message)
            else:
                st.error(send_result.message)
    else:
        st.info("Generate the PDF report above before downloading or emailing it.")


                                                                               
              
                                                                               
def render_history_page():
    st.markdown('<div class="section-title">Analysis History</div>', unsafe_allow_html=True)
    history = st.session_state["history"]
    if not history:
        st.info("No past analyses yet. Run your first analysis from the Home tab.")
        return

    for entry in history:
        with st.container():
            st.markdown(
                f"""<div class="glass-card fade-in">
                        <b>{entry['candidate']}</b> — {entry['role']}<br>
                        <span class="score-label">{entry['timestamp']}</span><br>
                        <span class="badge badge-success">Score: {entry['score']:.0f} ({entry['label']})</span>
                    </div>""",
                unsafe_allow_html=True,
            )


                                                                               
               
                                                                               
def render_settings_page():
    st.markdown('<div class="section-title">Settings</div>', unsafe_allow_html=True)

    st.markdown("#### AI & Analysis Options")
    
    st.session_state["settings_include_project_dives"] = st.checkbox(
        "Generate Project Deep-Dive Analysis", value=st.session_state["settings_include_project_dives"]
    )

    st.markdown("#### System Status")
    analyzer = get_analyzer()
    st.write(f"**Gemini API configured:** {analyzer.ai_engine.client.is_available}")
    st.write(f"**Email delivery configured:** {get_email_service().is_configured}")
    st.write(f"**Max upload size:** {os.getenv('MAX_UPLOAD_SIZE_MB', '10')} MB")
    st.write(f"**Log level:** {os.getenv('LOG_LEVEL', 'INFO')}")

    st.divider()
    if st.button("🗑️ Clear Analysis Cache"):
        get_analyzer().clear_cache()
        st.success("In-memory analysis cache cleared.")


                                                                               
                  
                                                                               
def main():
    init_session_state()
    inject_css()

    nav = render_sidebar()

    if nav == "history":
        render_history_page()
        return
    if nav == "settings":
        render_settings_page()
        return

                    
    if st.session_state["view"] == "dashboard" and st.session_state["analysis_result"]:
        render_dashboard()
    else:
        render_hero()
        render_upload_form()


if __name__ == "__main__":
    main()
