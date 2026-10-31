"""PortOne V2 test-only checkout, entitlement, refund and webhook handling.

Live collection and seller payouts are intentionally unsupported. Prices are
test-catalog values maintained by the share owner; real marketplace prices and
settlement are outside this integration.
"""
import base64
import hashlib
import hmac
import json
import time
import urllib.error
from urllib.parse import quote
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError

PORTONE_API = "https://api.portone.io"
MAX_ORDER_AGE = timedelta(minutes=15)
MAX_WEBHOOK_AGE_SECONDS = 300


def test_price_krw(share):
    """Return a validated test price, accepting only an integer KRW amount."""
    if not isinstance(share, dict):
        return None
    nested = share.get("marketplace_share")
    value = (nested.get("test_price_krw") if isinstance(nested, dict) else None)
    if value is None:
        value = share.get("test_price_krw")
    if type(value) is not int or not 100 <= value <= 100_000:
        return None
    return value


def entitlement_id(teacher_id, kind, share_id):
    key = f"{teacher_id}:{kind}:{share_id}".encode("utf-8")
    return hashlib.sha256(key).hexdigest()


def has_active_entitlement(db, teacher_id, kind, share_id):
    ref = db.collection("marketplaceEntitlements").document(
        entitlement_id(teacher_id, kind, share_id))
    snap = ref.get()
    row = snap.to_dict() if snap.exists else None
    return bool(row and row.get("buyer_id") == teacher_id and row.get("type") == kind
                and row.get("share_id") == share_id and row.get("status") == "active")


def require_marketplace_access(db, teacher_id, kind, share_id, share):
    """Fail closed for a priced share unless the teacher owns it or paid."""
    price = test_price_krw(share)
    if price is None or (isinstance(share, dict) and share.get("owner_id") == teacher_id):
        return
    if not has_active_entitlement(db, teacher_id, kind, share_id):
        raise IdentityError("이 자료는 결제가 확인된 교사만 이용할 수 있습니다.",
                            402, "MARKETPLACE_PAYMENT_REQUIRED")


