import re
import unittest
from unittest.mock import AsyncMock, patch

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.main import app, optional_database


class SchemaStrippingConnection:
    def __init__(self, conn: sa.Connection) -> None:
        self._conn = conn

    def execute(self, statement, params=None):
        sql = re.sub(r"\bpublic\.", "", str(statement))
        return self._conn.execute(sa.text(sql), params or {})

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return self._conn.__exit__(*args)


class SQLiteAIChatEngine:
    """Runs ai_chat queries against real SQLAlchemy RowMappings so missing aliases fail."""

    def __init__(self) -> None:
        self._engine = sa.create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=sa.pool.StaticPool,
        )
        with self._engine.begin() as conn:
            conn.execute(
                sa.text(
                    """
                    create table categories (
                        id text primary key,
                        name text not null,
                        description text,
                        is_active boolean not null
                    )
                    """
                )
            )
            conn.execute(
                sa.text(
                    """
                    create table products (
                        id text primary key,
                        category_id text,
                        product_name text not null,
                        brand text,
                        thickness real,
                        length real,
                        width real,
                        colour text,
                        price real,
                        description text,
                        stock_quantity integer not null,
                        is_available boolean not null,
                        is_purchasable boolean not null,
                        is_active boolean not null
                    )
                    """
                )
            )
            conn.execute(
                sa.text(
                    """
                    create table business_settings (
                        shop_name text,
                        owner_name text,
                        contact_number text,
                        address text,
                        opening_hours text,
                        whatsapp_number text,
                        delivery_information text,
                        installation_policy text,
                        warranty_policy text,
                        cod_enabled boolean
                    )
                    """
                )
            )
            conn.execute(
                sa.text(
                    "insert into categories values ('cat-1', 'AC Roofing Sheet', 'Roofing sheets for buildings.', 1)"
                )
            )
            conn.execute(
                sa.text(
                    """
                    insert into products values (
                        'prod-1', 'cat-1', 'AC Sheet', 'TATA', 0.5, 30, 5, 'blue',
                        100.0, 'Cool AC roof sheet', 199, 1, 1, 1
                    )
                    """
                )
            )
            conn.execute(
                sa.text(
                    """
                    insert into business_settings values (
                        'OMKARA STEEL ROOFING', 'A. Marimuthu', '9677734563',
                        '121/2A, Unnipatti Main Road, Kalligudi', '9:00 AM - 7:00 PM',
                        '8270479749', 'Confirm with shop', 'Customer scope',
                        '5 to 20 years', 1
                    )
                    """
                )
            )

    def connect(self):
        return SchemaStrippingConnection(self._engine.connect())


class AIChatDatabaseRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_ai_chat_queries_real_row_mappings_and_passes_stock_and_availability(self) -> None:
        engine = SQLiteAIChatEngine()
        provider_result = {
            "content": "AC Sheet is available with 199 units in stock.",
            "provider": "gemini",
            "model": "gemini-helium",
        }
        with (
            patch.dict(app.dependency_overrides, {optional_database: lambda: engine}),
            patch(
                "app.main.ai_configuration",
                return_value={
                    "provider": "gemini",
                    "api_key": "test-only",
                    "model": "gemini-helium",
                    "base_url": "",
                },
            ),
            patch("app.main.call_ai_provider", new=AsyncMock(return_value=provider_result)) as call_provider,
            patch("app.main.ai_rate_windows", {}),
        ):
            for query in ("available of AC sheet", "Do you have AC Sheet?", "Do you sell marble tiles?"):
                with self.subTest(query=query):
                    resp = self.client.post("/api/ai/chat", json={"message": query, "history": []})
                    self.assertEqual(resp.status_code, 200)
                    self.assertEqual(resp.json()["message"], provider_result["content"])

        facts_message = next(
            msg["content"] for msg in call_provider.call_args.args[0] if msg["content"].startswith("Verified facts:")
        )
        self.assertIn("Category: AC Roofing Sheet. Roofing sheets for buildings.", facts_message)
        self.assertIn("Product: AC Sheet", facts_message)
        self.assertIn("Available: ", facts_message)
        self.assertIn("Stock: 199", facts_message)
        self.assertIn("Price: 100.0", facts_message)
        self.assertNotIn("marble tiles", facts_message.lower())

    def test_ai_chat_rejects_empty_message(self) -> None:
        resp = self.client.post("/api/ai/chat", json={"message": "", "history": []})
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
