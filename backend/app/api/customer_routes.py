import json
from decimal import Decimal
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Header, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from psycopg import errors as psycopg_errors
from sqlalchemy import text

from app.core.runtime import (
    get_current_customer,
    get_main,
    get_settings,
    require_configured_engine,
)
from app.core.validation import (
    ORDER_STATUS_LABELS,
    can_customer_cancel,
    canonical_options,
    normalize_indian_phone,
    normalize_pin_code,
    quantize_money,
    validate_uuid,
)
from app.services.pricing import load_business_config

router = APIRouter(tags=["customer-ecommerce"])


class CustomerRegisterPayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    phone: str = Field(min_length=10, max_length=20)
    password: str = Field(min_length=8, max_length=128)


class CustomerLoginPayload(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1)


class CustomerRefreshPayload(BaseModel):
    refresh_token: str = Field(min_length=1)


class CustomerProfileUpdatePayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=10, max_length=20)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)


class AddressPayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=10, max_length=20)
    house_building: str = Field(min_length=1, max_length=200)
    street: str = Field(min_length=1, max_length=200)
    area: str | None = Field(default=None, max_length=150)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pin_code: str = Field(min_length=6, max_length=10)
    delivery_instructions: str | None = Field(default=None, max_length=300)
    is_default: bool = False


class CartItemAddPayload(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, le=500)
    selected_options: dict[str, Any] = Field(default_factory=dict)


class CartItemUpdatePayload(BaseModel):
    quantity: int = Field(ge=0, le=500)


class CartMergePayload(BaseModel):
    items: list[CartItemAddPayload] = Field(default_factory=list)


class CancelOrderPayload(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


def _require_supabase_auth() -> tuple[str, str]:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Customer authentication is pending Supabase configuration.",
        )
    return settings.supabase_url.rstrip("/"), settings.supabase_anon_key


@router.post("/api/customer/auth/register")
async def customer_register(payload: CustomerRegisterPayload) -> dict[str, Any]:
    base_url, anon_key = _require_supabase_auth()
    db = require_configured_engine()
    try:
        normalized_phone = normalize_indian_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{base_url}/auth/v1/signup",
                headers={"apikey": anon_key, "Content-Type": "application/json"},
                json={
                    "email": email,
                    "password": payload.password,
                    "data": {"full_name": full_name, "phone": normalized_phone},
                },
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Registration timed out.")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Authentication service is unavailable.")

    data = response.json() if response.content else {}
    if response.status_code not in {200, 201}:
        detail = data.get("msg") or data.get("error_description") or data.get("message") or "Registration failed."
        raise HTTPException(status_code=400, detail=str(detail))

    user = data.get("user") or (data if data.get("id") else None)
    user_id = (user or {}).get("id")
    customer_profile: dict[str, Any] | None = None
    if user_id:
        with db.begin() as connection:
            existing = connection.execute(
                text(
                    """
                    select id::text, auth_user_id::text
                    from public.customers
                    where auth_user_id = cast(:uid as uuid)
                       or lower(btrim(email)) = lower(btrim(:email))
                       or btrim(phone) = btrim(:phone)
                    limit 1
                    """
                ),
                {"uid": user_id, "email": email, "phone": normalized_phone},
            ).mappings().first()
            if existing is None:
                row = connection.execute(
                    text(
                        """
                        insert into public.customers (auth_user_id, full_name, phone, email)
                        values (cast(:uid as uuid), :full_name, :phone, :email)
                        returning id::text, full_name, phone, email, address, city, created_at
                        """
                    ),
                    {
                        "uid": user_id,
                        "full_name": full_name,
                        "phone": normalized_phone,
                        "email": email,
                    },
                ).mappings().first()
                customer_profile = dict(row)
            else:
                row = connection.execute(
                    text(
                        """
                        update public.customers
                        set auth_user_id = coalesce(auth_user_id, cast(:uid as uuid)),
                            full_name = :full_name,
                            phone = coalesce(phone, :phone),
                            email = coalesce(email, :email),
                            updated_at = timezone('utc', now())
                        where id = cast(:cid as uuid)
                        returning id::text, full_name, phone, email, address, city, created_at
                        """
                    ),
                    {
                        "uid": user_id,
                        "cid": existing["id"],
                        "full_name": full_name,
                        "phone": normalized_phone,
                        "email": email,
                    },
                ).mappings().first()
                customer_profile = dict(row)

    return {
        "access_token": data.get("access_token"),
        "refresh_token": data.get("refresh_token"),
        "expires_in": data.get("expires_in"),
        "confirmation_required": not bool(data.get("access_token")),
        "customer": customer_profile,
        "user": user,
    }