class PortOneClient:
    """Minimal REST client using the official PortOne V2 API."""

    def __init__(self, api_secret, timeout=12):
        self.api_secret = api_secret
        self.timeout = timeout

    def _request(self, method, path, payload=None):
        body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(
            PORTONE_API + path, data=body, method=method,
            headers={"Authorization": "PortOne " + self.api_secret,
                     "Accept": "application/json",
                     **({"Content-Type": "application/json"} if body is not None else {})})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = response.read(1024 * 1024 + 1)
                if len(data) > 1024 * 1024:
                    raise ValueError("PortOne response too large")
                result = json.loads(data.decode("utf-8")) if data else {}
                if not isinstance(result, dict):
                    raise ValueError("Invalid PortOne response")
                return result
        except urllib.error.HTTPError as error:
            # Don't propagate the provider's body, which may contain payment data.
            raise IdentityError("결제 서비스 요청을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                502, "PORTONE_REQUEST_FAILED") from error
        except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as error:
            raise IdentityError("결제 서비스를 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "PORTONE_UNAVAILABLE") from error

    def get_payment(self, payment_id):
        return self._request("GET", "/payments/" + quote(payment_id, safe=""))

    def cancel_payment(self, payment_id, amount, reason):
        return self._request("POST", "/payments/" + quote(payment_id, safe="") + "/cancel",
                             {"amountToCancel": amount, "reason": reason})


class MarketplacePaymentService:
    """Owns test catalog pricing and server-verified marketplace payment state."""

    def __init__(self, settings, marketplace, portone_client=None, clock=None):
        self.settings = settings
        self.marketplace = marketplace
        self.db = marketplace.learning.db
        self.client = portone_client or PortOneClient(settings.portone_api_secret)
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    @property
    def enabled(self):
        return bool(getattr(self.settings, "marketplace_payment_test_ready", False))

    def _require_enabled(self):
        if not self.enabled:
            raise IdentityError("테스트 결제가 설정되지 않았습니다. 운영 결제는 비활성 상태입니다.",
                                503, "MARKETPLACE_TEST_PAYMENT_DISABLED")

    def public_config(self):
        ready = self.enabled
        return {"enabled": ready, "mode": "test" if ready else "off",
                "store_id": self.settings.portone_store_id if ready else "",
                "channel_key": self.settings.portone_channel_key if ready else "",
                "currency": "KRW", "live_payments": False,
                "message": "PortOne 테스트 결제만 이용할 수 있습니다." if ready
                else "결제 테스트 설정이 완료되지 않았습니다."}

    def _source(self, actor, kind, share_id):
        teacher_id = self.marketplace._teacher(actor)
        if kind not in {"problem", "game"} or not isinstance(share_id, str) or not share_id:
            raise IdentityError("자료 유형과 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if kind == "problem":
            ref = self.db.collection("problemShares").document(share_id)
            snap = ref.get()
            share = snap.to_dict() if snap.exists else None
            if not share or share.get("status") != "published":
                raise IdentityError("공개 중인 자료를 찾을 수 없습니다.", 404, "MARKETPLACE_ITEM_NOT_FOUND")
            return ref, share, share, share.get("title", ""), share.get("version", "")
        ref = self.db.collection("gameShares").document(share_id)
        snap = ref.get()
        share = snap.to_dict() if snap.exists else None
        if share and share.get("status") == "published" and self.marketplace.games._share_submission_is_current(share):
            return ref, share, share, share.get("title", ""), share.get("version", "")
        service = self.marketplace._server_game_service()
        if service is not None:
            record = service.marketplace_share_record(actor, share_id)
            doc = record["submission"]
            return (self.db.collection("serverGameSubmissions").document(share_id),
                    doc, doc.get("marketplace_share") or {}, doc.get("title", ""),
                    doc.get("version", ""))
        raise IdentityError("공개 중인 게임을 찾을 수 없습니다.", 404, "MARKETPLACE_ITEM_NOT_FOUND")

    def access_info(self, actor, kind, share_id, share, owner_id=None):
        teacher_id = self.marketplace._teacher(actor)
        price = test_price_krw(share)
        owner = owner_id or (share.get("owner_id") if isinstance(share, dict) else None)
        if price is None:
            return {"payment_required": False, "can_access": True,
                    "purchase_available": False, "price_krw": None,
                    "payment_status": "free"}
        entitled = owner == teacher_id or has_active_entitlement(self.db, teacher_id, kind, share_id)
        return {"payment_required": not (owner == teacher_id), "can_access": entitled,
                "purchase_available": bool(self.enabled and not entitled and owner != teacher_id),
                "price_krw": price, "payment_status": "owned" if owner == teacher_id
                else "purchased" if entitled else "test_purchase_required"}

    def require_access(self, actor, kind, share_id, share=None):
        teacher_id = self.marketplace._teacher(actor)
        if share is None:
            _, _, share, _, _ = self._source(actor, kind, share_id)
        require_marketplace_access(self.db, teacher_id, kind, share_id, share)

    def set_price(self, actor, payload):
        self._require_enabled()
        if not isinstance(payload, dict):
            raise IdentityError("가격 설정을 확인해 주세요.", 400, "INVALID_REQUEST")
        kind, share_id = payload.get("type"), payload.get("id")
        price = payload.get("price_krw")
        if price is not None and (type(price) is not int or not 100 <= price <= 100_000):
            raise IdentityError("테스트 가격은 100원~100,000원 정수로 입력해 주세요.",
                                400, "INVALID_TEST_PRICE")
        ref, doc, share, title, version = self._source(actor, kind, share_id)
        teacher_id = self.marketplace._teacher(actor)
        if doc.get("owner_id") != teacher_id:
            raise IdentityError("본인이 게시한 자료만 테스트 가격을 설정할 수 있습니다.",
                                403, "MARKETPLACE_OWNER_REQUIRED")
        now = self._clock()
        if kind == "game" and isinstance(doc.get("marketplace_share"), dict):
            nested = dict(doc.get("marketplace_share") or {})
            if price is None:
                nested.pop("test_price_krw", None)
                nested.pop("test_price_mode", None)
            else:
                nested.update({"test_price_krw": price, "test_price_mode": "portone_test",
                               "test_price_updated_at": now})
            ref.update({"marketplace_share": nested, "updated_at": now})
        else:
            if price is None:
                ref.update({"test_price_krw": None, "test_price_mode": None,
                            "test_price_updated_at": now})
            else:
                ref.update({"test_price_krw": price, "test_price_mode": "portone_test",
                            "test_price_updated_at": now})
        return {"id": share_id, "type": kind, "price_krw": price,
                "status": "test_price_set" if price is not None else "test_price_cleared",
                "title": title, "version": version}

    def _order_ref(self, order_id):
        return self.db.collection("marketplacePaymentOrders").document(order_id)

    def _entitlement_ref(self, buyer_id, kind, share_id):
        return self.db.collection("marketplaceEntitlements").document(
            entitlement_id(buyer_id, kind, share_id))

    def _active_order_ref(self, buyer_id, kind, share_id):
        key = hashlib.sha256(f"{buyer_id}:{kind}:{share_id}".encode("utf-8")).hexdigest()
        return self.db.collection("marketplacePaymentActiveOrders").document(key)

    @staticmethod
    def _safe_order(order_id, order, *, already_paid=False):
        return {"order_id": order_id, "payment_id": order.get("payment_id"),
                "type": order.get("type"), "share_id": order.get("share_id"),
                "title": order.get("title", ""), "amount_krw": order.get("amount_krw"),
                "status": order.get("status"), "created_at": order.get("created_at"),
                "updated_at": order.get("updated_at"), "refundable": order.get("status") == "paid",
                "already_paid": already_paid}

    def create_order(self, actor, payload):
        self._require_enabled()
        if not isinstance(payload, dict):
            raise IdentityError("결제 주문 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        kind, share_id, idempotency_key = payload.get("type"), payload.get("id"), payload.get("idempotency_key")
        if (not isinstance(idempotency_key, str) or not 8 <= len(idempotency_key) <= 200
                or not all(char.isalnum() or char in "-_.:" for char in idempotency_key)):
            raise IdentityError("중복 방지 키가 올바르지 않습니다.", 400, "IDEMPOTENCY_KEY_REQUIRED")
        teacher_id = self.marketplace._teacher(actor)
        _, share_doc, share_meta, title, version = self._source(actor, kind, share_id)
        owner_id = share_doc.get("owner_id")
        if owner_id == teacher_id:
            raise IdentityError("본인이 게시한 자료는 구매할 수 없습니다.", 400, "CANNOT_BUY_OWN_SHARE")
        price = test_price_krw(share_meta) or test_price_krw(share_doc)
        if price is None:
            raise IdentityError("이 자료에는 테스트 가격이 설정되지 않았습니다.", 409,
                                "MARKETPLACE_ITEM_NOT_FOR_TEST_SALE")
        if has_active_entitlement(self.db, teacher_id, kind, share_id):
            return {"status": "paid", "already_paid": True, "can_access": True}
        fingerprint = hashlib.sha256(
            f"{teacher_id}:{kind}:{share_id}:{version}:{idempotency_key}".encode("utf-8")).hexdigest()
        order_id = "tg-" + fingerprint[:32]
        payment_id = "tgpay-" + fingerprint[:32]
        now = self._clock()
        record = {"id": order_id, "payment_id": payment_id, "buyer_id": teacher_id,
                  "seller_id": owner_id, "type": kind, "share_id": share_id,
                  "title": str(title)[:200], "version": str(version)[:80],
                  "amount_krw": price, "currency": "KRW", "status": "pending",
                  "idempotency_fingerprint": fingerprint, "created_at": now,
                  "updated_at": now, "expires_at": now + MAX_ORDER_AGE,
                  "payment_mode": "test"}
        ref = self._order_ref(order_id)
        active_ref = self._active_order_ref(teacher_id, kind, share_id)

        @self.marketplace.learning.identity._transactional
        def create(transaction):
            active_snap = active_ref.get(transaction=transaction)
            active = active_snap.to_dict() if active_snap.exists else None
            if active and isinstance(active.get("order_id"), str):
                active_order_snap = self._order_ref(active["order_id"]).get(transaction=transaction)
                active_order = active_order_snap.to_dict() if active_order_snap.exists else None
                if active_order and active_order.get("status") in {"pending", "paid", "refund_pending"}:
                    if active_order.get("buyer_id") != teacher_id or active_order.get("share_id") != share_id:
                        raise IdentityError("기존 활성 결제 주문의 소유권이 다릅니다.", 409,
                                            "PAYMENT_ORDER_CONFLICT")
                    if active_order.get("status") == "refund_pending":
                        raise IdentityError("환불 확인이 끝날 때까지 새 주문을 만들 수 없습니다.",
                                            409, "PAYMENT_REFUND_PENDING")
                    return self._safe_order(active_order["id"], active_order,
                                            already_paid=active_order.get("status") == "paid")
            existing_snap = ref.get(transaction=transaction)
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing:
                if existing.get("buyer_id") != teacher_id or existing.get("idempotency_fingerprint") != fingerprint:
                    raise IdentityError("기존 주문 정보가 요청과 일치하지 않습니다.", 409,
                                        "PAYMENT_ORDER_CONFLICT")
                if existing.get("status") not in {"pending", "paid", "refund_pending"}:
                    raise IdentityError("종료된 주문입니다. 새 결제 시도를 시작해 주세요.", 409,
                                        "PAYMENT_ORDER_CLOSED")
                return self._safe_order(order_id, existing, already_paid=existing.get("status") == "paid")
            transaction.create(ref, record)
            transaction.set(active_ref, {"buyer_id": teacher_id, "type": kind,
                                         "share_id": share_id, "order_id": order_id,
                                         "updated_at": now})
            return self._safe_order(order_id, record)
        return create(self.db.transaction())

    def _verified_test_payment(self, order, payment_id):
        if payment_id != order.get("payment_id"):
            raise IdentityError("결제 식별자가 주문과 일치하지 않습니다.", 409, "PAYMENT_ID_MISMATCH")
        payment = self.client.get_payment(payment_id)
        amount = payment.get("amount") if isinstance(payment.get("amount"), dict) else {}
        channel = payment.get("channel") if isinstance(payment.get("channel"), dict) else {}
        if (payment.get("paymentId") != payment_id
                or payment.get("storeId") != self.settings.portone_store_id
                or payment.get("status") != "PAID"
                or amount.get("total") != order.get("amount_krw")
                or amount.get("currency") != "KRW"
                or channel.get("type") != "TEST"
                or payment.get("orderName") != order.get("title")):
            raise IdentityError("결제 금액·상태·주문 정보가 확인되지 않아 권한을 부여하지 않았습니다.",
                                409, "PAYMENT_VERIFICATION_FAILED")
        return payment

    def _grant_entitlement(self, order_id, order, payment_id):
        order_ref = self._order_ref(order_id)
        entitlement_ref = self._entitlement_ref(order["buyer_id"], order["type"], order["share_id"])
        now = self._clock()

        @self.marketplace.learning.identity._transactional
        def grant(transaction):
            order_snap = order_ref.get(transaction=transaction)
            ent_snap = entitlement_ref.get(transaction=transaction)
            current = order_snap.to_dict() if order_snap.exists else None
            entitlement = ent_snap.to_dict() if ent_snap.exists else None
            if not current or current.get("payment_id") != payment_id:
                raise IdentityError("결제 주문을 확인할 수 없습니다.", 404, "PAYMENT_ORDER_NOT_FOUND")
            if current.get("status") == "paid":
                return self._safe_order(order_id, current, already_paid=True)
            if current.get("status") == "refund_pending":
                return self._safe_order(order_id, current)
            if current.get("status") != "pending":
                raise IdentityError("현재 주문 상태에서는 권한을 부여할 수 없습니다.", 409,
                                    "PAYMENT_ORDER_NOT_PAYABLE")
            if entitlement and (entitlement.get("buyer_id") != current.get("buyer_id")
                                or entitlement.get("share_id") != current.get("share_id")):
                raise IdentityError("기존 이용 권한 기록과 충돌합니다.", 409,
                                    "MARKETPLACE_ENTITLEMENT_CONFLICT")
            paid = {**current, "status": "paid", "updated_at": now,
                    "portone_payment_status": "PAID", "verified_payment_id": payment_id}
            transaction.set(order_ref, paid)
            transaction.set(entitlement_ref, {
                "id": entitlement_ref.id, "buyer_id": current["buyer_id"],
                "seller_id": current["seller_id"], "type": current["type"],
                "share_id": current["share_id"], "status": "active",
                "order_id": order_id, "payment_id": payment_id,
                "amount_krw": current["amount_krw"], "currency": "KRW",
                "payment_mode": "test", "granted_at": now, "updated_at": now})
            return self._safe_order(order_id, paid)
        return grant(self.db.transaction())

    def complete_order(self, actor, payload):
        self._require_enabled()
        teacher_id = self.marketplace._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("결제 확인 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        order_id, payment_id = payload.get("order_id"), payload.get("payment_id")
        if not isinstance(order_id, str) or not order_id.startswith("tg-"):
            raise IdentityError("주문 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        snap = self._order_ref(order_id).get()
        order = snap.to_dict() if snap.exists else None
        if not order or order.get("buyer_id") != teacher_id:
            raise IdentityError("본인 결제 주문을 찾을 수 없습니다.", 404, "PAYMENT_ORDER_NOT_FOUND")
        if order.get("status") == "paid":
            return self._safe_order(order_id, order, already_paid=True)
        payment = self._verified_test_payment(order, payment_id)
        return self._grant_entitlement(order_id, order, payment.get("paymentId"))

    def list_orders(self, actor):
        teacher_id = self.marketplace._teacher(actor)
        rows = []
        for snap in (self.db.collection("marketplacePaymentOrders")
                     .where("buyer_id", "==", teacher_id).limit(100).stream()):
            row = snap.to_dict() or {}
            rows.append(self._safe_order(snap.id, row))
        rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        return {"orders": rows, "payment_mode": "test" if self.enabled else "off",
                "live_payments": False}

    def _finalize_refund(self, order_id, order, cancellation_id=None):
        order_ref = self._order_ref(order_id)
        entitlement_ref = self._entitlement_ref(order["buyer_id"], order["type"], order["share_id"])
        active_ref = self._active_order_ref(order["buyer_id"], order["type"], order["share_id"])
        now = self._clock()

        @self.marketplace.learning.identity._transactional
        def finalize(transaction):
            order_snap = order_ref.get(transaction=transaction)
            ent_snap = entitlement_ref.get(transaction=transaction)
            active_snap = active_ref.get(transaction=transaction)
            current = order_snap.to_dict() if order_snap.exists else None
            entitlement = ent_snap.to_dict() if ent_snap.exists else None
            active = active_snap.to_dict() if active_snap.exists else None
            if not current or current.get("buyer_id") != order.get("buyer_id"):
                raise IdentityError("환불 주문을 확인할 수 없습니다.", 404, "PAYMENT_ORDER_NOT_FOUND")
            if current.get("status") == "refunded":
                return self._safe_order(order_id, current)
            if current.get("status") not in {"paid", "refund_pending"}:
                raise IdentityError("환불 가능한 결제 상태가 아닙니다.", 409, "PAYMENT_NOT_REFUNDABLE")
            refunded = {**current, "status": "refunded", "updated_at": now,
                        "refund_completed_at": now, "cancellation_id": cancellation_id}
            transaction.set(order_ref, refunded)
            if entitlement:
                if (entitlement.get("buyer_id") != current.get("buyer_id")
                        or entitlement.get("order_id") != order_id):
                    raise IdentityError("이용 권한 기록의 소유자가 주문과 다릅니다.", 409,
                                        "MARKETPLACE_ENTITLEMENT_CONFLICT")
                transaction.set(entitlement_ref, {**entitlement, "status": "revoked",
                                                   "revoked_at": now, "updated_at": now,
                                                   "revoked_reason": "portone_test_refund"})
            if active and active.get("order_id") == order_id:
                transaction.delete(active_ref)
            return self._safe_order(order_id, refunded)
        return finalize(self.db.transaction())

    def refund_order(self, actor, payload):
        self._require_enabled()
        buyer_id = self.marketplace._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("환불 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        order_id = payload.get("order_id")
        reason = payload.get("reason")
        if (not isinstance(order_id, str) or not order_id.startswith("tg-")
                or not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500):
            raise IdentityError("환불 사유를 5~500자로 입력해 주세요.", 400, "INVALID_REQUEST")
        ref = self._order_ref(order_id)
        snap = ref.get()
        order = snap.to_dict() if snap.exists else None
        if not order or order.get("buyer_id") != buyer_id:
            raise IdentityError("본인 환불 주문을 찾을 수 없습니다.", 404, "PAYMENT_ORDER_NOT_FOUND")
        if order.get("status") == "refunded":
            return self._safe_order(order_id, order)
        if order.get("status") == "refund_pending":
            return self._safe_order(order_id, order)
        if order.get("status") != "paid":
            raise IdentityError("환불 가능한 테스트 결제가 아닙니다.", 409, "PAYMENT_NOT_REFUNDABLE")
        result = self.client.cancel_payment(order["payment_id"], order["amount_krw"], reason.strip())
        cancellation = result.get("cancellation") if isinstance(result.get("cancellation"), dict) else {}
        status = result.get("status") or cancellation.get("status")
        cancellation_id = cancellation.get("id") or result.get("cancellationId")
        if status == "SUCCEEDED":
            return self._finalize_refund(order_id, order, cancellation_id)
        if status == "REQUESTED":
            now = self._clock()
            @self.marketplace.learning.identity._transactional
            def pending(transaction):
                current_snap = ref.get(transaction=transaction)
                current = current_snap.to_dict() if current_snap.exists else None
                if not current or current.get("buyer_id") != buyer_id:
                    raise IdentityError("환불 주문을 확인할 수 없습니다.", 404, "PAYMENT_ORDER_NOT_FOUND")
                if current.get("status") == "refunded":
                    return self._safe_order(order_id, current)
                if current.get("status") not in {"paid", "refund_pending"}:
                    raise IdentityError("현재 주문 상태에서는 환불 대기 처리할 수 없습니다.", 409,
                                        "PAYMENT_NOT_REFUNDABLE")
                updated = {**current, "status": "refund_pending", "updated_at": now,
                           "cancellation_id": cancellation_id}
                transaction.set(ref, updated)
                return self._safe_order(order_id, updated)
            return pending(self.db.transaction())
        if status == "FAILED":
            raise IdentityError("PortOne에서 테스트 환불을 완료하지 못했습니다.", 409,
                                "PORTONE_REFUND_FAILED")
        raise IdentityError("환불 처리 상태를 확인할 수 없어 이용 권한은 유지됩니다.", 502,
                            "PORTONE_REFUND_UNVERIFIED")

    @staticmethod
    def _webhook_signature_valid(raw_body, headers, secret, now_seconds=None):
        webhook_id = headers.get("webhook-id", "")
        timestamp = headers.get("webhook-timestamp", "")
        signature_header = headers.get("webhook-signature", "")
        if not webhook_id or not timestamp or not signature_header:
            return False
        try:
            timestamp_int = int(timestamp)
            now_seconds = int(time.time() if now_seconds is None else now_seconds)
            if abs(now_seconds - timestamp_int) > MAX_WEBHOOK_AGE_SECONDS:
                return False
            encoded_secret = secret.removeprefix("whsec_")
            key = base64.b64decode(encoded_secret, validate=True)
        except (ValueError, TypeError):
            return False
        signed = webhook_id.encode("utf-8") + b"." + timestamp.encode("ascii") + b"." + raw_body
        expected = "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode("ascii")
        return any(hmac.compare_digest(expected, token.strip())
                   for token in signature_header.split())

    def handle_webhook(self, raw_body, headers):
        if not getattr(self.settings, "portone_webhook_secret", ""):
            raise IdentityError("PortOne 웹훅 검증 키가 설정되지 않았습니다.", 503,
                                "PORTONE_WEBHOOK_DISABLED")
        if not self._webhook_signature_valid(raw_body, headers, self.settings.portone_webhook_secret):
            raise IdentityError("PortOne 웹훅 서명이 올바르지 않습니다.", 401,
                                "PORTONE_WEBHOOK_SIGNATURE_INVALID")
        try:
            event = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            raise IdentityError("웹훅 본문 형식이 올바르지 않습니다.", 400,
                                "PORTONE_WEBHOOK_INVALID") from error
        if not isinstance(event, dict):
            raise IdentityError("웹훅 본문 형식이 올바르지 않습니다.", 400, "PORTONE_WEBHOOK_INVALID")
        event_id = str(headers.get("webhook-id", ""))[:200]
        event_type = event.get("type")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        payment_id = data.get("paymentId") or (data.get("payment") or {}).get("paymentId")
        if not isinstance(payment_id, str) or not payment_id.startswith("tgpay-"):
            return {"received": True, "ignored": True}
        event_ref = self.db.collection("marketplacePaymentWebhooks").document(
            hashlib.sha256(event_id.encode("utf-8")).hexdigest())
        if event_ref.get().exists:
            return {"received": True, "duplicate": True}
        payment = self.client.get_payment(payment_id)
        # Orders use the same stable suffix for their id and provider payment ID.
        order_id = "tg-" + payment_id.removeprefix("tgpay-")
        order_ref = self._order_ref(order_id)
        order_snap = order_ref.get()
        order = order_snap.to_dict() if order_snap.exists else None
        if not order:
            return {"received": True, "ignored": True}
        if event_type == "Transaction.Paid":
            self._verified_test_payment(order, payment_id)
            self._grant_entitlement(order_id, order, payment_id)
        elif event_type == "Transaction.Cancelled":
            amount = payment.get("amount") if isinstance(payment.get("amount"), dict) else {}
            cancelled = amount.get("cancelled")
            total = amount.get("total")
            if (payment.get("status") == "CANCELLED"
                    or (type(cancelled) is int and type(total) is int and cancelled >= total)):
                cancellation = data.get("cancellation") if isinstance(data.get("cancellation"), dict) else {}
                if order.get("status") in {"paid", "refund_pending"}:
                    self._finalize_refund(order_id, order, cancellation.get("id"))
                elif order.get("status") == "pending":
                    active_ref = self._active_order_ref(order["buyer_id"], order["type"], order["share_id"])
                    now = self._clock()
                    @self.marketplace.learning.identity._transactional
                    def close_pending(transaction):
                        current_snap = order_ref.get(transaction=transaction)
                        active_snap = active_ref.get(transaction=transaction)
                        current = current_snap.to_dict() if current_snap.exists else None
                        active = active_snap.to_dict() if active_snap.exists else None
                        if current and current.get("status") == "pending":
                            transaction.update(order_ref, {"status": "cancelled", "updated_at": now})
                            if active and active.get("order_id") == order_id:
                                transaction.delete(active_ref)
                    close_pending(self.db.transaction())
        elif event_type == "Transaction.CancelPending":
            if order.get("status") == "paid":
                order_ref.update({"status": "refund_pending", "updated_at": self._clock()})
        event_ref.set({"id": event_id, "type": event_type, "received_at": self._clock(),
                       "payment_id": payment_id, "order_id": order_id})
        return {"received": True, "processed": True}
