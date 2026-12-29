import hashlib
import hmac
import json
import re
import secrets
import uuid
from decimal import Decimal
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi import Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import Engine

from app.core.runtime import (
    get_settings,
    optional_database,
    require_configured_engine,
)
from app.core.validation import (
    ORDER_STATUS_LABELS,
    VALID_PAYMENT_METHODS,
    can_customer_cancel,
    canonical_options,
    normalize_indian_phone,
    normalize_pin_code,
    quantize_money,
    validate_uuid,
)
from app.services.notifications import send_order_confirmation_email
from app.services.pricing import (
    build_delivery_options,
    build_payment_options,
    compute_order_totals,
    evaluate_pincode_serviceability,
    is_razorpay_configured,
    load_business_config,
)

router = APIRouter(tags=["checkout-payments"])


def hash_guest_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


class CheckoutItemInput(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, le=500)
    selected_options: dict[str, Any] = Field(default_factory=dict)


class GuestCustomerInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    phone: str = Field(min_length=10, max_length=20)


class GuestAddressInput(BaseModel):
    house_building: str = Field(min_length=1, max_length=200)
    street: str = Field(min_length=1, max_length=200)
    area: str | None = Field(default=None, max_length=150)
    city: str = Field(min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pin_code: str = Field(min_length=6, max_length=10)
    delivery_instructions: str | None = Field(default=None, max_length=300)


class GuestCartValidatePayload(BaseModel):
    items: list[CheckoutItemInput] = Field(default_factory=list)


class CheckoutPreviewPayload(BaseModel):
    items: list[CheckoutItemInput] = Field(default_factory=list)
    direct_items: list[CheckoutItemInput] = Field(default_factory=list)
    delivery_method: str = "store_pickup"
    pin_code: str | None = None
    source: str = "guest"


class PlaceGuestOrderPayload(BaseModel):
    customer: GuestCustomerInput
    address: GuestAddressInput | None = None
    items: list[CheckoutItemInput] = Field(min_length=1)
    delivery_method: str
    payment_method: str
    utr_reference: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=128)


class RazorpayCreateOrderPayload(BaseModel):
    order_id: str
    access_token: str = Field(min_length=16, max_length=256)


class RazorpayVerifyPayload(BaseModel):
    order_id: str
    access_token: str = Field(min_length=16, max_length=256)
    razorpay_order_id: str = Field(min_length=4, max_length=128)
    razorpay_payment_id: str = Field(min_length=4, max_length=128)
    razorpay_signature: str = Field(min_length=16, max_length=256)


class GuestOrderLookupPayload(BaseModel):
    order_number: str = Field(min_length=4, max_length=64)
    contact: str = Field(min_length=5, max_length=255)


class CancelOrderPayload(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


@router.get("/api/business/public")
def get_public_business_info(
    db: Engine | None = Depends(optional_database),
) -> dict[str, Any]:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database integration pending.",
        )
    with db.connect() as connection:
        config = load_business_config(connection)
    return {
        "shop_name": config.get("shop_name"),
        "owner_name": config.get("owner_name"),
        "contact_number": config.get("contact_number"),
        "whatsapp_number": config.get("whatsapp_number"),
        "address": config.get("address"),
        "opening_hours": config.get("opening_hours"),
        "delivery_information": config.get("delivery_information"),
        "payment_information": config.get("payment_information"),
        "maps_url": config.get("maps_url"),
        "installation_policy": config.get("installation_policy"),
        "warranty_policy": config.get("warranty_policy"),
        "tax_enabled": bool(config.get("tax_enabled")),
        "tax_label": config.get("tax_label") or "GST",
        "tax_rate_percent": float(config.get("tax_rate_percent") or 0),
        "gst_number": config.get("gst_number"),
        "delivery_enabled": bool(config.get("delivery_enabled")),
        "pickup_enabled": bool(config.get("pickup_enabled", True)),
        "cod_enabled": bool(config.get("cod_enabled")),
        "pay_at_shop_enabled": bool(config.get("pay_at_shop_enabled")),
        "razorpay_configured": is_razorpay_configured(),
    }


@router.get("/api/checkout/config")
def get_checkout_config(
    pin_code: str | None = None,
    delivery_method: str | None = None,
    subtotal: float = 0.0,
    db: Engine | None = Depends(optional_database),
) -> dict[str, Any]:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database integration pending.",
        )
    with db.connect() as connection:
        config = load_business_config(connection)

    delivery_options = build_delivery_options(config, pin_code)
    payment_options = build_payment_options(
        config,
        quantize_money(max(0.0, subtotal)),
        delivery_method,
        pin_code,
    )
    serviceability_status, serviceability_note = evaluate_pincode_serviceability(pin_code, config)
    return {
        "delivery_options": delivery_options,
        "payment_options": payment_options,
        "serviceability": {"status": serviceability_status, "note": serviceability_note},
        "tax": {
            "enabled": bool(config.get("tax_enabled")),
            "label": str(config.get("tax_label") or "GST"),
            "rate_percent": float(config.get("tax_rate_percent") or 0),
        },
        "discount": {
            "enabled": bool(config.get("discount_enabled")),
            "percent": float(config.get("discount_percent") or 0),
        },
        "razorpay_configured": is_razorpay_configured(),
    }


