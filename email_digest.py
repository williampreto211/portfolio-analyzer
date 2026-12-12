"""
Email digest — sends portfolio report via SMTP.

For Gmail:
  1. Enable 2FA on your Google account
  2. Generate App Password at myaccount.google.com/apppasswords
  3. Save SMTP creds in Settings → Email

Standalone CLI usage (for cron):
  python email_digest.py
"""
from __future__ import annotations

import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import intelligence as INTEL
import report as REPORT


def send_digest(subject: str = None, recipient: str = None) -> tuple[bool, str]:
    """Send the weekly HTML report to the configured recipient. Returns (ok, msg)."""
    s = INTEL.load_settings()
    host = s.get("smtp_host", "smtp.gmail.com")
    port = int(s.get("smtp_port", 587))
    user = s.get("smtp_user")
    pwd  = s.get("smtp_pass")
    to   = recipient or s.get("smtp_to") or user

    if not user or not pwd:
        return False, "SMTP not configured (see Settings → 📧 Email Digest)."

    html = REPORT.weekly_report_html()
    subject = subject or f"📊 Portfolio Briefing"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = user
    msg["To"]      = to
    msg.attach(MIMEText(html, "html"))

    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls(context=ctx)
            server.login(user, pwd)
            server.sendmail(user, [to], msg.as_string())
        return True, f"Sent to {to}"
    except Exception as e:
        return False, f"SMTP error: {e}"


if __name__ == "__main__":
    ok, msg = send_digest()
    print(("✓ " if ok else "✗ ") + msg)
