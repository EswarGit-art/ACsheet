import hashlib
import hmac
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class StatefulResult:
    def __init__(self, rows=None, scalar=None, rowcount=1):
        self._rows = rows or []
        self._scalar = scalar
        self.rowcount = rowcount

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows

    def scalar_one(self):
        return self._scalar


class InMemoryEcommerceDB:
    """Deterministic stateful fake PostgreSQL engine for Guest E2E API verification."""

    def __init__(self):
        self.admin_id = "11111111-1111-1111-1111-111111111111"
        self.cust_a_id = "22222222-2222-2222-2222-222222222222"
        self.cat_id = "44444444-4444-4444-4444-444444444444"
        self.prod_id = "55555555-5555-5555-5555-555555555555"
        self.order_id = "99999999-9999-9999-9999-999999999999"
        self.payment_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

        self.business_settings = {
            "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "shop_name": "OMKARA STEEL ROOFING",
            "owner_name": "M. Muthumari",
            "contact_number": "6380805468",
            "whatsapp_number": "8270479749",
            "address": "121/2A, Unnipatti Main Road, Kalligudi.",
            "opening_hours": "9:00 AM – 7:00 PM",
            "delivery_information": "Delivery availability should be confirmed based on the customer's location.",
            "payment_information": "COD and Razorpay",
            "tax_enabled": True,
            "tax_label": "GST",
            "tax_rate_percent": 18,
            "delivery_enabled": True,
            "delivery_charge": 200,
            "free_delivery_threshold": 5000,
            "serviceable_pincodes": "625*",
            "pickup_enabled": True,
            "cod_enabled": True,
            "cod_max_amount": 50000,
            "online_card_enabled": True,
            "upi_enabled": True,
            "discount_enabled": False,
            "discount_percent": 0,
            "allow_customer_cancellation_until": "ready_for_dispatch",
        }
        self.products = {
            self.prod_id: {
                "id": self.prod_id,
                "category_id": self.cat_id,
                "category_name": "Colour Coated Roofing Sheets",
                "category_slug": "colour-coated-roofing-sheets",
                "product_name": "Tata Durashine 0.45mm Sheet",
                "slug": "tata-durashine-045",
                "sku": "OMK-TDS-045",
                "unit": "sheet",
                "brand": "Tata",
                "thickness": 0.45,
                "length": 10.0,
                "width": 3.5,
                "colour": "Royal Blue",
                "price": 1000.0,
                "description": "Verified sheet",
                "image_url": "/uploads/products/sample.jpg",
                "stock_quantity": 25,
                "low_stock_threshold": 5,
                "is_available": True,
                "is_purchasable": True,
                "is_active": True,
                "variants": {"colours": ["Royal Blue", "Brick Red"]},
            }
        }
        self.customers = {}
        self.orders = {}
        self.order_items = []
        self.history = []
        self.payments = []
        self.movements = []

    def connect(self):
        return _Conn(self)

    def begin(self):
        return _Conn(self)