@router.post("/api/guest/cart/validate")
def validate_guest_cart(
    payload: GuestCartValidatePayload,
    db: Engine | None = Depends(optional_database),
) -> dict[str, Any]:
    """Revalidates guest cart items against live product availability, prices, and stock."""
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database integration pending.",
        )

    with db.connect() as connection:
        config = load_business_config(connection)
        validated: list[dict[str, Any]] = []
        warnings: list[str] = []
        subtotal = Decimal("0.00")

        for item in payload.items:
            try:
                validate_uuid(item.product_id, "product_id")
            except ValueError:
                warnings.append("Removed an invalid product entry.")
                continue
            opts, _ = canonical_options(item.selected_options)
            prod = connection.execute(
                text(
                    """
                    select p.id::text, p.product_name, p.slug, p.brand, p.price, p.stock_quantity,
                           p.is_active, p.is_available, p.is_purchasable, p.image_url, p.unit,
                           c.name as category_name
                    from public.products p
                    left join public.categories c on c.id = p.category_id
                    where p.id = cast(:pid as uuid)
                    """
                ),
                {"pid": item.product_id},
            ).mappings().first()
            if prod is None or not prod["is_active"] or not prod["is_available"]:
                warnings.append("One item in your cart is no longer available.")
                continue

            stock = int(prod["stock_quantity"] or 0)
            purchasable = bool(prod["is_purchasable"] and prod["price"] is not None and stock > 0)
            issue = None
            if not prod["is_purchasable"] or prod["price"] is None:
                issue = f"{prod['product_name']} is Price on Request and cannot be checked out online."
            elif stock < int(item.quantity):
                issue = f"Only {stock} units available for {prod['product_name']}."
            if issue:
                warnings.append(issue)

            unit_price = quantize_money(prod["price"]) if prod["price"] is not None else Decimal("0.00")
            line_total = quantize_money(unit_price * int(item.quantity)) if prod["price"] is not None else Decimal("0.00")
            if purchasable and stock >= int(item.quantity):
                subtotal += line_total

            validated.append(
                {
                    "product_id": prod["id"],
                    "product_name": prod["product_name"],
                    "slug": prod["slug"],
                    "brand": prod["brand"],
                    "image_url": prod["image_url"],
                    "unit": prod["unit"],
                    "category_name": prod["category_name"],
                    "quantity": int(item.quantity),
                    "selected_options": opts,
                    "unit_price": float(unit_price) if prod["price"] is not None else None,
                    "line_total": float(line_total) if prod["price"] is not None else None,
                    "stock_quantity": stock,
                    "is_purchasable": bool(prod["is_purchasable"]),
                    "can_checkout": purchasable and stock >= int(item.quantity),
                    "issue": issue,
                }
            )

        subtotal = quantize_money(subtotal)
        tax_rate = Decimal(str(config.get("tax_rate_percent") or 0))
        tax_amount = quantize_money(subtotal * tax_rate / Decimal("100")) if bool(config.get("tax_enabled")) and tax_rate > 0 else Decimal("0.00")
        return {
            "items": validated,
            "warnings": warnings,
            "subtotal": float(subtotal),
            "tax_enabled": bool(config.get("tax_enabled")),
            "tax_label": str(config.get("tax_label") or "GST"),
            "tax_rate_percent": float(tax_rate),
            "tax_amount": float(tax_amount),
            "estimated_total": float(quantize_money(subtotal + tax_amount)),
        }


def _load_verified_items(
    connection,
    items: list[CheckoutItemInput],
    lock_products: bool = False,
) -> list[dict[str, Any]]:
    if not items:
        raise HTTPException(status_code=422, detail="At least one product is required for checkout.")

    resolved_items: list[dict[str, Any]] = []
    requested_by_product: dict[str, int] = {}
    lock_clause = " for update" if lock_products else ""
    for item in items:
        try:
            validate_uuid(item.product_id, "product_id")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        opts, _ = canonical_options(item.selected_options)
        product = connection.execute(
            text(
                f"""
                select id::text, product_name, sku, brand, price, stock_quantity,
                       is_active, is_available, is_purchasable, image_url, unit
                from public.products
                where id = cast(:pid as uuid)
                {lock_clause}
                """
            ),
            {"pid": item.product_id},
        ).mappings().first()
        if product is None or not product["is_active"] or not product["is_available"]:
            raise HTTPException(status_code=404, detail="One or more products are no longer available.")
        if not product["is_purchasable"] or product["price"] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{product['product_name']} is Price on Request. Please submit a quotation request instead.",
            )
        stock = int(product["stock_quantity"] or 0)
        cumulative_qty = requested_by_product.get(product["id"], 0) + int(item.quantity)
        if stock < cumulative_qty:
            raise HTTPException(
                status_code=422,
                detail=f"Insufficient stock for {product['product_name']}. Only {stock} available.",
            )
        requested_by_product[product["id"]] = cumulative_qty
        resolved_items.append(
            {
                "product_id": product["id"],
                "product_name": product["product_name"],
                "sku": product["sku"],
                "brand": product["brand"],
                "image_url": product["image_url"],
                "unit": product["unit"],
                "quantity": int(item.quantity),
                "unit_price": quantize_money(product["price"]),
                "selected_options": opts,
            }
        )
    return resolved_items


