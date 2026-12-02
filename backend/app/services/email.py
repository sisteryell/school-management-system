import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings


def send_password_reset_email(email: str, reset_token: str | None) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Password reset email delivery is not configured")

    message = EmailMessage()
    message["Subject"] = "Password reset request"
    message["From"] = settings.smtp_from_email
    message["To"] = email
    content = (
        "A password reset was requested for this email address. "
        "If you have an account, reset your password using this single-use link:\n\n"
        f"{settings.frontend_url.rstrip('/')}/reset-password?token={reset_token}\n\n"
        "The link expires in 30 minutes. Ignore this message if you did not request it."
    )
    message.set_content(content)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
