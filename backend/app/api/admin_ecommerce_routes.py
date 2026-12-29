import json
import logging
import os
import uuid
from decimal import Decimal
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
    quantize_money,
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
LOCAL_CATEGORY_UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads" / "categories"
LOCAL_QR_UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads" / "business" / "payment-qr"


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
    amount_collected: Decimal | None = Field(default=None, ge=0)
    collection_method: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=300)


class ManualPaymentReviewPayload(BaseModel):
    decision: str
    note: str | None = Field(default=None, max_length=400)


def _image_signature_matches(content_type: str, data: bytes) -> bool:
    if content_type in {"image/jpeg", "image/jpg"}:
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


async def _store_admin_image(
    data: bytes,
    content_type: str,
    object_directory: str,
    local_upload_dir: Path,
    local_url_prefix: str,
) -> dict[str, str]:
    ext = ALLOWED_IMAGE_TYPES[content_type]
    filename = f"{uuid.uuid4().hex}{ext}"
    settings = get_settings()
    bucket = getattr(settings, "supabase_storage_bucket", "product-images").strip() or "product-images"
    has_storage_url = bool(settings.supabase_url)
    has_storage_key = bool(settings.supabase_service_role_key)

    if has_storage_url and has_storage_key:
        base_url = settings.supabase_url.rstrip("/")
        object_path = f"{object_directory}/{filename}"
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
            logger.warning("Admin image storage upload failed: reason=timeout")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Image storage timed out. Please try again.",
            )
        except httpx.RequestError as exc:
            logger.warning(
                "Admin image storage upload failed: reason=transport_error exception_type=%s",
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Image storage could not save the upload.",
            )
        if response.status_code not in {200, 201}:
            logger.warning(
                "Admin image storage upload failed: reason=provider_rejected status=%s",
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
            detail="Image storage is not configured.",
        )

    local_upload_dir.mkdir(parents=True, exist_ok=True)
    (local_upload_dir / filename).write_bytes(data)
    return {"url": f"{local_url_prefix}/{filename}", "storage_mode": "local_backend"}


async def _read_and_validate_admin_image(
    file: UploadFile,
    label: str = "image",
) -> tuple[bytes, str]:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Only JPEG, PNG, and WebP {label}s are supported.",
        )
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail=f"Uploaded {label} is empty." if label != "image" else "Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"{label[:1].upper()}{label[1:]} size must not exceed 5 MB.")
    if not _image_signature_matches(content_type, data):
        raise HTTPException(status_code=422, detail=f"The {label} content does not match its image type.")
    return data, content_type


@router.post("/api/admin/uploads/image")
async def upload_product_image(
    file: UploadFile = File(...),
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, str]:
    data, content_type = await _read_and_validate_admin_image(file, "image")
    return await _store_admin_image(
        data,
        content_type,
        "products",
        LOCAL_UPLOAD_DIR,
        "/uploads/products",
    )


@router.post("/api/admin/uploads/category-image")
async def upload_category_image(
    file: UploadFile = File(...),
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, str]:
    data, content_type = await _read_and_validate_admin_image(file, "image")
    return await _store_admin_image(
        data,
        content_type,
        "categories",
        LOCAL_CATEGORY_UPLOAD_DIR,
        "/uploads/categories",
    )