@router.post("/api/checkout/preview")
def preview_guest_checkout(payload: CheckoutPreviewPayload) -> dict[str, Any]:
    db = require_configured_engine()
    raw_items = payload.items or payload.direct_items
    clean_pin = None
    if payload.pin_code and payload.pin_code.strip():
        try:
            clean_pin = normalize_pin_code(payload.pin_code)
        except ValueError:
            clean_pin = None

    with db.connect() as connection:
        config = load_business_config(connection)
        items = _load_verified_items(connection, raw_items, lock_products=False)
        try:
            totals = compute_order_totals(items, config, payload.delivery_method, clean_pin)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

        delivery_options = build_delivery_options(config, clean_pin)
        payment_options = build_payment_options(
            config,
            totals["total_amount"],
            payload.delivery_method,
            clean_pin,
        )

    return {
        "items": [
            {
                **item,
                "unit_price": float(item["unit_price"]),
                "total_price": float(item["total_price"]),
            }
            for item in items
        ],
        "totals": {
            "subtotal": float(totals["subtotal"]),
            "discount_amount": float(totals["discount_amount"]),
            "delivery_charge": float(totals["delivery_charge"]),
            "delivery_charge_confirmed": totals["delivery_charge_confirmed"],
            "tax_enabled": totals["tax_enabled"],
            "tax_label": totals["tax_label"],
            "tax_rate_percent": float(totals["tax_rate_percent"]),
            "tax_amount": float(totals["tax_amount"]),
            "total_amount": float(totals["total_amount"]),
        },
        "delivery_options": delivery_options,
        "payment_options": payment_options,
    }


def _upsert_guest_customer(
    connection,
    full_name: str,
    email: str,
    phone: str,
    city: str | None,
    address_line: str | None,
) -> str:
    existing = connection.execute(
        text(
            """
            select id::text
            from public.customers
            where btrim(phone) = btrim(:phone)
               or lower(btrim(email)) = lower(btrim(:email))
            order by created_at asc
            limit 1
            """
        ),
        {"phone": phone, "email": email},
    ).mappings().first()

    if existing is not None:
        connection.execute(
            text(
                """
                update public.customers
                set full_name = :full_name,
                    phone = coalesce(phone, :phone),
                    email = coalesce(email, :email),
                    city = coalesce(:city, city),
                    address = coalesce(:address, address),
                    updated_at = timezone('utc', now())
                where id = cast(:cid as uuid)
                """
            ),
            {
                "cid": existing["id"],
                "full_name": full_name,
                "phone": phone,
                "email": email,
                "city": city,
                "address": address_line,
            },
        )
        return existing["id"]

    created = connection.execute(
        text(
            """
            insert into public.customers (full_name, phone, email, city, address)
            values (:full_name, :phone, :email, :city, :address)
            returning id::text
            """
        ),
        {
            "full_name": full_name,
            "phone": phone,
            "email": email,
            "city": city,
            "address": address_line,
        },
    ).mappings().first()
    return created["id"]


