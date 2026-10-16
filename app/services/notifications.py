import smtplib
from email.message import EmailMessage

from flask import current_app


def send_status_email(report):
    """Best-effort notification; silently skips when SMTP is not configured."""
    if not report.user or not report.user.email or not current_app.config.get("SMTP_HOST"):
        return False
    message = EmailMessage()
    message["Subject"] = f"VitiaConnect · Përditësim për {report.tracking_code}"
    message["From"] = current_app.config.get("SMTP_FROM")
    message["To"] = report.user.email
    message.set_content(f"Statusi i raportimit tuaj {report.tracking_code} është: {report.status_label}.\n\nShiko detajet: /raporto/{report.tracking_code}")
    try:
        with smtplib.SMTP(current_app.config["SMTP_HOST"], current_app.config["SMTP_PORT"], timeout=10) as server:
            server.starttls()
            if current_app.config.get("SMTP_USER"):
                server.login(current_app.config["SMTP_USER"], current_app.config["SMTP_PASSWORD"])
            server.send_message(message)
        return True
    except Exception:
        current_app.logger.exception("SMTP notification failed")
        return False
