from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def is_smtp_configured() -> bool:
    return bool(os.getenv("SMTP_USER", "").strip() and os.getenv("SMTP_PASSWORD", "").strip())


def send_otp_email(*, to_email: str, full_name: str, otp_code: str, expiry_minutes: int = 10) -> None:
    """Send a 6-digit password reset OTP via SMTP (supports Gmail App Password, Brevo, Zoho, etc.)."""
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT", "587").strip() or "587")
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    from_addr = os.getenv("SMTP_FROM", "").strip() or user

    if not user or not password:
        raise RuntimeError(
            "Email service (SMTP_USER / SMTP_PASSWORD) is not configured on the server yet. "
            "Add SMTP_USER (your Gmail) and SMTP_PASSWORD (a 16-char Google App Password) in Render → Environment Variables."
        )

    msg = EmailMessage()
    msg["Subject"] = f"PreLab Toolkit — Your Password Reset OTP: {otp_code}"
    msg["From"] = f"PreLab Toolkit <{from_addr}>"
    msg["To"] = to_email

    plain = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your PreLab Toolkit password.\n\n"
        f"Your 6-digit OTP code is: {otp_code}\n\n"
        f"This code expires in {expiry_minutes} minutes.\n"
        f"If you did not request a password reset, you can safely ignore this email.\n\n"
        f"— PreLab Toolkit"
    )
    msg.set_content(plain)

    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;">
      <h2 style="color:#0a1c2e;margin:0 0 8px 0;">PreLab Toolkit</h2>
      <p style="color:#475569;font-size:14px;margin:0 0 18px 0;">Password Reset Verification</p>
      <p style="color:#1e293b;font-size:14px;">Hello <strong>{full_name}</strong>,</p>
      <p style="color:#334155;font-size:14px;">Use the 6-digit OTP below to reset your password. This code expires in <strong>{expiry_minutes} minutes</strong>.</p>
      <div style="margin:20px 0;padding:16px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;text-align:center;">
        <span style="font-size:32px;font-weight:700;letter-spacing:8px;color:#0f766e;font-family:monospace;">{otp_code}</span>
      </div>
      <p style="color:#64748b;font-size:12px;">If you did not request this password reset, you can safely ignore this email. Your password has not been changed.</p>
    </div>
    """
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(user, password)
            server.send_message(msg)
