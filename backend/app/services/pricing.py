from decimal import Decimal
import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.runtime import get_settings
from app.core.validation import quantize_money


DEFAULT_BUSINESS_CONFIG: dict[str, Any] = {
    "shop_name": "OMKARA STEEL ROOFING",
    "owner_name": "M. Muthumari",
    "contact_number": "6380805468",
    "whatsapp_number": "8270479749",
    "address": "121/2A, Unnipatti Main Road, Kalligudi.",
    "opening_hours": "9:00 AM – 7:00 PM",
    "delivery_information": "Delivery availability should be confirmed based on the customer's location.",
    "payment_information": "Payment methods are active only when configured by the business.",
    "maps_url": None,
    "installation_policy": "Customer Scope",
    "warranty_policy": "5 to 20 years depending on the selected brand and product.",
    "tax_enabled": False,
    "tax_rate_percent": Decimal("0.00"),
    "tax_label": "GST",
    "gst_number": None,
    "delivery_enabled": False,
    "delivery_charge": Decimal("0.00"),
    "free_delivery_threshold": None,
    "serviceable_pincodes": None,
    "pickup_enabled": True,
    "cod_enabled": False,
    "pay_at_shop_enabled": False,
    "cod_max_amount": None,
    "upi_enabled": False,
    "online_card_enabled": False,
    "manual_upi_enabled": False,
    "manual_upi_qr_image_url": None,
    "manual_upi_id": None,
    "manual_upi_mobile": None,
    "manual_upi_receiver_name": None,
    "manual_upi_instructions": None,
    "discount_enabled": False,
    "discount_percent": Decimal("0.00"),
    "allow_customer_cancellation_until": "ready_for_dispatch",
}


def load_business_config(connection: Connection) -> dict[str, Any]:
    row = connection.execute(
        text("select * from public.business_settings limit 1")
    ).mappings().first()
    config = dict(DEFAULT_BUSINESS_CONFIG)
    if row is not None:
        for key, value in dict(row).items():
            if value is not None:
                config[key] = value
    return config


def is_razorpay_configured() -> bool:
    settings = get_settings()
    return bool(
        getattr(settings, "razorpay_key_id", "").strip()
        and getattr(settings, "razorpay_key_secret", "").strip()
    )


def manual_upi_configuration(config: dict[str, Any]) -> dict[str, str] | None:
    if not bool(config.get("manual_upi_enabled")):
        return None

    qr_image_url = str(config.get("manual_upi_qr_image_url") or "").strip()
    upi_id = str(config.get("manual_upi_id") or "").strip()
    mobile = str(config.get("manual_upi_mobile") or "").strip()
    receiver_name = str(config.get("manual_upi_receiver_name") or "").strip()
    instructions = str(config.get("manual_upi_instructions") or "").strip()

    if not all((qr_image_url, receiver_name, instructions)):
        return None
    if not (
        qr_image_url.startswith("https://")
        or qr_image_url.startswith("/uploads/business/payment-qr/")
    ):
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,128}@[A-Za-z0-9.-]{2,64}", upi_id):
        return None
    if not re.fullmatch(r"[6-9]\d{9}", mobile):
        return None

    return {
        "qr_image_url": qr_image_url,
        "upi_id": upi_id,
        "mobile": mobile,
        "receiver_name": receiver_name,
        "instructions": instructions,
    }


def evaluate_pincode_serviceability(
    pin_code: str | None,
    config: dict[str, Any],
) -> tuple[str, str]:
    raw_pincodes = str(config.get("serviceable_pincodes") or "").strip()
    if not bool(config.get("delivery_enabled")):
        return (
            "confirmation_required",
            "Standard shipping rates and delivery slots are confirmed directly by OMKARA STEEL ROOFING after order placement.",
        )
    if not raw_pincodes:
        return (
            "confirmation_required",
            "Delivery serviceability for your PIN code will be confirmed by OMKARA STEEL ROOFING.",
        )
    if not pin_code:
        return ("unknown", "Select or enter a delivery address to verify PIN code serviceability.")
    allowed = [item.strip() for item in raw_pincodes.split(",") if item.strip()]
    clean_pin = pin_code.strip()
    for rule in allowed:
        if rule.endswith("*") and clean_pin.startswith(rule[:-1]):
            return ("serviceable", f"Delivery available to PIN {clean_pin}.")
        if clean_pin == rule:
            return ("serviceable", f"Delivery available to PIN {clean_pin}.")
    return (
        "not_serviceable",
        f"Direct delivery is currently not configured for PIN {clean_pin}. Choose Store Pickup or request a quotation.",
    )


