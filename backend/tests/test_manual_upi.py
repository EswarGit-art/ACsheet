import base64
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.runtime import get_admin_profile as runtime_admin_profile
from app.main import app, get_admin_profile as main_admin_profile, public_database


class FakeResult:
    def __init__(self, rows=None):
        self.rows = rows or []

    def mappings(self):
        return self

    def first(self):
        return self.rows[0] if self.rows else None


class FakeSettingsConnection:
    def __init__(self, database):
        self.database = database

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split()).lower()
        values = params or {}
        if "select id::text from public.business_settings" in query:
            if self.database.row is None:
                return FakeResult()
            return FakeResult([{"id": self.database.row["id"]}])
        if "insert into public.business_settings" in query:
            self.database.row = {**values, "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"}
            return FakeResult([dict(self.database.row)])
        if "update public.business_settings" in query:
            self.database.row.update({key: value for key, value in values.items() if key != "settings_id"})
            return FakeResult([dict(self.database.row)])
        if "select * from public.business_settings" in query:
            return FakeResult([dict(self.database.row)] if self.database.row else [])
        raise AssertionError(f"Unexpected settings query: {query}")


class FakeSettingsDatabase:
    def __init__(self):
        self.row = None

    def connect(self):
        return FakeSettingsConnection(self)

    def begin(self):
        return FakeSettingsConnection(self)


class ManualUpiAdminApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    @staticmethod
    def _admin():
        return {
            "id": "11111111-1111-1111-1111-111111111111",
            "role": "owner",
            "full_name": "Test Owner",
            "is_active": True,
        }

    def _override_admin(self):
        app.dependency_overrides[main_admin_profile] = self._admin
        app.dependency_overrides[runtime_admin_profile] = self._admin

    @staticmethod
    def _settings_payload():
        return {
            "shop_name": "Test Roofing",
            "manual_upi_enabled": True,
            "manual_upi_qr_image_url": (
                "https://storage.example.test/storage/v1/object/public/"
                "product-images/business/payment-qr/qr.png"
            ),
            "manual_upi_id": "roofverse@upi",
            "manual_upi_mobile": "+91 98765-43210",
            "manual_upi_receiver_name": "OMKARA STEEL ROOFING",
            "manual_upi_instructions": "Pay the exact total and enter the UTR.",
        }

    def test_admin_settings_save_and_reload_manual_upi_configuration(self):
        database = FakeSettingsDatabase()
        self._override_admin()
        app.dependency_overrides[public_database] = lambda: database

        with (
            patch("app.main.settings.supabase_url", "https://storage.example.test"),
            patch("app.main.settings.supabase_storage_bucket", "product-images"),
            patch("app.main.settings.app_env", "development"),
        ):
            saved = self.client.put("/api/admin/business-settings", json=self._settings_payload())
            self.assertEqual(saved.status_code, 200)
            self.assertTrue(saved.json()["manual_upi_enabled"])
            self.assertEqual(saved.json()["manual_upi_mobile"], "9876543210")

            reloaded = self.client.get("/api/admin/business-settings")

        self.assertEqual(reloaded.status_code, 200)
        self.assertEqual(reloaded.json()["manual_upi_id"], "roofverse@upi")
        self.assertEqual(reloaded.json()["manual_upi_receiver_name"], "OMKARA STEEL ROOFING")
        self.assertEqual(reloaded.json()["manual_upi_qr_image_url"], self._settings_payload()["manual_upi_qr_image_url"])

    def test_admin_cannot_enable_manual_upi_with_incomplete_configuration(self):
        database = FakeSettingsDatabase()
        self._override_admin()
        app.dependency_overrides[public_database] = lambda: database
        payload = self._settings_payload()
        payload["manual_upi_qr_image_url"] = None

        with (
            patch("app.main.settings.supabase_url", "https://storage.example.test"),
            patch("app.main.settings.supabase_storage_bucket", "product-images"),
            patch("app.main.settings.app_env", "development"),
        ):
            response = self.client.put("/api/admin/business-settings", json=payload)

        self.assertEqual(response.status_code, 422)
        self.assertIsNone(database.row)

    def test_payment_qr_upload_validates_content_type_signature_and_size(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jkVQAAAAASUVORK5CYII="
        )
        self._override_admin()
        storage_settings = SimpleNamespace(
            supabase_url="",
            supabase_service_role_key="",
            supabase_storage_bucket="product-images",
            app_env="development",
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            upload_dir = Path(temp_dir) / "payment-qr"
            with (
                patch("app.api.admin_ecommerce_routes.get_settings", return_value=storage_settings),
                patch("app.api.admin_ecommerce_routes.LOCAL_QR_UPLOAD_DIR", upload_dir),
            ):
                valid = self.client.post(
                    "/api/admin/uploads/payment-qr",
                    files={"file": ("qr.png", png, "image/png")},
                )
                spoofed = self.client.post(
                    "/api/admin/uploads/payment-qr",
                    files={"file": ("qr.png", b"not an image", "image/png")},
                )
                oversized = self.client.post(
                    "/api/admin/uploads/payment-qr",
                    files={"file": ("qr.png", png + b"x" * (5 * 1024 * 1024), "image/png")},
                )
                self.assertEqual(valid.status_code, 200)
                self.assertEqual(valid.json()["storage_mode"], "local_backend")
                self.assertTrue((upload_dir / Path(valid.json()["url"]).name).is_file())
                self.assertEqual(spoofed.status_code, 422)
                self.assertEqual(oversized.status_code, 413)

    def test_manual_review_endpoint_requires_admin_authorization(self):
        response = self.client.post(
            "/api/admin/payments/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/manual-review",
            json={"decision": "verified"},
        )
        self.assertEqual(response.status_code, 401)

    def test_admin_order_detail_and_manual_upi_verify_reject_flow(self):
        class FakeAllResult:
            def __init__(self, rows=None):
                self.rows = rows or []

            def mappings(self):
                return self

            def first(self):
                return self.rows[0] if self.rows else None

            def all(self):
                return list(self.rows)

        class FakeOrderDb:
            def __init__(self):
                self.order = {
                    "id": "22222222-2222-2222-2222-222222222222",
                    "order_number": "ORD-20261229-UPI01",
                    "order_date": "2026-12-29",
                    "subtotal": 1000.0,
                    "delivery_charge": 0.0,
                    "tax_amount": 0.0,
                    "discount_amount": 0.0,
                    "total_amount": 1000.0,
                    "status": "pending_confirmation",
                    "payment_status": "pending",
                    "payment_method": "manual_upi",
                    "delivery_method": "store_pickup",
                    "delivery_address_snapshot": {"pickup": True},
                    "notes": None,
                    "cancellation_reason": None,
                    "cancelled_at": None,
                    "expected_delivery_date": None,
                    "delivery_info": None,
                    "created_at": "2026-12-29T10:00:00Z",
                    "updated_at": "2026-12-29T10:00:00Z",
                    "customer_id": "44444444-4444-4444-4444-444444444444",
                    "customer_name": "Test Customer",
                    "customer_phone": "9876543210",
                    "customer_email": "customer@example.test",
                }
                self.payment = {
                    "id": "33333333-3333-3333-3333-333333333333",
                    "order_id": self.order["id"],
                    "provider": "manual",
                    "payment_method": "upi",
                    "gateway_order_id": None,
                    "gateway_payment_id": None,
                    "amount": 1000.0,
                    "currency": "INR",
                    "status": "pending",
                    "refund_status": "none",
                    "refund_reference": None,
                    "collected_at": None,
                    "utr_reference": "UTR-2026-TEST01",
                    "manual_verification_status": "pending",
                    "manual_reviewed_by": None,
                    "manual_reviewed_at": None,
                    "manual_review_note": None,
                    "created_at": "2026-12-29T10:00:00Z",
                }
                self.history = []

            def connect(self):
                return FakeOrderConn(self)

            def begin(self):
                return FakeOrderConn(self)

        class FakeOrderConn:
            def __init__(self, db):
                self.db = db

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def execute(self, statement, params=None):
                q = " ".join(str(statement).split()).lower()
                p = params or {}
                if "from public.orders o join public.customers c" in q:
                    return FakeAllResult([dict(self.db.order)])
                if "from public.order_items" in q:
                    return FakeAllResult([])
                if "from public.order_status_history" in q:
                    return FakeAllResult(list(self.db.history))
                if "from public.payments p left join public.admin_profiles collector" in q:
                    return FakeAllResult([
                        {
                            **self.db.payment,
                            "collected_by": None,
                            "collected_by_name": None,
                            "metadata": {},
                        }
                    ])
                if "from public.payments p join public.orders o" in q:
                    return FakeAllResult([
                        {
                            **self.db.payment,
                            "order_number": self.db.order["order_number"],
                            "order_payment_method": self.db.order["payment_method"],
                            "payment_status": self.db.order["payment_status"],
                            "order_status": self.db.order["status"],
                        }
                    ])
                if "update public.payments" in q:
                    if self.db.payment["manual_verification_status"] != "pending":
                        return FakeAllResult([])
                    self.db.payment["manual_verification_status"] = p["decision"]
                    self.db.payment["manual_reviewed_by"] = p["admin_id"]
                    self.db.payment["manual_reviewed_at"] = "2026-12-29T11:00:00Z"
                    self.db.payment["manual_review_note"] = p["note"]
                    if p["decision"] == "verified":
                        self.db.payment["status"] = "paid"
                    return FakeAllResult([dict(self.db.payment)])
                if "update public.orders set payment_status = 'paid'" in q:
                    self.db.order["payment_status"] = "paid"
                    return FakeAllResult([dict(self.db.order)])
                if "insert into public.order_status_history" in q:
                    self.db.history.append({
                        "id": "55555555-5555-5555-5555-555555555555",
                        "status": p["status"],
                        "note": p["note"],
                        "actor_type": "admin",
                        "created_at": "2026-12-29T11:00:00Z",
                    })
                    return FakeAllResult([])
                raise AssertionError(f"Unexpected query: {q}")

        db = FakeOrderDb()
        self._override_admin()
        with patch("app.api.admin_ecommerce_routes.require_configured_engine", return_value=db):
            detail = self.client.get(f"/api/admin/orders/{db.order['id']}")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["payments"][0]["utr_reference"], "UTR-2026-TEST01")
            self.assertEqual(detail.json()["payments"][0]["manual_verification_status"], "pending")

            verified = self.client.post(
                f"/api/admin/payments/{db.payment['id']}/manual-review",
                json={"decision": "verified", "note": "Matched bank statement"},
            )
            self.assertEqual(verified.status_code, 200)
            self.assertEqual(verified.json()["manual_verification_status"], "verified")
            self.assertEqual(verified.json()["order_payment_status"], "paid")
            self.assertEqual(db.payment["manual_review_note"], "Matched bank statement")

            duplicate = self.client.post(
                f"/api/admin/payments/{db.payment['id']}/manual-review",
                json={"decision": "rejected"},
            )
            self.assertEqual(duplicate.status_code, 409)


if __name__ == "__main__":
    unittest.main()
