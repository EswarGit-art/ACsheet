import json
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

INDIAN_MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
INDIAN_PIN_RE = re.compile(r"^[1-9]\d{5}$")
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

ORDER_STATUS_LABELS: dict[str, str] = {
    "pending": "Pending Confirmation",
    "pending_confirmation": "Pending Confirmation",
    "confirmed": "Confirmed",
    "processing": "Processing",
    "ready_for_dispatch": "Ready for Dispatch",
    "shipped": "Shipped",
    "out_for_delivery": "Out for Delivery",
    "delivered": "Delivered",
    "completed": "Delivered",
    "cancelled": "Cancelled",
}

ORDER_LIFECYCLE_SEQUENCE: tuple[str, ...] = (
    "pending_confirmation",
    "confirmed",
    "processing",
    "ready_for_dispatch",
    "shipped",
    "out_for_delivery",
    "delivered",
)

VALID_ORDER_STATUSES: set[str] = set(ORDER_STATUS_LABELS.keys())
VALID_PAYMENT_STATUSES: set[str] = {
    "pending",
    "unpaid",
    "partially_paid",
    "paid",
    "failed",
    "refunded",
}
VALID_PAYMENT_METHODS: set[str] = {
    "cod",
    "pay_at_shop",
    "razorpay_card",
    "razorpay_debit_card",
    "razorpay_credit_card",
    "razorpay_upi",
    "manual_upi",
}

CATEGORY_SLUG_GROUPS: tuple[tuple[str, ...], ...] = (
    ("colour-coated-roofing-sheets", "colour-coated-roofing-sheet", "color-coated-roofing-sheets"),
    ("tata-profile-sheets", "tata-profile", "tata-profile-sheet"),
    ("tile-indian-tile-sheets", "tile-profile-sheet", "indian-tile-sheets", "indian-tile-profile"),
    ("linear-profile-sheets", "linear-profile-sheet", "linear-profile"),
    ("upvc-sheets", "upvc-sheet", "upvc-roofing-sheets"),
    ("ms-pipes", "ms-pipe", "ms-steel-pipes"),
    ("puf-roofing-sheets", "puf-roofing-panel", "puf-roofing-panels", "puf-panels"),
    ("polycarbonate-sheets", "polycarbonate-sheet"),
    ("ventilator-fans", "ventilator-fan", "roof-ventilator-fan", "roof-ventilator-fans"),
    ("zinc-and-aluminium-screws", "roofing-screw", "roofing-screws", "zinc-aluminium-screws"),
)


def expand_category_slugs(category: str | None) -> list[str]:
    if not category:
        return []
    clean = category.strip().lower()
    if not clean:
        return []
    for group in CATEGORY_SLUG_GROUPS:
        if clean in group:
            return list(group)
    # Also try singular/plural toggle as fallback
    variants = [clean]
    if clean.endswith("s"):
        variants.append(clean[:-1])
    else:
        variants.append(f"{clean}s")
    return variants


def quantize_money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_indian_phone(raw_phone: str) -> str:
    cleaned = re.sub(r"[\s\-()]+", "", raw_phone.strip())
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]
    if not INDIAN_MOBILE_RE.match(cleaned):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6-9.")
    return cleaned


def normalize_pin_code(raw_pin: str) -> str:
    cleaned = re.sub(r"\s+", "", raw_pin.strip())
    if not INDIAN_PIN_RE.match(cleaned):
        raise ValueError("Enter a valid 6-digit Indian PIN code.")
    return cleaned


def validate_uuid(value: str, field_name: str = "id") -> str:
    candidate = value.strip()
    if not UUID_RE.match(candidate):
        raise ValueError(f"Invalid {field_name} format.")
    return candidate


def canonical_options(options: dict[str, Any] | None) -> tuple[dict[str, str], str]:
    if not options:
        return {}, ""
    normalized: dict[str, str] = {}
    for key in sorted(options.keys()):
        raw_val = options[key]
        if raw_val is None:
            continue
        clean_key = str(key).strip().lower()
        clean_val = str(raw_val).strip()
        if clean_key and clean_val:
            normalized[clean_key] = clean_val
    if not normalized:
        return {}, ""
    signature = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return normalized, signature


def can_customer_cancel(current_status: str, cancel_until_status: str | None) -> bool:
    normalized = "pending_confirmation" if current_status == "pending" else current_status
    if normalized in {"cancelled", "delivered", "completed"}:
        return False
    limit = (cancel_until_status or "ready_for_dispatch").strip()
    if limit not in ORDER_LIFECYCLE_SEQUENCE:
        limit = "ready_for_dispatch"
    if normalized not in ORDER_LIFECYCLE_SEQUENCE:
        return False
    return ORDER_LIFECYCLE_SEQUENCE.index(normalized) <= ORDER_LIFECYCLE_SEQUENCE.index(limit)
