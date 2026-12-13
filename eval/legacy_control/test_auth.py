import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from auth import (
    AuthError, IdentityHTTPError, AuthorizationDenied, ISSUER, REQUIRED_SCOPES, Store, callback_result,
    current_account, http_json, make_record, verify_id_token,
)


class IdentityHttpTests(unittest.TestCase):
    def test_machine_codes_are_parsed_without_echoing_upstream_text(self):
        for body in [b'{"error":"invalid_grant","error_description":"secret-canary"}',
                     b'{"error":{"code":"invalid_grant","message":"secret-canary"}}']:
            with self.subTest(body=body), patch("auth.requests.Session") as session:
                response = Mock(status_code=400)
                response.iter_content.return_value = [body]
                session.return_value.__enter__.return_value.request.return_value.__enter__.return_value = response
                with self.assertRaises(IdentityHTTPError) as caught:
                    http_json("POST", "https://fixed.example/token")
                self.assertEqual(caught.exception.code, "invalid_grant")
                self.assertEqual(str(caught.exception), "identity/provider HTTP 400")

    def test_nonjson_error_is_not_misclassified_as_revocation(self):
        with patch("auth.requests.Session") as session:
            response = Mock(status_code=503)
            response.iter_content.return_value = [b"temporary infrastructure failure secret-canary"]
            session.return_value.__enter__.return_value.request.return_value.__enter__.return_value = response
            with self.assertRaises(IdentityHTTPError) as caught:
                http_json("POST", "https://fixed.example/token")
            self.assertIsNone(caught.exception.code)
            self.assertNotIn("canary", str(caught.exception))


