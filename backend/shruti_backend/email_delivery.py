"""Authenticated SMTP with TLS; no verification tokens in logs or API responses."""
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote


def send_verification(settings, email, token):
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    message["Subject"] = "Verify your Shruti email"
    link = settings.origin + "/signup#verify=" + quote(token, safe="")
    message.set_content(
        "Complete your Shruti account registration by opening the link below "
        "and entering the password you chose. The link expires in 30 minutes.\n\n"
        + link + "\n\nIf you did not request this, ignore this email."
    )
    context = ssl.create_default_context()
    if settings.smtp_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=context) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