@router.post("/api/admin/uploads/payment-qr")
async def upload_manual_upi_qr(
    file: UploadFile = File(...),
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, str]:
    data, content_type = await _read_and_validate_admin_image(file, "QR image")
    return await _store_admin_image(
        data,
        content_type,
        "business/payment-qr",
        LOCAL_QR_UPLOAD_DIR,
        "/uploads/business/payment-qr",
    )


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
                select p.id::text, p.provider, p.payment_method, p.gateway_order_id,
                       p.gateway_payment_id, p.amount, p.currency, p.status,
                       p.refund_status, p.refund_reference,
                       p.collected_by::text, collector.full_name as collected_by_name,
                       p.collected_at, p.metadata,
                       p.utr_reference, p.manual_verification_status, p.manual_reviewed_by::text,
                       p.manual_reviewed_at, p.manual_review_note, p.created_at
                from public.payments p
                left join public.admin_profiles collector on collector.id = p.collected_by
                where p.order_id = cast(:oid as uuid)
                order by p.created_at desc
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

        if existing["status"] == "cancelled" and payload.status != "cancelled":
            raise HTTPException(
                status_code=409,
                detail="Cancelled orders cannot be reopened because inventory has already been restored.",
            )
        if existing["status"] in {"delivered", "completed"} and payload.status == "cancelled":
            raise HTTPException(
                status_code=409,
                detail="Delivered orders cannot be cancelled online.",
            )

        next_payment_status = payload.payment_status or existing["payment_status"]
        if (
            existing["payment_method"] in {"cod", "pay_at_shop"}
            and payload.payment_status == "paid"
            and existing["payment_status"] != "paid"
        ):
            raise HTTPException(
                status_code=422,
                detail="COD and Pay at Shop payment status can only be marked as paid through the payment collection action.",
            )
        if (
            existing["payment_method"] == "manual_upi"
            and payload.payment_status is not None
            and payload.payment_status != existing["payment_status"]
        ):
            raise HTTPException(
                status_code=422,
                detail="Manual UPI payment status can only be changed through payment verification.",
            )
        # Security Rule: Never allow manual status edits to falsely claim online gateway payment success!
        if (
            next_payment_status == "paid"
            and existing["payment_status"] != "paid"
            and existing["payment_method"] in {
                "razorpay_card",
                "razorpay_debit_card",
                "razorpay_credit_card",
                "razorpay_upi",
                "online_card",
                "upi",
            }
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
            raise HTTPException(
                status_code=422,
                detail="Offline collection can only be recorded for COD or Pay at Shop orders.",
            )
        if order["status"] == "cancelled":
            raise HTTPException(
                status_code=409,
                detail="Payment collection cannot be recorded for a cancelled order.",
            )
        if order["payment_status"] == "paid":
            raise HTTPException(
                status_code=409,
                detail="Payment is already recorded as collected.",
            )

        payment = connection.execute(
            text(
                """
                select id::text, provider, payment_method, amount, status
                from public.payments
                where order_id = cast(:oid as uuid)
                  and provider in ('cod', 'manual')
                  and payment_method in ('cod', 'pay_at_shop')
                order by created_at desc
                limit 1
                for update
                """
            ),
            {"oid": order_id},
        ).mappings().first()
        if payment is None:
            raise HTTPException(
                status_code=409,
                detail="No eligible pending payment record exists for this order.",
            )
        if payment["status"] == "paid":
            raise HTTPException(
                status_code=409,
                detail="Payment is already recorded as collected.",
            )

        expected_amount = quantize_money(
            payment["amount"] if payment["amount"] is not None else order["total_amount"]
        )
        if payload.amount_collected is not None:
            supplied_amount = quantize_money(payload.amount_collected)
            if supplied_amount <= 0 or supplied_amount != expected_amount:
                raise HTTPException(
                    status_code=422,
                    detail=f"Collected amount must match the exact outstanding amount (₹{expected_amount:,.2f}).",
                )

        if order["payment_method"] == "cod":
            raw_method = (payload.collection_method or "cash_on_delivery").strip().lower()
            if raw_method not in {"cash_on_delivery", "cod"}:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid collection method for a COD order.",
                )
            collection_method = "cash_on_delivery"
            method_label = "COD"
        else:
            raw_method = (payload.collection_method or "pay_at_shop").strip().lower()
            if raw_method not in {"pay_at_shop", "cash_at_shop", "upi_at_shop"}:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid collection method for a Pay at Shop order.",
                )
            collection_method = raw_method
            method_label = "Pay at Shop"

        admin_name = admin.get("full_name") or "admin"
        clean_note = (payload.note or "").strip() or None
        collection_meta = {
            "amount_collected": float(expected_amount),
            "collection_method": collection_method,
            "collected_by_name": admin_name,
        }
        if clean_note:
            collection_meta["collection_note"] = clean_note

        updated_payment = connection.execute(
            text(
                """
                update public.payments
                set status = 'paid',
                    collected_by = cast(:aid as uuid),
                    collected_at = timezone('utc', now()),
                    metadata = coalesce(metadata, '{}'::jsonb) || cast(:meta as jsonb),
                    updated_at = timezone('utc', now())
                where id = cast(:pid as uuid)
                  and status <> 'paid'
                returning id::text, collected_at
                """
            ),
            {
                "aid": admin["id"],
                "pid": payment["id"],
                "meta": json.dumps(collection_meta),
            },
        ).mappings().first()
        if updated_payment is None:
            raise HTTPException(
                status_code=409,
                detail="Payment is already recorded as collected.",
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
        history_note = (
            f"{method_label} payment of ₹{expected_amount:,.2f} collected by {admin_name} "
            f"(method: {collection_method})."
        )
        if clean_note:
            history_note = f"{history_note} {clean_note}"
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, changed_by, actor_type)
                values (cast(:oid as uuid), :status, :note, cast(:aid as uuid), 'admin')
                """
            ),
            {
                "oid": order_id,
                "status": order["status"],
                "note": history_note[:400],
                "aid": admin["id"],
            },
        )

    return {
        "status": "collected",
        "order_id": order_id,
        "payment_id": updated_payment["id"],
        "payment_status": "paid",
        "amount_collected": float(expected_amount),
        "collection_method": collection_method,
        "collected_by": admin["id"],
        "collected_by_name": admin_name,
        "collected_at": updated_payment["collected_at"],
    }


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
                       p.refund_status, p.refund_reference,
                       p.collected_by::text, collector.full_name as collected_by_name,
                       p.collected_at, p.metadata,
                       p.utr_reference, p.manual_verification_status, p.manual_reviewed_by::text,
                       p.manual_reviewed_at, p.manual_review_note,
                       reviewer.full_name as manual_reviewed_by_name, p.created_at
                from public.payments p
                join public.orders o on o.id = p.order_id
                join public.customers c on c.id = p.customer_id
                left join public.admin_profiles collector on collector.id = p.collected_by
                left join public.admin_profiles reviewer on reviewer.id = p.manual_reviewed_by
                order by p.created_at desc
                limit 200
                """
            )
        ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/api/admin/payments/{payment_id}/manual-review")