@router.post("/api/orders")
def place_guest_order(payload: PlaceGuestOrderPayload) -> dict[str, Any]:
    db = require_configured_engine()
    if payload.payment_method not in VALID_PAYMENT_METHODS:
        raise HTTPException(status_code=422, detail="Unsupported payment method.")

    utr_reference = (payload.utr_reference or "").strip() or None
    if payload.payment_method == "manual_upi":
        if (
            utr_reference is None
            or not 6 <= len(utr_reference) <= 64
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", utr_reference) is None
        ):
            raise HTTPException(status_code=422, detail="Enter a valid UTR or transaction reference for Manual UPI.")
    elif utr_reference is not None:
        raise HTTPException(status_code=422, detail="A UTR reference is only accepted for Manual UPI orders.")

    try:
        clean_phone = normalize_indian_phone(payload.customer.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    clean_email = payload.customer.email.strip().lower()
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    clean_name = payload.customer.full_name.strip()

    pin_code: str | None = None
    address_snapshot: dict[str, Any]
    city_val: str | None = None
    address_line: str | None = None

    if payload.delivery_method == "store_pickup" and payload.address is None:
        address_snapshot = {
            "full_name": clean_name,
            "phone": clean_phone,
            "email": clean_email,
            "pickup": True,
            "note": "Store Pickup at OMKARA STEEL ROOFING",
        }
    else:
        if payload.address is None:
            raise HTTPException(status_code=422, detail="Delivery address is required.")
        try:
            pin_code = normalize_pin_code(payload.address.pin_code)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        city_val = payload.address.city.strip()
        address_line = f"{payload.address.house_building.strip()}, {payload.address.street.strip()}"
        address_snapshot = {
            "full_name": clean_name,
            "phone": clean_phone,
            "email": clean_email,
            "house_building": payload.address.house_building.strip(),
            "street": payload.address.street.strip(),
            "area": payload.address.area.strip() if payload.address.area else None,
            "city": city_val,
            "district": payload.address.district.strip() if payload.address.district else None,
            "state": payload.address.state.strip(),
            "pin_code": pin_code,
            "delivery_instructions": payload.address.delivery_instructions.strip() if payload.address.delivery_instructions else None,
        }

    idem_key = f"guest:{payload.idempotency_key.strip()}"
    raw_access_token = secrets.token_urlsafe(32)
    token_hash = hash_guest_token(raw_access_token)

    try:
        with db.begin() as connection:
            existing = connection.execute(
                text(
                    """
                    select id::text, order_number, order_date, total_amount,
                           status, payment_status, payment_method, delivery_method
                    from public.orders
                    where idempotency_key = :idem
                    """
                ),
                {"idem": idem_key},
            ).mappings().first()
            if existing is not None:
                result = dict(existing)
                result["status_label"] = ORDER_STATUS_LABELS.get(result["status"], result["status"])
                result["idempotent_replay"] = True
                return result

            config = load_business_config(connection)
            items = _load_verified_items(connection, payload.items, lock_products=True)
            try:
                totals = compute_order_totals(items, config, payload.delivery_method, pin_code)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc))

            payment_options = {
                opt["id"]: opt
                for opt in build_payment_options(
                    config,
                    totals["total_amount"],
                    payload.delivery_method,
                    pin_code,
                )
            }
            chosen_payment = payment_options.get(payload.payment_method)
            if not chosen_payment or not chosen_payment["eligible"]:
                raise HTTPException(
                    status_code=422,
                    detail=chosen_payment["description"] if chosen_payment else "Payment method is not available.",
                )

            customer_id = _upsert_guest_customer(
                connection, clean_name, clean_email, clean_phone, city_val, address_line
            )

            unique_suffix = uuid.uuid4().hex[:8].upper()
            date_prefix = connection.execute(
                text("select to_char(timezone('utc', now()), 'YYYYMMDD')")
            ).scalar_one()
            order_number = f"ORD-{date_prefix}-{unique_suffix}"

            order_row = connection.execute(
                text(
                    """
                    insert into public.orders (
                        order_number, customer_id, subtotal, delivery_charge,
                        tax_amount, discount_amount, total_amount, status,
                        payment_status, payment_method, delivery_method,
                        delivery_address_snapshot, notes, idempotency_key,
                        guest_access_token_hash, customer_name, customer_email, customer_phone
                    )
                    values (
                        :order_number, cast(:customer_id as uuid), :subtotal, :delivery_charge,
                        :tax_amount, :discount_amount, :total_amount, 'pending_confirmation',
                        'pending', :payment_method, :delivery_method,
                        cast(:address_snapshot as jsonb), :notes, :idempotency_key,
                        :token_hash, :customer_name, :customer_email, :customer_phone
                    )
                    returning id::text, order_number, order_date, subtotal, delivery_charge,
                              tax_amount, discount_amount, total_amount, status,
                              payment_status, payment_method, delivery_method,
                              delivery_address_snapshot, customer_name, customer_email,
                              customer_phone, created_at
                    """
                ),
                {
                    "order_number": order_number,
                    "customer_id": customer_id,
                    "subtotal": totals["subtotal"],
                    "delivery_charge": totals["delivery_charge"],
                    "tax_amount": totals["tax_amount"],
                    "discount_amount": totals["discount_amount"],
                    "total_amount": totals["total_amount"],
                    "payment_method": payload.payment_method,
                    "delivery_method": payload.delivery_method,
                    "address_snapshot": json.dumps(address_snapshot),
                    "notes": payload.notes.strip() if payload.notes else None,
                    "idempotency_key": idem_key,
                    "token_hash": token_hash,
                    "customer_name": clean_name,
                    "customer_email": clean_email,
                    "customer_phone": clean_phone,
                },
            ).mappings().first()

            sync_trigger_exists = connection.execute(
                text(
                    """
                    select exists (
                        select 1 from information_schema.triggers
                        where trigger_schema = 'public'
                          and event_object_table = 'inventory_movements'
                          and trigger_name = 'apply_inventory_movement'
                    )
                    """
                )
            ).scalar_one()

            for item in items:
                connection.execute(
                    text(
                        """
                        insert into public.order_items (
                            order_id, product_id, product_name, sku,
                            quantity, unit_price, total_price, selected_options
                        )
                        values (
                            cast(:order_id as uuid), cast(:product_id as uuid),
                            :product_name, :sku, :quantity, :unit_price, :total_price,
                            cast(:selected_options as jsonb)
                        )
                        """
                    ),
                    {
                        "order_id": order_row["id"],
                        "product_id": item["product_id"],
                        "product_name": item["product_name"],
                        "sku": item["sku"],
                        "quantity": item["quantity"],
                        "unit_price": item["unit_price"],
                        "total_price": item["total_price"],
                        "selected_options": json.dumps(item["selected_options"]),
                    },
                )

                prod = connection.execute(
                    text("select stock_quantity from public.products where id = cast(:pid as uuid)"),
                    {"pid": item["product_id"]},
                ).mappings().first()
                prev_qty = int(prod["stock_quantity"])
                new_qty = prev_qty - int(item["quantity"])
                if new_qty < 0:
                    raise HTTPException(status_code=422, detail=f"Insufficient stock for {item['product_name']}.")
                connection.execute(
                    text(
                        """
                        insert into public.inventory_movements (
                            product_id, movement_type, quantity,
                            previous_quantity, new_quantity, reason
                        )
                        values (
                            cast(:pid as uuid), 'stock_out', :qty,
                            :prev, :new_qty, :reason
                        )
                        """
                    ),
                    {
                        "pid": item["product_id"],
                        "qty": int(item["quantity"]),
                        "prev": prev_qty,
                        "new_qty": new_qty,
                        "reason": f"Guest order {order_number} placed",
                    },
                )
                if not sync_trigger_exists:
                    connection.execute(
                        text(
                            """
                            update public.products
                            set stock_quantity = :new_qty, updated_at = timezone('utc', now())
                            where id = cast(:pid as uuid)
                            """
                        ),
                        {"new_qty": new_qty, "pid": item["product_id"]},
                    )

            connection.execute(
                text(
                    """
                    insert into public.order_status_history (order_id, status, note, actor_type)
                    values (cast(:oid as uuid), 'pending_confirmation', :note, 'customer')
                    """
                ),
                {
                    "oid": order_row["id"],
                    "note": (
                        "Order placed with Cash on Delivery; awaiting business confirmation."
                        if payload.payment_method == "cod"
                        else (
                            "Order placed with Pay at Shop; payment pending at store pickup."
                            if payload.payment_method == "pay_at_shop"
                            else (
                                "Order placed with Manual UPI; payment reference awaiting business verification."
                                if payload.payment_method == "manual_upi"
                                else "Order created; awaiting verified online payment."
                            )
                        )
                    ),
                },
            )

            provider = (
                "cod"
                if payload.payment_method == "cod"
                else (
                    "manual"
                    if payload.payment_method in {"pay_at_shop", "manual_upi"}
                    else "razorpay"
                )
            )
            method_short = (
                "cod"
                if payload.payment_method == "cod"
                else (
                    "pay_at_shop"
                    if payload.payment_method == "pay_at_shop"
                    else (
                        "upi"
                        if payload.payment_method in {"manual_upi", "razorpay_upi"}
                        else "card"
                    )
                )
            )
            try:
                connection.execute(
                    text(
                        """
                        insert into public.payments (
                            order_id, customer_id, provider, payment_method, amount, currency, status,
                            utr_reference, manual_verification_status
                        )
                        values (
                            cast(:oid as uuid), cast(:cid as uuid), :provider,
                            :payment_method, :amount, 'INR', 'pending',
                            :utr_reference, :manual_verification_status
                        )
                        """
                    ),
                    {
                        "oid": order_row["id"],
                        "cid": customer_id,
                        "provider": provider,
                        "payment_method": method_short,
                        "amount": totals["total_amount"],
                        "utr_reference": utr_reference,
                        "manual_verification_status": (
                            "pending" if payload.payment_method == "manual_upi" else "not_applicable"
                        ),
                    },
                )
            except IntegrityError as exc:
                constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
                if (
                    constraint_name == "payments_manual_utr_reference_unique_idx"
                    or "payments_manual_utr_reference_unique_idx" in str(exc.orig)
                ):
                    raise HTTPException(
                        status_code=409,
                        detail="This UTR or transaction reference has already been submitted.",
                    ) from exc
                raise
    except IntegrityError as exc:
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name == "orders_idempotency_key_key" or "idempotency_key" in str(exc.orig):
            with db.connect() as connection:
                existing = connection.execute(
                    text(
                        """
                        select id::text, order_number, order_date, total_amount,
                               status, payment_status, payment_method, delivery_method
                        from public.orders
                        where idempotency_key = :idem
                        """
                    ),
                    {"idem": idem_key},
                ).mappings().first()
                if existing is not None:
                    result = dict(existing)
                    result["status_label"] = ORDER_STATUS_LABELS.get(result["status"], result["status"])
                    result["idempotent_replay"] = True
                    return result
        raise

    email_result = send_order_confirmation_email(
        to_email=clean_email,
        customer_name=clean_name,
        order_number=order_number,
        total_amount=float(totals["total_amount"]),
        payment_method=payload.payment_method,
        payment_status="pending",
        order_status=ORDER_STATUS_LABELS["pending_confirmation"],
    )

    result = dict(order_row)
    result["status_label"] = ORDER_STATUS_LABELS.get(result["status"], result["status"])
    result["requires_online_payment"] = payload.payment_method in {
        "razorpay_card",
        "razorpay_debit_card",
        "razorpay_credit_card",
        "razorpay_upi",
    }
    result["access_token"] = raw_access_token
    result.update(email_result)
    return result