def build_delivery_options(config: dict[str, Any], pin_code: str | None = None) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    if bool(config.get("pickup_enabled", True)):
        options.append(
            {
                "id": "store_pickup",
                "label": "Store Pickup — Kalligudi Yard",
                "description": f"Collect directly from {config.get('address') or '121/2A, Unnipatti Main Road, Kalligudi.'} during business hours ({config.get('opening_hours') or '9:00 AM – 7:00 PM'}).",
                "charge": 0.0,
                "charge_confirmed": True,
                "eligible": True,
            }
        )
    serviceability_status, serviceability_note = evaluate_pincode_serviceability(pin_code, config)
    if bool(config.get("delivery_enabled")):
        charge = float(quantize_money(config.get("delivery_charge") or 0))
        threshold = config.get("free_delivery_threshold")
        options.append(
            {
                "id": "standard_delivery",
                "label": "Local / Regional Transport Delivery",
                "description": serviceability_note,
                "charge": charge,
                "free_above": float(quantize_money(threshold)) if threshold is not None else None,
                "charge_confirmed": serviceability_status == "serviceable",
                "serviceability": serviceability_status,
                "eligible": serviceability_status != "not_serviceable",
            }
        )
    else:
        options.append(
            {
                "id": "delivery_on_confirmation",
                "label": "Delivery (Charge & Schedule Confirmed by OMKARA)",
                "description": str(config.get("delivery_information") or "Transport availability and unloading charges are confirmed by OMKARA STEEL ROOFING before dispatch."),
                "charge": 0.0,
                "charge_confirmed": False,
                "serviceability": "confirmation_required",
                "eligible": True,
            }
        )
    return options


def build_payment_options(
    config: dict[str, Any],
    total_amount: Decimal,
    delivery_method: str | None = None,
    pin_code: str | None = None,
) -> list[dict[str, Any]]:
    razorpay_ready = is_razorpay_configured()
    card_business_enabled = bool(config.get("online_card_enabled"))
    upi_business_enabled = bool(config.get("upi_enabled"))
    cod_enabled = bool(config.get("cod_enabled"))
    pay_at_shop_enabled = bool(config.get("pay_at_shop_enabled"))
    cod_max = config.get("cod_max_amount")
    serviceability_status, _ = evaluate_pincode_serviceability(pin_code, config)

    cod_eligible = cod_enabled
    cod_reason = "Pay in cash or via verified terminal when materials are delivered."
    if not cod_enabled:
        cod_reason = "Cash on Delivery is currently disabled in business settings."
    elif delivery_method == "standard_delivery" and serviceability_status == "not_serviceable":
        cod_eligible = False
        cod_reason = "COD is unavailable for unserviceable PIN codes."
    elif cod_max is not None and total_amount > quantize_money(cod_max):
        cod_eligible = False
        cod_reason = f"COD is available up to ₹{quantize_money(cod_max):,.2f}."

    shop_eligible = pay_at_shop_enabled and (not delivery_method or delivery_method == "store_pickup")
    shop_reason = (
        "Pay directly at the OMKARA STEEL ROOFING counter in Kalligudi upon pickup."
        if shop_eligible
        else (
            "Pay at Shop is available only for Store Pickup orders."
            if pay_at_shop_enabled
            else "Pay at Shop is currently disabled in business settings."
        )
    )

    card_configured = razorpay_ready and card_business_enabled
    upi_configured = razorpay_ready and upi_business_enabled

    options = [
        {
            "id": "razorpay_upi",
            "group": "online",
            "label": "UPI",
            "provider": "razorpay",
            "configured": upi_configured,
            "eligible": upi_configured,
            "status_label": "Active (Razorpay UPI)" if upi_configured else "Not Configured",
            "description": (
                "Pay via GPay, PhonePe, Paytm, or any UPI app through Razorpay."
                if upi_configured
                else "Unavailable — UPI gateway credentials or business activation are not configured."
            ),
        },
        {
            "id": "razorpay_debit_card",
            "group": "online",
            "label": "Debit Card",
            "provider": "razorpay",
            "configured": card_configured,
            "eligible": card_configured,
            "status_label": "Active (Razorpay)" if card_configured else "Not Configured",
            "description": (
                "Pay securely with RuPay, Visa, or Mastercard debit card via Razorpay."
                if card_configured
                else "Unavailable — Online card gateway credentials or business activation are not configured."
            ),
        },
        {
            "id": "razorpay_credit_card",
            "group": "online",
            "label": "Credit Card",
            "provider": "razorpay",
            "configured": card_configured,
            "eligible": card_configured,
            "status_label": "Active (Razorpay)" if card_configured else "Not Configured",
            "description": (
                "Pay securely with Visa, Mastercard, or RuPay credit card via Razorpay."
                if card_configured
                else "Unavailable — Online card gateway credentials or business activation are not configured."
            ),
        },
        {
            "id": "cod",
            "group": "offline",
            "label": "Cash on Delivery",
            "provider": "cod",
            "configured": cod_enabled,
            "eligible": cod_eligible,
            "status_label": "Available" if cod_eligible else ("Not Eligible" if cod_enabled else "Disabled"),
            "description": cod_reason,
        },
        {
            "id": "pay_at_shop",
            "group": "offline",
            "label": "Pay at Shop",
            "provider": "manual",
            "configured": pay_at_shop_enabled,
            "eligible": shop_eligible,
            "status_label": "Available" if shop_eligible else ("Pickup Only" if pay_at_shop_enabled else "Disabled"),
            "description": shop_reason,
        },
    ]
    manual_upi = manual_upi_configuration(config)
    if manual_upi is not None:
        options.append(
            {
                "id": "manual_upi",
                "group": "offline",
                "label": "Manual UPI",
                "provider": "manual",
                "configured": True,
                "eligible": True,
                "status_label": "Available",
                "description": "Pay using the QR code or UPI details. Payment remains pending until the business verifies your reference.",
                **manual_upi,
            }
        )
    return options