def review_manual_upi_payment(
    payment_id: str,
    payload: ManualPaymentReviewPayload,
    admin: dict[str, Any] = Depends(get_admin_profile),
) -> dict[str, Any]:
    db = require_configured_engine()
    try:
        validate_uuid(payment_id, "payment_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if payload.decision not in {"verified", "rejected"}:
        raise HTTPException(status_code=422, detail="Decision must be verified or rejected.")

    note = payload.note.strip() if payload.note else None
    with db.begin() as connection:
        payment = connection.execute(
            text(
                """
                select p.id::text, p.order_id::text, p.provider, p.payment_method,
                       p.status, p.manual_verification_status,
                       o.order_number, o.payment_method as order_payment_method,
                       o.payment_status, o.status as order_status
                from public.payments p
                join public.orders o on o.id = p.order_id
                where p.id = cast(:payment_id as uuid)
                for update of p, o
                """
            ),
            {"payment_id": payment_id},
        ).mappings().first()
        if payment is None:
            raise HTTPException(status_code=404, detail="Payment not found.")
        if (
            payment["provider"] != "manual"
            or payment["payment_method"] != "upi"
            or payment["order_payment_method"] != "manual_upi"
        ):
            raise HTTPException(status_code=422, detail="Only Manual UPI payments can be reviewed here.")
        if payment["manual_verification_status"] != "pending":
            raise HTTPException(status_code=409, detail="This Manual UPI payment has already been reviewed.")
        if payment["status"] != "pending" or payment["payment_status"] != "pending":
            raise HTTPException(status_code=409, detail="Only pending Manual UPI payments can be reviewed.")
        if payment["order_status"] == "cancelled":
            raise HTTPException(status_code=409, detail="A cancelled order cannot be payment-verified.")

        reviewed = connection.execute(
            text(
                """
                update public.payments
                set manual_verification_status = :decision,
                    manual_reviewed_by = cast(:admin_id as uuid),
                    manual_reviewed_at = timezone('utc', now()),
                    manual_review_note = :note,
                    status = case when :decision = 'verified' then 'paid' else status end,
                    updated_at = timezone('utc', now())
                where id = cast(:payment_id as uuid)
                  and manual_verification_status = 'pending'
                returning id::text, order_id::text, status,
                          manual_verification_status, manual_reviewed_by::text,
                          manual_reviewed_at, manual_review_note
                """
            ),
            {
                "decision": payload.decision,
                "admin_id": admin["id"],
                "note": note,
                "payment_id": payment_id,
            },
        ).mappings().first()
        if reviewed is None:
            raise HTTPException(status_code=409, detail="This Manual UPI payment has already been reviewed.")

        order_payment_status = payment["payment_status"]
        if payload.decision == "verified":
            connection.execute(
                text(
                    """
                    update public.orders
                    set payment_status = 'paid',
                        updated_at = timezone('utc', now())
                    where id = cast(:order_id as uuid)
                      and payment_status <> 'paid'
                    """
                ),
                {"order_id": payment["order_id"]},
            )
            order_payment_status = "paid"

        decision_note = (
            f"Manual UPI payment verified by {admin.get('full_name') or 'admin'}."
            if payload.decision == "verified"
            else f"Manual UPI payment reference rejected by {admin.get('full_name') or 'admin'}."
        )
        if note:
            decision_note = f"{decision_note} {note}"
        connection.execute(
            text(
                """
                insert into public.order_status_history (order_id, status, note, changed_by, actor_type)
                values (cast(:order_id as uuid), :status, :note, cast(:admin_id as uuid), 'admin')
                """
            ),
            {
                "order_id": payment["order_id"],
                "status": payment["order_status"],
                "note": decision_note[:400],
                "admin_id": admin["id"],
            },
        )

    return {**dict(reviewed), "order_payment_status": order_payment_status}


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
