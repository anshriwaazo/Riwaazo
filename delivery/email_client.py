import smtplib
import os
import logging
from email.message import EmailMessage

log = logging.getLogger("leadradar")

def send_email(to_email: str, subject: str, body: str):
    user = os.environ.get("GMAIL_USER")
    password = os.environ.get("GMAIL_PASSWORD") # App Password
    
    if not user or not password:
        log.error("Missing GMAIL_USER or GMAIL_PASSWORD")
        return

    msg = EmailMessage()
    msg.set_content(body)
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to_email
    
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
        log.info(f"Successfully sent email to {to_email}")
    except Exception as e:
        log.error(f"Failed to send email to {to_email}: {e}")
