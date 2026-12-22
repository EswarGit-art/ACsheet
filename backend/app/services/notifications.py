import smtplib
import logging
from email.message import EmailMessage
from datetime import datetime, timezone
from html import escape
from typing import Any

from app.core.runtime import get_settings

ENQUIRY_NOTIFICATION_RECIPIENT = "omkarasteelroofing@gmail.com"
logger = logging.getLogger(__name__)


def send_customer_enquiry_email(
    *,
    full_name: str,
    phone: str,
    email: str | None,
    product_name: str | None,
    quantity: str | None,
    location: str | None,
    message: str,
    submitted_at: datetime | str | None,
) -> dict[str, Any]:
    settings = get_settings()
    smtp_host = getattr(settings, "smtp_host", "").strip()
    smtp_user = getattr(settings, "smtp_user", "").strip()
    smtp_password = getattr(settings, "smtp_password", "").strip()
    smtp_from = getattr(settings, "smtp_from_email", "").strip() or smtp_user
    smtp_port = int(getattr(settings, "smtp_port", 587) or 587)

    if not smtp_host or not smtp_user or not smtp_password or not smtp_from:
        return {
            "email_sent": False,
            "email_status": "SMTP is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD.",
        }

    if isinstance(submitted_at, datetime):
        timestamp = submitted_at
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        submitted_at_text = timestamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    else:
        submitted_at_text = str(submitted_at or "Time unavailable")

    details = [
        ("Customer name", full_name),
        ("Mobile number", phone),
        ("Customer email", email or "Not provided"),
        ("Selected product", product_name or "Not specified"),
        ("Required quantity", quantity or "Not specified"),
        ("Location", location or "Not provided"),
        ("Submitted", submitted_at_text),
        ("Enquiry message", message),
    ]
    msg = EmailMessage()
    msg["Subject"] = "New Customer Enquiry – ROOFVERSE AI"
    msg["From"] = smtp_from
    msg["To"] = ENQUIRY_NOTIFICATION_RECIPIENT
    msg.set_content(
        "New customer enquiry for OMKARA STEEL ROOFING\n\n"
        + "\n\n".join(f"{label}:\n{value}" for label, value in details)
        + "\n\nContact: +91 6380805468 | WhatsApp: +91 8270479749\n"
    )
    rows = "".join(
        "<tr>"
        f'<th style="padding:12px 14px;text-align:left;color:#536273;'
        f'font-size:12px;border-bottom:1px solid #e6ebef;width:180px">{escape(label)}</th>'
        f'<td style="padding:12px 14px;color:#172735;font-size:14px;'
        f'border-bottom:1px solid #e6ebef;white-space:pre-wrap">{escape(value)}</td>'
        "</tr>"
        for label, value in details
    )
    msg.add_alternative(
        f"""<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px;background:#f1f4f6;font-family:Arial,sans-serif">
    <table role="presentation" style="max-width:720px;width:100%;margin:0 auto;background:#fff;border-collapse:collapse">
      <tr><td style="padding:24px 28px;background:#172735;color:#fff">
        <div style="font-size:11px;letter-spacing:2px;color:#d6b475">ROOFVERSE AI</div>
        <h1 style="margin:10px 0 0;font-size:22px">OMKARA STEEL ROOFING</h1>
        <p style="margin:8px 0 0;color:#dbe4ea;font-size:14px">New customer enquiry</p>
      </td></tr>
      <tr><td style="padding:18px 28px">
        <table role="presentation" style="width:100%;border-collapse:collapse">{rows}</table>
      </td></tr>
      <tr><td style="padding:18px 28px;background:#f7f8f9;color:#536273;font-size:12px">
        Contact: +91 6380805468 &nbsp;|&nbsp; WhatsApp: +91 8270479749
      </td></tr>
    </table>
  </body>
</html>""",
        subtype="html",
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            refused = server.send_message(msg)
        if refused:
            logger.warning("SMTP refused delivery to the enquiry notification recipient.")
            return {
                "email_sent": False,
                "email_status": "SMTP rejected the enquiry notification recipient.",
            }
    except (smtplib.SMTPException, OSError, ValueError):
        logger.exception("Customer enquiry email delivery failed.")
        return {
            "email_sent": False,
            "email_status": "Email delivery failed. Check the backend SMTP configuration and relay logs.",
        }
    return {"email_sent": True, "email_status": "Enquiry notification sent to the business inbox."}


def send_order_confirmation_email(
    to_email: str | None,
    customer_name: str,
    order_number: str,
    total_amount: float,
    payment_method: str,
    payment_status: str,
    order_status: str,
) -> dict[str, Any]:
    if not to_email:
        return {"email_sent": False, "email_status": "No email address provided."}

    settings = get_settings()
    smtp_host = getattr(settings, "smtp_host", "").strip()
    smtp_user = getattr(settings, "smtp_user", "").strip()
    smtp_password = getattr(settings, "smtp_password", "").strip()
    smtp_from = getattr(settings, "smtp_from_email", "").strip() or smtp_user
    smtp_port = int(getattr(settings, "smtp_port", 587) or 587)

    if not smtp_host or not smtp_user or not smtp_password or not smtp_from:
        return {
            "email_sent": False,
            "email_status": "Email notification unavailable (SMTP provider is not configured).",
        }

    msg = EmailMessage()
    msg["Subject"] = f"OMKARA STEEL ROOFING — Order {order_number} Confirmation"
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Hello {customer_name},\n\n"
        f"Thank you for your order with OMKARA STEEL ROOFING.\n\n"
        f"Order Number: {order_number}\n"
        f"Total Amount: INR {total_amount:,.2f}\n"
        f"Payment Method: {payment_method.upper()}\n"
        f"Payment Status: {payment_status}\n"
        f"Order Status: {order_status}\n\n"
        f"Store Address: 121/2A, Unnipatti Main Road, Kalligudi.\n"
        f"WhatsApp Support: +91 8270479749\n"
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return {"email_sent": True, "email_status": f"Confirmation sent to {to_email}."}
    except Exception:
        return {
            "email_sent": False,
            "email_status": "Email notification could not be delivered right now; save your order number and tracking link.",
        }
