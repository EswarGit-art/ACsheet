import logging
import os
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.runtime import (
    get_admin_profile,
    get_settings,
    require_configured_engine,
    supabase_admin_headers,
)
from app.core.validation import (
    ORDER_STATUS_LABELS,
    VALID_ORDER_STATUSES,
    VALID_PAYMENT_STATUSES,
    validate_uuid,
)

router = APIRouter(tags=["admin-ecommerce"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
LOCAL_UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads" / "products"


class ProductImagePayload(BaseModel):
    image_url: str = Field(min_length=1, max_length=2000)
    alt_text: str | None = Field(default=None, max_length=255)
    sort_order: int = Field(default=0, ge=0)
    is_primary: bool = False


class AdminOrderStatusUpdatePayload(BaseModel):
    status: str
    payment_status: str | None = None
    note: str | None = Field(default=None, max_length=400)
    expected_delivery_date: str | None = None
    delivery_info: str | None = Field(default=None, max_length=400)


class CodCollectPayload(BaseModel):
    note: str | None = Field(default=None, max_length=300)


@router.post("/api/admin/uploads/image")
async def upload_product_image(
    file: UploadFile = File(...),
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, str]:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=422,
            detail="Only JPEG, PNG, and WebP images are supported.",
        )
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image size must not exceed 5 MB.")

    ext = ALLOWED_IMAGE_TYPES[content_type]
    filename = f"{uuid.uuid4().hex}{ext}"
    settings = get_settings()
    bucket = getattr(settings, "supabase_storage_bucket", "product-images").strip() or "product-images"
    has_storage_url = bool(settings.supabase_url)
    has_storage_key = bool(settings.supabase_service_role_key)

    if has_storage_url and has_storage_key:
        base_url = settings.supabase_url.rstrip("/")
        object_path = f"products/{filename}"
        upload_url = f"{base_url}/storage/v1/object/{bucket}/{object_path}"
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(
                    upload_url,
                    headers=supabase_admin_headers(
                        settings.supabase_service_role_key,
                        content_type,
                    ),
                    content=data,
                )
        except httpx.TimeoutException:
            logger.warning("Product image storage upload failed: reason=timeout")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Image storage timed out. Please try again.",
            )
        except httpx.RequestError as exc:
            logger.warning(
                "Product image storage upload failed: reason=transport_error exception_type=%s",
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Image storage could not save the upload.",
            )
        if response.status_code not in {200, 201}:
            logger.warning(
                "Product image storage upload failed: reason=provider_rejected status=%s",
                response.status_code,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Image storage could not save the upload.",
            )

        public_url = f"{base_url}/storage/v1/object/public/{bucket}/{object_path}"
        return {"url": public_url, "storage_mode": "supabase_storage"}

    if has_storage_url or has_storage_key or settings.app_env.strip().lower() != "development":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Product image storage is not configured.",
        )

    LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_path = LOCAL_UPLOAD_DIR / filename
    target_path.write_bytes(data)
    return {"url": f"/uploads/products/{filename}", "storage_mode": "local_backend"}