def compute_order_totals(
    line_items: list[dict[str, Any]],
    config: dict[str, Any],
    delivery_method: str,
    pin_code: str | None = None,
) -> dict[str, Any]:
    subtotal = Decimal("0.00")
    for item in line_items:
        unit_price = quantize_money(item["unit_price"])
        qty = int(item["quantity"])
        line_total = quantize_money(unit_price * qty)
        item["unit_price"] = unit_price
        item["total_price"] = line_total
        subtotal += line_total

    subtotal = quantize_money(subtotal)

    discount_amount = Decimal("0.00")
    if bool(config.get("discount_enabled")) and Decimal(str(config.get("discount_percent") or 0)) > 0:
        pct = Decimal(str(config["discount_percent"]))
        discount_amount = quantize_money(subtotal * pct / Decimal("100"))

    taxable_amount = max(Decimal("0.00"), subtotal - discount_amount)

    delivery_charge = Decimal("0.00")
    delivery_charge_confirmed = True
    if delivery_method == "store_pickup":
        if not bool(config.get("pickup_enabled", True)):
            raise ValueError("Store pickup is currently disabled.")
        delivery_charge = Decimal("0.00")
    elif delivery_method == "standard_delivery":
        if not bool(config.get("delivery_enabled")):
            raise ValueError("Standard delivery is not configured.")
        serviceability_status, note = evaluate_pincode_serviceability(pin_code, config)
        if serviceability_status == "not_serviceable":
            raise ValueError(note)
        delivery_charge_confirmed = serviceability_status == "serviceable"
        threshold = config.get("free_delivery_threshold")
        if threshold is not None and taxable_amount >= quantize_money(threshold):
            delivery_charge = Decimal("0.00")
        else:
            delivery_charge = quantize_money(config.get("delivery_charge") or 0)
    elif delivery_method == "delivery_on_confirmation":
        delivery_charge = Decimal("0.00")
        delivery_charge_confirmed = False
    else:
        raise ValueError("Unsupported delivery method.")

    tax_amount = Decimal("0.00")
    tax_rate = Decimal("0.00")
    if bool(config.get("tax_enabled")) and Decimal(str(config.get("tax_rate_percent") or 0)) > 0:
        tax_rate = Decimal(str(config["tax_rate_percent"]))
        tax_amount = quantize_money(taxable_amount * tax_rate / Decimal("100"))

    total_amount = quantize_money(taxable_amount + delivery_charge + tax_amount)

    return {
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "delivery_charge": delivery_charge,
        "delivery_charge_confirmed": delivery_charge_confirmed,
        "tax_enabled": bool(config.get("tax_enabled")),
        "tax_label": str(config.get("tax_label") or "GST"),
        "tax_rate_percent": tax_rate,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
    }