class _Conn:
    def __init__(self, db: InMemoryEcommerceDB):
        self.db = db

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return None

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split()).lower()
        p = params or {}

        if "from public.admin_profiles" in sql:
            return StatefulResult([{
                "id": self.db.admin_id,
                "full_name": "Marimuthu",
                "email": "owner@omkara.example",
                "role": "owner",
                "is_active": True,
            }])

        if "from public.business_settings" in sql:
            return StatefulResult([self.db.business_settings])

        if "from public.customers" in sql and "btrim(phone)" in sql:
            for c in self.db.customers.values():
                if c["phone"] == p.get("phone") or c["email"] == p.get("email"):
                    return StatefulResult([c])
            return StatefulResult([])

        if "insert into public.customers" in sql:
            c = {
                "id": self.db.cust_a_id,
                "full_name": p["full_name"],
                "phone": p["phone"],
                "email": p["email"],
                "city": p.get("city"),
                "address": p.get("address"),
            }
            self.db.customers[c["id"]] = c
            return StatefulResult([c])

        if "from public.products p" in sql and "where p.id =" in sql:
            prod = self.db.products.get(p.get("pid"))
            return StatefulResult([prod] if prod else [])

        if "from public.products" in sql and "where id =" in sql:
            prod = self.db.products.get(p.get("pid"))
            return StatefulResult([prod] if prod else [])

        if "select to_char(" in sql:
            return StatefulResult(scalar="20261221")

        if "select exists ( select 1 from information_schema.triggers" in sql:
            return StatefulResult(scalar=False)

        if "from public.orders where idempotency_key" in sql:
            for o in self.db.orders.values():
                if o["idempotency_key"] == p["idem"]:
                    return StatefulResult([o])
            return StatefulResult([])

        if "insert into public.orders" in sql:
            o = {
                "id": self.db.order_id,
                "order_number": p["order_number"],
                "customer_id": p["customer_id"],
                "order_date": "2026-12-21",
                "subtotal": float(p["subtotal"]),
                "delivery_charge": float(p["delivery_charge"]),
                "tax_amount": float(p["tax_amount"]),
                "discount_amount": float(p["discount_amount"]),
                "total_amount": float(p["total_amount"]),
                "status": "pending_confirmation",
                "payment_status": "pending",
                "payment_method": p["payment_method"],
                "delivery_method": p["delivery_method"],
                "delivery_address_snapshot": json.loads(p["address_snapshot"]),
                "idempotency_key": p["idempotency_key"],
                "guest_access_token_hash": p["token_hash"],
                "customer_name": p["customer_name"],
                "customer_email": p["customer_email"],
                "customer_phone": p["customer_phone"],
                "notes": p.get("notes"),
                "cancellation_reason": None,
                "cancelled_at": None,
                "created_at": "2026-12-21T10:05:00Z",
                "updated_at": "2026-12-21T10:05:00Z",
            }
            self.db.orders[o["id"]] = o
            return StatefulResult([o])

        if "insert into public.order_items" in sql:
            self.db.order_items.append({
                "id": f"oi-{len(self.db.order_items)+1}",
                "order_id": p["order_id"],
                "product_id": p["product_id"],
                "product_name": p["product_name"],
                "sku": p.get("sku"),
                "quantity": p["quantity"],
                "unit_price": float(p["unit_price"]),
                "total_price": float(p["total_price"]),
                "selected_options": json.loads(p["selected_options"]),
                "image_url": None,
            })
            return StatefulResult([])

        if "insert into public.inventory_movements" in sql:
            self.db.movements.append(dict(p))
            return StatefulResult([])

        if "update public.products set stock_quantity" in sql:
            prod = self.db.products.get(p["pid"])
            if prod:
                prod["stock_quantity"] = p["new_qty"]
            return StatefulResult([])

        if "insert into public.order_status_history" in sql:
            self.db.history.append({
                "id": f"h-{len(self.db.history)+1}",
                "order_id": p["oid"],
                "status": p.get("status", "pending_confirmation"),
                "note": p.get("note"),
                "actor_type": "system",
                "created_at": "2026-12-21T10:05:00Z",
            })
            return StatefulResult([])

        if "insert into public.payments" in sql:
            self.db.payments.append({
                "id": self.db.payment_id,
                "order_id": p["oid"],
                "customer_id": p["cid"],
                "provider": p["provider"],
                "payment_method": p["payment_method"],
                "gateway_order_id": None,
                "gateway_payment_id": None,
                "amount": float(p["amount"]),
                "currency": "INR",
                "status": "pending",
                "refund_status": "none",
                "refund_reference": None,
                "collected_at": None,
                "created_at": "2026-12-21T10:05:00Z",
            })
            return StatefulResult([])

        if "from public.orders o left join public.customers c" in sql:
            for o in self.db.orders.values():
                if o["order_number"].upper() == p["order_num"]:
                    if (p["email"] and o["customer_email"] == p["email"]) or (p["phone"] and o["customer_phone"] == p["phone"]):
                        return StatefulResult([o])
            return StatefulResult([])

        if "update public.orders set guest_access_token_hash" in sql:
            o = self.db.orders.get(p["oid"])
            if o:
                o["guest_access_token_hash"] = p["th"]
            return StatefulResult([])

        if "from public.orders where id = cast(:oid as uuid)" in sql:
            o = self.db.orders.get(p["oid"])
            return StatefulResult([o] if o else [])

        if "from public.order_items oi" in sql or "from public.order_items where order_id" in sql:
            return StatefulResult([i for i in self.db.order_items if i["order_id"] == p["oid"]])

        if "from public.order_status_history" in sql:
            return StatefulResult([h for h in self.db.history if h["order_id"] == p["oid"]])

        if "from public.payments where order_id" in sql:
            return StatefulResult([pay for pay in self.db.payments if pay["order_id"] == p["oid"]])

        if "update public.orders set status = 'cancelled'" in sql:
            o = self.db.orders.get(p["oid"])
            if o:
                o["status"] = "cancelled"
                o["cancellation_reason"] = p.get("reason")
            return StatefulResult([])

        if "update public.payments set status = 'paid'" in sql:
            for pay in self.db.payments:
                if pay["order_id"] == p["oid"]:
                    pay["status"] = "paid"
                    pay["gateway_payment_id"] = p.get("rz_pid", pay["gateway_payment_id"])
            return StatefulResult([])

        if "update public.orders set payment_status = 'paid'" in sql:
            o = self.db.orders.get(p["oid"])
            if o:
                o["payment_status"] = "paid"
                if "new_status" in p:
                    o["status"] = p["new_status"]
            return StatefulResult([o] if o else [])

        if "update public.payments set gateway_order_id" in sql:
            for pay in self.db.payments:
                if pay["order_id"] == p["oid"]:
                    pay["gateway_order_id"] = p["rz_oid"]
            return StatefulResult([])

        return StatefulResult([])


