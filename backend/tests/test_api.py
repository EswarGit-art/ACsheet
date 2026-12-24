import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from fastapi import HTTPException, Request
from psycopg.errors import InsufficientPrivilege, UndefinedColumn, UndefinedTable
from sqlalchemy.exc import ProgrammingError

from app.main import (
    app,
    ai_configuration,
    call_ai_provider,
    configured_cors_origins,
    bootstrap_owner,
    get_admin_profile,
    OwnerBootstrapRequest,
    _supabase_admin_headers,
    _supabase_service_key_format,
    sqlalchemy_exception_handler,
    sqlalchemy_database_url,
    public_database,
    optional_database,
)
from app.services.notifications import ENQUIRY_NOTIFICATION_RECIPIENT, send_customer_enquiry_email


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


class FakeBootstrapResult:
    def scalar_one(self) -> bool:
        return False


class FakeBootstrapConnection:
    def __init__(self) -> None:
        self.admin_profile_inserts = 0

    def __enter__(self) -> "FakeBootstrapConnection":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def execute(self, statement, params=None) -> FakeBootstrapResult:
        if "insert into public.admin_profiles" in str(statement).lower():
            self.admin_profile_inserts += 1
        return FakeBootstrapResult()


class FakeBootstrapEngine:
    def __init__(self) -> None:
        self.connection = FakeBootstrapConnection()

    def begin(self) -> FakeBootstrapConnection:
        return self.connection


class FakeFailingDatabaseConnection:
    def __enter__(self) -> "FakeFailingDatabaseConnection":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def execute(self, statement, params=None):
        raise ProgrammingError(
            str(statement),
            params,
            UndefinedColumn("simulated undefined column"),
        )


class FakeFailingDatabaseEngine:
    def connect(self) -> FakeFailingDatabaseConnection:
        return FakeFailingDatabaseConnection()


class FakeSchemaDiagnosticResult:
    def __init__(
        self,
        rows: list[dict[str, object]] | None = None,
        row: dict[str, object] | None = None,
        scalar: bool | None = None,
    ) -> None:
        self.rows = rows or []
        self.row = row
        self.scalar = scalar

    def mappings(self) -> "FakeSchemaDiagnosticResult":
        return self

    def all(self) -> list[dict[str, object]]:
        return self.rows

    def one(self) -> dict[str, object]:
        if self.row is None:
            raise AssertionError("Expected one metadata row.")
        return self.row

    def scalar_one(self) -> bool:
        if self.scalar is None:
            raise AssertionError("Expected one migration status value.")
        return self.scalar


class FakeSchemaDiagnosticConnection:
    def __init__(
        self,
        column_rows: list[dict[str, object]],
        ledger_metadata: dict[str, bool],
        migration_recorded: bool,
    ) -> None:
        self.column_rows = column_rows
        self.ledger_metadata = ledger_metadata
        self.migration_recorded = migration_recorded
        self.statements: list[str] = []

    def __enter__(self) -> "FakeSchemaDiagnosticConnection":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def execute(self, statement, params=None) -> FakeSchemaDiagnosticResult:
        query = str(statement)
        self.statements.append(query)
        normalized_query = query.lower()
        if "with requested(table_name, column_name)" in normalized_query:
            return FakeSchemaDiagnosticResult(rows=self.column_rows)
        if "as ledger_present" in normalized_query:
            return FakeSchemaDiagnosticResult(row=self.ledger_metadata)
        if "from supabase_migrations.schema_migrations" in normalized_query:
            return FakeSchemaDiagnosticResult(scalar=self.migration_recorded)
        raise AssertionError("Unexpected schema diagnostic query.")