class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key()))
        cls.jwk.update(kid="test-key", alg="RS256", use="sig")

    def token(self, **changes):
        claims = dict(iss=ISSUER, aud="issued-client", sub="account-one",
                      exp=int(time.time()) + 60, iat=int(time.time()), nonce="nonce")
        claims.update(changes)
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "test-key"})

    def verify(self, token, keys=None):
        return verify_id_token(token, keys or {"keys": [self.jwk]},
                               "issued-client", "nonce", "account-one")

    def test_valid_signature_identity_and_nonce(self):
        self.assertEqual(self.verify(self.token())["sub"], "account-one")

    def test_rejects_wrong_claims(self):
        for claims in [
            {"iss": "https://attacker.test"}, {"aud": "another-client"},
            {"sub": "other-account"}, {"nonce": "another-attempt"},
            {"exp": int(time.time()) - 120}, {"iat": int(time.time()) + 120},
            {"aud": ["issued-client", "other-client"]}, {"azp": "other-client"},
        ]:
            with self.subTest(claims=claims), self.assertRaises(AuthError):
                self.verify(self.token(**claims))

    def test_rejects_wrong_signature_and_unknown_key(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token = jwt.encode({"sub": "x"}, other, algorithm="RS256", headers={"kid": "test-key"})
        with self.assertRaises(AuthError):
            self.verify(token)
        with self.assertRaises(AuthError):
            self.verify(self.token(), {"keys": []})

    def test_algorithm_confusion_and_missing_claims(self):
        token = jwt.encode({"sub": "x"}, "synthetic-test-key-that-is-at-least-32-bytes", algorithm="HS256",
                           headers={"kid": "test-key"})
        with self.assertRaises(AuthError):
            self.verify(token)
        token = jwt.encode({"sub": "x"}, self.key, algorithm="RS256",
                           headers={"kid": "test-key"})
        with self.assertRaises(AuthError):
            self.verify(token)

    def test_duplicate_signing_keys(self):
        with self.assertRaises(AuthError):
            self.verify(self.token(), {"keys": [self.jwk, self.jwk]})


class CallbackTests(unittest.TestCase):
    def test_only_state_bound_denials_end_login(self):
        with self.assertRaises(AuthorizationDenied):
            callback_result("/auth/callback?state=s&error=access_denied", "s")
        for target in [
            "/auth/callback?state=forged&error=access_denied",
            "/auth/callback?state=s&state=s&error=access_denied",
            "/other?state=s&error=access_denied",
        ]:
            with self.subTest(target=target):
                try:
                    callback_result(target, "s")
                except AuthorizationDenied:
                    self.fail("untrusted callback terminated login")
                except AuthError:
                    pass
                else:
                    self.fail("untrusted callback accepted")

    def test_initial_and_returning_registration(self):
        self.assertEqual(callback_result("/auth/callback?state=s&code=c&client_id=issued", "s"),
                         ("c", "issued"))
        self.assertEqual(callback_result("/auth/callback?state=s&code=c", "s", "issued"),
                         ("c", "issued"))

    def test_rejects_forged_denied_and_ambiguous_callbacks(self):
        for path in [
            "/auth/callback?state=wrong&code=c&client_id=issued",
            "/auth/callback?state=s&state=s&code=c&client_id=issued",
            "/auth/callback?state=s&error=access_denied",
            "/auth/callback?state=s&code=c",
            "/auth/callback?state=s&code=c&client_id=dynamic_agent_client",
            "/auth/callback?state=%E6%97%A5&code=c&client_id=issued",
            "/different?state=s&code=c&client_id=issued",
            "https://attacker.test/auth/callback?state=s&code=c&client_id=issued",
        ]:
            with self.subTest(path=path), self.assertRaises(AuthError):
                callback_result(path, "s")
        with self.assertRaises(AuthError):
            callback_result("/auth/callback?state=s&code=c&client_id=other", "s", "issued")


class StorageTests(unittest.TestCase):
    def test_permissions_and_symlink_rejection(self):
        with tempfile.TemporaryDirectory() as path:
            store = Store(path)
            with store.locked():
                store.save("account.json", {"access_token": "synthetic"})
            self.assertEqual(os.stat(Path(path) / "account.json").st_mode & 0o777, 0o600)
            self.assertEqual(store.load("account.json")["access_token"], "synthetic")
            (Path(path) / "alias.json").symlink_to("account.json")
            with self.assertRaises(OSError):
                store.load("alias.json")
            os.chmod(Path(path) / "account.json", 0o644)
            with self.assertRaises(AuthError):
                store.load("account.json")

    def test_unsafe_directory(self):
        with tempfile.TemporaryDirectory() as path:
            os.chmod(path, 0o755)
            with self.assertRaises(AuthError):
                Store(path)

    def test_refresh_failure_keeps_record(self):
        with tempfile.TemporaryDirectory() as path:
            store = Store(path)
            old = {"expires_at": 0, "refresh_token": "synthetic", "client_id": "issued"}
            store.save("account.json", old)
            with patch("auth.http_json", side_effect=AuthError("identity/provider HTTP 401")):
                with self.assertRaises(AuthError):
                    current_account(store)
            self.assertEqual(store.load("account.json"), old)

    def test_refresh_rotation_and_identity_preserved(self):
        with tempfile.TemporaryDirectory() as path:
            store = Store(path)
            old = dict(expires_at=0, refresh_token="old", client_id="issued",
                       ext_agent_host_id="host", subject="subject", id_token="old-id",
                       scopes=list(REQUIRED_SCOPES))
            store.save("account.json", old)
            response = dict(access_token="new", refresh_token="rotated",
                            token_type="Bearer", expires_in=3600)
            with patch("auth.http_json", return_value=response):
                new = current_account(store)
            self.assertEqual(new["subject"], "subject")
            self.assertEqual(new["refresh_token"], "rotated")
            self.assertEqual(store.load("account.json"), new)

    def test_terminal_refresh_discards_tokens_but_keeps_registration(self):
        for code in ("invalid_grant", "invalid_refresh_token", "token_expired",
                     "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as path:
                store = Store(path)
                store.save("account.json", dict(expires_at=0, refresh_token="secret-refresh",
                    access_token="secret-access", id_token="secret-id", client_id="issued", subject="subject"))
                with patch("auth.http_json", side_effect=IdentityHTTPError(400, code)):
                    with self.assertRaisesRegex(AuthError, "sign in again"):
                        current_account(store)
                saved = store.load("account.json")
                self.assertEqual(saved, {"client_id": "issued", "subject": "subject", "reauthentication_required": True})
                with patch("auth.http_json") as request:
                    with self.assertRaisesRegex(AuthError, "sign in again"):
                        current_account(store)
                    request.assert_not_called()

    def test_nonterminal_or_ambiguous_refresh_errors_preserve_tokens(self):
        for status, code in [(503, "invalid_grant"), (400, "invalid_client"), (401, None), (400, "unknown")]:
            with self.subTest(status=status, code=code), tempfile.TemporaryDirectory() as path:
                store = Store(path)
                old = dict(expires_at=0, refresh_token="synthetic", client_id="issued", subject="subject")
                store.save("account.json", old)
                with patch("auth.http_json", side_effect=IdentityHTTPError(status, code)):
                    with self.assertRaises(AuthError):
                        current_account(store)
                self.assertEqual(store.load("account.json"), old)

    def test_missing_inference_scope_rejected(self):
        response = dict(access_token="synthetic", refresh_token="synthetic",
                        token_type="Bearer", expires_in=3600, scope="openid")
        with self.assertRaises(AuthError):
            make_record(response, "issued", "host", {"sub": "subject"})


if __name__ == "__main__":
    unittest.main()
