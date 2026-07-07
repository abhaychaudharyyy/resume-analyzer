"""
core/email_service.py

Sends the premium PDF report to the candidate via SMTP as a
professionally formatted HTML email with the report attached.

Security notes:
  - SMTP credentials are read only from environment variables (.env),
    never hardcoded, per spec.
  - Recipient address is validated (utils/validators.py) before any
    network call is attempted.
  - Connection uses STARTTLS by default; falls back gracefully with a
    clear error if credentials are missing rather than silently failing.
"""

import os
import smtplib
from dataclasses import dataclass
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from utils.constants import APP_NAME, APP_VERSION
from utils.helpers import timestamp_now
from utils.logger import get_logger
from utils.validators import validate_email_address

logger = get_logger(__name__)


@dataclass
class EmailSendResult:
    success: bool
    message: str


class EmailService:
    """Handles SMTP configuration and premium HTML email delivery."""

    def __init__(self):
        self.host = os.getenv("SMTP_HOST", "")
        self.port = int(os.getenv("SMTP_PORT", "587"))
        self.username = os.getenv("SMTP_USERNAME", "")
        self.password = os.getenv("SMTP_PASSWORD", "")
        self.use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        self.from_name = os.getenv("EMAIL_FROM_NAME", APP_NAME)

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.username and self.password)

    def send_report(
        self,
        recipient_email: str,
        candidate_name: str,
        overall_score: float,
        score_label: str,
        job_role: str,
        pdf_path: str,
    ) -> EmailSendResult:
        validation = validate_email_address(recipient_email)
        if not validation.is_valid:
            return EmailSendResult(False, validation.error_message)

        if not self.is_configured:
            return EmailSendResult(
                False,
                "Email delivery is not configured. Set SMTP_HOST, SMTP_USERNAME, and "
                "SMTP_PASSWORD in your .env file.",
            )

        if not os.path.exists(pdf_path):
            return EmailSendResult(False, "Report file could not be found for attachment.")

        try:
            message = MIMEMultipart("mixed")
            message["Subject"] = f"Your {APP_NAME} Resume Analysis Report — {score_label} ({overall_score:.0f}/100)"
            message["From"] = f"{self.from_name} <{self.username}>"
            message["To"] = recipient_email

            html_body = self._build_html_body(candidate_name, overall_score, score_label, job_role)
            message.attach(MIMEText(html_body, "html"))

            with open(pdf_path, "rb") as f:
                attachment = MIMEApplication(f.read(), _subtype="pdf")
                attachment.add_header(
                    "Content-Disposition", "attachment", filename=os.path.basename(pdf_path)
                )
                message.attach(attachment)

            with smtplib.SMTP(self.host, self.port, timeout=20) as server:
                if self.use_tls:
                    server.starttls()
                server.login(self.username, self.password)
                server.sendmail(self.username, [recipient_email], message.as_string())

            logger.info("Report emailed successfully to %s", recipient_email)
            return EmailSendResult(True, f"Report successfully sent to {recipient_email}.")

        except smtplib.SMTPAuthenticationError:
            logger.error("SMTP authentication failed for user %s", self.username)
            return EmailSendResult(False, "SMTP authentication failed. Check SMTP_USERNAME/SMTP_PASSWORD (use an app password for Gmail).")
        except smtplib.SMTPException as exc:
            logger.error("SMTP error while sending report: %s", exc)
            return EmailSendResult(False, f"Failed to send email due to an SMTP error: {exc}")
        except OSError as exc:
            logger.error("Network error while sending report: %s", exc)
            return EmailSendResult(False, f"Network error while sending email: {exc}")

    @staticmethod
    def _build_html_body(candidate_name: str, overall_score: float, score_label: str, job_role: str) -> str:
        score_color = "#2ecc71" if overall_score >= 75 else "#f1c40f" if overall_score >= 60 else "#e74c3c"
        return f"""
        <html>
        <body style="margin:0;padding:0;background-color:#f6f8fb;font-family:Helvetica,Arial,sans-serif;">
          <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f6f8fb;padding:30px 0;">
            <tr>
              <td align="center">
                <table width="580" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:8px;overflow:hidden;box-shadow:0 2px 10px rgba(0,0,0,0.06);">
                  <tr>
                    <td style="background:linear-gradient(135deg,#0f1b2d,#1f3a5f);padding:32px 40px;text-align:center;">
                      <h1 style="color:#c9a94c;font-size:14px;letter-spacing:2px;margin:0 0 8px 0;">{APP_NAME.upper()}</h1>
                      <h2 style="color:#ffffff;font-size:22px;margin:0;">Your Resume Analysis Is Ready</h2>
                    </td>
                  </tr>
                  <tr>
                    <td style="padding:32px 40px;">
                      <p style="font-size:15px;color:#1c1c1c;">Hi {candidate_name or "there"},</p>
                      <p style="font-size:14px;color:#5b6774;line-height:1.6;">
                        Your AI-powered resume analysis for the <b>{job_role}</b> role is complete.
                        The full premium report is attached as a PDF, covering your ATS score,
                        strengths, weaknesses, keyword optimization, project analysis, interview
                        readiness, and a personalized career roadmap.
                      </p>
                      <table width="100%" cellpadding="0" cellspacing="0" style="margin:24px 0;">
                        <tr>
                          <td align="center" style="padding:20px;background:#f6f8fb;border-radius:8px;">
                            <div style="font-size:36px;font-weight:bold;color:{score_color};">{overall_score:.0f}<span style="font-size:16px;color:#5b6774;">/100</span></div>
                            <div style="font-size:13px;color:#5b6774;margin-top:4px;">{score_label} — Overall ATS Score</div>
                          </td>
                        </tr>
                      </table>
                      <p style="font-size:13px;color:#5b6774;line-height:1.6;">
                        Open the attached PDF for the complete breakdown, including a section-by-section
                        action plan you can start using today.
                      </p>
                    </td>
                  </tr>
                  <tr>
                    <td style="padding:20px 40px;background:#f6f8fb;text-align:center;">
                      <p style="font-size:11px;color:#9aa5b1;margin:0;">
                        {APP_NAME} v{APP_VERSION} · Confidential · Generated {timestamp_now()}
                      </p>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
        </body>
        </html>
        """
