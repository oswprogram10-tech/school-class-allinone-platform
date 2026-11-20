"""Synthetic issuer protocol checks: real RSA signing, no external calls or real accounts."""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cloud.identity import IdentityError
from cloud.oidc_provider import dispatch_oidc_route, _digest
from test_classroom_toolkit import MockFirestore, MockIdentityService, MockDocumentReference


class Handler:
    def __init__(self, path, method="GET", headers=None, body=b""):
        self.path=path; self.command=method; self.headers=headers or {}; self.rfile=io.BytesIO(body)
        self.status=None; self.value=None; self.response_headers={}
    def cookie_value(self):return "synthetic-session"
    def send_json(self,status,value):self.status=status;self.value=value
    def reply(self,status,body,content_type,headers=()):self.status=status;self.body=body;self.content_type=content_type;self.response_headers=dict(headers)


class OidcFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.pem=cls.key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode()

    def setUp(self):
        self.db=MockFirestore();self.identity=MockIdentityService(self.db)
        self.profile={"id":"teacher-a","name":"합성 교사","role":"teacher","school_id":"school-a","membership_status":"active"}
        self.identity.session=lambda token:dict(self.profile)
        self.settings=SimpleNamespace(mode="cloud",public_origin="https://schoolclassscorecheck.web.app")
        env={"THINKGROW_OIDC_ENABLED":"1","THINKGROW_OIDC_KEY_ID":"synthetic-key","THINKGROW_OIDC_SIGNING_KEY":self.pem}
        for app in ("B21","B22"):
            env.update({f"THINKGROW_OIDC_{app}_CLIENT_ID":app.lower(),f"THINKGROW_OIDC_{app}_CLIENT_SECRET":"synthetic-"+app.lower(),
                f"THINKGROW_OIDC_{app}_REDIRECT_URI":f"https://{app.lower()}.invalid/api/auth/oidc/callback"})
        self.patches=[patch.dict(os.environ,env),patch("google.cloud.firestore.transactional",self.identity._transactional),
            patch.object(MockDocumentReference,"create",lambda ref,value:ref.set(value),create=True)]
        for item in self.patches:item.start();self.addCleanup(item.stop)

    def call(self,handler):
        dispatch_oidc_route(handler,urlsplit(handler.path).path,settings=self.settings,identity_provider=lambda:self.identity)
        return handler

    def authorize(self,app="b22"):
        verifier="v"*43
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params=dict(client_id=app,redirect_uri=f"https://{app}.invalid/api/auth/oidc/callback",response_type="code",scope="openid profile",
            state="synthetic-state-123456",nonce="synthetic-nonce-123456",code_challenge=challenge,code_challenge_method="S256")
        response=self.call(Handler("/api/oidc/authorize?"+urlencode(params)))
        self.assertEqual(response.status,302,response.value)
        return parse_qs(urlsplit(response.response_headers["Location"]).query)["code"][0],verifier

    def exchange(self,code,verifier,app="b22",**changes):
        payload=dict(grant_type="authorization_code",code=code,code_verifier=verifier,redirect_uri=f"https://{app}.invalid/api/auth/oidc/callback")
        payload.update(changes);body=urlencode(payload).encode()
        auth=base64.b64encode(f"{app}:synthetic-{app}".encode()).decode()
        return self.call(Handler("/api/oidc/token","POST",{"Authorization":"Basic "+auth,"Content-Type":"application/x-www-form-urlencoded","Content-Length":str(len(body))},body))

    def test_pkce_failure_does_not_consume_code_and_success_signs_audience_bound_nonce_and_is_single_use(self):
        code,verifier=self.authorize()
        self.assertEqual(self.exchange(code,"x"*43).status,400)
        response=self.exchange(code,verifier);self.assertEqual(response.status,200,response.value)
        header,body,signature=response.value["id_token"].split(".")
        decode=lambda value:base64.urlsafe_b64decode(value+"="*(-len(value)%4))
        self.key.public_key().verify(decode(signature),(header+"."+body).encode(),padding.PKCS1v15(),hashes.SHA256())
        claims=json.loads(decode(body));self.assertEqual(claims["aud"],"b22");self.assertEqual(claims["sub"],"teacher-a")
        self.assertEqual(claims["nonce"],"synthetic-nonce-123456")
        self.assertEqual(claims["iss"],"https://schoolclassscorecheck.web.app/api/oidc")
        self.assertEqual(self.exchange(code,verifier).status,400)
        token=response.value["access_token"]
        info=self.call(Handler("/api/oidc/userinfo",headers={"Authorization":"Bearer "+token}))
        self.assertEqual(info.status,200);self.assertEqual(info.value["sub"],"teacher-a")
        self.db.collection("oidcAccessTokens").document(_digest(token)).update({"expires_at":datetime.now(timezone.utc)-timedelta(seconds=1)})
        self.assertEqual(self.call(Handler("/api/oidc/userinfo",headers={"Authorization":"Bearer "+token})).status,401)

    def test_wrong_redirect_and_expired_code_cannot_be_exchanged(self):
        code,verifier=self.authorize()
        self.assertEqual(self.exchange(code,verifier,redirect_uri="https://forged.invalid/callback").status,400)
        self.db.collection("oidcAuthorizationCodes").document(_digest(code)).update({"expires_at":datetime.now(timezone.utc)-timedelta(seconds=1)})
        self.assertEqual(self.exchange(code,verifier).status,400)

    def test_form_encoded_basic_credentials_from_real_client_library(self):
        # oauth4webapi encodes even '-' as %2D; '+' in a secret must survive.
        client_id = "thinkgrow-b22-v1"
        secret = "synthetic-secret+colon:percent%"
        body = urlencode(dict(grant_type="authorization_code", code="nonexistent",
            code_verifier="v"*43, redirect_uri="https://b22.invalid/api/auth/oidc/callback")).encode()
        with patch.dict(os.environ, {"THINKGROW_OIDC_B22_CLIENT_ID": client_id,
                                     "THINKGROW_OIDC_B22_CLIENT_SECRET": secret}):
            encoded = "thinkgrow%2Db22%2Dv1:synthetic%2Dsecret%2Bcolon%3Apercent%25"
            auth = base64.b64encode(encoded.encode()).decode()
            response = self.call(Handler("/api/oidc/token", "POST", {
                "Authorization": "Basic " + auth,
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": str(len(body))}, body))
            self.assertEqual((response.status, response.value["error"]), (400, "invalid_grant"))
            bad = base64.b64encode((encoded + "wrong").encode()).decode()
            response = self.call(Handler("/api/oidc/token", "POST", {
                "Authorization": "Basic " + bad,
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": str(len(body))}, body))
            self.assertEqual(response.status, 401)

    def test_jwks_exposes_only_public_key_and_unregistered_redirect_never_redirects(self):
        result=self.call(Handler("/api/oidc/jwks"));self.assertEqual(result.status,200)
        self.assertEqual(set(result.value["keys"][0]),{"kty","use","alg","kid","n","e"})
        result=self.call(Handler("/api/oidc/authorize?client_id=b22&redirect_uri=https://forged.invalid"))
        self.assertEqual(result.status,400);self.assertNotIn("Location",result.response_headers)

    def test_b22_roster_is_client_role_subject_bound_and_rejects_browser_origin(self):
        code,verifier=self.authorize();token=self.exchange(code,verifier).value["access_token"]
        with patch("cloud.classroom_data.ClassroomDataService.transition_roster",return_value={"classes":[]}) as roster:
            result=self.call(Handler("/api/oidc/b22-roster?teacher_id=forged",headers={"Authorization":"Bearer "+token}))
            self.assertEqual(result.status,200);self.assertEqual(result.value["sub"],"teacher-a")
            self.assertEqual(roster.call_args.args[0]["id"],"teacher-a")
        result=self.call(Handler("/api/oidc/b22-roster",headers={"Authorization":"Bearer "+token,"Origin":"https://b22.invalid"}))
        self.assertEqual(result.status,403)
        self.profile.update(role="school_admin")
        code,verifier=self.authorize("b21");token=self.exchange(code,verifier,"b21").value["access_token"]
        self.assertEqual(self.call(Handler("/api/oidc/b22-roster",headers={"Authorization":"Bearer "+token})).status,403)


    def authorize_params(self):
        challenge=base64.urlsafe_b64encode(hashlib.sha256(b"v"*43).digest()).rstrip(b"=").decode()
        return urlencode(dict(client_id="b22",redirect_uri="https://b22.invalid/api/auth/oidc/callback",response_type="code",
            scope="openid profile",state="synthetic-state-123456",nonce="synthetic-nonce-123456",code_challenge=challenge,code_challenge_method="S256"))

    def html_authorize(self,query=None,accept="text/html,application/xhtml+xml"):
        return self.call(Handler("/api/oidc/authorize?"+(query or self.authorize_params()),headers={"Accept":accept}))

    def test_failed_authorize_shows_readable_page_only_for_html_accept(self):
        def deny(code,status):
            def raiser(token):raise IdentityError("x",status,code)
            self.identity.session=raiser
        query=self.authorize_params()
        deny("AUTH_REQUIRED",401)
        page=self.html_authorize(query)
        self.assertEqual(page.status,401);self.assertEqual(page.content_type,"text/html; charset=utf-8")
        text=page.body.decode()
        self.assertIn("생각쑥쑥에 먼저 로그인해 주세요",text);self.assertNotIn("<script",text.lower())
        from urllib.parse import quote
        self.assertIn("/교사용_프로그램/essay.html?next="+quote("/api/oidc/authorize?"+query,safe=""),text)
        self.assertEqual(page.response_headers["Cache-Control"],"no-store")
        self.assertEqual(page.response_headers["X-Frame-Options"],"DENY")
        self.assertIn("default-src 'none'",page.response_headers["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'",page.response_headers["Content-Security-Policy"])
        deny("OIDC_MEMBERSHIP_REQUIRED",403)
        page=self.html_authorize();self.assertEqual(page.status,403);self.assertIn("학교 소속 확인이 필요합니다",page.body.decode())
        deny("OIDC_ROLE_NOT_ALLOWED",403)
        page=self.html_authorize();self.assertEqual(page.status,403);self.assertIn("이 계정으로는 열 수 없는 앱입니다",page.body.decode())
        deny("OIDC_IDENTITY_INVALID",403)
        page=self.html_authorize();self.assertIn("앱을 열 수 없습니다",page.body.decode())
        for accept in (None,"application/json","*/*"):
            headers={"Accept":accept} if accept else {}
            plain=self.call(Handler("/api/oidc/authorize?"+query,headers=headers))
            self.assertEqual(plain.status,403);self.assertEqual(plain.value["error"],"OIDC_IDENTITY_INVALID")

    def test_invalid_authorize_request_stays_json_even_for_html_accept(self):
        result=self.html_authorize("client_id=nope&redirect_uri=https://forged.invalid")
        self.assertEqual(result.status,400);self.assertEqual(result.value["error"],"invalid_request")
        self.assertNotIn("Location",result.response_headers)


if __name__=="__main__":unittest.main()
