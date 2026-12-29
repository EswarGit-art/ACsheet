import asyncio
import hashlib
import hmac
import io
import json
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from psycopg.errors import AmbiguousParameter
from sqlalchemy.exc import ProgrammingError
from starlette.datastructures import Headers, UploadFile

from app.api.admin_ecommerce_routes import upload_category_image, upload_product_image
from app.core.validation import (
    can_customer_cancel,
    canonical_options,
    normalize_indian_phone,
    normalize_pin_code,
)
from app.main import app, convert_quotation_to_order, get_admin_profile, public_database
from app.services.pricing import (
    DEFAULT_BUSINESS_CONFIG,
    build_payment_options,
    compute_order_totals,
)


class FakeResult:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows

    def scalar_one(self):
        return self._scalar


class FakeConnection:
    def __init__(self, handler):
        self._handler = handler

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return None

    def execute(self, statement, params=None):
        return self._handler(str(statement), params or {})


class FakeEngine:
    def __init__(self, handler):
        self._handler = handler

    def connect(self):
        return FakeConnection(self._handler)

    def begin(self):
        return FakeConnection(self._handler)


class FakeQuotationConversionConnection:
    def __init__(self, database) -> None:
        self.database = database

    def __enter__(self):
        self.database.lock.acquire()
        self.snapshot = (
            list(self.database.orders),
            list(self.database.order_items),
            list(self.database.status_history),
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            (
                self.database.orders,
                self.database.order_items,
                self.database.status_history,
            ) = self.snapshot
        self.database.lock.release()
        return None

    def execute(self, statement, params=None):
        query = str(statement).lower()
        params = params or {}
        self.database.statements.append(query)

        if "from public.quotations q" in query and "for update of q" in query:
            quotation = self.database.quotation
            if quotation is None or quotation["id"] != params["quotation_id"]:
                return FakeResult()
            return FakeResult([dict(quotation)])
        if "from public.orders" in query and query.lstrip().startswith("select"):
            matched = next(
                (
                    order for order in self.database.orders
                    if order["quotation_id"] == params["quotation_id"]
                    or order["idempotency_key"] == params["idempotency_key"]
                ),
                None,
            )
            return FakeResult([dict(matched)] if matched else [])
        if "from public.quotation_items" in query:
            return FakeResult([dict(item) for item in self.database.quotation_items])
        if "select to_char(timezone('utc', now())" in query:
            return FakeResult(scalar="20261228")
        if "insert into public.orders" in query:
            self.database.created_order_params = dict(params)
            order = {
                "id": f"00000000-0000-0000-0000-{len(self.database.orders) + 101:012d}",
                "order_number": params["order_number"],
                "status": "pending_confirmation",
                "total_amount": params["total_amount"],
                "quotation_id": params["quotation_id"],
                "idempotency_key": params["idempotency_key"],
                "customer_id": params["customer_id"],
                "payment_status": "pending",
                "payment_method": "enquiry",
                "notes": params["notes"],
            }
            self.database.orders.append(order)
            return FakeResult([dict(order)])
        if "insert into public.order_items" in query:
            self.database.order_items.append(dict(params))
            return FakeResult()
        if "insert into public.order_status_history" in query:
            self.database.status_history.append({**params, "actor_type": "admin"})
            return FakeResult()
        raise AssertionError(f"Unexpected quotation conversion query: {statement}")


class FakeQuotationConversionDatabase:
    def __init__(self, status="approved", include_quotation=True) -> None:
        self.lock = Lock()
        self.quotation = {
            "id": "00000000-0000-0000-0000-000000000020",
            "quotation_number": "RV-20261228-9BD4167F",
            "customer_id": "00000000-0000-0000-0000-000000000021",
            "subtotal": Decimal("200.00"),
            "discount": Decimal("10.00"),
            "tax": Decimal("5.00"),
            "total_amount": Decimal("195.00"),
            "status": status,
            "notes": "Confirm delivery access.",
            "customer_name": "Test Customer",
            "customer_email": "customer@example.test",
            "customer_phone": "9876543210",
        } if include_quotation else None
        self.quotation_items = [{
            "product_id": "00000000-0000-0000-0000-000000000022",
            "product_name": "AC Sheet",
            "quantity": Decimal("2"),
            "unit_price": Decimal("100.00"),
            "total_price": Decimal("200.00"),
        }]
        self.orders = []
        self.order_items = []
        self.status_history = []
        self.statements = []

    def begin(self):
        return FakeQuotationConversionConnection(self)


class FakeProductDetailConnection:
    def __init__(self, product, images, related_products) -> None:
        self.product = product
        self.images = images
        self.related_products = related_products
        self.statements: list[tuple[str, dict]] = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def execute(self, statement, params=None):
        query = str(statement).lower()
        params = params or {}
        self.statements.append((query, params))
        if ":category_id is null" in query:
            raise ProgrammingError(
                statement,
                params,
                AmbiguousParameter("could not determine data type of parameter"),
            )
        if "from public.product_images" in query:
            return FakeResult(rows=self.images)
        if "p.id <> cast(:product_id as uuid)" in query:
            self.related_params = params
            return FakeResult(rows=self.related_products)
        if "select p.id::text, p.category_id::text" in query:
            return FakeResult(rows=[self.product])
        raise AssertionError(f"Unexpected product detail query: {statement}")


class FakeProductDetailEngine:
    def __init__(self, connection) -> None:
        self.connection = connection

    def connect(self):
        return self.connection


class FakePublicQuotationConnection:
    def __init__(self, customer) -> None:
        self.customer = customer
        self.statements: list[tuple[str, dict]] = []
        self.customer_lookup_query = ""
        self.customer_lookup_params: dict = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def execute(self, statement, params=None):
        query = str(statement).lower()
        params = params or {}
        self.statements.append((query, params))

        if "from public.customers" in query and query.lstrip().startswith("select"):
            self.customer_lookup_query = query
            self.customer_lookup_params = params
            if ":email is not null" in query:
                raise ProgrammingError(
                    statement,
                    params,
                    AmbiguousParameter("could not determine data type of parameter"),
                )
            matches_phone = params["phone"] == self.customer["phone"]
            matches_email = params["email"] is not None and params["email"] == self.customer["email"]
            return FakeResult(rows=[{"id": self.customer["id"]}] if matches_phone or matches_email else [])
        if "from public.products" in query and query.lstrip().startswith("select"):
            return FakeResult(rows=[{
                "id": params["product_id"],
                "product_name": "Quotation test product",
                "price": Decimal("100"),
            }])
        if "select to_char(timezone('utc', now())" in query:
            return FakeResult(scalar="20261228")
        if "insert into public.quotations" in query:
            return FakeResult(rows=[{
                "id": "00000000-0000-0000-0000-000000000020",
                "quotation_number": params["quotation_number"],
                "total_amount": params["total_amount"],
                "status": "pending",
            }])
        return FakeResult()


class FakePublicQuotationEngine:
    def __init__(self, connection) -> None:
        self.connection = connection

    def begin(self):
        return self.connection


class FakeStorageResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


class FakeStorageClient:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        self.request_headers = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    async def post(self, url, headers, content):
        self.request_headers = headers
        return FakeStorageResponse(self.status_code)


class EcommerceBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_indian_phone_validation(self) -> None:
        self.assertEqual(normalize_indian_phone("+91 98765-43210"), "9876543210")
        self.assertEqual(normalize_indian_phone("08270479749"), "8270479749")
        with self.assertRaises(ValueError):
            normalize_indian_phone("1234567890")
        with self.assertRaises(ValueError):
            normalize_indian_phone("98765")

    def test_storage_rejection_does_not_report_local_upload_success(self) -> None:
        storage_settings = SimpleNamespace(
            supabase_url="https://project.supabase.co",
            supabase_service_role_key="sb_secret_private-test-key",
            supabase_storage_bucket="product-images",
            app_env="production",
        )
        storage_client = FakeStorageClient(403)
        upload = UploadFile(
            filename="roofing.png",
            file=io.BytesIO(b"\x89PNG\r\n\x1a\nimage-bytes"),
            headers=Headers({"content-type": "image/png"}),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            local_upload_dir = Path(temp_dir) / "products"
            with (
                patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                patch("app.api.admin_ecommerce_routes.LOCAL_UPLOAD_DIR", local_upload_dir),
                patch("app.api.admin_ecommerce_routes.httpx.AsyncClient", return_value=storage_client),
                self.assertLogs("app.api.admin_ecommerce_routes", level="WARNING"),
            ):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(upload_product_image(upload, {}))

            self.assertEqual(raised.exception.status_code, 502)
            self.assertFalse(local_upload_dir.exists())
            self.assertEqual(storage_client.request_headers["apikey"], storage_settings.supabase_service_role_key)
            self.assertNotIn("Authorization", storage_client.request_headers)
            self.assertNotIn("x-upsert", storage_client.request_headers)

    def test_local_image_fallback_is_limited_to_development(self) -> None:
        storage_settings = SimpleNamespace(
            supabase_url="",
            supabase_service_role_key="",
            supabase_storage_bucket="product-images",
            app_env="production",
        )
        upload = UploadFile(
            filename="roofing.png",
            file=io.BytesIO(b"\x89PNG\r\n\x1a\nimage-bytes"),
            headers=Headers({"content-type": "image/png"}),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            local_upload_dir = Path(temp_dir) / "products"
            with (
                patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                patch("app.api.admin_ecommerce_routes.LOCAL_UPLOAD_DIR", local_upload_dir),
            ):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(upload_product_image(upload, {}))

            self.assertEqual(raised.exception.status_code, 503)
            self.assertFalse(local_upload_dir.exists())

    def test_local_image_upload_remains_available_in_development(self) -> None:
        storage_settings = SimpleNamespace(
            supabase_url="",
            supabase_service_role_key="",
            supabase_storage_bucket="product-images",
            app_env="development",
        )
        upload = UploadFile(
            filename="roofing.png",
            file=io.BytesIO(b"\x89PNG\r\n\x1a\nimage-bytes"),
            headers=Headers({"content-type": "image/png"}),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            local_upload_dir = Path(temp_dir) / "products"
            with (
                patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                patch("app.api.admin_ecommerce_routes.LOCAL_UPLOAD_DIR", local_upload_dir),
            ):
                result = asyncio.run(upload_product_image(upload, {}))

            self.assertEqual(result["storage_mode"], "local_backend")
            self.assertTrue((local_upload_dir / Path(result["url"]).name).is_file())

    def test_product_image_upload_rejects_oversized_file_with_bounded_read(self) -> None:
        max_bytes = 5 * 1024 * 1024
        read_sizes: list[int | None] = []

        class BoundedUploadFile:
            content_type = "image/png"

            async def read(self, size: int = -1) -> bytes:
                read_sizes.append(size)
                return b"\x89PNG\r\n\x1a\n" + (b"x" * max_bytes)

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(upload_product_image(BoundedUploadFile(), {}))

        self.assertEqual(raised.exception.status_code, 413)
        self.assertEqual(read_sizes, [max_bytes + 1])

    def test_product_image_upload_rejects_invalid_signatures(self) -> None:
        cases = (
            ("roofing.jpg", "image/jpeg", b"not-a-jpeg"),
            ("roofing.jpg", "image/jpg", b"not-a-jpeg"),
            ("roofing.png", "image/png", b"not-a-png"),
            ("roofing.webp", "image/webp", b"RIFF0000XXXX"),
            ("roofing.webp", "image/webp", b"short"),
        )
        for filename, content_type, body in cases:
            with self.subTest(content_type=content_type, body=body):
                upload = UploadFile(
                    filename=filename,
                    file=io.BytesIO(body),
                    headers=Headers({"content-type": content_type}),
                )
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(upload_product_image(upload, {}))
                self.assertEqual(raised.exception.status_code, 422)
                self.assertEqual(
                    raised.exception.detail,
                    "The image content does not match its image type.",
                )

    def test_product_image_upload_accepts_valid_supported_formats_in_production(self) -> None:
        storage_settings = SimpleNamespace(
            supabase_url="https://project.supabase.co",
            supabase_service_role_key="sb_secret_private-test-key",
            supabase_storage_bucket="product-images",
            app_env="production",
        )
        cases = (
            ("roofing.jpg", "image/jpeg", b"\xff\xd8\xff\xe0test-jpeg", ".jpg"),
            ("roofing.jpg", "image/jpg", b"\xff\xd8\xff\xe0test-jpg", ".jpg"),
            ("roofing.png", "image/png", b"\x89PNG\r\n\x1a\ntest-png", ".png"),
            ("roofing.webp", "image/webp", b"RIFF\x24\x00\x00\x00WEBPVP8 test", ".webp"),
        )
        for filename, content_type, body, expected_ext in cases:
            with self.subTest(content_type=content_type):
                storage_client = FakeStorageClient(200)
                upload = UploadFile(
                    filename=filename,
                    file=io.BytesIO(body),
                    headers=Headers({"content-type": content_type}),
                )
                with (
                    patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                    patch("app.api.admin_ecommerce_routes.httpx.AsyncClient", return_value=storage_client),
                ):
                    result = asyncio.run(upload_product_image(upload, {}))

                self.assertEqual(set(result.keys()), {"url", "storage_mode"})
                self.assertEqual(result["storage_mode"], "supabase_storage")
                self.assertTrue(
                    result["url"].startswith(
                        "https://project.supabase.co/storage/v1/object/public/product-images/products/"
                    )
                )
                self.assertTrue(result["url"].endswith(expected_ext))

    def test_category_image_upload_requires_admin_auth(self) -> None:
        resp = self.client.post(
            "/api/admin/uploads/category-image",
            files={"file": ("cat.png", b"\x89PNG\r\n\x1a\ntest", "image/png")},
        )
        self.assertEqual(resp.status_code, 401)

    def test_category_image_upload_validates_and_uses_supabase_storage_in_production(self) -> None:
        storage_settings = SimpleNamespace(
            supabase_url="https://project.supabase.co",
            supabase_service_role_key="sb_secret_private-test-key",
            supabase_storage_bucket="product-images",
            app_env="production",
        )
        valid_cases = (
            ("cat.jpg", "image/jpeg", b"\xff\xd8\xff\xe0jpeg-data", ".jpg"),
            ("cat.png", "image/png", b"\x89PNG\r\n\x1a\npng-data", ".png"),
            ("cat.webp", "image/webp", b"RIFF\x24\x00\x00\x00WEBPVP8 data", ".webp"),
        )
        for filename, content_type, body, expected_ext in valid_cases:
            with self.subTest(content_type=content_type):
                storage_client = FakeStorageClient(200)
                upload = UploadFile(
                    filename=filename,
                    file=io.BytesIO(body),
                    headers=Headers({"content-type": content_type}),
                )
                with (
                    patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                    patch("app.api.admin_ecommerce_routes.httpx.AsyncClient", return_value=storage_client),
                ):
                    result = asyncio.run(upload_category_image(upload, {}))
                self.assertEqual(result["storage_mode"], "supabase_storage")
                self.assertTrue(
                    result["url"].startswith(
                        "https://project.supabase.co/storage/v1/object/public/product-images/categories/"
                    )
                )
                self.assertTrue(result["url"].endswith(expected_ext))

        # Invalid signature -> 422
        spoofed = UploadFile(
            filename="cat.png",
            file=io.BytesIO(b"not-a-png"),
            headers=Headers({"content-type": "image/png"}),
        )
        with self.assertRaises(HTTPException) as raised_sig:
            asyncio.run(upload_category_image(spoofed, {}))
        self.assertEqual(raised_sig.exception.status_code, 422)

        # Oversized file -> 413 with bounded read
        max_bytes = 5 * 1024 * 1024
        read_sizes: list[int] = []

        class OversizedUpload:
            content_type = "image/png"

            async def read(self, size: int = -1) -> bytes:
                read_sizes.append(size)
                return b"\x89PNG\r\n\x1a\n" + (b"x" * max_bytes)

        with self.assertRaises(HTTPException) as raised_size:
            asyncio.run(upload_category_image(OversizedUpload(), {}))
        self.assertEqual(raised_size.exception.status_code, 413)
        self.assertEqual(read_sizes, [max_bytes + 1])

        # Missing storage config in production -> 503, no local disk fallback
        unconfigured = SimpleNamespace(
            supabase_url="",
            supabase_service_role_key="",
            supabase_storage_bucket="product-images",
            app_env="production",
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            local_dir = Path(temp_dir) / "categories"
            valid_upload = UploadFile(
                filename="cat.png",
                file=io.BytesIO(b"\x89PNG\r\n\x1a\npng-data"),
                headers=Headers({"content-type": "image/png"}),
            )
            with (
                patch("app.api.admin_ecommerce_routes.get_settings", return_value=unconfigured),
                patch("app.api.admin_ecommerce_routes.LOCAL_CATEGORY_UPLOAD_DIR", local_dir),
            ):
                with self.assertRaises(HTTPException) as raised_cfg:
                    asyncio.run(upload_category_image(valid_upload, {}))
            self.assertEqual(raised_cfg.exception.status_code, 503)
            self.assertFalse(local_dir.exists())

    def test_admin_category_create_replace_and_remove_image(self) -> None:
        saved_params: list[dict] = []
        cat_id = "00000000-0000-0000-0000-000000000099"

        def handler(sql, params):
            if "insert into public.categories" in sql or "update public.categories" in sql:
                saved_params.append(dict(params))
                return FakeResult([{
                    "id": cat_id,
                    "name": params["name"],
                    "slug": params["slug"],
                    "description": params["description"],
                    "image_url": params["image_url"],
                    "display_order": params["display_order"],
                    "is_active": params["is_active"],
                }])
            return FakeResult()

        app.dependency_overrides[get_admin_profile] = lambda: {"id": "admin-1", "role": "owner"}
        app.dependency_overrides[public_database] = lambda: FakeEngine(handler)
        try:
            first_url = "https://project.supabase.co/storage/v1/object/public/product-images/categories/one.png"
            second_url = "https://project.supabase.co/storage/v1/object/public/product-images/categories/two.webp"

            created = self.client.post(
                "/api/admin/categories",
                json={"name": "Tile Sheet", "slug": "tile-sheet", "image_url": first_url, "display_order": 1, "is_active": True},
            )
            self.assertEqual(created.status_code, 200)
            self.assertEqual(created.json()["image_url"], first_url)

            replaced = self.client.put(
                f"/api/admin/categories/{cat_id}",
                json={"name": "Tile Sheet", "slug": "tile-sheet", "image_url": second_url, "display_order": 1, "is_active": True},
            )
            self.assertEqual(replaced.status_code, 200)
            self.assertEqual(replaced.json()["image_url"], second_url)

            removed = self.client.put(
                f"/api/admin/categories/{cat_id}",
                json={"name": "Tile Sheet", "slug": "tile-sheet", "image_url": None, "display_order": 1, "is_active": True},
            )
            self.assertEqual(removed.status_code, 200)
            self.assertIsNone(removed.json()["image_url"])
        finally:
            app.dependency_overrides.pop(get_admin_profile, None)
            app.dependency_overrides.pop(public_database, None)

        self.assertEqual([p["image_url"] for p in saved_params], [first_url, second_url, None])

    def test_indian_pin_validation(self) -> None:
        self.assertEqual(normalize_pin_code("625701"), "625701")
        with self.assertRaises(ValueError):
            normalize_pin_code("025701")
        with self.assertRaises(ValueError):
            normalize_pin_code("62570")

    def test_canonical_options_signature(self) -> None:
        opts1, sig1 = canonical_options({"Colour": "Royal Blue", "Thickness": "0.45mm"})
        opts2, sig2 = canonical_options({"thickness": "0.45mm", "colour": "Royal Blue"})
        self.assertEqual(opts1, opts2)
        self.assertEqual(sig1, sig2)

    def test_decimal_totals_calculation(self) -> None:
        config = {
            **DEFAULT_BUSINESS_CONFIG,
            "tax_enabled": True,
            "tax_rate_percent": Decimal("18.00"),
            "delivery_enabled": True,
            "delivery_charge": Decimal("250.00"),
            "free_delivery_threshold": Decimal("10000.00"),
            "serviceable_pincodes": "625*",
            "discount_enabled": True,
            "discount_percent": Decimal("10.00"),
        }
        items = [{"unit_price": Decimal("500.00"), "quantity": 3}]
        totals = compute_order_totals(items, config, "standard_delivery", "625701")
        # Subtotal 1500, 10% discount = 150 -> taxable = 1350
        # Delivery = 250, Tax 18% of 1350 = 243 -> Total = 1350 + 250 + 243 = 1843
        self.assertEqual(totals["subtotal"], Decimal("1500.00"))
        self.assertEqual(totals["discount_amount"], Decimal("150.00"))
        self.assertEqual(totals["delivery_charge"], Decimal("250.00"))
        self.assertEqual(totals["tax_amount"], Decimal("243.00"))
        self.assertEqual(totals["total_amount"], Decimal("1843.00"))

    def test_free_delivery_threshold_and_unserviceable_pincode(self) -> None:
        config = {
            **DEFAULT_BUSINESS_CONFIG,
            "delivery_enabled": True,
            "delivery_charge": Decimal("300.00"),
            "free_delivery_threshold": Decimal("5000.00"),
            "serviceable_pincodes": "625701,625001",
        }
        items = [{"unit_price": Decimal("2500.00"), "quantity": 2}]
        totals = compute_order_totals(items, config, "standard_delivery", "625701")
        self.assertEqual(totals["delivery_charge"], Decimal("0.00"))
        with self.assertRaises(ValueError):
            compute_order_totals(items, config, "standard_delivery", "600001")

    def test_payment_options_never_active_without_gateway_credentials(self) -> None:
        config = {
            **DEFAULT_BUSINESS_CONFIG,
            "online_card_enabled": True,
            "upi_enabled": True,
            "cod_enabled": True,
            "cod_max_amount": Decimal("5000.00"),
        }
        with (
            patch("app.main.settings.razorpay_key_id", ""),
            patch("app.main.settings.razorpay_key_secret", ""),
        ):
            opts = {o["id"]: o for o in build_payment_options(config, Decimal("6000.00"))}
        self.assertFalse(opts["razorpay_debit_card"]["configured"])
        self.assertFalse(opts["razorpay_debit_card"]["eligible"])
        self.assertEqual(opts["razorpay_debit_card"]["status_label"], "Not Configured")
        self.assertFalse(opts["razorpay_credit_card"]["configured"])
        self.assertFalse(opts["razorpay_upi"]["configured"])
        self.assertFalse(opts["pay_at_shop"]["configured"])
        self.assertFalse(opts["cod"]["eligible"])

    def test_customer_cancel_rules(self) -> None:
        self.assertTrue(can_customer_cancel("pending_confirmation", "ready_for_dispatch"))
        self.assertTrue(can_customer_cancel("ready_for_dispatch", "ready_for_dispatch"))
        self.assertFalse(can_customer_cancel("shipped", "ready_for_dispatch"))
        self.assertFalse(can_customer_cancel("delivered", "ready_for_dispatch"))
        self.assertFalse(can_customer_cancel("cancelled", "ready_for_dispatch"))

    def test_guest_checkout_and_order_routes_enforce_validation_and_tokens(self) -> None:
        # Guest checkout does not require login (422 validation when empty, not 401)
        resp_orders = self.client.post("/api/orders", json={})
        self.assertEqual(resp_orders.status_code, 422)

        # Guest order detail requires an unpredictable token (403/422 without valid token)
        resp_detail = self.client.get("/api/guest/orders/00000000-0000-0000-0000-000000000001")
        self.assertEqual(resp_detail.status_code, 422)
        resp_detail_short = self.client.get("/api/guest/orders/00000000-0000-0000-0000-000000000001?token=short")
        self.assertEqual(resp_detail_short.status_code, 422)

        # Private customer account routes remain protected
        for method, path in (
            ("GET", "/api/customer/me"),
            ("GET", "/api/customer/addresses"),
            ("GET", "/api/cart"),
            ("GET", "/api/customer/orders"),
        ):
            resp = self.client.request(method, path, json={})
            self.assertEqual(resp.status_code, 401, f"{method} {path} should require auth")

    def test_admin_ecommerce_routes_require_authentication(self) -> None:
        for method, path in (
            ("GET", "/api/admin/payments"),
            ("GET", "/api/admin/orders/00000000-0000-0000-0000-000000000001"),
            ("POST", "/api/admin/orders/00000000-0000-0000-0000-000000000001/cod-collect"),
            ("PATCH", "/api/admin/orders/00000000-0000-0000-0000-000000000001/status"),
            ("POST", "/api/admin/quotations/00000000-0000-0000-0000-000000000020/convert-to-order"),
        ):
            resp = self.client.request(method, path, json={})
            self.assertEqual(resp.status_code, 401, f"{method} {path} should require admin auth")

    def _post_quotation_conversion(self, database):
        overrides = {
            get_admin_profile: lambda: {
                "id": "00000000-0000-0000-0000-000000000023",
                "role": "admin",
            },
            public_database: lambda: database,
        }
        with patch.dict(app.dependency_overrides, overrides):
            return self.client.post(
                "/api/admin/quotations/00000000-0000-0000-0000-000000000020/convert-to-order",
            )

    def test_approved_quotation_conversion_copies_customer_amounts_items_without_checkout_side_effects(self) -> None:
        database = FakeQuotationConversionDatabase()

        response = self._post_quotation_conversion(database)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["already_converted"])
        self.assertEqual(payload["order"]["quotation_id"], database.quotation["id"])
        self.assertEqual(payload["order"]["quotation_number"], database.quotation["quotation_number"])
        self.assertEqual(payload["order"]["status"], "pending_confirmation")
        self.assertEqual(len(database.orders), 1)
        self.assertEqual(database.orders[0]["customer_id"], database.quotation["customer_id"])
        self.assertEqual(database.orders[0]["payment_status"], "pending")
        self.assertEqual(database.orders[0]["payment_method"], "enquiry")
        self.assertEqual(database.created_order_params["subtotal"], Decimal("200.00"))
        self.assertEqual(database.created_order_params["tax_amount"], Decimal("5.00"))
        self.assertEqual(database.created_order_params["discount_amount"], Decimal("10.00"))
        self.assertEqual(database.created_order_params["total_amount"], Decimal("195.00"))
        self.assertEqual(
            database.created_order_params["idempotency_key"],
            f"quotation:{database.quotation['id']}",
        )
        self.assertEqual(len(database.order_items), 1)
        copied_item = database.order_items[0]
        self.assertEqual(copied_item["product_id"], database.quotation_items[0]["product_id"])
        self.assertEqual(copied_item["product_name"], "AC Sheet")
        self.assertEqual(copied_item["quantity"], Decimal("2"))
        self.assertEqual(copied_item["unit_price"], Decimal("100.00"))
        self.assertEqual(copied_item["total_price"], Decimal("200.00"))
        self.assertEqual(database.status_history[0]["actor_type"], "admin")
        self.assertTrue(any("for update of q" in query for query in database.statements))
        self.assertFalse(any("insert into public.payments" in query for query in database.statements))
        self.assertFalse(any("inventory_movements" in query for query in database.statements))
        self.assertFalse(any("from public.products" in query for query in database.statements))

    def test_quotation_conversion_rejects_nonapproved_and_missing_quotations(self) -> None:
        pending_database = FakeQuotationConversionDatabase(status="pending")
        pending_response = self._post_quotation_conversion(pending_database)
        self.assertEqual(pending_response.status_code, 409)
        self.assertEqual(pending_database.orders, [])

        missing_database = FakeQuotationConversionDatabase(include_quotation=False)
        missing_response = self._post_quotation_conversion(missing_database)
        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(missing_database.orders, [])

    def test_quotation_conversion_returns_existing_order_without_duplicates(self) -> None:
        database = FakeQuotationConversionDatabase()

        first_response = self._post_quotation_conversion(database)
        second_response = self._post_quotation_conversion(database)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertFalse(first_response.json()["already_converted"])
        self.assertTrue(second_response.json()["already_converted"])
        self.assertEqual(
            first_response.json()["order"]["id"],
            second_response.json()["order"]["id"],
        )
        self.assertEqual(len(database.orders), 1)
        self.assertEqual(len(database.order_items), 1)

    def test_concurrent_quotation_conversion_is_serialized_and_idempotent(self) -> None:
        database = FakeQuotationConversionDatabase()
        admin = {"id": "00000000-0000-0000-0000-000000000023", "role": "admin"}
        quotation_id = uuid.UUID("00000000-0000-0000-0000-000000000020")

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda _: convert_quotation_to_order(quotation_id, database, admin),
                range(2),
            ))

        self.assertEqual(sorted(result["already_converted"] for result in results), [False, True])
        self.assertEqual(results[0]["order"]["id"], results[1]["order"]["id"])
        self.assertEqual(len(database.orders), 1)
        self.assertEqual(len(database.order_items), 1)

    def test_admin_lists_expose_the_order_and_quotation_link(self) -> None:
        order = {
            "id": "00000000-0000-0000-0000-000000000024",
            "order_number": "ORD-20261228-A1B2C3D4",
            "order_date": "2026-12-28",
            "subtotal": Decimal("200.00"),
            "delivery_charge": Decimal("0.00"),
            "tax_amount": Decimal("5.00"),
            "discount_amount": Decimal("10.00"),
            "total_amount": Decimal("195.00"),
            "status": "pending_confirmation",
            "payment_status": "pending",
            "payment_method": "enquiry",
            "delivery_method": None,
            "notes": "Confirm delivery access.",
            "created_at": "2026-12-28T00:00:00Z",
            "quotation_id": "00000000-0000-0000-0000-000000000020",
            "quotation_number": "RV-20261228-9BD4167F",
            "customer_id": "00000000-0000-0000-0000-000000000021",
            "full_name": "Test Customer",
            "phone": "9876543210",
        }
        quotation = {
            "id": "00000000-0000-0000-0000-000000000020",
            "quotation_number": "RV-20261228-9BD4167F",
            "quotation_date": "2026-12-28",
            "valid_until": None,
            "subtotal": Decimal("200.00"),
            "discount": Decimal("10.00"),
            "tax": Decimal("5.00"),
            "total_amount": Decimal("195.00"),
            "status": "approved",
            "notes": "Confirm delivery access.",
            "full_name": "Test Customer",
            "phone": "9876543210",
            "linked_order_number": order["order_number"],
        }
        statements = []

        def handler(sql, _params):
            statements.append(sql.lower())
            if "from public.quotations q" in sql.lower():
                return FakeResult([quotation])
            if "from public.orders o" in sql.lower():
                return FakeResult([order])
            raise AssertionError(f"Unexpected admin list query: {sql}")

        overrides = {
            get_admin_profile: lambda: {"id": "00000000-0000-0000-0000-000000000023", "role": "admin"},
            public_database: lambda: FakeEngine(handler),
        }
        with patch.dict(app.dependency_overrides, overrides):
            orders_response = self.client.get("/api/admin/orders")
            quotations_response = self.client.get("/api/admin/quotations")

        self.assertEqual(orders_response.status_code, 200)
        self.assertEqual(
            orders_response.json()[0]["quotation_number"],
            "RV-20261228-9BD4167F",
        )
        self.assertEqual(quotations_response.status_code, 200)
        self.assertEqual(
            quotations_response.json()[0]["linked_order_number"],
            order["order_number"],
        )
        self.assertTrue(any("left join public.quotations q" in sql for sql in statements))
        self.assertTrue(any("left join lateral" in sql for sql in statements))

    def test_checkout_config_and_public_business_info_require_database(self) -> None:
        with patch("app.main.engine", None):
            pub = self.client.get("/api/business/public")
            cfg = self.client.get("/api/checkout/config")
        self.assertEqual(pub.status_code, 503)
        self.assertEqual(cfg.status_code, 503)

    def test_razorpay_webhook_rejects_invalid_signature(self) -> None:
        payload = json.dumps({"event": "payment.captured"}).encode("utf-8")
        with patch("app.main.settings.razorpay_webhook_secret", "webhook-secret-test"):
            resp = self.client.post(
                "/api/payments/razorpay/webhook",
                content=payload,
                headers={"X-Razorpay-Signature": "invalid-sig"},
            )
        self.assertEqual(resp.status_code, 400)

    def test_admin_cannot_manually_mark_online_order_as_paid(self) -> None:
        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def get(self, *args, **kwargs):
                class R:
                    status_code = 200

                    def json(self):
                        return {"id": "00000000-0000-0000-0000-000000000010", "app_metadata": {}}

                return R()

        protected_methods = (
            "razorpay_card",
            "razorpay_upi",
            "razorpay_debit_card",
            "razorpay_credit_card",
            "online_card",
            "upi",
        )

        for payment_method in protected_methods:
            with self.subTest(payment_method=payment_method):
                def handler(sql, params, method=payment_method):
                    if "from public.admin_profiles" in sql:
                        return FakeResult([{
                            "id": "00000000-0000-0000-0000-000000000010",
                            "full_name": "Marimuthu",
                            "email": "owner@example.com",
                            "role": "owner",
                            "is_active": True,
                        }])
                    if "from public.orders" in sql and "for update" in sql:
                        return FakeResult([{
                            "id": "00000000-0000-0000-0000-000000000001",
                            "order_number": "ORD-20261221-1234",
                            "status": "pending_confirmation",
                            "payment_status": "pending",
                            "payment_method": method,
                        }])
                    if "from public.payments" in sql:
                        return FakeResult(scalar=False)
                    return FakeResult()

                with (
                    patch("app.main.settings.supabase_url", "https://example.invalid"),
                    patch("app.main.settings.supabase_anon_key", "test-only"),
                    patch("app.main.httpx.AsyncClient", return_value=FakeClient()),
                    patch("app.main.engine", FakeEngine(handler)),
                ):
                    resp = self.client.patch(
                        "/api/admin/orders/00000000-0000-0000-0000-000000000001/status",
                        headers={"Authorization": "Bearer test-token"},
                        json={"status": "confirmed", "payment_status": "paid"},
                    )
                self.assertEqual(resp.status_code, 422)
                self.assertIn("verified payment gateway transaction", resp.json()["detail"])

    def test_paginated_products_without_db_reports_database_unavailable(self) -> None:
        with patch("app.main.engine", None):
            resp = self.client.get("/api/products?paginated=true&page=1&page_size=12")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["detail"], "Database integration pending.")

    def test_product_detail_types_nullable_category_parameter_and_returns_images_and_related(self) -> None:
        product_id = "00000000-0000-0000-0000-000000000001"
        category_id = "00000000-0000-0000-0000-000000000002"
        product = {
            "id": product_id,
            "category_id": category_id,
            "product_name": "AC Sheet",
            "category_name": "AC Roofing Sheet",
            "category_slug": "ac-roofing-sheet",
        }
        image = {
            "id": "00000000-0000-0000-0000-000000000003",
            "image_url": "/uploads/ac-sheet-detail.jpg",
        }
        related_product = {
            "id": "00000000-0000-0000-0000-000000000004",
            "product_name": "Related AC Sheet",
            "category_name": "AC Roofing Sheet",
        }
        connection = FakeProductDetailConnection(product, [image], [related_product])

        # Confirm the fake database reproduces PostgreSQL's original 42P08 condition.
        with self.assertRaises(ProgrammingError) as raised:
            connection.execute(
                "select :category_id is null",
                {"category_id": None},
            )
        self.assertEqual(raised.exception.orig.sqlstate, "42P08")

        with patch("app.main.engine", FakeProductDetailEngine(connection)):
            response = self.client.get(f"/api/products/{product_id}")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["category_id"], category_id)
        self.assertEqual(body["category_name"], "AC Roofing Sheet")
        self.assertEqual(body["images"], [image])
        self.assertEqual(body["related_products"], [related_product])
        related_query = next(
            query.lower()
            for query, _ in connection.statements
            if "p.id <> cast(:product_id as uuid)" in query.lower()
        )
        self.assertIn("cast(:category_id as uuid) is null", related_query)
        self.assertNotIn("and (:category_id is null", related_query)

    def test_product_detail_with_nullable_category_returns_images_and_unfiltered_related_products(self) -> None:
        product_id = "00000000-0000-0000-0000-000000000011"
        product = {
            "id": product_id,
            "category_id": None,
            "product_name": "Uncategorized Sheet",
            "category_name": None,
            "category_slug": None,
        }
        related_product = {
            "id": "00000000-0000-0000-0000-000000000012",
            "product_name": "Related Sheet",
            "category_name": "Different Category",
        }
        connection = FakeProductDetailConnection(product, [], [related_product])

        with patch("app.main.engine", FakeProductDetailEngine(connection)):
            response = self.client.get(f"/api/products/{product_id}")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIsNone(body["category_id"])
        self.assertEqual(body["images"], [])
        self.assertEqual(body["related_products"], [related_product])
        self.assertIsNone(connection.related_params["category_id"])
        self.assertEqual(connection.related_params["product_id"], product_id)
        self.assertTrue(
            any(
                "cast(:category_id as uuid) is null" in query
                for query, _ in connection.statements
                if "p.id <> cast(:product_id as uuid)" in query
            )
        )

    def test_public_quotation_customer_lookup_types_nullable_email_and_preserves_matching(self) -> None:
        product_id = "00000000-0000-0000-0000-000000000030"
        customer = {
            "id": "00000000-0000-0000-0000-000000000031",
            "phone": "9876543210",
            "email": "buyer@example.com",
        }
        legacy_query = """
            select id::text
            from public.customers
            where phone = :phone
               or (:email is not null and email = :email)
            order by created_at
            limit 1
        """
        corrected_fragment = "or (cast(:email as text) is not null and email = :email)"
        cases = (
            {
                "name": "email omitted, existing customer matched by phone",
                "phone": customer["phone"],
                "email": None,
            },
            {
                "name": "existing customer matched by email",
                "phone": "9123456780",
                "email": customer["email"],
            },
        )

        for case in cases:
            with self.subTest(case["name"]):
                connection = FakePublicQuotationConnection(customer)
                legacy_params = {"phone": case["phone"], "email": case["email"]}
                with self.assertRaises(ProgrammingError) as raised:
                    connection.execute(legacy_query, legacy_params)
                self.assertEqual(raised.exception.orig.sqlstate, "42P08")

                payload = {
                    "full_name": "Quotation Customer",
                    "phone": case["phone"],
                    "email": case["email"],
                    "items": [{"product_id": product_id, "quantity": 1}],
                }
                with patch("app.main.engine", FakePublicQuotationEngine(connection)):
                    response = self.client.post("/api/quotations", json=payload)

                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["status"], "pending")
                self.assertIn("where phone = :phone", connection.customer_lookup_query)
                self.assertIn(corrected_fragment, connection.customer_lookup_query)
                self.assertIn("order by created_at", connection.customer_lookup_query)
                self.assertIn("limit 1", connection.customer_lookup_query)
                self.assertEqual(connection.customer_lookup_params["phone"], case["phone"])
                self.assertEqual(connection.customer_lookup_params["email"], case["email"])
                self.assertTrue(
                    any(
                        query.lstrip().startswith("update public.customers")
                        for query, _ in connection.statements
                    )
                )

    def test_public_products_types_optional_postgres_parameters(self) -> None:
        class PostgreSQLParameterTypingConnection:
            def __init__(self) -> None:
                self.statements: list[str] = []

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def execute(self, statement, params=None):
                query = str(statement)
                normalized_query = query.lower()
                if ":search is null" in normalized_query or ":brand is null" in normalized_query:
                    raise ProgrammingError(
                        query,
                        params,
                        AmbiguousParameter("could not determine data type of parameter"),
                    )

                self.statements.append(query)
                if "select count(*)" in normalized_query:
                    return FakeResult(scalar=13)
                return FakeResult(rows=[{"id": "product-1", "product_name": "Tata Profile"}])

        class PostgreSQLParameterTypingEngine:
            def __init__(self) -> None:
                self.connection = PostgreSQLParameterTypingConnection()

            def connect(self):
                return self.connection

        # Model PostgreSQL's reported SQLSTATE for the legacy, untyped IS NULL
        # pattern so the regression fails if that pattern returns to the route.
        legacy_connection = PostgreSQLParameterTypingConnection()
        with self.assertRaises(ProgrammingError) as raised:
            legacy_connection.execute("select :search is null", {"search": None})
        self.assertEqual(raised.exception.orig.sqlstate, "42P08")

        engine = PostgreSQLParameterTypingEngine()
        with patch("app.main.engine", engine):
            response = self.client.get(
                "/api/products?paginated=true&page=2&page_size=5"
                "&category=puf-roofing-panels"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "items": [{"id": "product-1", "product_name": "Tata Profile"}],
                "total": 13,
                "page": 2,
                "page_size": 5,
                "total_pages": 3,
            },
        )
        self.assertEqual(len(engine.connection.statements), 2)
        count_query, products_query = (
            statement.lower() for statement in engine.connection.statements
        )
        for query in (count_query, products_query):
            self.assertIn("cast(:search as text) is null", query)
            self.assertIn("lower(cast(:brand as text))", query)
            self.assertIn("any(cast(:category_slugs as text[]))", query)
            self.assertIn("cast(:clean_category as text)", query)
        self.assertIn(
            "limit cast(:limit as bigint) offset cast(:offset as bigint)",
            products_query,
        )

    def test_public_product_invalid_uuid_returns_404(self) -> None:
        with patch("app.main.engine", FakeProductDetailEngine(FakeProductDetailConnection({}, [], []))):
            response = self.client.get("/api/products/not-a-uuid")
        self.assertEqual(response.status_code, 404)

    def test_inventory_movement_validation_and_zero_adjustment(self) -> None:
        from app.main import get_admin_profile as main_admin_profile
        from app.core.runtime import get_admin_profile as rt_admin_profile

        admin = {"id": "11111111-1111-1111-1111-111111111111", "role": "owner", "full_name": "Owner", "is_active": True}

        class FakeInvConn:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def execute(self, statement, params=None):
                q = " ".join(str(statement).split()).lower()
                if "select id::text, stock_quantity from public.products" in q:
                    return FakeResult(rows=[{"id": params["id"], "stock_quantity": 10}])
                if "insert into public.inventory_movements" in q:
                    return FakeResult(rows=[{
                        "id": "mov-1",
                        "product_id": params["product_id"],
                        "movement_type": params["movement_type"],
                        "quantity": params["quantity"],
                        "previous_quantity": params["previous_quantity"],
                        "new_quantity": params["new_quantity"],
                        "reason": params["reason"],
                        "created_at": "2026-12-29T10:00:00Z",
                    }])
                if "information_schema.triggers" in q:
                    return FakeResult(scalar=False)
                if "update public.products" in q:
                    return FakeResult()
                raise AssertionError(f"Unexpected query: {q}")

        class FakeInvEngine:
            def begin(self):
                return FakeInvConn()

        app.dependency_overrides[main_admin_profile] = lambda: admin
        app.dependency_overrides[rt_admin_profile] = lambda: admin
        try:
            with patch("app.main.engine", FakeInvEngine()):
                bad_in = self.client.post(
                    "/api/admin/inventory/movements",
                    json={
                        "product_id": "22222222-2222-2222-2222-222222222222",
                        "movement_type": "stock_in",
                        "quantity": 0,
                        "reason": "invalid zero",
                    },
                )
                self.assertEqual(bad_in.status_code, 422)

                bad_uuid = self.client.post(
                    "/api/admin/inventory/movements",
                    json={
                        "product_id": "not-a-uuid",
                        "movement_type": "adjustment",
                        "quantity": 0,
                        "reason": "invalid id",
                    },
                )
                self.assertEqual(bad_uuid.status_code, 422)

                adj_zero = self.client.post(
                    "/api/admin/inventory/movements",
                    json={
                        "product_id": "22222222-2222-2222-2222-222222222222",
                        "movement_type": "adjustment",
                        "quantity": 0,
                        "reason": "out of stock audit",
                    },
                )
                self.assertEqual(adj_zero.status_code, 200, adj_zero.text)
                self.assertEqual(adj_zero.json()["new_quantity"], 0)
        finally:
            app.dependency_overrides.clear()

    def test_admin_order_status_blocks_reopening_cancelled_and_cancelling_delivered(self) -> None:
        from app.main import get_admin_profile as main_admin_profile
        from app.core.runtime import get_admin_profile as rt_admin_profile

        admin = {"id": "11111111-1111-1111-1111-111111111111", "role": "owner", "full_name": "Owner", "is_active": True}

        class FakeOrderConn:
            def __init__(self, current_status: str) -> None:
                self.current_status = current_status

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def execute(self, statement, params=None):
                q = " ".join(str(statement).split()).lower()
                if "from public.orders" in q and "for update" in q:
                    return FakeResult(rows=[{
                        "id": params["oid"],
                        "order_number": "ORD-TEST-1",
                        "status": self.current_status,
                        "payment_status": "pending",
                        "payment_method": "cod",
                    }])
                raise AssertionError(f"Unexpected query: {q}")

        class FakeOrderEngine:
            def __init__(self, current_status: str) -> None:
                self.current_status = current_status

            def begin(self):
                return FakeOrderConn(self.current_status)

        app.dependency_overrides[main_admin_profile] = lambda: admin
        app.dependency_overrides[rt_admin_profile] = lambda: admin
        try:
            with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=FakeOrderEngine("cancelled")):
                reopen = self.client.patch(
                    "/api/admin/orders/33333333-3333-3333-3333-333333333333/status",
                    json={"status": "confirmed"},
                )
                self.assertEqual(reopen.status_code, 409)

            with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=FakeOrderEngine("delivered")):
                cancel_del = self.client.patch(
                    "/api/admin/orders/33333333-3333-3333-3333-333333333333/status",
                    json={"status": "cancelled"},
                )
                self.assertEqual(cancel_del.status_code, 409)
        finally:
            app.dependency_overrides.clear()


class CodCollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def _override_admin(self) -> dict[str, Any]:
        from app.main import get_admin_profile as main_admin_profile
        from app.core.runtime import get_admin_profile as rt_admin_profile

        admin = {
            "id": "11111111-1111-1111-1111-111111111111",
            "role": "owner",
            "full_name": "Test Owner",
            "is_active": True,
        }
        app.dependency_overrides[main_admin_profile] = lambda: admin
        app.dependency_overrides[rt_admin_profile] = lambda: admin
        return admin

    @staticmethod
    def _make_db(
        *,
        payment_method: str = "cod",
        order_status: str = "delivered",
        payment_status: str = "pending",
        total_amount: str = "1500.00",
        has_payment_row: bool = True,
        payment_row_status: str = "pending",
    ):
        state = {
            "order": {
                "id": "22222222-2222-2222-2222-222222222222",
                "order_number": "ORD-20261229-COD01",
                "payment_method": payment_method,
                "payment_status": payment_status,
                "status": order_status,
                "total_amount": total_amount,
            },
            "payment": (
                {
                    "id": "33333333-3333-3333-3333-333333333333",
                    "order_id": "22222222-2222-2222-2222-222222222222",
                    "provider": "cod" if payment_method == "cod" else "manual",
                    "payment_method": payment_method if payment_method in {"cod", "pay_at_shop"} else "upi",
                    "amount": total_amount,
                    "status": payment_row_status,
                    "collected_by": None,
                    "collected_at": None,
                    "metadata": {"existing_key": "keep"},
                }
                if has_payment_row
                else None
            ),
            "history": [],
        }

        class FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def execute(self, statement, params=None):
                import json as _json

                q = " ".join(str(statement).split()).lower()
                p = params or {}
                if "from public.orders" in q and "for update" in q:
                    return FakeResult(rows=[dict(state["order"])])
                if "from public.payments" in q and "for update" in q:
                    pay = state["payment"]
                    if pay and pay["provider"] in {"cod", "manual"} and pay["payment_method"] in {"cod", "pay_at_shop"}:
                        return FakeResult(rows=[dict(pay)])
                    return FakeResult(rows=[])
                if "update public.payments" in q:
                    pay = state["payment"]
                    if pay is None or pay["status"] == "paid":
                        return FakeResult(rows=[])
                    pay["status"] = "paid"
                    pay["collected_by"] = p["aid"]
                    pay["collected_at"] = "2026-12-29T13:10:00Z"
                    pay["metadata"] = {**pay["metadata"], **_json.loads(p["meta"])}
                    return FakeResult(rows=[{"id": pay["id"], "collected_at": pay["collected_at"]}])
                if "update public.orders set payment_status = 'paid'" in q:
                    state["order"]["payment_status"] = "paid"
                    return FakeResult(rows=[dict(state["order"])])
                if "update public.orders set status = :status" in q:
                    state["order"]["status"] = p["status"]
                    state["order"]["payment_status"] = p["payment_status"]
                    return FakeResult(rows=[dict(state["order"])])
                if "insert into public.order_status_history" in q:
                    state["history"].append(dict(p))
                    return FakeResult(rows=[])
                raise AssertionError(f"Unexpected query: {q}")

        class FakeDb:
            def begin(self):
                return FakeConn()

            def connect(self):
                return FakeConn()

        return FakeDb(), state

    def test_cod_collection_requires_admin_auth(self) -> None:
        resp = self.client.post(
            "/api/admin/orders/22222222-2222-2222-2222-222222222222/cod-collect",
            json={"amount_collected": 1500.0},
        )
        self.assertEqual(resp.status_code, 401)

    def test_cod_collection_success_and_duplicate_rejected(self) -> None:
        admin = self._override_admin()
        db, state = self._make_db()
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db):
            ok = self.client.post(
                f"/api/admin/orders/{state['order']['id']}/cod-collect",
                json={
                    "amount_collected": 1500.0,
                    "collection_method": "cash_on_delivery",
                    "note": "Cash handed over at gate",
                },
            )
            self.assertEqual(ok.status_code, 200, ok.text)
            body = ok.json()
            self.assertEqual(body["status"], "collected")
            self.assertEqual(body["payment_status"], "paid")
            self.assertEqual(body["amount_collected"], 1500.0)
            self.assertEqual(body["collection_method"], "cash_on_delivery")
            self.assertEqual(body["collected_by"], admin["id"])
            self.assertEqual(body["collected_by_name"], "Test Owner")
            self.assertIsNotNone(body["collected_at"])
            self.assertEqual(state["order"]["payment_status"], "paid")
            self.assertEqual(state["payment"]["status"], "paid")
            self.assertEqual(state["payment"]["metadata"]["existing_key"], "keep")
            self.assertEqual(state["payment"]["metadata"]["collection_note"], "Cash handed over at gate")
            self.assertEqual(len(state["history"]), 1)
            self.assertIn("1,500.00", state["history"][0]["note"])

            dup = self.client.post(
                f"/api/admin/orders/{state['order']['id']}/cod-collect",
                json={"amount_collected": 1500.0},
            )
            self.assertEqual(dup.status_code, 409)

    def test_cod_collection_rejects_wrong_amount(self) -> None:
        self._override_admin()
        db, state = self._make_db(total_amount="1500.00")
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db):
            for bad_amount in (0, 1499.99, 1500.01):
                resp = self.client.post(
                    f"/api/admin/orders/{state['order']['id']}/cod-collect",
                    json={"amount_collected": bad_amount},
                )
                self.assertEqual(resp.status_code, 422, f"amount={bad_amount}: {resp.text}")
        self.assertEqual(state["order"]["payment_status"], "pending")
        self.assertEqual(state["payment"]["status"], "pending")

    def test_cod_collection_rejects_non_cod_cancelled_and_missing_payment(self) -> None:
        self._override_admin()

        for method in ("razorpay_card", "razorpay_upi", "manual_upi"):
            db, state = self._make_db(payment_method=method)
            with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db):
                resp = self.client.post(
                    f"/api/admin/orders/{state['order']['id']}/cod-collect",
                    json={"amount_collected": 1500.0},
                )
                self.assertEqual(resp.status_code, 422, f"method={method}")

        db_cancel, state_cancel = self._make_db(order_status="cancelled")
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db_cancel):
            resp = self.client.post(
                f"/api/admin/orders/{state_cancel['order']['id']}/cod-collect",
                json={"amount_collected": 1500.0},
            )
            self.assertEqual(resp.status_code, 409)

        db_missing, state_missing = self._make_db(has_payment_row=False)
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db_missing):
            resp = self.client.post(
                f"/api/admin/orders/{state_missing['order']['id']}/cod-collect",
                json={"amount_collected": 1500.0},
            )
            self.assertEqual(resp.status_code, 409)
            self.assertEqual(state_missing["order"]["payment_status"], "pending")

    def test_delivered_status_alone_never_marks_cod_paid_and_bypass_blocked(self) -> None:
        self._override_admin()
        db, state = self._make_db(order_status="out_for_delivery", payment_status="pending")
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db):
            delivered = self.client.patch(
                f"/api/admin/orders/{state['order']['id']}/status",
                json={"status": "delivered"},
            )
            self.assertEqual(delivered.status_code, 200, delivered.text)
            self.assertEqual(state["order"]["status"], "delivered")
            self.assertEqual(state["order"]["payment_status"], "pending")

            bypass = self.client.patch(
                f"/api/admin/orders/{state['order']['id']}/status",
                json={"status": "delivered", "payment_status": "paid"},
            )
            self.assertEqual(bypass.status_code, 422)
            self.assertEqual(state["order"]["payment_status"], "pending")


if __name__ == "__main__":
    unittest.main()