def _verify_guest_order_access(
    connection,
    order_id: str,
    raw_token: str,
    for_update: bool = False,
) -> dict[str, Any]:
    try:
        validate_uuid(order_id, "order_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if not raw_token or len(raw_token.strip()) < 16:
        raise HTTPException(status_code=403, detail="Valid order access token is required.")

    lock_clause = " for update" if for_update else ""
    order = connection.execute(
        text(
            f"""
            select id::text, order_number, order_date, subtotal,
                   delivery_charge, tax_amount, discount_amount,
                   total_amount, status, payment_status, payment_method,
                   delivery_method, delivery_address_snapshot, notes,
                   cancellation_reason, cancelled_at,
                   expected_delivery_date, delivery_info,
                   customer_name, customer_email, customer_phone,
                   guest_access_token_hash, created_at, updated_at
            from public.orders
            where id = cast(:oid as uuid)
            {lock_clause}
            """
        ),
        {"oid": order_id},
    ).mappings().first()

    if order is None or not order["guest_access_token_hash"]:
        raise HTTPException(status_code=404, detail="Order not found.")

    expected_hash = order["guest_access_token_hash"]
    supplied_hash = hash_guest_token(raw_token)
    if not hmac.compare_digest(expected_hash, supplied_hash):
        raise HTTPException(status_code=403, detail="Invalid order access token.")

    return dict(order)


def _hydrate_guest_order(connection, order_dict: dict[str, Any]) -> dict[str, Any]:
    order_dict.pop("guest_access_token_hash", None)
    config = load_business_config(connection)
    order_id = order_dict["id"]

    items = connection.execute(
        text(
            """
            select oi.id::text, oi.product_id::text, oi.product_name, oi.sku,
                   oi.quantity, oi.unit_price, oi.total_price, oi.selected_options,
                   p.image_url
            from public.order_items oi
            left join public.products p on p.id = oi.product_id
            where oi.order_id = cast(:oid as uuid)
            order by oi.created_at
            """
        ),
        {"oid": order_id},
    ).mappings().all()

    history = connection.execute(
        text(
            """
            select id::text, status, note, actor_type, created_at
            from public.order_status_history
            where order_id = cast(:oid as uuid)
            order by created_at asc
            """
        ),
        {"oid": order_id},
    ).mappings().all()

    payments = connection.execute(
        text(
            """
            select id::text, provider, payment_method, gateway_order_id,
                   gateway_payment_id, amount, currency, status,
                   refund_status, refund_reference, collected_at,
                   utr_reference, manual_verification_status, manual_reviewed_at,
                   created_at
            from public.payments
            where order_id = cast(:oid as uuid)
            order by created_at desc
            """
        ),
        {"oid": order_id},
    ).mappings().all()

    order_dict["status_label"] = ORDER_STATUS_LABELS.get(order_dict["status"], order_dict["status"])
    order_dict["delivery_information"] = order_dict.get("delivery_info") or config.get("delivery_information")
    order_dict["can_cancel"] = can_customer_cancel(
        order_dict["status"],
        config.get("allow_customer_cancellation_until"),
    )
    order_dict["items"] = [dict(i) for i in items]
    order_dict["status_history"] = [
        {**dict(h), "status_label": ORDER_STATUS_LABELS.get(h["status"], h["status"])}
        for h in history
    ]
    order_dict["payments"] = [dict(p) for p in payments]
    return order_dict


@router.get("/api/guest/orders/{order_id}")
def get_guest_order_detail(
    order_id: str,
    token: str = Query(..., min_length=16),
) -> dict[str, Any]:
    db = require_configured_engine()
    with db.connect() as connection:
        order = _verify_guest_order_access(connection, order_id, token)
        return _hydrate_guest_order(connection, order)


@router.post("/api/guest/orders/lookup")
def lookup_guest_order(payload: GuestOrderLookupPayload) -> dict[str, Any]:
    """Allows a guest to track an order using Order Number + matching email or 10-digit mobile."""
    db = require_configured_engine()
    order_num = payload.order_number.strip().upper()
    contact_raw = payload.contact.strip()
    contact_email = contact_raw.lower() if "@" in contact_raw else None
    contact_phone = None
    if not contact_email:
        try:
            contact_phone = normalize_indian_phone(contact_raw)
        except ValueError:
            raise HTTPException(status_code=422, detail="Enter the email address or 10-digit mobile number used during checkout.")

    with db.begin() as connection:
        order = connection.execute(
            text(
                """
                select o.id::text, o.order_number, o.order_date, o.subtotal,
                       o.delivery_charge, o.tax_amount, o.discount_amount,
                       o.total_amount, o.status, o.payment_status, o.payment_method,
                       o.delivery_method, o.delivery_address_snapshot, o.notes,
                       o.cancellation_reason, o.cancelled_at,
                       o.expected_delivery_date, o.delivery_info,
                       coalesce(o.customer_name, c.full_name) as customer_name,
                       coalesce(o.customer_email, c.email) as customer_email,
                       coalesce(o.customer_phone, c.phone) as customer_phone,
                       o.created_at, o.updated_at
                from public.orders o
                left join public.customers c on c.id = o.customer_id
                where upper(btrim(o.order_number)) = :order_num
                  and (
                      (cast(:email as text) is not null and lower(btrim(coalesce(o.customer_email, c.email))) = cast(:email as text))
                      or (cast(:phone as text) is not null and btrim(coalesce(o.customer_phone, c.phone)) = cast(:phone as text))
                  )
                limit 1
                """
            ),
            {"order_num": order_num, "email": contact_email, "phone": contact_phone},
        ).mappings().first()

        if order is None:
            raise HTTPException(status_code=404, detail="No matching order found for those details.")

        # Issue a fresh session-scoped guest token for subsequent cancel/refresh calls
        fresh_token = secrets.token_urlsafe(32)
        connection.execute(
            text("update public.orders set guest_access_token_hash = :th where id = cast(:oid as uuid)"),
            {"th": hash_guest_token(fresh_token), "oid": order["id"]},
        )
        hydrated = _hydrate_guest_order(connection, dict(order))
        hydrated["access_token"] = fresh_token
        return hydrated


@router.post("/api/guest/orders/{order_id}/cancel")
def cancel_guest_order(
    order_id: str,
    payload: CancelOrderPayload,
    token: str = Query(..., min_length=16),
) -> dict[str, Any]:
    db = require_configured_engine()
    with db.begin() as connection:
        order = _verify_guest_order_access(connection, order_id, token, for_update=True)
        config = load_business_config(connection)
        if not can_customer_cancel(order["status"], config.get("allow_customer_cancellation_until")):
            raise HTTPException(
                status_code=422,
                detail="This order can no longer be cancelled online. Please contact OMKARA STEEL ROOFING.",
            )

        reason = (payload.reason or "").strip() or "Cancelled by customer"
        connection.execute(
            text(
                """
                update public.orders
                set status = 'cancelled',
                    cancellation_reason = :reason,
                    cancelled_at = timezone('utc', now()),
                    updated_at = timezone('utc', now())
                where id = cast(:oid as uuid)
                """
            ),
            {"oid": order_id, "reason": reason},
        )
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, actor_type)
                values (cast(:oid as uuid), 'cancelled', :note, 'customer')
                """
            ),
            {"oid": order_id, "note": reason},
        )

        order_items = connection.execute(
            text(
                """
                select product_id::text, quantity
                from public.order_items
                where order_id = cast(:oid as uuid) and product_id is not null
                """
            ),
            {"oid": order_id},
        ).mappings().all()

        sync_trigger_exists = connection.execute(
            text(
                """
                select exists (
                    select 1 from information_schema.triggers
                    where trigger_schema = 'public'
                      and event_object_table = 'inventory_movements'
                      and trigger_name = 'apply_inventory_movement'
                )
                """
            )
        ).scalar_one()

        for oi in order_items:
            qty = int(oi["quantity"])
            if qty <= 0:
                continue
            prod = connection.execute(
                text("select stock_quantity from public.products where id = cast(:pid as uuid) for update"),
                {"pid": oi["product_id"]},
            ).mappings().first()
            if prod is None:
                continue
            prev_stock = int(prod["stock_quantity"])
            new_stock = prev_stock + qty
            connection.execute(
                text(
                    """
                    insert into public.inventory_movements (
                        product_id, movement_type, quantity,
                        previous_quantity, new_quantity, reason
                    )
                    values (
                        cast(:pid as uuid), 'stock_in', :qty,
                        :prev, :new_qty, :reason
                    )
                    """
                ),
                {
                    "pid": oi["product_id"],
                    "qty": qty,
                    "prev": prev_stock,
                    "new_qty": new_stock,
                    "reason": f"Order {order['order_number']} cancelled by customer",
                },
            )
            if not sync_trigger_exists:
                connection.execute(
                    text(
                        """
                        update public.products
                        set stock_quantity = :new_qty, updated_at = timezone('utc', now())
                        where id = cast(:pid as uuid)
                        """
                    ),
                    {"new_qty": new_stock, "pid": oi["product_id"]},
                )

    return {"status": "cancelled", "order_id": order_id, "order_number": order["order_number"]}


# --- Razorpay Gateway Endpoints (Guest-capable, verified via order access token & signature) ---

@router.post("/api/payments/razorpay/order")
async def create_razorpay_payment_order(payload: RazorpayCreateOrderPayload) -> dict[str, Any]:
    if not is_razorpay_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Online payment gateway is NOT CONFIGURED.",
        )
    db = require_configured_engine()
    settings = get_settings()
    with db.connect() as connection:
        order = _verify_guest_order_access(connection, payload.order_id, payload.access_token)
        if order["payment_method"] not in {
            "razorpay_card",
            "razorpay_debit_card",
            "razorpay_credit_card",
            "razorpay_upi",
        }:
            raise HTTPException(status_code=422, detail="Order is not configured for online Razorpay payment.")
        if order["status"] == "cancelled":
            raise HTTPException(status_code=409, detail="Cancelled orders cannot be paid online.")
        if order["payment_status"] == "paid":
            raise HTTPException(status_code=409, detail="Order is already paid.")

    amount_paise = int((quantize_money(order["total_amount"]) * 100))
    if amount_paise <= 0:
        raise HTTPException(status_code=422, detail="Order amount must be positive for online payment.")

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                json={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": order["order_number"],
                    "notes": {"order_id": order["id"]},
                },
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Payment gateway request timed out.")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Payment gateway is unreachable.")

    if response.status_code not in {200, 201}:
        raise HTTPException(status_code=502, detail="Payment gateway rejected order creation.")
    rz_order = response.json()
    rz_order_id = rz_order.get("id")
    if not rz_order_id:
        raise HTTPException(status_code=502, detail="Invalid payment gateway response.")

    with db.begin() as connection:
        connection.execute(
            text(
                """
                update public.payments
                set gateway_order_id = :rz_oid,
                    updated_at = timezone('utc', now())
                where order_id = cast(:oid as uuid)
                  and provider = 'razorpay'
                """
            ),
            {"rz_oid": rz_order_id, "oid": order["id"]},
        )

    return {
        "razorpay_order_id": rz_order_id,
        "amount": amount_paise,
        "currency": "INR",
        "key_id": settings.razorpay_key_id,
        "order_number": order["order_number"],
    }


@router.post("/api/payments/razorpay/verify")
async def verify_razorpay_payment(payload: RazorpayVerifyPayload) -> dict[str, Any]:
    if not is_razorpay_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Online payment gateway is NOT CONFIGURED.",
        )
    db = require_configured_engine()
    settings = get_settings()
    expected_sig = hmac.new(
        settings.razorpay_key_secret.encode("utf-8"),
        f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, payload.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            rz_resp = await client.get(
                f"https://api.razorpay.com/v1/payments/{payload.razorpay_payment_id}",
                auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Payment gateway verification timed out.")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Payment gateway verification unreachable.")

    if rz_resp.status_code != 200:
        raise HTTPException(status_code=400, detail="Could not verify payment with Razorpay.")
    rz_payment = rz_resp.json()
    rz_status = rz_payment.get("status")
    if rz_status not in {"captured", "authorized"}:
        raise HTTPException(status_code=400, detail=f"Payment status is {rz_status}, not captured.")
    if rz_payment.get("order_id") != payload.razorpay_order_id:
        raise HTTPException(status_code=400, detail="Payment does not belong to the specified Razorpay order.")
    if str(rz_payment.get("currency") or "INR").upper() != "INR":
        raise HTTPException(status_code=400, detail="Payment currency does not match INR.")

    with db.begin() as connection:
        order = _verify_guest_order_access(connection, payload.order_id, payload.access_token, for_update=True)
        if order["payment_method"] not in {
            "razorpay_card",
            "razorpay_debit_card",
            "razorpay_credit_card",
            "razorpay_upi",
        }:
            raise HTTPException(status_code=422, detail="Order is not configured for online Razorpay payment.")
        if order["status"] == "cancelled":
            raise HTTPException(status_code=409, detail="Cancelled orders cannot be marked as paid.")
        expected_paise = int(quantize_money(order["total_amount"]) * 100)
        if int(rz_payment.get("amount") or 0) != expected_paise:
            raise HTTPException(status_code=400, detail="Verified payment amount does not match order total.")

        if order["payment_status"] == "paid":
            return {"status": "verified", "order_id": order["id"], "payment_status": "paid", "idempotent_replay": True}

        pay_row = connection.execute(
            text(
                """
                select id::text, gateway_order_id, status
                from public.payments
                where order_id = cast(:oid as uuid)
                  and provider = 'razorpay'
                order by created_at desc
                limit 1
                for update
                """
            ),
            {"oid": order["id"]},
        ).mappings().first()
        if pay_row is None or pay_row["gateway_order_id"] != payload.razorpay_order_id:
            raise HTTPException(
                status_code=400,
                detail="Razorpay order does not match this order's payment record.",
            )

        connection.execute(
            text(
                """
                update public.payments
                set gateway_order_id = :rz_oid,
                    gateway_payment_id = :rz_pid,
                    gateway_signature = :rz_sig,
                    status = 'paid',
                    collected_at = timezone('utc', now()),
                    metadata = cast(:meta as jsonb),
                    updated_at = timezone('utc', now())
                where order_id = cast(:oid as uuid) and provider = 'razorpay'
                """
            ),
            {
                "rz_oid": payload.razorpay_order_id,
                "rz_pid": payload.razorpay_payment_id,
                "rz_sig": payload.razorpay_signature,
                "meta": json.dumps({"method": rz_payment.get("method"), "status": rz_status}),
                "oid": order["id"],
            },
        )
        new_order_status = "confirmed" if order["status"] in {"pending", "pending_confirmation"} else order["status"]
        connection.execute(
            text(
                """
                update public.orders
                set payment_status = 'paid',
                    status = :new_status,
                    updated_at = timezone('utc', now())
                where id = cast(:oid as uuid)
                """
            ),
            {"new_status": new_order_status, "oid": order["id"]},
        )
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, actor_type)
                values (cast(:oid as uuid), :status, :note, 'payment_gateway')
                """
            ),
            {
                "oid": order["id"],
                "status": new_order_status,
                "note": f"Razorpay payment verified ({payload.razorpay_payment_id}).",
            },
        )

    return {"status": "verified", "order_id": payload.order_id, "payment_status": "paid"}


