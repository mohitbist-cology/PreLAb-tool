from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def is_smtp_configured() -> bool:
    return bool(os.getenv("SMTP_USER", "").strip() and os.getenv("SMTP_PASSWORD", "").strip())


def _send_email_message(msg: EmailMessage) -> None:
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT", "587").strip() or "587")
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()

    if not user or not password:
        raise RuntimeError(
            "Email service (SMTP_USER / SMTP_PASSWORD) is not configured on the server yet. "
            "Add SMTP_USER (your Gmail) and SMTP_PASSWORD (a 16-char Google App Password) in Render → Environment Variables."
        )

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


def send_otp_email(*, to_email: str, full_name: str, otp_code: str, expiry_minutes: int = 10) -> None:
    """Send a 6-digit password reset OTP via SMTP (supports Gmail App Password, Brevo, Zoho, etc.)."""
    user = os.getenv("SMTP_USER", "").strip()
    from_addr = os.getenv("SMTP_FROM", "").strip() or user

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
    _send_email_message(msg)


def send_project_invite_email(
    *,
    to_email: str,
    inviter_name: str,
    inviter_email: str,
    project_title: str,
    permission: str,
    invite_url: str,
    account_exists: bool = False,
    expiry_days: int = 7,
) -> None:
    """Send a PI/Collaborator invitation email with a direct link to create a PI account (auto role=PI) & accept."""
    user = os.getenv("SMTP_USER", "").strip()
    from_addr = os.getenv("SMTP_FROM", "").strip() or user

    access_label = "View Only (Safe)" if permission == "view" else "View & Edit"
    cta_label = "Open Invitation & Accept →" if account_exists else "Create PI Account & Accept →"
    note_line = (
        "Click the button above, sign in to your account, and tap Accept &amp; Link."
        if account_exists
        else "New to PreLab Toolkit? Click the button above — your email and <strong>Principal Investigator (PI) role</strong> will be set automatically. Just add your name &amp; password to start viewing immediately."
    )

    msg = EmailMessage()
    msg["Subject"] = f"{inviter_name} invited you to PreLab Toolkit — {project_title[:60]}"
    msg["From"] = f"PreLab Toolkit <{from_addr}>"
    msg["To"] = to_email

    plain = (
        f"Hello,\n\n"
        f"{inviter_name} ({inviter_email}) has invited you to link with their research project on PreLab Toolkit:\n\n"
        f"Project: {project_title}\n"
        f"Access: {access_label}\n"
        f"Role: Principal Investigator (PI)\n\n"
        f"Open this link to create your PI account (or sign in) and accept:\n"
        f"{invite_url}\n\n"
        f"This private invitation link expires in {expiry_days} days and can be revoked anytime.\n\n"
        f"— PreLab Toolkit"
    )
    msg.set_content(plain)

    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;background:#ffffff;">
      <div style="background:#0a1c2e;padding:20px 24px;">
        <h2 style="color:#ffffff;margin:0;font-size:20px;">PreLab Toolkit</h2>
        <p style="color:#5eead4;margin:4px 0 0 0;font-size:12px;">Preclinical Research Management System</p>
      </div>
      <div style="padding:24px;">
        <p style="color:#1e293b;font-size:14px;margin:0 0 12px 0;">Hello,</p>
        <p style="color:#334155;font-size:14px;line-height:1.5;margin:0 0 16px 0;">
          <strong>{inviter_name}</strong> ({inviter_email}) has invited you to link with their preclinical research study on PreLab Toolkit:
        </p>
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin:0 0 20px 0;font-size:13px;">
          <div style="margin-bottom:6px;"><span style="color:#64748b;">Project:</span> <strong style="color:#0a1c2e;">{project_title}</strong></div>
          <div style="margin-bottom:6px;"><span style="color:#64748b;">Access Level:</span> <strong style="color:#0f766e;">{access_label}</strong></div>
          <div><span style="color:#64748b;">Account Role:</span> <strong style="color:#0a1c2e;">Principal Investigator (PI)</strong></div>
        </div>
        <div style="text-align:center;margin:24px 0;">
          <a href="{invite_url}" style="display:inline-block;background:#0f766e;color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;padding:12px 24px;border-radius:8px;">
            {cta_label}
          </a>
        </div>
        <p style="color:#475569;font-size:12px;line-height:1.5;margin:0 0 12px 0;">{note_line}</p>
        <p style="color:#94a3b8;font-size:11px;line-height:1.4;margin:16px 0 0 0;border-top:1px solid #f1f5f9;padding-top:12px;">
          Link expires in {expiry_days} days. Unshared projects stay completely private and access can be revoked anytime by the project owner.
        </p>
      </div>
    </div>
    """
    msg.add_alternative(html, subtype="html")
    _send_email_message(msg)
