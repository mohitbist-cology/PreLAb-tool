from __future__ import annotations

import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage


def _clean_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def get_email_provider() -> str:
    """Return active email provider: 'brevo', 'resend', 'smtp', or 'none'."""
    if _clean_env("BREVO_API_KEY"):
        return "brevo"
    if _clean_env("RESEND_API_KEY"):
        return "resend"
    if _clean_env("SMTP_USER") and _clean_env("SMTP_PASSWORD"):
        return "smtp"
    return "none"


def is_smtp_configured() -> bool:
    """True if ANY outbound email provider (Brevo HTTPS, Resend HTTPS, or SMTP) is configured."""
    return get_email_provider() != "none"


def _send_via_brevo(*, to_email: str, subject: str, html: str, text: str) -> None:
    api_key = _clean_env("BREVO_API_KEY")
    sender_email = _clean_env("BREVO_SENDER_EMAIL") or _clean_env("SMTP_FROM") or _clean_env("SMTP_USER")
    sender_name = _clean_env("EMAIL_SENDER_NAME", "PreLab Toolkit")
    if not sender_email:
        raise RuntimeError("BREVO_SENDER_EMAIL is required alongside BREVO_API_KEY in Render Environment Variables.")

    payload = json.dumps({
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        method="POST",
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status >= 300:
                raise RuntimeError(f"Brevo API returned HTTP {resp.status}.")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:250]
        raise RuntimeError(f"Brevo API error ({exc.code}): {body}") from exc


def _send_via_resend(*, to_email: str, subject: str, html: str, text: str) -> None:
    api_key = _clean_env("RESEND_API_KEY")
    from_addr = _clean_env("RESEND_FROM", "PreLab Toolkit <onboarding@resend.dev>")

    payload = json.dumps({
        "from": from_addr,
        "to": [to_email],
        "subject": subject,
        "html": html,
        "text": text,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status >= 300:
                raise RuntimeError(f"Resend API returned HTTP {resp.status}.")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:250]
        raise RuntimeError(f"Resend API error ({exc.code}): {body}") from exc


def _send_via_smtp(*, to_email: str, subject: str, html: str, text: str) -> None:
    host = _clean_env("SMTP_HOST", "smtp.gmail.com") or "smtp.gmail.com"
    port = int(_clean_env("SMTP_PORT", "587") or "587")
    user = _clean_env("SMTP_USER")
    # Auto-strip spaces from pasted 16-char Gmail App Passwords
    password = _clean_env("SMTP_PASSWORD").replace(" ", "")
    from_addr = _clean_env("SMTP_FROM") or user

    if not user or not password:
        raise RuntimeError(
            "Email service is not configured on Render. Add BREVO_API_KEY + BREVO_SENDER_EMAIL "
            "(recommended for Render Free Tier) or SMTP_USER + SMTP_PASSWORD in Render → Environment Variables."
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"PreLab Toolkit <{from_addr}>"
    msg["To"] = to_email
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=15) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
    except (OSError, TimeoutError, smtplib.SMTPException) as exc:
        raise RuntimeError(
            f"SMTP failed ({type(exc).__name__}: {exc}). "
            "Note: Render Free Tier often blocks outbound SMTP ports (587/465). Use BREVO_API_KEY (HTTPS) for reliable delivery."
        ) from exc


def _deliver_email(*, to_email: str, subject: str, html: str, text: str) -> None:
    provider = get_email_provider()
    if provider == "brevo":
        _send_via_brevo(to_email=to_email, subject=subject, html=html, text=text)
    elif provider == "resend":
        _send_via_resend(to_email=to_email, subject=subject, html=html, text=text)
    elif provider == "smtp":
        _send_via_smtp(to_email=to_email, subject=subject, html=html, text=text)
    else:
        raise RuntimeError(
            "No email provider configured on Render yet. Add BREVO_API_KEY + BREVO_SENDER_EMAIL "
            "(free 300/day, works on Render Free Tier) in Render → Environment Variables."
        )


def send_otp_email(*, to_email: str, full_name: str, otp_code: str, expiry_minutes: int = 10) -> None:
    """Send a 6-digit password reset OTP via Brevo HTTPS API, Resend HTTPS API, or SMTP."""
    subject = f"PreLab Toolkit — Your Password Reset OTP: {otp_code}"
    text = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your PreLab Toolkit password.\n\n"
        f"Your 6-digit OTP code is: {otp_code}\n\n"
        f"This code expires in {expiry_minutes} minutes.\n"
        f"If you did not request a password reset, you can safely ignore this email.\n\n"
        f"— PreLab Toolkit"
    )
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
    _deliver_email(to_email=to_email, subject=subject, html=html, text=text)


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
    access_label = "View Only (Safe)" if permission == "view" else "View & Edit"
    cta_label = "Open Invitation & Accept →" if account_exists else "Create PI Account & Accept →"
    note_line = (
        "Click the button above, sign in to your account, and tap Accept &amp; Link."
        if account_exists
        else "New to PreLab Toolkit? Click the button above — your email and <strong>Principal Investigator (PI) role</strong> will be set automatically. Just add your name &amp; password to start viewing immediately."
    )

    subject = f"{inviter_name} invited you to PreLab Toolkit — {project_title[:60]}"
    text = (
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
    _deliver_email(to_email=to_email, subject=subject, html=html, text=text)
