# mailer.py
# Sends the "forgot password" reset link by email.
# Set these in .env or Streamlit Secrets (for Gmail, make an App Password in your Google account):
#   SMTP_HOST = "smtp.gmail.com"
#   SMTP_PORT = "587"
#   SMTP_USER = "yourapp@gmail.com"
#   SMTP_PASSWORD = "your 16-letter app password"
#   APP_URL = "https://your-app.streamlit.app"   (so the link in the email opens your app)
# If they're not set, the app runs in demo mode and shows the link on screen instead.

import os
import smtplib
from email.message import EmailMessage

SETTINGS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "APP_URL")


def email_ready():
    return all(os.getenv(name) for name in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "APP_URL"))


def reset_link(token):
    return os.getenv("APP_URL", "http://localhost:8501").rstrip("/") + "/?reset=" + token


def send_reset_link(to, first_name, link):
    msg = EmailMessage()
    msg["Subject"] = "Reset your Finance Agent password"
    msg["From"] = os.getenv("SMTP_USER")
    msg["To"] = to
    msg.set_content(
        f"Hi {first_name},\n\n"
        "We got a request to reset the password for your Finance Agent account.\n"
        f"Click this link to choose a new password:\n\n{link}\n\n"
        "The link works once and expires in 30 minutes.\n"
        "If you didn't ask for this, you can ignore this email. Your password won't change.\n\n"
        "Finance Agent")
    with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587")), timeout=20) as server:
        server.starttls()
        server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
        server.send_message(msg)
