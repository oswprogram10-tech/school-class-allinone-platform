"""승인 증명서 (plan P6): the online service signs approved static games, the 설치판 verifies.

``cloud/market_certificate.py`` signs and ``서버/game_crypto.verify_market_certificate``
verifies. The cloud image cannot import ``서버/``, so this test signs on one side and
verifies on the other. Keys here are throwaway synthetic keys made per test run; the
real marketplace key is created and kept by the operator, never in the repository.
"""
import base64
import hashlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from cloud import market_certificate
from 서버 import game_crypto

PACKAGE = b"PK synthetic approved package bytes"
PACKAGE_SHA = hashlib.sha256(PACKAGE).hexdigest()


def synthetic_key(key_id="market-test-1"):
    seed = os.urandom(32)
    public = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return (key_id, seed), {key_id: public.hex()}


def issue(key, **changes):
    fields = {"share_id": "share-1", "game_id": "synthetic-game", "version": "1.0.0",
              "package_sha256": PACKAGE_SHA, "approved_at": "2026-11-13T00:00:00+00:00"}
    fields.update(changes)
    return market_certificate.issue(key=key, **fields)


class CertificateParityTests(unittest.TestCase):
    def setUp(self):
        self.key, self.trusted = synthetic_key()

    def test_both_sides_agree_on_format_fields_and_signed_bytes(self):
        self.assertEqual(market_certificate.CERTIFICATE_FORMAT, game_crypto.MARKET_CERT_FORMAT)
        self.assertEqual(market_certificate.PAYLOAD_FIELDS, game_crypto.MARKET_CERT_FIELDS)
        cert = issue(self.key, game_id="합성-게임")
        self.assertEqual(market_certificate.canonical_payload(cert["payload"]),
                         game_crypto.market_certificate_payload_bytes(cert["payload"]))
        self.assertEqual(set(cert["payload"]), set(game_crypto.MARKET_CERT_FIELDS))

    def test_cloud_certificate_verifies_on_the_installed_version(self):
        cert = issue(self.key)
        self.assertEqual(game_crypto.verify_market_certificate(
            cert, PACKAGE, expected_game_id="synthetic-game", expected_version="1.0.0",
            trusted_keys=self.trusted), (True, "market-test-1"))

    def test_tampering_and_mismatches_are_refused(self):
        cert = issue(self.key)
        verify = lambda c, data=PACKAGE, **kw: game_crypto.verify_market_certificate(
            c, data, trusted_keys=kw.pop("trusted", self.trusted), **kw)[0]
        self.assertFalse(verify(cert, PACKAGE + b"x"), "changed package bytes")
        for field, value in (("version", "9.9.9"), ("game_id", "other-game"), ("share_id", "share-2"),
                             ("approved_at", "2030-01-01T00:00:00+00:00")):
            forged = {"payload": {**cert["payload"], field: value}, "signature": cert["signature"]}
            self.assertFalse(verify(forged), field)
        self.assertFalse(verify(cert, trusted={}), "no trusted key")
        _, other = synthetic_key()
        self.assertFalse(verify(cert, trusted=other), "same key id, different key")
        self.assertFalse(verify(cert, expected_game_id="other-game"))
        self.assertFalse(verify(cert, expected_version="2.0.0"))
        server_cert = {"payload": {**cert["payload"], "runtime_type": "node_builtin"},
                       "signature": cert["signature"]}
        self.assertFalse(verify(server_cert))
        extra = {"payload": {**cert["payload"], "extra": "x"}, "signature": cert["signature"]}
        self.assertFalse(verify(extra))
        for broken in (None, {}, {"payload": cert["payload"]}, {"payload": "x", "signature": "y"},
                       {"payload": cert["payload"], "signature": "zz"}):
            self.assertFalse(verify(broken), broken)
        self.assertFalse(verify(cert, None))

    def test_the_shipped_trust_store_has_no_key_yet(self):
        """Until the operator adds the marketplace public key, nothing is trusted."""
        self.assertEqual(dict(game_crypto.TRUSTED_MARKET_CERT_KEYS), {})
        ok, reason = game_crypto.verify_market_certificate(issue(self.key), PACKAGE)
        self.assertFalse(ok)
        self.assertIn("신뢰할 수 없는", reason)


