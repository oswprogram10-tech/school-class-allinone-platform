"""Synthetic PortOne checkout, entitlement, refund and webhook tests."""
import base64
import hashlib
import hmac
import json
from types import SimpleNamespace
from unittest import mock

try:
    from tests.test_marketplace import MarketplaceTestBase, TEACHER_A, TEACHER_B
except ImportError:
    from test_marketplace import MarketplaceTestBase, TEACHER_A, TEACHER_B
from cloud.identity import IdentityError
from cloud.config import Settings
from cloud.marketplace_payments import MarketplacePaymentService, has_active_entitlement


class FakePortOne:
    def __init__(self):
        self.payment = {}
        self.cancel_result = {"status": "SUCCEEDED", "cancellation": {"id": "cancel-synthetic"}}

    def get_payment(self, payment_id):
        return {"paymentId": payment_id, **self.payment}

    def cancel_payment(self, payment_id, amount, reason):
        self.last_cancel = (payment_id, amount, reason)
        return self.cancel_result


class MarketplacePaymentTests(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.share_id, _ = self.seed_problem_share(TEACHER_A, 4242)
        self.portone = FakePortOne()
        self.settings = SimpleNamespace(
            marketplace_payment_mode="test", marketplace_payment_test_ready=True,
            portone_store_id="synthetic-store", portone_channel_key="synthetic-test-channel",
            portone_api_secret="not-a-real-secret", portone_webhook_secret="")
        self.payments = MarketplacePaymentService(self.settings, self.market, self.portone)
        self.market.payment_service = self.payments
        self.payments.set_price(TEACHER_A, {
            "type": "problem", "id": self.share_id, "price_krw": 1200})

    def _order_and_payment(self):
        order = self.payments.create_order(TEACHER_B, {
            "type": "problem", "id": self.share_id,
            "idempotency_key": "synthetic-order-0001"})
        self.portone.payment = {
            "storeId": self.settings.portone_store_id, "status": "PAID",
            "amount": {"total": order["amount_krw"], "currency": "KRW"},
            "orderName": order["title"], "channel": {"type": "TEST"},
        }
        return order

    def test_unpaid_item_hides_package_and_allows_no_import(self):
        detail = self.market.item(TEACHER_B, "problem", self.share_id)
        self.assertTrue(detail["payment_required"])
        self.assertFalse(detail["can_access"])
        self.assertNotIn("package", detail)
        with self.assertRaises(IdentityError) as caught:
            self.learning.get_problem_share(TEACHER_B, self.share_id)
        self.assertEqual(caught.exception.code, "MARKETPLACE_PAYMENT_REQUIRED")
        page = self.market.search(TEACHER_B, {"type": ["problem"]})
        row = next(item for item in page["items"] if item["id"] == self.share_id)
        self.assertEqual(row["price_krw"], 1200)
        self.assertFalse(row["can_access"])
        with self.assertRaises(IdentityError) as download_error:
            self.market.download(TEACHER_B, "problem", self.share_id)
        self.assertEqual(download_error.exception.code, "MARKETPLACE_PAYMENT_REQUIRED")
        with self.assertRaises(IdentityError) as copy_error:
            self.market.copy_and_assign(TEACHER_B, {
                "reviewed": True, "idempotency_key": "synthetic-payment-guard",
                "type": "problem", "id": self.share_id, "class_id": "synthetic-class"})
        self.assertEqual(copy_error.exception.code, "MARKETPLACE_PAYMENT_REQUIRED")
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "합성 유료 문항", "subject": "과학",
                        "body": "상태 변화를 설명하세요.", "evaluation_mode": "score"},
            "rubrics": [{"label": "개념 설명", "max_score": 2,
                         "description": "과학 개념을 설명합니다.", "level_guide": {},
                         "student_description": ""}],
        })
        published = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True,
            "privacy_reviewed": True})
        import_share_id = published["id"]
        self.payments.set_price(TEACHER_A, {
            "type": "problem", "id": import_share_id, "price_krw": 1200})
        share = self.db.collection("problemShares").document(import_share_id).get().to_dict()
        preview = self.learning.preview_problem_package(TEACHER_B, share["package"])
        with self.assertRaises(IdentityError) as import_error:
            self.learning.import_problem_package(TEACHER_B, {
                "package": share["package"], "preview_hash": preview["preview_hash"],
                "reviewed": True, "share_id": import_share_id})
        self.assertEqual(import_error.exception.code, "MARKETPLACE_PAYMENT_REQUIRED")

    def test_server_verified_payment_grants_access_idempotently(self):
        order = self._order_and_payment()
        second_click = self.payments.create_order(TEACHER_B, {
            "type": "problem", "id": self.share_id,
            "idempotency_key": "synthetic-order-duplicate-click"})
        self.assertEqual(second_click["order_id"], order["order_id"])
        complete = self.payments.complete_order(TEACHER_B, {
            "order_id": order["order_id"], "payment_id": order["payment_id"]})
        duplicate = self.payments.complete_order(TEACHER_B, {
            "order_id": order["order_id"], "payment_id": order["payment_id"]})
        self.assertEqual(complete["status"], "paid")
        self.assertTrue(duplicate["already_paid"])
        self.assertTrue(has_active_entitlement(self.db, TEACHER_B["id"], "problem", self.share_id))
        detail = self.market.item(TEACHER_B, "problem", self.share_id)
        self.assertTrue(detail["can_access"])
        self.assertIn("package", detail)
        self.assertEqual(self.payments.list_orders(TEACHER_B)["orders"][0]["status"], "paid")

    def test_payment_mismatch_never_grants_access(self):
        order = self._order_and_payment()
        self.portone.payment["amount"]["total"] += 1
        with self.assertRaises(IdentityError) as caught:
            self.payments.complete_order(TEACHER_B, {
                "order_id": order["order_id"], "payment_id": order["payment_id"]})
        self.assertEqual(caught.exception.code, "PAYMENT_VERIFICATION_FAILED")
        self.assertFalse(has_active_entitlement(self.db, TEACHER_B["id"], "problem", self.share_id))

    def test_synchronous_refund_revokes_entitlement(self):
        order = self._order_and_payment()
        self.payments.complete_order(TEACHER_B, {
            "order_id": order["order_id"], "payment_id": order["payment_id"]})
        refunded = self.payments.refund_order(TEACHER_B, {
            "order_id": order["order_id"], "reason": "합성 테스트 환불"})
        self.assertEqual(refunded["status"], "refunded")
        self.assertFalse(has_active_entitlement(self.db, TEACHER_B["id"], "problem", self.share_id))
        self.assertFalse(self.market.item(TEACHER_B, "problem", self.share_id)["can_access"])

    def test_requested_refund_keeps_access_until_portone_confirms(self):
        order = self._order_and_payment()
        self.payments.complete_order(TEACHER_B, {
            "order_id": order["order_id"], "payment_id": order["payment_id"]})
        self.portone.cancel_result = {"status": "REQUESTED", "cancellation": {"id": "cancel-pending"}}
        pending = self.payments.refund_order(TEACHER_B, {
            "order_id": order["order_id"], "reason": "합성 테스트 환불 대기"})
        self.assertEqual(pending["status"], "refund_pending")
        late_browser_return = self.payments.complete_order(TEACHER_B, {
            "order_id": order["order_id"], "payment_id": order["payment_id"]})
        self.assertEqual(late_browser_return["status"], "refund_pending")
        self.assertTrue(has_active_entitlement(self.db, TEACHER_B["id"], "problem", self.share_id))

    def test_test_price_is_owner_only_and_live_mode_is_never_ready(self):
        with self.assertRaises(IdentityError) as caught:
            self.payments.set_price(TEACHER_B, {
                "type": "problem", "id": self.share_id, "price_krw": 500})
        self.assertEqual(caught.exception.code, "MARKETPLACE_OWNER_REQUIRED")
        self.settings.marketplace_payment_mode = "live"
        self.settings.marketplace_payment_test_ready = False
        with self.assertRaises(IdentityError) as disabled:
            self.payments.create_order(TEACHER_B, {
                "type": "problem", "id": self.share_id,
                "idempotency_key": "synthetic-order-0002"})
        self.assertEqual(disabled.exception.code, "MARKETPLACE_TEST_PAYMENT_DISABLED")

    def test_settings_require_complete_test_credentials_and_reject_live_mode(self):
        common = {
            "THINKGROW_MARKETPLACE_PAYMENT_MODE": "test",
            "THINKGROW_PORTONE_STORE_ID": "synthetic-store",
            "THINKGROW_PORTONE_CHANNEL_KEY": "synthetic-channel",
            "THINKGROW_PORTONE_API_SECRET": "synthetic-api-secret",
        }
        partial = Settings.load(common)
        self.assertFalse(partial.marketplace_payment_test_ready)
        ready = Settings.load({**common, "THINKGROW_PORTONE_WEBHOOK_SECRET": "whsec-synthetic"})
        self.assertTrue(ready.marketplace_payment_test_ready)
        with self.assertRaises(ValueError):
            Settings.load({"THINKGROW_MARKETPLACE_PAYMENT_MODE": "live"})

    def test_webhook_signature_requires_exact_raw_body_and_fresh_timestamp(self):
        key = b"synthetic-webhook-key"
        secret = "whsec_" + base64.b64encode(key).decode("ascii")
        raw = json.dumps({"type": "Transaction.Paid"}, separators=(",", ":")).encode()
        headers = {"webhook-id": "evt-synthetic", "webhook-timestamp": "1000"}
        signed = b"evt-synthetic.1000." + raw
        headers["webhook-signature"] = "v1," + base64.b64encode(
            hmac.new(key, signed, hashlib.sha256).digest()).decode("ascii")
        self.assertTrue(MarketplacePaymentService._webhook_signature_valid(
            raw, headers, secret, now_seconds=1000))
        self.assertFalse(MarketplacePaymentService._webhook_signature_valid(
            raw + b" ", headers, secret, now_seconds=1000))
        self.assertFalse(MarketplacePaymentService._webhook_signature_valid(
            raw, headers, secret, now_seconds=1400))

    def test_signed_paid_webhook_grants_entitlement_and_deduplicates(self):
        order = self._order_and_payment()
        self.settings.portone_webhook_secret = "whsec_" + base64.b64encode(
            b"synthetic-webhook-key").decode("ascii")
        raw = json.dumps({"type": "Transaction.Paid",
                          "data": {"paymentId": order["payment_id"]}},
                         separators=(",", ":")).encode("utf-8")
        webhook_id, timestamp = "evt-synthetic-paid", "1000"
        signed = webhook_id.encode() + b"." + timestamp.encode() + b"." + raw
        signature = base64.b64encode(hmac.new(
            b"synthetic-webhook-key", signed, hashlib.sha256).digest()).decode("ascii")
        headers = {"webhook-id": webhook_id, "webhook-timestamp": timestamp,
                   "webhook-signature": "v1," + signature}
        with mock.patch("cloud.marketplace_payments.time.time", return_value=1000):
            result = self.payments.handle_webhook(raw, headers)
            duplicate = self.payments.handle_webhook(raw, headers)
        self.assertTrue(result["processed"])
        self.assertTrue(duplicate["duplicate"])
        self.assertTrue(has_active_entitlement(self.db, TEACHER_B["id"], "problem", self.share_id))