@router.get("/api/admin/products/{product_id}/images")
def list_product_images(
    product_id: str,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> list[dict[str, Any]]:
    db = require_configured_engine()
    try:
        validate_uuid(product_id, "product_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.connect() as connection:
        rows = connection.execute(
            text(
                """
                select id::text, product_id::text, image_url, alt_text,
                       sort_order, is_primary, created_at
                from public.product_images
                where product_id = cast(:pid as uuid)
                order by is_primary desc, sort_order asc, created_at asc
                """
            ),
            {"pid": product_id},
        ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/api/admin/products/{product_id}/images")
def add_product_image(
    product_id: str,
    payload: ProductImagePayload,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(product_id, "product_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        product = connection.execute(
            text("select id::text, image_url from public.products where id = cast(:pid as uuid)"),
            {"pid": product_id},
        ).mappings().first()
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found.")

        existing_count = connection.execute(
            text("select count(*) from public.product_images where product_id = cast(:pid as uuid)"),
            {"pid": product_id},
        ).scalar_one()

        make_primary = payload.is_primary or existing_count == 0 or not product["image_url"]
        if make_primary:
            connection.execute(
                text("update public.product_images set is_primary = false where product_id = cast(:pid as uuid)"),
                {"pid": product_id},
            )
            connection.execute(
                text(
                    """
                    update public.products
                    set image_url = :url, updated_at = timezone('utc', now())
                    where id = cast(:pid as uuid)
                    """
                ),
                {"url": payload.image_url.strip(), "pid": product_id},
            )

        row = connection.execute(
            text(
                """
                insert into public.product_images (product_id, image_url, alt_text, sort_order, is_primary)
                values (cast(:pid as uuid), :url, :alt, :sort_order, :is_primary)
                returning id::text, product_id::text, image_url, alt_text, sort_order, is_primary, created_at
                """
            ),
            {
                "pid": product_id,
                "url": payload.image_url.strip(),
                "alt": payload.alt_text.strip() if payload.alt_text else None,
                "sort_order": payload.sort_order,
                "is_primary": make_primary,
            },
        ).mappings().first()
    return dict(row)


@router.patch("/api/admin/products/{product_id}/images/{image_id}/primary")
def set_primary_product_image(
    product_id: str,
    image_id: str,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(product_id, "product_id")
        validate_uuid(image_id, "image_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        target = connection.execute(
            text(
                """
                select id::text, image_url
                from public.product_images
                where id = cast(:iid as uuid) and product_id = cast(:pid as uuid)
                """
            ),
            {"iid": image_id, "pid": product_id},
        ).mappings().first()
        if target is None:
            raise HTTPException(status_code=404, detail="Product image not found.")
        connection.execute(
            text("update public.product_images set is_primary = false where product_id = cast(:pid as uuid)"),
            {"pid": product_id},
        )
        row = connection.execute(
            text(
                """
                update public.product_images set is_primary = true
                where id = cast(:iid as uuid)
                returning id::text, image_url, is_primary
                """
            ),
            {"iid": image_id},
        ).mappings().first()
        connection.execute(
            text("update public.products set image_url = :url, updated_at = timezone('utc', now()) where id = cast(:pid as uuid)"),
            {"url": target["image_url"], "pid": product_id},
        )
    return dict(row)


@router.delete("/api/admin/products/{product_id}/images/{image_id}")
def delete_product_image(
    product_id: str,
    image_id: str,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, str]:
    db = require_configured_engine()
    try:
        validate_uuid(product_id, "product_id")
        validate_uuid(image_id, "image_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.begin() as connection:
        deleted = connection.execute(
            text(
                """
                delete from public.product_images
                where id = cast(:iid as uuid) and product_id = cast(:pid as uuid)
                returning is_primary
                """
            ),
            {"iid": image_id, "pid": product_id},
        ).mappings().first()
        if deleted is None:
            raise HTTPException(status_code=404, detail="Product image not found.")
        if deleted["is_primary"]:
            replacement = connection.execute(
                text(
                    """
                    select id::text, image_url
                    from public.product_images
                    where product_id = cast(:pid as uuid)
                    order by sort_order asc, created_at asc
                    limit 1
                    """
                ),
                {"pid": product_id},
            ).mappings().first()
            if replacement:
                connection.execute(
                    text("update public.product_images set is_primary = true where id = cast(:iid as uuid)"),
                    {"iid": replacement["id"]},
                )
                connection.execute(
                    text("update public.products set image_url = :url, updated_at = timezone('utc', now()) where id = cast(:pid as uuid)"),
                    {"url": replacement["image_url"], "pid": product_id},
                )
            else:
                connection.execute(
                    text("update public.products set image_url = null, updated_at = timezone('utc', now()) where id = cast(:pid as uuid)"),
                    {"pid": product_id},
                )
    return {"status": "deleted"}


# --- Admin Order Detail, Lifecycle, COD Collection & Payments ---

@router.get("/api/admin/orders/{order_id}")
def admin_order_detail(
    order_id: str,
    admin: dict[str, Any] = Depends(get_admin_profile),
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
                select o.id::text, o.order_number, o.order_date, o.subtotal,
                       o.delivery_charge, o.tax_amount, o.discount_amount,
                       o.total_amount, o.status, o.payment_status,
                       o.payment_method, o.delivery_method,
                       o.delivery_address_snapshot, o.notes,
                       o.cancellation_reason, o.cancelled_at,
                       o.expected_delivery_date, o.delivery_info,
                       o.created_at, o.updated_at,
                       c.id::text as customer_id, c.full_name as customer_name,
                       c.phone as customer_phone, c.email as customer_email
                from public.orders o
                join public.customers c on c.id = o.customer_id
                where o.id = cast(:oid as uuid)
                """
            ),
            {"oid": order_id},
        ).mappings().first()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")

        items = connection.execute(
            text(
                """
                select id::text, product_id::text, product_name, sku,
                       quantity, unit_price, total_price, selected_options
                from public.order_items
                where order_id = cast(:oid as uuid)
                order by created_at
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
                       refund_status, refund_reference, collected_at, created_at
                from public.payments
                where order_id = cast(:oid as uuid)
                order by created_at desc
                """
            ),
            {"oid": order_id},
        ).mappings().all()

    result = dict(order)
    result["status_label"] = ORDER_STATUS_LABELS.get(result["status"], result["status"])
    result["items"] = [dict(i) for i in items]
    result["status_history"] = [
        {**dict(h), "status_label": ORDER_STATUS_LABELS.get(h["status"], h["status"])}
        for h in history
    ]
    result["payments"] = [dict(p) for p in payments]
    return result


@router.patch("/api/admin/orders/{order_id}/status")
def admin_update_order_status(
    order_id: str,
    payload: AdminOrderStatusUpdatePayload,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(order_id, "order_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if payload.status not in VALID_ORDER_STATUSES:
        raise HTTPException(status_code=422, detail="Unsupported order status.")
    if payload.payment_status and payload.payment_status not in VALID_PAYMENT_STATUSES:
        raise HTTPException(status_code=422, detail="Unsupported payment status.")

    with db.begin() as connection:
        existing = connection.execute(
            text(
                """
                select id::text, order_number, status, payment_status, payment_method
                from public.orders
                where id = cast(:oid as uuid)
                for update
                """
            ),
            {"oid": order_id},
        ).mappings().first()
        if existing is None:
            raise HTTPException(status_code=404, detail="Order not found.")

        next_payment_status = payload.payment_status or existing["payment_status"]
        # Security Rule: Never allow manual status edits to falsely claim online gateway payment success!
        if (
            next_payment_status == "paid"
            and existing["payment_status"] != "paid"
            and existing["payment_method"] in {"razorpay_card", "razorpay_upi", "online_card", "upi"}
        ):
            verified_gateway_payment = connection.execute(
                text(
                    """
                    select exists (
                        select 1 from public.payments
                        where order_id = cast(:oid as uuid)
                          and gateway_payment_id is not null
                          and status = 'paid'
                    )
                    """
                ),
                {"oid": order_id},
            ).scalar_one()
            if not verified_gateway_payment:
                raise HTTPException(
                    status_code=422,
                    detail="Online payment status cannot be manually marked as paid without a verified payment gateway transaction.",
                )

        if payload.payment_method if hasattr(payload, "payment_method") else False:
            pass

        row = connection.execute(
            text(
                """
                update public.orders
                set status = :status,
                    payment_status = :payment_status,
                    expected_delivery_date = coalesce(cast(:expected_delivery_date as date), expected_delivery_date),
                    delivery_info = coalesce(:delivery_info, delivery_info),
                    cancelled_at = case
                        when :status = 'cancelled' and cancelled_at is null then timezone('utc', now())
                        else cancelled_at
                    end,
                    updated_at = timezone('utc', now())
                where id = cast(:oid as uuid)
                returning id::text, order_number, status, payment_status, total_amount, expected_delivery_date, delivery_info
                """
            ),
            {
                "oid": order_id,
                "status": payload.status,
                "payment_status": next_payment_status,
                "expected_delivery_date": payload.expected_delivery_date or None,
                "delivery_info": payload.delivery_info.strip() if payload.delivery_info else None,
            },
        ).mappings().first()

        # If transitioning into cancelled from a non-cancelled status, restore inventory
        if payload.status == "cancelled" and existing["status"] != "cancelled":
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
                if prod:
                    prev_qty = int(prod["stock_quantity"])
                    new_qty = prev_qty + qty
                    connection.execute(
                        text(
                            """
                            insert into public.inventory_movements (
                                product_id, movement_type, quantity,
                                previous_quantity, new_quantity, reason, created_by
                            )
                            values (
                                cast(:pid as uuid), 'stock_in', :qty,
                                :prev, :new_qty, :reason, cast(:admin_id as uuid)
                            )
                            """
                        ),
                        {
                            "pid": oi["product_id"],
                            "qty": qty,
                            "prev": prev_qty,
                            "new_qty": new_qty,
                            "reason": f"Order {existing['order_number']} cancelled by admin",
                            "admin_id": admin["id"],
                        },
                    )
                    if not sync_trigger_exists:
                        connection.execute(
                            text("update public.products set stock_quantity = :new_qty, updated_at = timezone('utc', now()) where id = cast(:pid as uuid)"),
                            {"new_qty": new_qty, "pid": oi["product_id"]},
                        )

        note_text = (payload.note or "").strip() or f"Status updated to {ORDER_STATUS_LABELS.get(payload.status, payload.status)}"
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, changed_by, actor_type)
                values (cast(:oid as uuid), :status, :note, cast(:aid as uuid), 'admin')
                """
            ),
            {"oid": order_id, "status": payload.status, "note": note_text, "aid": admin["id"]},
        )

    return {**dict(row), "status_label": ORDER_STATUS_LABELS.get(row["status"], row["status"])}


@router.post("/api/admin/orders/{order_id}/cod-collect")
def admin_record_cod_collection(
    order_id: str,
    payload: CodCollectPayload,
    admin: dict[str, Any] = Depends(get_admin_profile),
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
                select id::text, order_number, payment_method, payment_status, status, total_amount
                from public.orders
                where id = cast(:oid as uuid)
                for update
                """
            ),
            {"oid": order_id},
        ).mappings().first()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        if order["payment_method"] not in {"cod", "pay_at_shop"}:
            raise HTTPException(status_code=422, detail="Offline collection can only be recorded for COD or Pay at Shop orders.")
        if order["payment_status"] == "paid":
            raise HTTPException(status_code=409, detail="Payment is already recorded as collected.")

        connection.execute(
            text(
                """
                update public.payments
                set status = 'paid',
                    collected_by = cast(:aid as uuid),
                    collected_at = timezone('utc', now()),
                    updated_at = timezone('utc', now())
                where order_id = cast(:oid as uuid) and provider in ('cod', 'manual')
                """
            ),
            {"aid": admin["id"], "oid": order_id},
        )
        connection.execute(
            text(
                """
                update public.orders
                set payment_status = 'paid', updated_at = timezone('utc', now())
                where id = cast(:oid as uuid)
                """
            ),
            {"oid": order_id},
        )
        note = (payload.note or "").strip() or f"COD payment collected by {admin.get('full_name') or 'admin'}."
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, changed_by, actor_type)
                values (cast(:oid as uuid), :status, :note, cast(:aid as uuid), 'admin')
                """
            ),
            {"oid": order_id, "status": order["status"], "note": note, "aid": admin["id"]},
        )

    return {"status": "collected", "order_id": order_id, "payment_status": "paid"}


@router.get("/api/admin/payments")
def admin_list_payments(
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> list[dict[str, Any]]:
    db = require_configured_engine()
    with db.connect() as connection:
        rows = connection.execute(
            text(
                """
                select p.id::text, p.order_id::text, o.order_number,
                       p.customer_id::text, c.full_name as customer_name, c.phone as customer_phone,
                       p.provider, p.payment_method, p.gateway_order_id,
                       p.gateway_payment_id, p.amount, p.currency, p.status,
                       p.refund_status, p.refund_reference, p.collected_at, p.created_at
                from public.payments p
                join public.orders o on o.id = p.order_id
                join public.customers c on c.id = p.customer_id
                order by p.created_at desc
                limit 200
                """
            )
        ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/api/admin/customers/{customer_id}")
def admin_customer_detail(
    customer_id: str,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(customer_id, "customer_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    with db.connect() as connection:
        customer = connection.execute(
            text(
                """
                select id::text, full_name, phone, email, address, city, created_at
                from public.customers
                where id = cast(:cid as uuid)
                """
            ),
            {"cid": customer_id},
        ).mappings().first()
        if customer is None:
            raise HTTPException(status_code=404, detail="Customer not found.")

        addresses = connection.execute(
            text(
                """
                select id::text, full_name, phone, house_building, street, area,
                       city, state, pin_code, delivery_instructions, is_default
                from public.customer_addresses
                where customer_id = cast(:cid as uuid)
                order by is_default desc, created_at desc
                """
            ),
            {"cid": customer_id},
        ).mappings().all()

        orders = connection.execute(
            text(
                """
                select id::text, order_number, order_date, total_amount,
                       status, payment_status, payment_method, created_at
                from public.orders
                where customer_id = cast(:cid as uuid)
                order by created_at desc
                """
            ),
            {"cid": customer_id},
        ).mappings().all()

    return {
        "customer": dict(customer),
        "addresses": [dict(a) for a in addresses],
        "orders": [
            {**dict(o), "status_label": ORDER_STATUS_LABELS.get(o["status"], o["status"])}
            for o in orders
        ],
    }