class SigningKeySettingTests(unittest.TestCase):
    def test_not_configured_means_no_certificate(self):
        self.assertIsNone(market_certificate.signing_key({}))
        self.assertIsNone(issue(None))

    def test_half_or_malformed_settings_fail_loudly(self):
        seed_hex = os.urandom(32).hex()
        for env in ({market_certificate.SEED_ENV: seed_hex},
                    {market_certificate.KEY_ID_ENV: "market-1"},
                    {market_certificate.KEY_ID_ENV: "market-1", market_certificate.SEED_ENV: "abcd"},
                    {market_certificate.KEY_ID_ENV: "market-1", market_certificate.SEED_ENV: "zz" * 32},
                    {market_certificate.KEY_ID_ENV: "Bad Id", market_certificate.SEED_ENV: seed_hex}):
            with self.subTest(env=sorted(env)), self.assertRaises(RuntimeError):
                market_certificate.signing_key(env)
        key = market_certificate.signing_key({market_certificate.KEY_ID_ENV: "market-1",
                                              market_certificate.SEED_ENV: seed_hex})
        self.assertEqual(key, ("market-1", bytes.fromhex(seed_hex)))

    def test_issue_refuses_incomplete_fields(self):
        key, _ = synthetic_key()
        with self.assertRaises(ValueError):
            issue(key, package_sha256="not-a-hash")
        with self.assertRaises(ValueError):
            issue(key, approved_at=None)


class ApprovalIssuesCertificateTests(unittest.TestCase):
    """Approving a public static submission stores a certificate the 설치판 accepts."""

    def setUp(self):
        import test_game_visibility_integration as gv

        self.gv = gv
        self.base = gv.GameVisibilityIntegrationTests("test_02_static_game_public_auto_publishes_upon_approval")
        env = mock.patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.key, self.trusted = synthetic_key("market-approval-1")

    def approve(self, module_id):
        zip_bytes = self.gv.make_static_zip(module_id, title="증명서 게임")
        submission = self.base.games.submit_game_package(self.gv.TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii")})
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.base.games.approve_submission(self.gv.TEACHER_REVIEWER, submission["id"])
        share = self.base.games.get_game_share(self.gv.TEACHER_B, approved["marketplace_share_id"])
        return zip_bytes, approved, share

    def test_configured_key_signs_the_approved_bytes(self):
        os.environ[market_certificate.KEY_ID_ENV] = self.key[0]
        os.environ[market_certificate.SEED_ENV] = self.key[1].hex()
        zip_bytes, approved, share = self.approve("mod-cert-signed")
        cert = share["approval_certificate"]
        self.assertEqual(cert["payload"]["share_id"], approved["marketplace_share_id"])
        self.assertEqual(cert["payload"]["game_id"], "mod-cert-signed")
        stored = self.base.db.collection("gameSubmissions").document(approved["id"]).get().to_dict()
        self.assertEqual(cert["payload"]["approved_at"], stored["approval"]["approved_at"])
        self.assertEqual(cert["payload"]["package_sha256"], hashlib.sha256(zip_bytes).hexdigest())
        self.assertEqual(game_crypto.verify_market_certificate(
            cert, zip_bytes, expected_game_id="mod-cert-signed", trusted_keys=self.trusted),
            (True, "market-approval-1"))

    def test_without_a_key_approval_still_publishes(self):
        _, approved, share = self.approve("mod-cert-unsigned")
        self.assertTrue(approved["marketplace_shared"])
        self.assertIsNone(share["approval_certificate"])

    def test_bad_key_setting_stops_before_approval(self):
        os.environ[market_certificate.KEY_ID_ENV] = "market-1"
        os.environ[market_certificate.SEED_ENV] = "abcd"
        with self.assertRaises(self.gv.IdentityError) as caught:
            self.approve("mod-cert-misconfigured")
        self.assertEqual(caught.exception.code, "MARKET_CERT_KEY_MISCONFIGURED")
        pending = list(self.base.db.collection("gameSubmissions").stream())
        self.assertTrue(pending and all((s.to_dict() or {}).get("status") == "pending_review" for s in pending))


if __name__ == "__main__":
    unittest.main()