@router.post("/api/payments/razorpay/webhook")
async def razorpay_webhook(request: Request) -> dict[str, str]:
    settings = get_settings()
    webhook_secret = getattr(settings, "razorpay_webhook_secret", "").strip()
    if not webhook_secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook is not configured.")

    signature = request.headers.get("X-Razorpay-Signature", "")
    raw_body = await request.body()
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid webhook JSON payload.")
    event_type = event.get("event", "")
    payment_entity = (event.get("payload") or {}).get("payment", {}).get("entity", {})
    rz_order_id = payment_entity.get("order_id")
    rz_payment_id = payment_entity.get("id")
    if not rz_order_id:
        return {"status": "ignored"}

    db = require_configured_engine()
    with db.begin() as connection:
        pay_row = connection.execute(
            text(
                """
                select p.id::text, p.order_id::text, p.status,
                       o.total_amount, o.status as order_status
                from public.payments p
                join public.orders o on o.id = p.order_id
                where p.gateway_order_id = :rz_oid
                for update of p, o
                """
            ),
            {"rz_oid": rz_order_id},
        ).mappings().first()
        if pay_row is None:
            return {"status": "ignored"}

        if event_type == "payment.captured" and pay_row["status"] != "paid":
            expected_paise = int(quantize_money(pay_row["total_amount"]) * 100)
            captured_amount = payment_entity.get("amount")
            captured_currency = str(payment_entity.get("currency") or "INR").upper()
            if captured_currency != "INR" or int(captured_amount or 0) != expected_paise:
                raise HTTPException(
                    status_code=400,
                    detail="Webhook payment amount or currency does not match order total.",
                )
            resulting_status = (
                "confirmed"
                if pay_row["order_status"] in {"pending", "pending_confirmation"}
                else pay_row["order_status"]
            )
            connection.execute(
                text(
                    """
                    update public.payments
                    set status = 'paid',
                        gateway_payment_id = coalesce(gateway_payment_id, :rz_pid),
                        collected_at = coalesce(collected_at, timezone('utc', now())),
                        updated_at = timezone('utc', now())
                    where id = cast(:pid as uuid)
                    """
                ),
                {"rz_pid": rz_payment_id, "pid": pay_row["id"]},
            )
            connection.execute(
                text(
                    """
                    update public.orders
                    set payment_status = 'paid',
                        status = case when status in ('pending', 'pending_confirmation') then 'confirmed' else status end,
                        updated_at = timezone('utc', now())
                    where id = cast(:oid as uuid)
                    """
                ),
                {"oid": pay_row["order_id"]},
            )
            connection.execute(
                text(
                    """
                    insert into public.order_status_history (order_id, status, note, actor_type)
                    values (cast(:oid as uuid), :status, :note, 'payment_gateway')
                    """
                ),
                {
                    "oid": pay_row["order_id"],
                    "status": resulting_status,
                    "note": f"Webhook captured payment {rz_payment_id}",
                },
            )
        elif event_type == "payment.failed" and pay_row["status"] == "pending":
            connection.execute(
                text(
                    """
                    update public.payments
                    set status = 'failed',
                        gateway_payment_id = coalesce(gateway_payment_id, :rz_pid),
                        updated_at = timezone('utc', now())
                    where id = cast(:pid as uuid)
                    """
                ),
                {"rz_pid": rz_payment_id, "pid": pay_row["id"]},
            )
            connection.execute(
                text(
                    """
                    update public.orders
                    set payment_status = 'failed', updated_at = timezone('utc', now())
                    where id = cast(:oid as uuid) and payment_status <> 'paid'
                    """
                ),
                {"oid": pay_row["order_id"]},
            )

    return {"status": "processed"}
