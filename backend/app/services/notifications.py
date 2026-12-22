import smtplib
from email.message import EmailMessage
from typing import Any

from app.core.runtime import get_settings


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
