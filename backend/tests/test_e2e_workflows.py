import hashlib
import hmac
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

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
            "manual_upi_enabled": False,
            "manual_upi_qr_image_url": None,
            "manual_upi_id": None,
            "manual_upi_mobile": None,
            "manual_upi_receiver_name": None,
            "manual_upi_instructions": None,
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
        self.payment_insert_error = None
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
            if "left join public.categories c" in sql:
                required_columns = (
                    "p.id::text",
                    "p.product_name",
                    "p.slug",
                    "p.brand",
                    "p.price",
                    "p.stock_quantity",
                    "p.is_active",
                    "p.is_available",
                    "p.is_purchasable",
                    "p.image_url",
                    "p.unit",
                    "c.name as category_name",
                )
                if not all(column in sql for column in required_columns):
                    raise AssertionError("Cart validation must qualify joined product columns.")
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
                "order_id": p.get("oid", p.get("order_id")),
                "status": p.get("status", "pending_confirmation"),
                "note": p.get("note"),
                "actor_type": p.get("actor_type", "system"),
                "created_at": "2026-12-21T10:05:00Z",
            })
            return StatefulResult([])

        if "insert into public.payments" in sql:
            if self.db.payment_insert_error is not None:
                raise self.db.payment_insert_error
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
                "utr_reference": p.get("utr_reference"),
                "manual_verification_status": p.get("manual_verification_status", "not_applicable"),
                "manual_reviewed_by": None,
                "manual_reviewed_at": None,
                "manual_review_note": None,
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
            rows = [pay for pay in self.db.payments if pay["order_id"] == p["oid"]]
            if "for update" in sql:
                if "provider = 'razorpay'" in sql:
                    rows = [pay for pay in rows if pay["provider"] == "razorpay"]
                else:
                    rows = [
                        pay for pay in rows
                        if pay["provider"] in {"cod", "manual"}
                        and pay["payment_method"] in {"cod", "pay_at_shop"}
                    ]
                return StatefulResult(rows[:1])
            return StatefulResult(rows)

        if "from public.payments p" in sql and "where p.gateway_order_id = :rz_oid" in sql:
            pay = next((x for x in self.db.payments if x.get("gateway_order_id") == p["rz_oid"]), None)
            if pay is None:
                return StatefulResult([])
            order = self.db.orders[pay["order_id"]]
            return StatefulResult([{
                "id": pay["id"],
                "order_id": pay["order_id"],
                "status": pay["status"],
                "total_amount": order["total_amount"],
                "order_status": order["status"],
            }])

        if "from public.payments p left join public.admin_profiles collector" in sql:
            rows = [pay for pay in self.db.payments if pay["order_id"] == p["oid"]]
            return StatefulResult([
                {
                    **pay,
                    "collected_by": pay.get("collected_by"),
                    "collected_by_name": "Test Owner" if pay.get("collected_by") else None,
                    "metadata": pay.get("metadata") or {},
                }
                for pay in rows
            ])

        if "from public.payments p" in sql and "for update of p, o" in sql:
            payment = next((pay for pay in self.db.payments if pay["id"] == p["payment_id"]), None)
            if payment is None:
                return StatefulResult([])
            order = self.db.orders[payment["order_id"]]
            return StatefulResult([{
                "id": payment["id"],
                "order_id": payment["order_id"],
                "provider": payment["provider"],
                "payment_method": payment["payment_method"],
                "status": payment["status"],
                "manual_verification_status": payment["manual_verification_status"],
                "order_number": order["order_number"],
                "order_payment_method": order["payment_method"],
                "payment_status": order["payment_status"],
                "order_status": order["status"],
            }])

        if "update public.payments set manual_verification_status" in sql:
            payment = next((pay for pay in self.db.payments if pay["id"] == p["payment_id"]), None)
            if payment is None or payment["manual_verification_status"] != "pending":
                return StatefulResult([])
            payment["manual_verification_status"] = p["decision"]
            payment["manual_reviewed_by"] = p["admin_id"]
            payment["manual_reviewed_at"] = "2026-12-21T10:06:00Z"
            payment["manual_review_note"] = p["note"]
            if p["decision"] == "verified":
                payment["status"] = "paid"
            return StatefulResult([{
                "id": payment["id"],
                "order_id": payment["order_id"],
                "status": payment["status"],
                "manual_verification_status": payment["manual_verification_status"],
                "manual_reviewed_by": payment["manual_reviewed_by"],
                "manual_reviewed_at": payment["manual_reviewed_at"],
                "manual_review_note": payment["manual_review_note"],
            }])

        if "update public.orders set status = 'cancelled'" in sql:
            o = self.db.orders.get(p["oid"])
            if o:
                o["status"] = "cancelled"
                o["cancellation_reason"] = p.get("reason")
            return StatefulResult([])

        if "update public.payments set status = 'paid'" in sql:
            if "where id = cast(:pid as uuid)" in sql:
                pay = next((x for x in self.db.payments if x["id"] == p["pid"]), None)
                if pay is None or pay["status"] == "paid":
                    return StatefulResult([])
                pay["status"] = "paid"
                if "aid" in p:
                    pay["collected_by"] = p["aid"]
                if "rz_pid" in p:
                    pay["gateway_payment_id"] = p["rz_pid"]
                pay["collected_at"] = "2026-12-29T13:00:00Z"
                meta = json.loads(p["meta"]) if "meta" in p else {}
                pay["metadata"] = {**(pay.get("metadata") or {}), **meta}
                return StatefulResult([{"id": pay["id"], "collected_at": pay["collected_at"]}])
            for pay in self.db.payments:
                if pay["order_id"] == p["oid"]:
                    pay["status"] = "paid"
                    pay["gateway_payment_id"] = p.get("rz_pid", pay["gateway_payment_id"])
            return StatefulResult([])

        if "update public.orders set payment_status = 'paid'" in sql:
            o = self.db.orders.get(p.get("oid", p.get("order_id")))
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

    def _mock_client(
        self,
        admin_uid: str = "",
        razorpay_amount_paise: int = 0,
        razorpay_order_id: str = "order_rzp_123",
        razorpay_currency: str = "INR",
    ):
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
                            return {
                                "id": "pay_test_123",
                                "order_id": razorpay_order_id,
                                "status": "captured",
                                "amount": razorpay_amount_paise,
                                "currency": razorpay_currency,
                                "method": "card",
                            }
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

    def test_guest_cart_validation_returns_current_product_price(self) -> None:
        db = InMemoryEcommerceDB()
        with patch("app.main.engine", db):
            response = self.client.post(
                "/api/guest/cart/validate",
                json={"items": [{"product_id": db.prod_id, "quantity": 1}]},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["items"][0]["product_id"], db.prod_id)
        self.assertEqual(body["items"][0]["unit_price"], 1000.0)
        self.assertTrue(body["items"][0]["can_checkout"])
        self.assertEqual(body["subtotal"], 1000.0)

    def test_guest_cart_validation_reports_insufficient_stock(self) -> None:
        db = InMemoryEcommerceDB()
        db.products[db.prod_id]["stock_quantity"] = 1
        with patch("app.main.engine", db):
            response = self.client.post(
                "/api/guest/cart/validate",
                json={"items": [{"product_id": db.prod_id, "quantity": 2}]},
            )

        self.assertEqual(response.status_code, 200)
        item = response.json()["items"][0]
        self.assertFalse(item["can_checkout"])
        self.assertEqual(item["issue"], "Only 1 units available for Tata Durashine 0.45mm Sheet.")
        self.assertEqual(response.json()["subtotal"], 0.0)

    def test_guest_cart_validation_omits_unavailable_product(self) -> None:
        db = InMemoryEcommerceDB()
        db.products[db.prod_id]["is_available"] = False
        with patch("app.main.engine", db):
            response = self.client.post(
                "/api/guest/cart/validate",
                json={"items": [{"product_id": db.prod_id, "quantity": 1}]},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(response.json()["warnings"], ["One item in your cart is no longer available."])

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

    def _enable_manual_upi(self, db: InMemoryEcommerceDB) -> None:
        db.business_settings.update({
            "manual_upi_enabled": True,
            "manual_upi_qr_image_url": "https://storage.example.test/payment-qr.png",
            "manual_upi_id": "roofverse@upi",
            "manual_upi_mobile": "9876543210",
            "manual_upi_receiver_name": "OMKARA STEEL ROOFING",
            "manual_upi_instructions": "Pay the exact order amount and enter your UTR.",
        })

    def _place_manual_upi_order(self, idempotency_key: str):
        return self.client.post(
            "/api/orders",
            json={
                "customer": {
                    "full_name": "UPI Buyer",
                    "email": "upi-buyer@example.com",
                    "phone": "9876543210",
                },
                "items": [{"product_id": "55555555-5555-5555-5555-555555555555", "quantity": 1}],
                "delivery_method": "store_pickup",
                "payment_method": "manual_upi",
                "utr_reference": "UPI1234567890",
                "idempotency_key": idempotency_key,
            },
        )

    @staticmethod
    def _duplicate_constraint_error(constraint_name: str) -> IntegrityError:
        original_error = Exception(
            f'duplicate key value violates unique constraint "{constraint_name}"'
        )
        original_error.diag = SimpleNamespace(constraint_name=constraint_name)
        return IntegrityError("insert into public.payments", {}, original_error)

    def test_duplicate_manual_upi_utr_constraint_returns_conflict(self) -> None:
        db = InMemoryEcommerceDB()
        self._enable_manual_upi(db)
        db.payment_insert_error = self._duplicate_constraint_error(
            "payments_manual_utr_reference_unique_idx"
        )
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.engine", db),
        ):
            response = self._place_manual_upi_order("manual-upi-duplicate-utr")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"],
            "This UTR or transaction reference has already been submitted.",
        )

    def test_unrelated_unique_constraint_is_not_reported_as_duplicate_utr(self) -> None:
        db = InMemoryEcommerceDB()
        self._enable_manual_upi(db)
        db.payment_insert_error = self._duplicate_constraint_error("payments_order_id_key")
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.engine", db),
        ):
            response = self._place_manual_upi_order("manual-upi-unrelated-unique")

        self.assertEqual(response.status_code, 503)
        self.assertNotEqual(
            response.json()["detail"],
            "This UTR or transaction reference has already been submitted.",
        )

    def test_manual_upi_order_requires_reference_and_waits_for_admin_verification(self) -> None:
        db = InMemoryEcommerceDB()
        self._enable_manual_upi(db)
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.engine", db),
        ):
            order_response = self._place_manual_upi_order("manual-upi-0001")
            self.assertEqual(order_response.status_code, 200)
            self.assertFalse(order_response.json()["requires_online_payment"])
            self.assertEqual(db.orders[db.order_id]["payment_status"], "pending")
            self.assertEqual(db.orders[db.order_id]["payment_method"], "manual_upi")
            self.assertEqual(db.payments[0]["provider"], "manual")
            self.assertEqual(db.payments[0]["payment_method"], "upi")
            self.assertEqual(db.payments[0]["utr_reference"], "UPI1234567890")
            self.assertEqual(db.payments[0]["manual_verification_status"], "pending")
            self.assertEqual(db.payments[0]["status"], "pending")

            unauthenticated = self.client.post(
                f"/api/admin/payments/{db.payment_id}/manual-review",
                json={"decision": "verified"},
            )
            self.assertEqual(unauthenticated.status_code, 401)

            headers = {"Authorization": "Bearer admin-token"}
            with patch("app.main.httpx.AsyncClient", return_value=self._mock_client(db.admin_id)):
                bypass = self.client.patch(
                    f"/api/admin/orders/{db.order_id}/status",
                    headers=headers,
                    json={"status": "pending_confirmation", "payment_status": "paid"},
                )
                self.assertEqual(bypass.status_code, 422)
                self.assertEqual(db.orders[db.order_id]["payment_status"], "pending")

                verified = self.client.post(
                    f"/api/admin/payments/{db.payment_id}/manual-review",
                    headers=headers,
                    json={"decision": "verified"},
                )
                self.assertEqual(verified.status_code, 200)
                self.assertEqual(verified.json()["manual_verification_status"], "verified")
                self.assertEqual(verified.json()["order_payment_status"], "paid")
                self.assertEqual(db.orders[db.order_id]["payment_status"], "paid")
                self.assertEqual(db.payments[0]["status"], "paid")
                self.assertEqual(db.payments[0]["manual_reviewed_by"], db.admin_id)
                self.assertIsNotNone(db.payments[0]["manual_reviewed_at"])

                duplicate = self.client.post(
                    f"/api/admin/payments/{db.payment_id}/manual-review",
                    headers=headers,
                    json={"decision": "rejected"},
                )
                self.assertEqual(duplicate.status_code, 409)
                self.assertEqual(db.orders[db.order_id]["payment_status"], "paid")

    def test_manual_upi_rejection_does_not_mark_order_paid(self) -> None:
        db = InMemoryEcommerceDB()
        self._enable_manual_upi(db)
        with (
            patch("app.main.settings.supabase_url", "https://example.invalid"),
            patch("app.main.settings.supabase_anon_key", "anon-key"),
            patch("app.main.engine", db),
        ):
            order_response = self._place_manual_upi_order("manual-upi-0002")
            self.assertEqual(order_response.status_code, 200)

            with patch("app.main.httpx.AsyncClient", return_value=self._mock_client(db.admin_id)):
                rejected = self.client.post(
                    f"/api/admin/payments/{db.payment_id}/manual-review",
                    headers={"Authorization": "Bearer admin-token"},
                    json={"decision": "rejected", "note": "Reference not found in bank statement."},
                )

            self.assertEqual(rejected.status_code, 200)
            self.assertEqual(rejected.json()["manual_verification_status"], "rejected")
            self.assertEqual(rejected.json()["order_payment_status"], "pending")
            self.assertEqual(db.orders[db.order_id]["payment_status"], "pending")
            self.assertEqual(db.payments[0]["status"], "pending")
            self.assertEqual(db.payments[0]["manual_reviewed_by"], db.admin_id)
            self.assertEqual(db.payments[0]["manual_review_note"], "Reference not found in bank statement.")

    def test_razorpay_verify_rejects_mismatched_order_currency_and_cancelled_order(self) -> None:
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
                        "idempotency_key": "guest-rzp-sec-0001",
                    },
                )
                self.assertEqual(order_resp.status_code, 200)
                access_token = order_resp.json()["access_token"]
                rzp_order = self.client.post(
                    "/api/payments/razorpay/order",
                    json={"order_id": db.order_id, "access_token": access_token},
                )
                self.assertEqual(rzp_order.status_code, 200)

            sig = hmac.new(b"rzp_test_secret", b"order_rzp_123|pay_test_123", hashlib.sha256).hexdigest()

            # Cross-order replay: payment belongs to a different Razorpay order
            with patch(
                "app.main.httpx.AsyncClient",
                return_value=self._mock_client(razorpay_amount_paise=118000, razorpay_order_id="order_other_999"),
            ):
                mismatch = self.client.post(
                    "/api/payments/razorpay/verify",
                    json={
                        "order_id": db.order_id,
                        "access_token": access_token,
                        "razorpay_order_id": "order_rzp_123",
                        "razorpay_payment_id": "pay_test_123",
                        "razorpay_signature": sig,
                    },
                )
                self.assertEqual(mismatch.status_code, 400)
                self.assertEqual(db.orders[db.order_id]["payment_status"], "pending")

            # Currency mismatch
            with patch(
                "app.main.httpx.AsyncClient",
                return_value=self._mock_client(razorpay_amount_paise=118000, razorpay_currency="USD"),
            ):
                bad_currency = self.client.post(
                    "/api/payments/razorpay/verify",
                    json={
                        "order_id": db.order_id,
                        "access_token": access_token,
                        "razorpay_order_id": "order_rzp_123",
                        "razorpay_payment_id": "pay_test_123",
                        "razorpay_signature": sig,
                    },
                )
                self.assertEqual(bad_currency.status_code, 400)

            # Cancelled order cannot initiate or verify online payment
            db.orders[db.order_id]["status"] = "cancelled"
            create_cancelled = self.client.post(
                "/api/payments/razorpay/order",
                json={"order_id": db.order_id, "access_token": access_token},
            )
            self.assertEqual(create_cancelled.status_code, 409)
            with patch(
                "app.main.httpx.AsyncClient",
                return_value=self._mock_client(razorpay_amount_paise=118000),
            ):
                verify_cancelled = self.client.post(
                    "/api/payments/razorpay/verify",
                    json={
                        "order_id": db.order_id,
                        "access_token": access_token,
                        "razorpay_order_id": "order_rzp_123",
                        "razorpay_payment_id": "pay_test_123",
                        "razorpay_signature": sig,
                    },
                )
                self.assertEqual(verify_cancelled.status_code, 409)

    def test_razorpay_webhook_validates_amount_currency_and_preserves_history_status(self) -> None:
        db = InMemoryEcommerceDB()
        webhook_secret = "whsec_test_123"
        with (
            patch("app.main.settings.razorpay_key_id", "rzp_test_key"),
            patch("app.main.settings.razorpay_key_secret", "rzp_test_secret"),
            patch("app.main.settings.razorpay_webhook_secret", webhook_secret),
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
                        "idempotency_key": "guest-rzp-wh-0001",
                    },
                )
                access_token = order_resp.json()["access_token"]
                self.client.post(
                    "/api/payments/razorpay/order",
                    json={"order_id": db.order_id, "access_token": access_token},
                )

            def send_event(payload_obj: dict):
                raw = json.dumps(payload_obj).encode("utf-8")
                sig = hmac.new(webhook_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                return self.client.post(
                    "/api/payments/razorpay/webhook",
                    content=raw,
                    headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
                )

            # Invalid JSON body with valid signature -> 400
            bad_raw = b"{not-json"
            bad_sig = hmac.new(webhook_secret.encode("utf-8"), bad_raw, hashlib.sha256).hexdigest()
            self.assertEqual(
                self.client.post(
                    "/api/payments/razorpay/webhook",
                    content=bad_raw,
                    headers={"Content-Type": "application/json", "X-Razorpay-Signature": bad_sig},
                ).status_code,
                400,
            )

            # Underpaid webhook -> rejected 400
            underpaid = send_event({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"order_id": "order_rzp_123", "id": "pay_1", "amount": 100, "currency": "INR"}}},
            })
            self.assertEqual(underpaid.status_code, 400)
            self.assertEqual(db.orders[db.order_id]["payment_status"], "pending")

            # Currency mismatch -> rejected 400
            wrong_curr = send_event({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"order_id": "order_rzp_123", "id": "pay_1", "amount": 118000, "currency": "USD"}}},
            })
            self.assertEqual(wrong_curr.status_code, 400)

            # Matching webhook on an already-shipped order preserves 'shipped' in history
            db.orders[db.order_id]["status"] = "shipped"
            valid = send_event({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"order_id": "order_rzp_123", "id": "pay_1", "amount": 118000, "currency": "INR"}}},
            })
            self.assertEqual(valid.status_code, 200)
            self.assertEqual(db.orders[db.order_id]["payment_status"], "paid")
            self.assertEqual(db.history[-1]["status"], "shipped")

    def test_duplicate_product_lines_enforce_cumulative_stock_and_disabled_pickup(self) -> None:
        db = InMemoryEcommerceDB()
        db.products[db.prod_id]["stock_quantity"] = 10
        with patch("app.main.engine", db):
            preview = self.client.post(
                "/api/checkout/preview",
                json={
                    "items": [
                        {"product_id": db.prod_id, "quantity": 6, "selected_options": {"colour": "Royal Blue"}},
                        {"product_id": db.prod_id, "quantity": 6, "selected_options": {"colour": "Brick Red"}},
                    ],
                    "delivery_method": "store_pickup",
                },
            )
            self.assertEqual(preview.status_code, 422)
            self.assertIn("Insufficient stock", preview.json()["detail"])

            db.business_settings["pickup_enabled"] = False
            disabled_pickup = self.client.post(
                "/api/checkout/preview",
                json={
                    "items": [{"product_id": db.prod_id, "quantity": 1}],
                    "delivery_method": "store_pickup",
                },
            )
            self.assertEqual(disabled_pickup.status_code, 422)
            self.assertIn("Store pickup is currently disabled", disabled_pickup.json()["detail"])

    def test_guest_cancel_locks_order_row_for_update(self) -> None:
        db = InMemoryEcommerceDB()
        seen_sql: list[str] = []
        original_conn = db.connect

        class SpyEngine:
            def begin(self):
                cm = original_conn()
                class SpyConn:
                    def __enter__(self_inner):
                        c = cm.__enter__()
                        orig_exec = c.execute
                        def exec_spy(stmt, params=None):
                            seen_sql.append(" ".join(str(stmt).lower().split()))
                            return orig_exec(stmt, params)
                        c.execute = exec_spy
                        return c
                    def __exit__(self_inner, *args):
                        return cm.__exit__(*args)
                return SpyConn()

            def connect(self):
                return original_conn()

        with patch("app.main.engine", SpyEngine()):
            order_resp = self.client.post(
                "/api/orders",
                json={
                    "customer": {"full_name": "Guest Buyer", "email": "buyer@example.com", "phone": "9876543210"},
                    "items": [{"product_id": db.prod_id, "quantity": 1}],
                    "delivery_method": "store_pickup",
                    "payment_method": "cod",
                    "idempotency_key": "guest-cancel-lock-0001",
                },
            )
            self.assertEqual(order_resp.status_code, 200)
            token = order_resp.json()["access_token"]
            seen_sql.clear()
            cancel_resp = self.client.post(
                f"/api/guest/orders/{db.order_id}/cancel?token={token}",
                json={"reason": "Test cancel"},
            )
            self.assertEqual(cancel_resp.status_code, 200)
            self.assertTrue(
                any("from public.orders where id = cast(:oid as uuid) for update" in q for q in seen_sql),
                "Expected guest cancel to lock public.orders row FOR UPDATE",
            )


if __name__ == "__main__":
    unittest.main()
