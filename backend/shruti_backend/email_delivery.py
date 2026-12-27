"""Authenticated SMTP with TLS; no verification tokens in logs or API responses."""
import smtplib
import ssl
from email.message import EmailMessage


def send_otp(settings, email, code, *, purpose="sign-in"):
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    message["Subject"] = "Your Shruti password reset code" if purpose == "password_reset" else "Your Shruti sign-in code"
    message.set_content(
        ("Your Shruti password reset code is: " if purpose == "password_reset" else "Your Shruti verification code is: ") + code
        + "\n\nIt expires in 10 minutes. Enter it only in the browser where you started."
        + "\nIf you did not request this, ignore this email. Never share the code."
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