class GuestE2EWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def _mock_client(self, admin_uid: str = "", razorpay_amount_paise: int = 0):
        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def get(self, url, **kwargs):
                class Resp:
                    status_code = 200

                    def json(self):
                        if "api.razorpay.com/v1/payments/" in url:
                            return {"id": "pay_test_123", "status": "captured", "amount": razorpay_amount_paise, "method": "card"}
                        return {"id": admin_uid, "email": "owner@omkara.example", "app_metadata": {}}

                return Resp()

            async def post(self, url, **kwargs):
                class Resp:
                    status_code = 200

                    def json(self):
                        if "api.razorpay.com/v1/orders" in url:
                            return {"id": "order_rzp_123"}
                        return {}

                return Resp()

        return FakeClient()

    def test_guest_cart_checkout_token_security_lookup_cancellation_and_admin(self) -> None:
        db = InMemoryEcommerceDB()
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.engine", db),
        ):
            # 1. Guest cart validation without login
            val_resp = self.client.post(
                "/api/guest/cart/validate",
                json={"items": [{"product_id": db.prod_id, "quantity": 2, "selected_options": {"colour": "Royal Blue"}}]},
            )
            self.assertEqual(val_resp.status_code, 200)
            self.assertEqual(val_resp.json()["subtotal"], 2000.0)

            # 2. Guest checkout preview without login: 2000 + 200 delivery + 360 GST = 2560
            prev_resp = self.client.post(
                "/api/checkout/preview",
                json={
                    "items": [{"product_id": db.prod_id, "quantity": 2, "selected_options": {"colour": "Royal Blue"}}],
                    "delivery_method": "standard_delivery",
                    "pin_code": "625701",
                },
            )
            self.assertEqual(prev_resp.status_code, 200)
            self.assertEqual(prev_resp.json()["totals"]["total_amount"], 2560.0)

            # 3. Place guest COD order without login
            order_resp = self.client.post(
                "/api/orders",
                json={
                    "customer": {"full_name": "Ramesh Kumar", "email": "ramesh@example.com", "phone": "9876543210"},
                    "address": {
                        "house_building": "12A",
                        "street": "Main Road",
                        "area": "Kalligudi",
                        "city": "Madurai",
                        "state": "Tamil Nadu",
                        "pin_code": "625701",
                    },
                    "items": [{"product_id": db.prod_id, "quantity": 2, "selected_options": {"colour": "Royal Blue"}}],
                    "delivery_method": "standard_delivery",
                    "payment_method": "cod",
                    "idempotency_key": "guest-idem-0001",
                },
            )
            self.assertEqual(order_resp.status_code, 200)
            body = order_resp.json()
            self.assertTrue(body["access_token"])
            self.assertFalse(body["email_sent"])
            self.assertIn("SMTP", body["email_status"])
            self.assertEqual(db.products[db.prod_id]["stock_quantity"], 23)

            # 4. Wrong guest token is rejected (403)
            bad_tok = self.client.get(f"/api/guest/orders/{db.order_id}?token=invalid-token-1234567890")
            self.assertEqual(bad_tok.status_code, 403)

            # 5. Valid guest token retrieves full order confirmation & tracking
            good_tok = self.client.get(f"/api/guest/orders/{db.order_id}?token={body['access_token']}")
            self.assertEqual(good_tok.status_code, 200)
            self.assertEqual(good_tok.json()["customer_email"], "ramesh@example.com")

            # 6. Lookup with mismatched contact fails (404), matching contact succeeds
            bad_lookup = self.client.post(
                "/api/guest/orders/lookup",
                json={"order_number": body["order_number"], "contact": "other@example.com"},
            )
            self.assertEqual(bad_lookup.status_code, 404)

            good_lookup = self.client.post(
                "/api/guest/orders/lookup",
                json={"order_number": body["order_number"], "contact": "9876543210"},
            )
            self.assertEqual(good_lookup.status_code, 200)
            fresh_token = good_lookup.json()["access_token"]

            # 7. Admin still requires authentication & can record COD collection
            unauth_admin = self.client.post(f"/api/admin/orders/{db.order_id}/cod-collect", json={})
            self.assertEqual(unauth_admin.status_code, 401)
            with patch("app.main.httpx.AsyncClient", return_value=self._mock_client(db.admin_id)):
                cod_resp = self.client.post(
                    f"/api/admin/orders/{db.order_id}/cod-collect",
                    headers={"Authorization": "Bearer admin-token"},
                    json={"note": "Collected on delivery"},
                )
                self.assertEqual(cod_resp.status_code, 200)
                self.assertEqual(db.orders[db.order_id]["payment_status"], "paid")

            # 8. Guest cancels order with valid token -> stock restored to 25
            cancel_resp = self.client.post(
                f"/api/guest/orders/{db.order_id}/cancel?token={fresh_token}",
                json={"reason": "Customer requested cancellation"},
            )
            self.assertEqual(cancel_resp.status_code, 200)
            self.assertEqual(db.orders[db.order_id]["status"], "cancelled")
            self.assertEqual(db.products[db.prod_id]["stock_quantity"], 25)

    def test_guest_razorpay_payment_flow(self) -> None:
        db = InMemoryEcommerceDB()
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.settings.razorpay_key_id", "rzp_test_key"),
            patch("app.main.settings.razorpay_key_secret", "rzp_test_secret"),
            patch("app.main.engine", db),
        ):
            with patch("app.main.httpx.AsyncClient", return_value=self._mock_client(razorpay_amount_paise=118000)):
                order_resp = self.client.post(
                    "/api/orders",
                    json={
                        "customer": {"full_name": "Guest Buyer", "email": "buyer@example.com", "phone": "9876543210"},
                        "items": [{"product_id": db.prod_id, "quantity": 1}],
                        "delivery_method": "store_pickup",
                        "payment_method": "razorpay_debit_card",
                        "idempotency_key": "guest-rzp-0001",
                    },
                )
                self.assertEqual(order_resp.status_code, 200)
                access_token = order_resp.json()["access_token"]

                rzp_order = self.client.post(
                    "/api/payments/razorpay/order",
                    json={"order_id": db.order_id, "access_token": access_token},
                )
                self.assertEqual(rzp_order.status_code, 200)
                self.assertEqual(rzp_order.json()["amount"], 118000)

                sig = hmac.new(
                    b"rzp_test_secret",
                    b"order_rzp_123|pay_test_123",
                    hashlib.sha256,
                ).hexdigest()
                verify_resp = self.client.post(
                    "/api/payments/razorpay/verify",
                    json={
                        "order_id": db.order_id,
                        "access_token": access_token,
                        "razorpay_order_id": "order_rzp_123",
                        "razorpay_payment_id": "pay_test_123",
                        "razorpay_signature": sig,
                    },
                )
                self.assertEqual(verify_resp.status_code, 200)
                self.assertEqual(db.orders[db.order_id]["payment_status"], "paid")
                self.assertEqual(db.orders[db.order_id]["status"], "confirmed")


if __name__ == "__main__":
    unittest.main()
