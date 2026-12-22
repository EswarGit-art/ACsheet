import asyncio
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app, ai_configuration, call_ai_provider, get_admin_profile, sqlalchemy_database_url


class FakeProviderResponse:
    def __init__(self, status_code: int, payload: dict[str, object]) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, object]:
        return self._payload


class FakeAuthClient:
    def __init__(self, response: FakeProviderResponse) -> None:
        self.response = response
        self.post_count = 0
        self.last_payload: dict[str, object] | None = None
        self.last_url: str | None = None
        self.last_headers: dict[str, str] | None = None

    async def __aenter__(self) -> "FakeAuthClient":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        return None

    async def post(self, *args, **kwargs) -> FakeProviderResponse:
        self.post_count += 1
        self.last_url = args[0]
        self.last_headers = kwargs.get("headers")
        self.last_payload = kwargs.get("json")
        return self.response


class FakeTimeoutClient:
    async def __aenter__(self) -> "FakeTimeoutClient":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        return None

    async def post(self, *args, **kwargs):
        import httpx

        raise httpx.TimeoutException("test timeout")


class FakeProfileResult:
    def __init__(self, profiles: list[dict[str, object]]) -> None:
        self.profiles = profiles

    def mappings(self) -> "FakeProfileResult":
        return self

    def first(self) -> dict[str, object] | None:
        return self.profiles[0] if self.profiles else None

    def all(self) -> list[dict[str, object]]:
        return self.profiles


class FakeProfileConnection:
    def __init__(self, profiles: list[dict[str, object]]) -> None:
        self.profiles = profiles

    def __enter__(self) -> "FakeProfileConnection":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def execute(self, *args, **kwargs) -> FakeProfileResult:
        return FakeProfileResult(self.profiles)


class FakeProfileEngine:
    def __init__(self, profiles: dict[str, object] | list[dict[str, object]] | None) -> None:
        if profiles is None:
            self.profiles = []
        elif isinstance(profiles, list):
            self.profiles = profiles
        else:
            self.profiles = [profiles]

    def connect(self) -> FakeProfileConnection:
        return FakeProfileConnection(self.profiles)


class RoofverseApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_postgres_uri_uses_installed_psycopg_driver(self) -> None:
        uri = "postgresql://pooler.example.com:5432/postgres"
        normalized = sqlalchemy_database_url(uri)
        self.assertEqual(
            normalized,
            "postgresql+psycopg://pooler.example.com:5432/postgres",
        )

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "healthy"})

    def test_config_health_does_not_return_secrets(self) -> None:
        response = self.client.get("/health/config")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("database_configured", body)
        self.assertIn("supabase_auth_configured", body)
        self.assertIn("groq_configured", body)
        serialized = str(body)
        self.assertNotIn("SUPABASE_SERVICE_ROLE_KEY=", serialized)

    def test_public_catalog_pending_state(self) -> None:
        with patch("app.main.engine", None):
            categories = self.client.get("/api/categories")
            products = self.client.get("/api/products")
        self.assertEqual(categories.status_code, 200)
        self.assertEqual(categories.json(), [])
        self.assertEqual(products.status_code, 200)
        self.assertEqual(products.json(), [])

    def test_customer_enquiry_is_saved_with_product_details(self) -> None:
        captured: dict[str, object] = {}

        class EnquiryConnection:
            def __enter__(self) -> "EnquiryConnection":
                return self

            def __exit__(self, exc_type, exc_value, traceback) -> None:
                return None

            def execute(self, statement, params):
                captured.update(params)
                return FakeProfileResult([{"id": "enquiry-reference"}])

        class EnquiryEngine:
            def begin(self) -> EnquiryConnection:
                return EnquiryConnection()

        payload = {
            "full_name": "Test Customer",
            "phone": "9876543210",
            "email": "customer@example.com",
            "location": "Kalligudi",
            "message": "Product category: TATA Profile Sheets\nRequired quantity: 25 sheets\nMessage: Project enquiry",
        }
        with patch("app.main.engine", EnquiryEngine()):
            response = self.client.post("/api/enquiries", json=payload)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "received", "reference": "enquiry-reference"})
        self.assertEqual(captured["full_name"], payload["full_name"])
        self.assertEqual(captured["phone"], payload["phone"])
        self.assertEqual(captured["location"], payload["location"])
        self.assertIn("TATA Profile Sheets", str(captured["message"]))
        self.assertIn("25 sheets", str(captured["message"]))

    def test_ai_without_configuration_is_safe(self) -> None:
        response = self.client.post("/api/ai/chat", json={"message": "What is available?"})
        self.assertIn(response.status_code, {503, 502})
        self.assertNotIn("api_key", response.text.lower())

    def test_protected_admin_route_requires_token(self) -> None:
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_bootstrap_status_without_database_is_safe(self) -> None:
        with patch("app.main.engine", None):
            response = self.client.get("/api/auth/bootstrap/status")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("owner_exists", response.json())

    def test_password_change_required_blocks_admin_profile(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(
                get_admin_profile(
                    {"app_metadata": {"password_change_required": True}}
                )
            )
        self.assertEqual(raised.exception.status_code, 403)

    def test_non_groq_provider_requires_its_own_model(self) -> None:
        with (
            patch("app.main.settings.ai_provider", "openrouter"),
            patch("app.main.settings.ai_api_key", "test-only"),
            patch("app.main.settings.ai_model", ""),
        ):
            config = ai_configuration()
        self.assertEqual(config["provider"], "openrouter")
        self.assertEqual(config["model"], "")

    def test_ai_provider_timeout_returns_gateway_timeout(self) -> None:
        config = {
            "provider": "groq",
            "api_key": "test-only",
            "model": "test-model",
            "base_url": "",
        }
        with (
            patch("app.main.ai_configuration", return_value=config),
            patch("app.main.httpx.AsyncClient", return_value=FakeTimeoutClient()),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(call_ai_provider([{"role": "user", "content": "test"}]))
        self.assertEqual(raised.exception.status_code, 504)

    def test_gemini_uses_interactions_api_and_extracts_output_text(self) -> None:
        client = FakeAuthClient(
            FakeProviderResponse(200, {"output_text": "Gemini is reachable."})
        )
        config = {
            "provider": "gemini",
            "api_key": "test-key",
            "model": "gemini-helium",
            "base_url": "",
        }
        with (
            patch("app.main.ai_configuration", return_value=config),
            patch("app.main.httpx.AsyncClient", return_value=client),
        ):
            result = asyncio.run(
                call_ai_provider(
                    [
                        {"role": "system", "content": "Answer briefly."},
                        {"role": "user", "content": "Connection test"},
                    ]
                )
            )
        self.assertEqual(client.last_url, "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(client.last_headers["x-goog-api-key"], "test-key")
        self.assertEqual(client.last_headers["Api-Revision"], "2026-05-20")
        self.assertEqual(
            client.last_payload,
            {
                "model": "gemini-helium",
                "input": "User: Connection test",
                "system_instruction": "Answer briefly.",
            },
        )
        self.assertEqual(result["content"], "Gemini is reachable.")

    def test_gemini_api_error_reports_provider_message_without_key(self) -> None:
        client = FakeAuthClient(
            FakeProviderResponse(
                404,
                {"error": {"message": "Model gemini-helium was not found."}},
            )
        )
        config = {
            "provider": "gemini",
            "api_key": "test-key",
            "model": "gemini-helium",
            "base_url": "",
        }
        with (
            patch("app.main.ai_configuration", return_value=config),
            patch("app.main.httpx.AsyncClient", return_value=client),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(call_ai_provider([{"role": "user", "content": "test"}]))
        self.assertIn("404", raised.exception.detail)
        self.assertIn("Model gemini-helium was not found.", raised.exception.detail)
        self.assertNotIn("test-key", raised.exception.detail)

    def test_login_rejects_invalid_supabase_credentials(self) -> None:
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=FakeAuthClient(FakeProviderResponse(400, {}))),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": "owner@example.invalid", "password": "wrong-test-password"},
            )
        self.assertEqual(response.status_code, 401)

    def test_login_rejects_inactive_admin_profile(self) -> None:
        auth_response = FakeProviderResponse(
            200,
            {"access_token": "test-token", "user": {"id": "test-user"}},
        )
        inactive_profile = {"id": "test-user", "is_active": False, "role": "owner"}
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=FakeAuthClient(auth_response)),
            patch("app.main.engine", FakeProfileEngine(inactive_profile)),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": "owner@example.invalid", "password": "test-only-password"},
            )
        self.assertEqual(response.status_code, 403)

    def test_login_rejects_active_non_admin_profile(self) -> None:
        auth_response = FakeProviderResponse(
            200,
            {"access_token": "test-token", "user": {"id": "test-user"}},
        )
        non_admin_profile = {"id": "test-user", "is_active": True, "role": "customer"}
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=FakeAuthClient(auth_response)),
            patch("app.main.engine", FakeProfileEngine(non_admin_profile)),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": "customer@example.invalid", "password": "test-only-password"},
            )
        self.assertEqual(response.status_code, 403)

    def test_login_allows_only_active_admin_and_owner_profiles(self) -> None:
        for role in ("admin", "owner"):
            auth_response = FakeProviderResponse(
                200,
                {
                    "access_token": "test-token",
                    "refresh_token": "test-refresh-token",
                    "user": {"id": "test-user"},
                },
            )
            profile = {"id": "test-user", "is_active": True, "role": role}
            with (
                patch("app.main.settings.supabase_url", "https://example.invalid"),
                patch("app.main.settings.supabase_anon_key", "test-only"),
                patch("app.main.httpx.AsyncClient", return_value=FakeAuthClient(auth_response)),
                patch("app.main.engine", FakeProfileEngine(profile)),
            ):
                response = self.client.post(
                    "/api/auth/login",
                    json={"identifier": "owner@example.invalid", "password": "test-only-password"},
                )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["profile"]["role"], role)

    def test_login_resolves_unique_display_name_to_profile_email(self) -> None:
        auth_client = FakeAuthClient(
            FakeProviderResponse(
                200,
                {
                    "access_token": "test-token",
                    "user": {"id": "test-user"},
                },
            )
        )
        owner_profile = {
            "id": "test-user",
            "full_name": "Marimuthu",
            "email": "owner@example.invalid",
            "role": "owner",
            "is_active": True,
        }
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=auth_client),
            patch("app.main.engine", FakeProfileEngine(owner_profile)),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": " Marimuthu ", "password": "test-only-password"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            auth_client.last_payload,
            {"email": "owner@example.invalid", "password": "test-only-password"},
        )
        self.assertEqual(response.json()["profile"]["role"], "owner")

    def test_login_rejects_unknown_display_name_without_calling_supabase(self) -> None:
        auth_client = FakeAuthClient(FakeProviderResponse(200, {}))
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=auth_client),
            patch("app.main.engine", FakeProfileEngine(None)),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": "Unknown User", "password": "test-only-password"},
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid account identifier or password.")
        self.assertEqual(auth_client.post_count, 0)

    def test_login_rejects_ambiguous_display_name(self) -> None:
        matching_profiles = [
            {"id": "user-1", "full_name": "Marimuthu", "email": "one@example.invalid"},
            {"id": "user-2", "full_name": "Marimuthu", "email": "two@example.invalid"},
        ]
        auth_client = FakeAuthClient(FakeProviderResponse(200, {}))
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "test-only"),
            patch("app.main.httpx.AsyncClient", return_value=auth_client),
            patch("app.main.engine", FakeProfileEngine(matching_profiles)),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"identifier": "Marimuthu", "password": "test-only-password"},
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(auth_client.post_count, 0)

    def test_ai_status_without_configuration_is_safe(self) -> None:
        response = self.client.get("/api/admin/ai/status")
        self.assertEqual(response.status_code, 401)

    def test_password_change_requires_token(self) -> None:
        response = self.client.post(
            "/api/auth/password/change",
            json={"current_password": "unchanged", "new_password": "A-Temporary-Password-12"},
        )
        self.assertEqual(response.status_code, 401)

    def test_ai_test_without_token_is_denied(self) -> None:
        response = self.client.post("/api/admin/ai/test")
        self.assertEqual(response.status_code, 401)

    def test_brands_admin_route_requires_token(self) -> None:
        response = self.client.get("/api/admin/brands")
        self.assertEqual(response.status_code, 401)

    def test_enquiries_admin_route_requires_token(self) -> None:
        response = self.client.get("/api/admin/enquiries")
        self.assertEqual(response.status_code, 401)

    def test_enquiry_status_update_requires_token(self) -> None:
        response = self.client.patch(
            "/api/admin/enquiries/00000000-0000-0000-0000-000000000001/status",
            json={"status": "closed"},
        )
        self.assertEqual(response.status_code, 401)

    def test_session_refresh_requires_supabase_configuration(self) -> None:
        response = self.client.post(
            "/api/auth/refresh",
            json={"refresh_token": "test-only"},
        )
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