@router.post("/api/customer/auth/login")
async def customer_login(payload: CustomerLoginPayload) -> dict[str, Any]:
    base_url, anon_key = _require_supabase_auth()
    db = require_configured_engine()
    email = payload.email.strip().lower()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{base_url}/auth/v1/token?grant_type=password",
                headers={"apikey": anon_key, "Content-Type": "application/json"},
                json={"email": email, "password": payload.password},
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Login timed out.")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Authentication service is unavailable.")

    if response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    data = response.json()
    user = data.get("user")
    if not user or not user.get("id"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid login response.")

    customer = await get_current_customer(user)
    return {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token"),
        "expires_in": data.get("expires_in"),
        "token_type": data.get("token_type", "bearer"),
        "customer": customer,
        "user": user,
    }


@router.post("/api/customer/auth/refresh")
async def customer_refresh(payload: CustomerRefreshPayload) -> dict[str, Any]:
    base_url, anon_key = _require_supabase_auth()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{base_url}/auth/v1/token?grant_type=refresh_token",
                headers={"apikey": anon_key, "Content-Type": "application/json"},
                json={"refresh_token": payload.refresh_token},
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Session refresh timed out.")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Authentication service is unavailable.")
    if response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    data = response.json()
    user = data.get("user")
    if not user or not data.get("access_token"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh response.")
    customer = await get_current_customer(user)
    return {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token") or payload.refresh_token,
        "expires_in": data.get("expires_in"),
        "customer": customer,
    }


@router.post("/api/customer/auth/logout")
async def customer_logout(authorization: str | None = Header(default=None)) -> dict[str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        return {"status": "logged_out"}
    base_url, anon_key = _require_supabase_auth()
    token = authorization.split(" ", 1)[1].strip()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{base_url}/auth/v1/logout",
                headers={"Authorization": f"Bearer {token}", "apikey": anon_key},
            )
    except httpx.RequestError:
        pass
    return {"status": "logged_out"}


@router.get("/api/customer/me")
async def get_customer_profile(
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    return customer


@router.patch("/api/customer/me")
async def update_customer_profile(
    payload: CustomerProfileUpdatePayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        phone = normalize_indian_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        row = connection.execute(
            text(
                """
                update public.customers
                set full_name = :full_name,
                    phone = :phone,
                    city = :city,
                    address = :address,
                    updated_at = timezone('utc', now())
                where id = cast(:customer_id as uuid)
                returning id::text, auth_user_id::text, full_name, phone, email, address, city, created_at
                """
            ),
            {
                "customer_id": customer["id"],
                "full_name": payload.full_name.strip(),
                "phone": phone,
                "city": payload.city.strip() if payload.city else None,
                "address": payload.address.strip() if payload.address else None,
            },
        ).mappings().first()
    return dict(row)


# --- Saved Addresses ---

@router.get("/api/customer/addresses")
async def list_customer_addresses(
    customer: dict[str, Any] = Depends(get_current_customer),
) -> list[dict[str, Any]]:
    db = require_configured_engine()
    try:
        with db.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    select id::text, customer_id::text, full_name, phone,
                           house_building, street, area, city, state, pin_code,
                           delivery_instructions, is_default, created_at, updated_at
                    from public.customer_addresses
                    where customer_id = cast(:customer_id as uuid)
                    order by is_default desc, created_at desc
                    """
                ),
                {"customer_id": customer["id"]},
            ).mappings().all()
        return [dict(r) for r in rows]
    except psycopg_errors.UndefinedTable:
        raise HTTPException(status_code=503, detail="Address migration 013 is pending.")


def _validate_address_fields(payload: AddressPayload) -> dict[str, Any]:
    try:
        phone = normalize_indian_phone(payload.phone)
        pin_code = normalize_pin_code(payload.pin_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "full_name": payload.full_name.strip(),
        "phone": phone,
        "house_building": payload.house_building.strip(),
        "street": payload.street.strip(),
        "area": payload.area.strip() if payload.area else None,
        "city": payload.city.strip(),
        "state": payload.state.strip(),
        "pin_code": pin_code,
        "delivery_instructions": payload.delivery_instructions.strip() if payload.delivery_instructions else None,
        "is_default": payload.is_default,
    }


@router.post("/api/customer/addresses")
async def create_customer_address(
    payload: AddressPayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    fields = _validate_address_fields(payload)
    try:
        with db.begin() as connection:
            existing_count = connection.execute(
                text("select count(*) from public.customer_addresses where customer_id = cast(:cid as uuid)"),
                {"cid": customer["id"]},
            ).scalar_one()
            make_default = fields["is_default"] or existing_count == 0
            if make_default:
                connection.execute(
                    text(
                        """
                        update public.customer_addresses
                        set is_default = false, updated_at = timezone('utc', now())
                        where customer_id = cast(:cid as uuid) and is_default = true
                        """
                    ),
                    {"cid": customer["id"]},
                )
            row = connection.execute(
                text(
                    """
                    insert into public.customer_addresses (
                        customer_id, full_name, phone, house_building, street,
                        area, city, state, pin_code, delivery_instructions, is_default
                    )
                    values (
                        cast(:customer_id as uuid), :full_name, :phone, :house_building, :street,
                        :area, :city, :state, :pin_code, :delivery_instructions, :is_default
                    )
                    returning id::text, customer_id::text, full_name, phone,
                              house_building, street, area, city, state, pin_code,
                              delivery_instructions, is_default, created_at
                    """
                ),
                {**fields, "customer_id": customer["id"], "is_default": make_default},
            ).mappings().first()
        return dict(row)
    except psycopg_errors.UndefinedTable:
        raise HTTPException(status_code=503, detail="Address migration 013 is pending.")


@router.put("/api/customer/addresses/{address_id}")
async def update_customer_address(
    address_id: str,
    payload: AddressPayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(address_id, "address_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    fields = _validate_address_fields(payload)
    with db.begin() as connection:
        if fields["is_default"]:
            connection.execute(
                text(
                    """
                    update public.customer_addresses
                    set is_default = false, updated_at = timezone('utc', now())
                    where customer_id = cast(:cid as uuid) and is_default = true
                    """
                ),
                {"cid": customer["id"]},
            )
        row = connection.execute(
            text(
                """
                update public.customer_addresses
                set full_name = :full_name,
                    phone = :phone,
                    house_building = :house_building,
                    street = :street,
                    area = :area,
                    city = :city,
                    state = :state,
                    pin_code = :pin_code,
                    delivery_instructions = :delivery_instructions,
                    is_default = :is_default,
                    updated_at = timezone('utc', now())
                where id = cast(:address_id as uuid)
                  and customer_id = cast(:customer_id as uuid)
                returning id::text, customer_id::text, full_name, phone,
                          house_building, street, area, city, state, pin_code,
                          delivery_instructions, is_default, updated_at
                """
            ),
            {**fields, "address_id": address_id, "customer_id": customer["id"]},
        ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Address not found.")
    return dict(row)


@router.patch("/api/customer/addresses/{address_id}/default")
async def set_default_address(
    address_id: str,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(address_id, "address_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    with db.begin() as connection:
        target = connection.execute(
            text(
                """
                select id::text from public.customer_addresses
                where id = cast(:aid as uuid) and customer_id = cast(:cid as uuid)
                """
            ),
            {"aid": address_id, "cid": customer["id"]},
        ).mappings().first()
        if target is None:
            raise HTTPException(status_code=404, detail="Address not found.")
        connection.execute(
            text(
                """
                update public.customer_addresses
                set is_default = false, updated_at = timezone('utc', now())
                where customer_id = cast(:cid as uuid) and is_default = true
                """
            ),
            {"cid": customer["id"]},
        )
        row = connection.execute(
            text(
                """
                update public.customer_addresses
                set is_default = true, updated_at = timezone('utc', now())
                where id = cast(:aid as uuid) and customer_id = cast(:cid as uuid)
                returning id::text, is_default
                """
            ),
            {"aid": address_id, "cid": customer["id"]},
        ).mappings().first()
    return dict(row)


@router.delete("/api/customer/addresses/{address_id}")
async def delete_customer_address(
    address_id: str,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, str]:
    db = require_configured_engine()
    try:
        validate_uuid(address_id, "address_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    with db.begin() as connection:
        deleted = connection.execute(
            text(
                """
                delete from public.customer_addresses
                where id = cast(:aid as uuid) and customer_id = cast(:cid as uuid)
                returning is_default
                """
            ),
            {"aid": address_id, "cid": customer["id"]},
        ).mappings().first()
        if deleted is None:
            raise HTTPException(status_code=404, detail="Address not found.")
        if deleted["is_default"]:
            connection.execute(
                text(
                    """
                    update public.customer_addresses
                    set is_default = true
                    where id = (
                        select id from public.customer_addresses
                        where customer_id = cast(:cid as uuid)
                        order by created_at desc
                        limit 1
                    )
                    """
                ),
                {"cid": customer["id"]},
            )
    return {"status": "deleted"}


# --- Shopping Cart ---

def _ensure_cart(connection, customer_id: str) -> str:
    row = connection.execute(
        text("select id::text from public.carts where customer_id = cast(:cid as uuid)"),
        {"cid": customer_id},
    ).mappings().first()
    if row is not None:
        return row["id"]
    created = connection.execute(
        text("insert into public.carts (customer_id) values (cast(:cid as uuid)) returning id::text"),
        {"cid": customer_id},
    ).mappings().first()
    return created["id"]


def _serialize_cart(connection, customer_id: str) -> dict[str, Any]:
    config = load_business_config(connection)
    cart_row = connection.execute(
        text("select id::text from public.carts where customer_id = cast(:cid as uuid)"),
        {"cid": customer_id},
    ).mappings().first()
    if cart_row is None:
        return {
            "items": [],
            "item_count": 0,
            "subtotal": 0.0,
            "tax_enabled": bool(config.get("tax_enabled")),
            "tax_label": str(config.get("tax_label") or "GST"),
            "tax_rate_percent": float(config.get("tax_rate_percent") or 0),
            "tax_amount": 0.0,
            "delivery_enabled": bool(config.get("delivery_enabled")),
            "delivery_charge": 0.0,
            "estimated_total": 0.0,
            "warnings": [],
        }

    rows = connection.execute(
        text(
            """
            select ci.id::text, ci.product_id::text, ci.quantity, ci.selected_options,
                   p.product_name, p.slug, p.brand, p.price, p.image_url,
                   p.stock_quantity, p.is_available, p.is_active, p.is_purchasable,
                   p.thickness, p.length, p.width, p.colour, p.unit,
                   c.name as category_name
            from public.cart_items ci
            join public.products p on p.id = ci.product_id
            left join public.categories c on c.id = p.category_id
            where ci.cart_id = cast(:cart_id as uuid)
            order by ci.created_at
            """
        ),
        {"cart_id": cart_row["id"]},
    ).mappings().all()

    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    subtotal = Decimal("0.00")
    total_qty = 0
    for row in rows:
        item = dict(row)
        unit_price = quantize_money(item["price"]) if item["price"] is not None else Decimal("0.00")
        stock = int(item["stock_quantity"] or 0)
        purchasable = bool(
            item["is_active"]
            and item["is_available"]
            and item["is_purchasable"]
            and item["price"] is not None
            and stock > 0
        )
        issue = None
        if not item["is_active"] or not item["is_available"] or not item["is_purchasable"]:
            issue = f"{item['product_name']} is currently unavailable for direct checkout."
        elif item["price"] is None:
            issue = f"{item['product_name']} is Price on Request and cannot be checked out online."
        elif stock < int(item["quantity"]):
            issue = f"Only {stock} units of {item['product_name']} are currently in stock."
        if issue:
            warnings.append(issue)

        line_total = quantize_money(unit_price * int(item["quantity"])) if item["price"] is not None else Decimal("0.00")
        if purchasable:
            subtotal += line_total
        total_qty += int(item["quantity"])
        items.append(
            {
                **item,
                "unit_price": float(unit_price) if item["price"] is not None else None,
                "line_total": float(line_total) if item["price"] is not None else None,
                "can_checkout": purchasable and stock >= int(item["quantity"]),
                "issue": issue,
            }
        )

    subtotal = quantize_money(subtotal)
    tax_amount = Decimal("0.00")
    tax_rate = Decimal(str(config.get("tax_rate_percent") or 0))
    if bool(config.get("tax_enabled")) and tax_rate > 0:
        tax_amount = quantize_money(subtotal * tax_rate / Decimal("100"))
    estimated_total = quantize_money(subtotal + tax_amount)

    return {
        "items": items,
        "item_count": total_qty,
        "subtotal": float(subtotal),
        "tax_enabled": bool(config.get("tax_enabled")),
        "tax_label": str(config.get("tax_label") or "GST"),
        "tax_rate_percent": float(tax_rate),
        "tax_amount": float(tax_amount),
        "delivery_enabled": bool(config.get("delivery_enabled")),
        "delivery_charge": float(quantize_money(config.get("delivery_charge") or 0)) if bool(config.get("delivery_enabled")) else None,
        "estimated_total": float(estimated_total),
        "warnings": warnings,
    }


@router.get("/api/cart")
async def get_cart(
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        with db.connect() as connection:
            return _serialize_cart(connection, customer["id"])
    except psycopg_errors.UndefinedTable:
        raise HTTPException(status_code=503, detail="Cart schema migration 013 is pending.")


@router.post("/api/cart/items")
async def add_cart_item(
    payload: CartItemAddPayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(payload.product_id, "product_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    normalized_opts, option_sig = canonical_options(payload.selected_options)
    with db.begin() as connection:
        product = connection.execute(
            text(
                """
                select id::text, product_name, price, stock_quantity,
                       is_active, is_available, is_purchasable
                from public.products
                where id = cast(:pid as uuid)
                """
            ),
            {"pid": payload.product_id},
        ).mappings().first()
        if product is None or not product["is_active"] or not product["is_available"]:
            raise HTTPException(status_code=404, detail="Product is unavailable.")
        if not product["is_purchasable"] or product["price"] is None:
            raise HTTPException(
                status_code=422,
                detail="This product is Price on Request. Please submit a quotation request instead.",
            )
        stock = int(product["stock_quantity"] or 0)
        cart_id = _ensure_cart(connection, customer["id"])
        existing = connection.execute(
            text(
                """
                select id::text, quantity from public.cart_items
                where cart_id = cast(:cart_id as uuid)
                  and product_id = cast(:pid as uuid)
                  and option_signature = :sig
                """
            ),
            {"cart_id": cart_id, "pid": payload.product_id, "sig": option_sig},
        ).mappings().first()

        new_qty = payload.quantity + (int(existing["quantity"]) if existing else 0)
        if stock < new_qty:
            raise HTTPException(
                status_code=422,
                detail=f"Only {stock} units available in stock for {product['product_name']}.",
            )
        if existing:
            connection.execute(
                text(
                    """
                    update public.cart_items
                    set quantity = :qty, updated_at = timezone('utc', now())
                    where id = cast(:item_id as uuid)
                    """
                ),
                {"qty": new_qty, "item_id": existing["id"]},
            )
        else:
            connection.execute(
                text(
                    """
                    insert into public.cart_items (
                        cart_id, product_id, quantity, selected_options, option_signature
                    )
                    values (
                        cast(:cart_id as uuid), cast(:pid as uuid), :qty,
                        cast(:opts as jsonb), :sig
                    )
                    """
                ),
                {
                    "cart_id": cart_id,
                    "pid": payload.product_id,
                    "qty": new_qty,
                    "opts": json.dumps(normalized_opts),
                    "sig": option_sig,
                },
            )
        return _serialize_cart(connection, customer["id"])


@router.patch("/api/cart/items/{item_id}")
async def update_cart_item(
    item_id: str,
    payload: CartItemUpdatePayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(item_id, "item_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        existing = connection.execute(
            text(
                """
                select ci.id::text, ci.product_id::text, p.stock_quantity, p.product_name,
                       p.is_active, p.is_available, p.is_purchasable, p.price
                from public.cart_items ci
                join public.carts c on c.id = ci.cart_id
                join public.products p on p.id = ci.product_id
                where ci.id = cast(:item_id as uuid)
                  and c.customer_id = cast(:cid as uuid)
                """
            ),
            {"item_id": item_id, "cid": customer["id"]},
        ).mappings().first()
        if existing is None:
            raise HTTPException(status_code=404, detail="Cart item not found.")
        if payload.quantity == 0:
            connection.execute(
                text("delete from public.cart_items where id = cast(:item_id as uuid)"),
                {"item_id": item_id},
            )
        else:
            if not existing["is_active"] or not existing["is_available"]:
                raise HTTPException(status_code=404, detail="Product is unavailable.")
            if not existing["is_purchasable"] or existing["price"] is None:
                raise HTTPException(
                    status_code=422,
                    detail="This product is Price on Request. Please submit a quotation request instead.",
                )
            stock = int(existing["stock_quantity"] or 0)
            if payload.quantity > stock:
                raise HTTPException(
                    status_code=422,
                    detail=f"Only {stock} units available for {existing['product_name']}.",
                )
            connection.execute(
                text(
                    """
                    update public.cart_items
                    set quantity = :qty, updated_at = timezone('utc', now())
                    where id = cast(:item_id as uuid)
                    """
                ),
                {"qty": payload.quantity, "item_id": item_id},
            )
        return _serialize_cart(connection, customer["id"])


@router.delete("/api/cart/items/{item_id}")
async def delete_cart_item(
    item_id: str,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(item_id, "item_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        result = connection.execute(
            text(
                """
                delete from public.cart_items ci
                using public.carts c
                where ci.cart_id = c.id
                  and ci.id = cast(:item_id as uuid)
                  and c.customer_id = cast(:cid as uuid)
                """
            ),
            {"item_id": item_id, "cid": customer["id"]},
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Cart item not found.")
        return _serialize_cart(connection, customer["id"])


@router.delete("/api/cart")
async def clear_cart(
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    with db.begin() as connection:
        connection.execute(
            text(
                """
                delete from public.cart_items ci
                using public.carts c
                where ci.cart_id = c.id
                  and c.customer_id = cast(:cid as uuid)
                """
            ),
            {"cid": customer["id"]},
        )
        return _serialize_cart(connection, customer["id"])


@router.post("/api/cart/merge")
async def merge_guest_cart(
    payload: CartMergePayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    """Safely merges guest cart items on login using max(existing, guest) capped at stock."""
    db = require_configured_engine()
    skipped: list[str] = []
    with db.begin() as connection:
        cart_id = _ensure_cart(connection, customer["id"])
        for guest_item in payload.items:
            try:
                validate_uuid(guest_item.product_id, "product_id")
            except ValueError:
                continue
            normalized_opts, option_sig = canonical_options(guest_item.selected_options)
            product = connection.execute(
                text(
                    """
                    select id::text, product_name, price, stock_quantity,
                           is_active, is_available, is_purchasable
                    from public.products
                    where id = cast(:pid as uuid)
                    """
                ),
                {"pid": guest_item.product_id},
            ).mappings().first()
            if (
                product is None
                or not product["is_active"]
                or not product["is_available"]
                or not product["is_purchasable"]
                or product["price"] is None
                or int(product["stock_quantity"] or 0) <= 0
            ):
                if product:
                    skipped.append(product["product_name"])
                continue

            stock = int(product["stock_quantity"])
            existing = connection.execute(
                text(
                    """
                    select id::text, quantity from public.cart_items
                    where cart_id = cast(:cart_id as uuid)
                      and product_id = cast(:pid as uuid)
                      and option_signature = :sig
                    """
                ),
                {"cart_id": cart_id, "pid": guest_item.product_id, "sig": option_sig},
            ).mappings().first()

            desired_qty = min(
                stock,
                max(int(existing["quantity"]) if existing else 0, int(guest_item.quantity)),
            )
            if desired_qty <= 0:
                continue
            if existing:
                connection.execute(
                    text(
                        """
                        update public.cart_items
                        set quantity = :qty, updated_at = timezone('utc', now())
                        where id = cast(:item_id as uuid)
                        """
                    ),
                    {"qty": desired_qty, "item_id": existing["id"]},
                )
            else:
                connection.execute(
                    text(
                        """
                        insert into public.cart_items (
                            cart_id, product_id, quantity, selected_options, option_signature
                        )
                        values (
                            cast(:cart_id as uuid), cast(:pid as uuid), :qty,
                            cast(:opts as jsonb), :sig
                        )
                        """
                    ),
                    {
                        "cart_id": cart_id,
                        "pid": guest_item.product_id,
                        "qty": desired_qty,
                        "opts": json.dumps(normalized_opts),
                        "sig": option_sig,
                    },
                )
        cart_data = _serialize_cart(connection, customer["id"])
        cart_data["skipped_products"] = skipped
        return cart_data


# --- Customer Order History, Details, Tracking & Cancellation ---

@router.get("/api/customer/orders")
async def list_customer_orders(
    customer: dict[str, Any] = Depends(get_current_customer),
) -> list[dict[str, Any]]:
    db = require_configured_engine()
    with db.connect() as connection:
        rows = connection.execute(
            text(
                """
                select o.id::text, o.order_number, o.order_date, o.subtotal,
                       o.delivery_charge, o.tax_amount, o.discount_amount,
                       o.total_amount, o.status, o.payment_status,
                       o.payment_method, o.delivery_method, o.created_at,
                       (select count(*) from public.order_items oi where oi.order_id = o.id) as item_count
                from public.orders o
                where o.customer_id = cast(:cid as uuid)
                order by o.created_at desc
                """
            ),
            {"cid": customer["id"]},
        ).mappings().all()
    results = []
    for row in rows:
        item = dict(row)
        item["status_label"] = ORDER_STATUS_LABELS.get(item["status"], item["status"])
        results.append(item)
    return results


@router.get("/api/customer/orders/{order_id}")
async def get_customer_order_detail(
    order_id: str,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(order_id, "order_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.connect() as connection:
        order = connection.execute(
            text(
                """
                select id::text, order_number, order_date, subtotal,
                       delivery_charge, tax_amount, discount_amount,
                       total_amount, status, payment_status, payment_method,
                       delivery_method, delivery_address_snapshot, notes,
                       cancellation_reason, cancelled_at,
                       expected_delivery_date, delivery_info,
                       created_at, updated_at
                from public.orders
                where id = cast(:oid as uuid)
                  and customer_id = cast(:cid as uuid)
                """
            ),
            {"oid": order_id, "cid": customer["id"]},
        ).mappings().first()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")

        config = load_business_config(connection)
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

    order_dict = dict(order)
    order_dict["status_label"] = ORDER_STATUS_LABELS.get(order_dict["status"], order_dict["status"])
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


@router.post("/api/customer/orders/{order_id}/cancel")
async def cancel_customer_order(
    order_id: str,
    payload: CancelOrderPayload,
    customer: dict[str, Any] = Depends(get_current_customer),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(order_id, "order_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        order = connection.execute(
            text(
                """
                select id::text, order_number, status, payment_status
                from public.orders
                where id = cast(:oid as uuid)
                  and customer_id = cast(:cid as uuid)
                for update
                """
            ),
            {"oid": order_id, "cid": customer["id"]},
        ).mappings().first()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")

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

        # Restore reserved/deducted inventory via inventory_movements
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
