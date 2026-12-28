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


if __name__ == "__main__":
    unittest.main()