class FakeSchemaDiagnosticEngine:
    def __init__(
        self,
        column_rows: list[dict[str, object]],
        ledger_metadata: dict[str, bool],
        migration_recorded: bool = False,
    ) -> None:
        self.connection = FakeSchemaDiagnosticConnection(
            column_rows,
            ledger_metadata,
            migration_recorded,
        )

    def connect(self) -> FakeSchemaDiagnosticConnection:
        return self.connection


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

    def test_database_backed_public_features_report_missing_database(self) -> None:
        with patch("app.main.engine", None):
            categories = self.client.get("/api/categories")
            products = self.client.get("/api/products")
            business = self.client.get("/api/business/public")
            checkout_config = self.client.get("/api/checkout/config")
            cart_validation = self.client.post(
                "/api/guest/cart/validate",
                json={"items": []},
            )

        for response in (categories, products, business, checkout_config, cart_validation):
            with self.subTest(path=response.request.url.path):
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["detail"], "Database integration pending.")

    def test_customer_enquiry_is_saved_with_product_details(self) -> None:
        captured: dict[str, object] = {}

        class EnquiryConnection:
            def __enter__(self) -> "EnquiryConnection":
                return self

            def __exit__(self, exc_type, exc_value, traceback) -> None:
                return None

            def execute(self, statement, params):
                query = str(statement).lower()
                if "insert into public.enquiries" in query:
                    captured.update(params)
                    return FakeProfileResult(
                        [{"id": "enquiry-reference", "created_at": datetime.now(timezone.utc)}]
                    )
                if "from public.enquiries" in query:
                    return FakeProfileResult([])
                return FakeProfileResult([])

        class EnquiryEngine:
            def begin(self) -> EnquiryConnection:
                return EnquiryConnection()

        payload = {
            "full_name": "Test Customer",
            "phone": "9876543210",
            "email": "customer@example.com",
            "location": "Kalligudi",
            "product_name": "TATA Profile Sheets",
            "quantity": "25 sheets",
            "message": "Project enquiry",
        }
        with (
            patch("app.main.engine", EnquiryEngine()),
            patch(
                "app.main.send_customer_enquiry_email",
                return_value={"email_sent": True, "email_status": "sent"},
            ) as send_email,
        ):
            response = self.client.post("/api/enquiries", json=payload)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "received")
        self.assertTrue(response.json()["email_sent"])
        self.assertEqual(captured["full_name"], payload["full_name"])
        self.assertEqual(captured["phone"], payload["phone"])
        self.assertEqual(captured["location"], payload["location"])
        self.assertIn("TATA Profile Sheets", str(captured["message"]))
        self.assertIn("25 sheets", str(captured["message"]))
        self.assertEqual(send_email.call_args.kwargs["product_name"], "TATA Profile Sheets")
        self.assertEqual(send_email.call_args.kwargs["quantity"], "25 sheets")

    def test_customer_enquiry_validation_rejects_bad_email(self) -> None:
        response = self.client.post(
            "/api/enquiries",
            json={
                "full_name": "Customer",
                "phone": "9876543210",
                "email": "invalid",
                "message": "Product enquiry",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_customer_enquiry_duplicate_does_not_send_second_email(self) -> None:
        class EnquiryConnection:
            def __enter__(self) -> "EnquiryConnection":
                return self

            def __exit__(self, exc_type, exc_value, traceback) -> None:
                return None

            def execute(self, statement, params):
                if "from public.enquiries" in str(statement).lower():
                    return FakeProfileResult(
                        [{"id": "existing-reference", "created_at": datetime.now(timezone.utc)}]
                    )
                return FakeProfileResult([])

        class EnquiryEngine:
            def begin(self) -> EnquiryConnection:
                return EnquiryConnection()

        with (
            patch("app.main.engine", EnquiryEngine()),
            patch("app.main.send_customer_enquiry_email") as send_email,
        ):
            response = self.client.post(
                "/api/enquiries",
                json={
                    "full_name": "Test Customer",
                    "phone": "9876543210",
                    "email": "customer@example.com",
                    "product_name": "UPVC Sheets",
                    "message": "Please share product details.",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "duplicate")
        send_email.assert_not_called()

    def test_customer_enquiry_email_failure_is_explicit(self) -> None:
        class EnquiryConnection:
            def __enter__(self) -> "EnquiryConnection":
                return self

            def __exit__(self, exc_type, exc_value, traceback) -> None:
                return None

            def execute(self, statement, params):
                if "from public.enquiries" in str(statement).lower():
                    return FakeProfileResult([])
                if "insert into public.enquiries" in str(statement).lower():
                    return FakeProfileResult(
                        [{"id": "saved-reference", "created_at": datetime.now(timezone.utc)}]
                    )
                return FakeProfileResult([])

        class EnquiryEngine:
            def begin(self) -> EnquiryConnection:
                return EnquiryConnection()

        with (
            patch("app.main.engine", EnquiryEngine()),
            patch(
                "app.main.send_customer_enquiry_email",
                return_value={"email_sent": False, "email_status": "SMTP unavailable"},
            ),
        ):
            response = self.client.post(
                "/api/enquiries",
                json={
                    "full_name": "Test Customer",
                    "phone": "9876543210",
                    "message": "Please share product details.",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "recorded_notification_failed")
        self.assertFalse(response.json()["email_sent"])
        self.assertEqual(response.json()["email_status"], "SMTP unavailable")

    def test_enquiry_email_uses_fixed_business_recipient_and_html_template(self) -> None:
        class FakeSMTP:
            message = None

            def __init__(self, host, port, timeout):
                self.host = host
                self.port = port
                self.timeout = timeout

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return None

            def starttls(self):
                return None

            def login(self, username, password):
                return None

            def send_message(self, message):
                self.message = message
                return {}

        smtp = FakeSMTP("smtp.example.invalid", 587, 10)
        settings = SimpleNamespace(
            smtp_host="smtp.example.invalid",
            smtp_port=587,
            smtp_user="sender@example.invalid",
            smtp_password="test-only",
            smtp_from_email="",
        )
        with (
            patch("app.services.notifications.get_settings", return_value=settings),
            patch("app.services.notifications.smtplib.SMTP", return_value=smtp),
        ):
            result = send_customer_enquiry_email(
                full_name="Test Customer",
                phone="9876543210",
                email="customer@example.com",
                product_name="Linear Profile Sheets",
                quantity="20 sheets",
                location="Kalligudi",
                message="Please share details.",
                submitted_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            )
        self.assertTrue(result["email_sent"])
        assert smtp.message is not None
        self.assertEqual(str(smtp.message["To"]), ENQUIRY_NOTIFICATION_RECIPIENT)
        self.assertIn("OMKARA STEEL ROOFING", smtp.message.get_body(preferencelist=("html",)).get_content())
        self.assertIn("Linear Profile Sheets", smtp.message.get_body(preferencelist=("html",)).get_content())

    def test_product_assistant_uses_only_selected_verified_product_facts(self) -> None:
        product = {
            "product_name": "TATA Profile Sheet",
            "category_name": "Profile Sheets",
            "brand": "TATA",
            "thickness": 0.45,
            "description": "Verified sheet description.",
        }
        provider_result = {
            "content": "This profile sheet is listed by TATA. Contact the business to confirm options.",
        }
        with (
            patch("app.main.engine", FakeProfileEngine(product)),
            patch("app.main.call_ai_provider", new=AsyncMock(return_value=provider_result)) as call_provider,
        ):
            response = self.client.post(
                "/api/ai/product-explanation",
                json={"product_id": "11111111-1111-1111-1111-111111111111"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["message"], provider_result["content"])
        message = call_provider.call_args.args[0][-1]["content"]
        self.assertIn("TATA Profile Sheet", message)
        self.assertNotIn("customer", message.lower())

    def test_development_cors_includes_local_admin_frontend_origin(self) -> None:
        origins = configured_cors_origins("development", "https://customer.example")
        self.assertIn("http://localhost:5174", origins)
        self.assertIn("https://customer.example", origins)

    def test_ai_without_configuration_is_safe(self) -> None:
        with patch(
            "app.main.ai_configuration",
            return_value={"provider": "", "api_key": "", "model": "", "base_url": ""},
        ):
            response = self.client.post("/api/ai/chat", json={"message": "What is available?"})
        self.assertIn(response.status_code, {503, 502})
        self.assertNotIn("api_key", response.text.lower())

    def test_protected_admin_route_requires_token(self) -> None:
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_schema_diagnostic_requires_authentication(self) -> None:
        response = self.client.get("/api/admin/diagnostics/schema")
        self.assertEqual(response.status_code, 401)

    def test_schema_diagnostic_rejects_forbidden_admin(self) -> None:
        def forbidden_admin() -> dict[str, object]:
            raise HTTPException(status_code=403, detail="Active administrator access required.")

        with patch.dict(
            app.dependency_overrides,
            {get_admin_profile: forbidden_admin},
        ):
            response = self.client.get("/api/admin/diagnostics/schema")

        self.assertEqual(response.status_code, 403)

    def test_schema_diagnostic_returns_column_types_and_recorded_migration(self) -> None:
        expected_columns = {
            "categories.display_order": ("integer", True),
            "brands.id": ("uuid", True),
            "enquiries.id": ("uuid", True),
            "products.sku": ("text", True),
            "products.unit": ("text", True),
            "products.is_purchasable": ("boolean", True),
            "products.low_stock_threshold": ("integer", True),
            "products.variants": ("jsonb", True),
            "orders.payment_method": ("text", True),
            "orders.delivery_method": ("text", True),
            "orders.guest_access_token_hash": ("text", True),
            "orders.expected_delivery_date": ("date", True),
            "orders.delivery_info": ("text", True),
            "business_settings.pay_at_shop_enabled": ("boolean", True),
        }
        column_rows = [
            {
                "table_name": key.split(".", 1)[0],
                "column_name": key.split(".", 1)[1],
                "table_present": True,
                "present": present,
                "data_type": data_type,
            }
            for key, (data_type, present) in expected_columns.items()
        ]
        database = FakeSchemaDiagnosticEngine(
            column_rows,
            {"ledger_present": True, "has_version": True, "has_name": True},
            migration_recorded=True,
        )
        with patch.dict(
            app.dependency_overrides,
            {
                get_admin_profile: lambda: {"role": "admin"},
                public_database: lambda: database,
            },
        ):
            response = self.client.get("/api/admin/diagnostics/schema")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "tables": {
                    "categories": True,
                    "brands": True,
                    "enquiries": True,
                    "products": True,
                    "orders": True,
                    "business_settings": True,
                },
                "columns": {
                    key: {"present": present, "data_type": data_type}
                    for key, (data_type, present) in expected_columns.items()
                },
                "migration_013": "recorded",
                "missing_migrations": [],
            },
        )
        self.assertTrue(database.connection.statements)
        for statement in database.connection.statements:
            self.assertRegex(statement.lstrip(), r"(?i)^(with|select)\b")
            self.assertNotRegex(
                statement,
                r"(?i)\b(insert|update|delete|alter|create|drop|truncate)\b",
            )
        self.assertNotIn("sql", response.json())
        self.assertNotIn("credentials", response.text.lower())

    def test_schema_diagnostic_reports_missing_columns_and_no_ledger(self) -> None:
        column_rows = [
            {
                "table_name": table_name,
                "column_name": column_name,
                "table_present": True,
                "present": False,
                "data_type": None,
            }
            for table_name, column_name in (
                ("categories", "display_order"),
                ("brands", "id"),
                ("enquiries", "id"),
                ("products", "sku"),
                ("products", "unit"),
                ("products", "is_purchasable"),
                ("products", "low_stock_threshold"),
                ("products", "variants"),
                ("orders", "payment_method"),
                ("orders", "delivery_method"),
                ("orders", "guest_access_token_hash"),
                ("orders", "expected_delivery_date"),
                ("orders", "delivery_info"),
                ("business_settings", "pay_at_shop_enabled"),
            )
        ]
        database = FakeSchemaDiagnosticEngine(
            column_rows,
            {"ledger_present": False, "has_version": False, "has_name": False},
        )
        with patch.dict(
            app.dependency_overrides,
            {
                get_admin_profile: lambda: {"role": "owner"},
                public_database: lambda: database,
            },
        ):
            response = self.client.get("/api/admin/diagnostics/schema")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            all(
                not column["present"] and column["data_type"] is None
                for column in response.json()["columns"].values()
            )
        )
        self.assertEqual(response.json()["migration_013"], "ledger_not_found")
        self.assertEqual(response.json()["missing_migrations"], ["012", "013", "014", "015"])
        self.assertEqual(len(database.connection.statements), 2)

    def test_schema_diagnostic_reports_unrecognized_and_unrecorded_ledgers(self) -> None:
        column_rows = [
            {
                "table_name": table_name,
                "column_name": column_name,
                "table_present": True,
                "present": False,
                "data_type": None,
            }
            for table_name, column_name in (
                ("categories", "display_order"),
                ("brands", "id"),
                ("enquiries", "id"),
                ("products", "sku"),
                ("products", "unit"),
                ("products", "is_purchasable"),
                ("products", "low_stock_threshold"),
                ("products", "variants"),
                ("orders", "payment_method"),
                ("orders", "delivery_method"),
                ("orders", "guest_access_token_hash"),
                ("orders", "expected_delivery_date"),
                ("orders", "delivery_info"),
                ("business_settings", "pay_at_shop_enabled"),
            )
        ]
        cases = (
            (
                {"ledger_present": True, "has_version": False, "has_name": False},
                False,
                "ledger_unrecognized",
                2,
            ),
            (
                {"ledger_present": True, "has_version": True, "has_name": True},
                False,
                "not_recorded",
                3,
            ),
        )
        for ledger_metadata, recorded, expected_status, expected_query_count in cases:
            with self.subTest(expected_status=expected_status):
                database = FakeSchemaDiagnosticEngine(
                    column_rows,
                    ledger_metadata,
                    migration_recorded=recorded,
                )
                with patch.dict(
                    app.dependency_overrides,
                    {
                        get_admin_profile: lambda: {"role": "owner"},
                        public_database: lambda: database,
                    },
                ):
                    response = self.client.get("/api/admin/diagnostics/schema")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["migration_013"], expected_status)
                self.assertEqual(len(response.json()["columns"]), 14)
                self.assertEqual(
                    len(database.connection.statements),
                    expected_query_count,
                )

    def test_schema_diagnostic_does_not_expose_database_error_details(self) -> None:
        with patch.dict(
            app.dependency_overrides,
            {
                get_admin_profile: lambda: {"role": "owner"},
                public_database: lambda: FakeFailingDatabaseEngine(),
            },
        ):
            with self.assertLogs("app.main", level="ERROR"):
                response = self.client.get("/api/admin/diagnostics/schema")

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("public.", response.text.lower())
        self.assertNotIn("select", response.text.lower())
        self.assertNotIn("sqlstate", response.text.lower())

    def test_bootstrap_status_without_database_is_safe(self) -> None:
        with patch("app.main.engine", None):
            response = self.client.get("/api/auth/bootstrap/status")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("owner_exists", response.json())

    def test_database_error_logs_wrapped_psycopg_diagnostics_without_sensitive_data(self) -> None:
        cases = (
            (UndefinedTable("simulated relation failure"), "42P01", "undefined_table_check_migrations"),
            (UndefinedColumn("simulated column failure"), "42703", "undefined_column_check_migrations"),
            (InsufficientPrivilege("simulated privilege failure"), "42501", "permission_or_rls_check"),
        )
        sensitive_email = "private.customer@example.test"
        sensitive_credential = "private-test-credential"
        statement = (
            "SELECT product_name FROM public.products "
            "WHERE customer_email = 'private.customer@example.test' AND api_key = :api_key"
        )

        for driver_error, sqlstate, migration_hint in cases:
            with self.subTest(driver_error=type(driver_error).__name__):
                request = Request(
                    {
                        "type": "http",
                        "http_version": "1.1",
                        "method": "GET",
                        "scheme": "https",
                        "path": "/api/admin/products",
                        "query_string": b"",
                        "headers": [],
                        "server": ("test", 443),
                        "client": ("127.0.0.1", 1),
                    }
                )
                request.scope["route"] = SimpleNamespace(path="/api/admin/products")
                error = ProgrammingError(
                    statement,
                    {
                        "customer_email": sensitive_email,
                        "api_key": sensitive_credential,
                    },
                    driver_error,
                )

                with self.assertLogs("app.main", level="ERROR") as captured_logs:
                    response = asyncio.run(sqlalchemy_exception_handler(request, error))

                log_output = "\n".join(captured_logs.output)
                self.assertIn("endpoint=/api/admin/products", log_output)
                self.assertIn("operation=SELECT", log_output)
                self.assertIn("exception_type=ProgrammingError", log_output)
                self.assertIn(f"driver_exception_type={type(driver_error).__name__}", log_output)
                self.assertIn(f"sqlstate={sqlstate}", log_output)
                self.assertIn("database_object=public.products", log_output)
                self.assertIn("database_column=unknown", log_output)
                self.assertIn(f"migration_hint={migration_hint}", log_output)
                self.assertRegex(log_output, r"query_fingerprint=[0-9a-f]{16}")
                self.assertNotIn(sensitive_email, log_output)
                self.assertNotIn(sensitive_credential, log_output)
                self.assertNotIn(statement, log_output)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.body,
                    b'{"detail":"Database operation unavailable. Verify Supabase configuration and migration status."}',
                )

    def test_database_error_logs_driver_reported_column_without_query_text(self) -> None:
        statement = "SELECT low_stock_threshold FROM public.products"
        driver_error = SimpleNamespace(
            sqlstate="42703",
            diag=SimpleNamespace(
                schema_name="public",
                table_name="products",
                column_name="low_stock_threshold",
            ),
        )
        error = ProgrammingError(statement, {}, driver_error)
        request = Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": "GET",
                "scheme": "https",
                "path": "/api/admin/products",
                "query_string": b"",
                "headers": [],
                "server": ("test", 443),
                "client": ("127.0.0.1", 1),
            }
        )
        request.scope["route"] = SimpleNamespace(path="/api/admin/products")

        with self.assertLogs("app.main", level="ERROR") as captured_logs:
            asyncio.run(sqlalchemy_exception_handler(request, error))

        log_output = "\n".join(captured_logs.output)
        self.assertIn("database_object=public.products", log_output)
        self.assertIn("database_column=low_stock_threshold", log_output)
        self.assertNotIn(statement, log_output)

    def test_admin_database_endpoints_log_wrapped_driver_errors(self) -> None:
        endpoints = (
            "/api/admin/categories",
            "/api/admin/products",
            "/api/admin/brands",
            "/api/admin/dashboard",
            "/api/brands",
        )
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                dependency_overrides = (
                    {optional_database: lambda: FakeFailingDatabaseEngine()}
                    if endpoint == "/api/brands"
                    else {
                        get_admin_profile: lambda: {"role": "owner"},
                        public_database: lambda: FakeFailingDatabaseEngine(),
                    }
                )
                with patch.dict(app.dependency_overrides, dependency_overrides):
                    with self.assertLogs("app.main", level="ERROR") as captured_logs:
                        response = self.client.get(endpoint)

                self.assertEqual(response.status_code, 503)
                log_output = "\n".join(captured_logs.output)
                self.assertIn(f"endpoint={endpoint}", log_output)
                self.assertIn("exception_type=ProgrammingError", log_output)
                self.assertIn("driver_exception_type=UndefinedColumn", log_output)
                self.assertIn("sqlstate=42703", log_output)
                self.assertIn("query_fingerprint=", log_output)
                self.assertNotIn("from public.", log_output.lower())

    def test_public_brands_does_not_return_empty_on_missing_database(self) -> None:
        with patch.dict(app.dependency_overrides, {optional_database: lambda: None}):
            response = self.client.get("/api/brands")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Database integration pending.")

    def test_bootstrap_auth_rejection_logs_sanitized_provider_error(self) -> None:
        service_key = "sb_secret_test-only-private"
        bootstrap_secret = "bootstrap-secret-private"
        payload = OwnerBootstrapRequest(
            email="owner@example.com",
            password="OwnerPassword!456",
            full_name="M. Muthumari",
        )
        fake_response = FakeProviderResponse(
            401,
            {
                "code": "invalid_api_key",
                "message": (
                    "Rejected owner@example.com, M. Muthumari, "
                    "password=OwnerPassword!456, phone 6380805468, "
                    "sb_secret_test-only-private, bootstrap-secret-private"
                ),
            },
        )
        fake_client = FakeAuthClient(fake_response)
        fake_engine = FakeBootstrapEngine()

        with (
            patch("app.main.engine", fake_engine),
            patch("app.main.settings.bootstrap_secret", bootstrap_secret),
            patch("app.main.settings.supabase_url", "https://project.supabase.co"),
            patch("app.main.settings.supabase_service_role_key", service_key),
            patch("app.main.httpx.AsyncClient", return_value=fake_client),
            self.assertLogs("app.main", level="WARNING") as captured_logs,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(bootstrap_owner(payload, bootstrap_secret))

        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(
            fake_client.last_url,
            "https://project.supabase.co/auth/v1/admin/users",
        )
        self.assertEqual(fake_client.last_headers["apikey"], service_key)
        self.assertNotIn("Authorization", fake_client.last_headers)
        self.assertEqual(
            fake_client.last_payload,
            {
                "email": payload.email,
                "password": payload.password,
                "email_confirm": True,
                "user_metadata": {"full_name": payload.full_name},
            },
        )
        self.assertEqual(fake_engine.connection.admin_profile_inserts, 0)
        log_output = "\n".join(captured_logs.output)
        self.assertIn("stage=create_auth_user", log_output)
        self.assertIn("status=401", log_output)
        self.assertIn("key_format=secret_key", log_output)
        self.assertIn("provider_error_code=invalid_api_key", log_output)
        for sensitive_value in (
            service_key,
            bootstrap_secret,
            payload.email,
            payload.password,
            payload.full_name,
            "6380805468",
        ):
            self.assertNotIn(sensitive_value, log_output)

    def test_legacy_service_role_jwt_keeps_bearer_header(self) -> None:
        service_key = "eyJhbGci.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.signature"
        headers = _supabase_admin_headers(service_key)

        self.assertEqual(_supabase_service_key_format(service_key), "legacy_jwt_shape")
        self.assertEqual(headers["apikey"], service_key)
        self.assertEqual(headers["Authorization"], f"Bearer {service_key}")

    def test_bootstrap_timeout_logs_stage_without_exception_details(self) -> None:
        payload = OwnerBootstrapRequest(
            email="owner@example.com",
            password="OwnerPassword!456",
            full_name="M. Muthumari",
        )
        fake_engine = FakeBootstrapEngine()

        with (
            patch("app.main.engine", fake_engine),
            patch("app.main.settings.bootstrap_secret", "bootstrap-secret"),
            patch("app.main.settings.supabase_url", "https://project.supabase.co"),
            patch("app.main.settings.supabase_service_role_key", "eyJheader.payload.signature"),
            patch("app.main.httpx.AsyncClient", return_value=FakeTimeoutClient()),
            self.assertLogs("app.main", level="WARNING") as captured_logs,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(bootstrap_owner(payload, "bootstrap-secret"))

        self.assertEqual(raised.exception.status_code, 504)
        self.assertIn("stage=create_auth_user", captured_logs.output[0])
        self.assertIn("key_format=legacy_jwt_shape", captured_logs.output[0])
        self.assertNotIn("test timeout", captured_logs.output[0])
        self.assertEqual(fake_engine.connection.admin_profile_inserts, 0)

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
                "store": False,
            },
        )
        self.assertEqual(result["content"], "Gemini is reachable.")

    def test_gemini_interactions_rest_steps_extract_model_text(self) -> None:
        client = FakeAuthClient(
            FakeProviderResponse(
                200,
                {
                    "steps": [
                        {
                            "type": "model_output",
                            "content": [{"type": "text", "text": "The connection is working."}],
                        }
                    ]
                },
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
            result = asyncio.run(
                call_ai_provider([{"role": "user", "content": "Connection test"}])
            )
        self.assertEqual(result["content"], "The connection is working.")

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
        with (
            patch("app.main.settings.supabase_url", ""),
            patch("app.main.settings.supabase_anon_key", ""),
        ):
            response = self.client.post(
                "/api/auth/refresh",
                json={"refresh_token": "test-only"},
            )
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
