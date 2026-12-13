"""Legacy OAuth primitives imported by remaining Python dependencies.

Login server and command entry points were removed. Current hrns product uses
native Rust authentication. This library remains unfinished migration debt.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import secrets
import stat
import tempfile
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import jwt
import requests

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
TOKEN = ISSUER + "/api/accounts/oauth/token"
REQUIRED_SCOPES = {"openid", "resource.invoke", "chatgpt.tokens.use.direct"}
MAX_BODY = 1024 * 1024


class AuthError(Exception):
    pass


class IdentityHTTPError(AuthError):
    def __init__(self, status, code=None):
        super().__init__(f"identity/provider HTTP {status}")
        self.status = status
        # The code is used only for exact internal comparisons, never echoed.
        self.code = code if isinstance(code, str) and len(code) <= 128 else None


def http_json(method, url, **kwargs):
    """Fixed callers choose endpoints; errors never echo a response body or token."""
    with requests.Session() as session:
        session.trust_env = False
        with session.request(method, url, timeout=(10, 30), allow_redirects=False,
                             stream=True, **kwargs) as response:
            body = bytearray()
            for chunk in response.iter_content(8192):
                body.extend(chunk)
                if len(body) > MAX_BODY:
                    raise AuthError("identity/provider response too large")
            try:
                data = json.loads(body)
            except ValueError:
                if response.status_code != 200:
                    raise IdentityHTTPError(response.status_code) from None
                raise AuthError("identity/provider returned invalid JSON") from None
            if response.status_code != 200:
                error = data.get("error") if isinstance(data, dict) else None
                code = error.get("code") if isinstance(error, dict) else error
                raise IdentityHTTPError(response.status_code, code)
            if not isinstance(data, dict):
                raise AuthError("identity/provider returned non-object JSON")
            return data


def validate_id_token(encoded, client_id, nonce=None, expected_subject=None):
    discovery = http_json("GET", ISSUER + "/.well-known/openid-configuration")
    if discovery.get("issuer") != ISSUER:
        raise AuthError("unexpected identity issuer")
    uri = discovery.get("jwks_uri", "")
    parsed = urlsplit(uri)
    if (parsed.scheme != "https" or parsed.netloc != "auth.openai.com"
            or parsed.query or parsed.fragment):
        raise AuthError("unexpected JWKS destination")
    keys = http_json("GET", uri)
    return verify_id_token(encoded, keys, client_id, nonce, expected_subject)


def verify_id_token(encoded, jwks, client_id, nonce=None, expected_subject=None):
    """No algorithm negotiation from untrusted tokens; only pinned RS256."""
    try:
        header = jwt.get_unverified_header(encoded)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            raise AuthError("unsupported ID token header")
        matches = [k for k in jwks.get("keys", [])
                   if k.get("kid") == header["kid"]
                   and k.get("kty") == "RSA"
                   and k.get("use", "sig") == "sig"
                   and k.get("alg", "RS256") == "RS256"]
        if len(matches) != 1:
            raise AuthError("ID token signing key is missing or ambiguous")
        key = jwt.PyJWK.from_dict(matches[0], algorithm="RS256").key
        claims = jwt.decode(encoded, key, algorithms=["RS256"], issuer=ISSUER,
                            audience=client_id, leeway=30,
                            options={"require": ["iss", "aud", "sub", "exp", "iat"]})
        if not isinstance(claims["sub"], str) or not claims["sub"]:
            raise AuthError("ID token subject is invalid")
        if claims.get("azp", client_id) != client_id:
            raise AuthError("ID token authorized party mismatch")
        if isinstance(claims["aud"], list) and len(claims["aud"]) > 1:
            if claims.get("azp") != client_id:
                raise AuthError("multi-audience ID token lacks authorized party")
        if nonce is not None:
            actual = claims.get("nonce")
            if not isinstance(actual, str) or not secrets.compare_digest(actual, nonce):
                raise AuthError("ID token nonce mismatch")
        if expected_subject is not None and claims["sub"] != expected_subject:
            raise AuthError("identity changed; credentials were not replaced")
        return claims
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise AuthError("ID token validation failed") from None


class Store:
    def __init__(self, directory):
        self.directory = Path(directory).expanduser().absolute()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise AuthError("credential directory must be owned by you with mode 0700")

    @contextlib.contextmanager
    def locked(self):
        fd = os.open(self.directory / "lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        except BlockingIOError:
            raise AuthError("another authentication operation is running") from None
        finally:
            os.close(fd)

    def load(self, name):
        try:
            fd = os.open(self.directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1):
                raise AuthError("credential file permissions or type are unsafe")
            body = file.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise AuthError("credential file too large")
        return json.loads(body)

    def save(self, name, record):
        fd, temp = tempfile.mkstemp(prefix=".auth-", dir=self.directory)
        try:
            with os.fdopen(fd, "w") as file:
                json.dump(record, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self.directory / name)
            directory = os.open(self.directory, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def host_id(self):
        host = self.load("host.json")
        if host is None:
            host = {"id": "urn:uuid:" + str(uuid.uuid4())}
            self.save("host.json", host)
        return host["id"]


def callback_result(target, expected_state, existing_client=None):
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or parsed.path != "/auth/callback" or parsed.fragment:
        raise AuthError("unexpected callback path")
    values = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=12)
    if any(len(value) != 1 for value in values.values()):
        raise AuthError("duplicate callback parameter")
    values = {key: value[0] for key, value in values.items()}
    supplied_state = values.get("state", "")
    if not supplied_state.isascii() or not secrets.compare_digest(supplied_state, expected_state):
        raise AuthError("callback state mismatch")
    if "error" in values:
        raise AuthorizationDenied("authorization denied or failed")
    client = values.get("client_id", existing_client)
    if (not client or client == "dynamic_agent_client"
            or (existing_client is not None and client != existing_client)):
        raise AuthError("issued client ID missing or mismatched")
    if not values.get("code"):
        raise AuthError("authorization code missing")
    return values["code"], client


class AuthorizationDenied(AuthError):
    """A denial bound to this login's validated state; stop this attempt."""


def make_record(response, client, host, claims, previous=None):
    previous = previous or {}
    scopes = response.get("scope")
    scopes = scopes.split() if isinstance(scopes, str) else previous.get("scopes", [])
    if not REQUIRED_SCOPES.issubset(set(scopes)):
        raise AuthError("ChatGPT plan inference permissions not granted")
    access = response.get("access_token")
    refresh = response.get("refresh_token", previous.get("refresh_token"))
    expires = response.get("expires_in")
    if (response.get("token_type", "").lower() != "bearer"
            or not isinstance(access, str) or not access
            or not isinstance(refresh, str) or not refresh
            or not isinstance(expires, (int, float)) or not 0 < expires <= 604800):
        raise AuthError("invalid or incomplete token response")
    return {
        "issuer": ISSUER, "subject": claims["sub"], "client_id": client,
        "ext_agent_host_id": host, "scopes": scopes,
        "access_token": access, "refresh_token": refresh,
        "id_token": response.get("id_token", previous.get("id_token")),
        "token_type": "Bearer", "expires_at": time.time() + expires,
    }


def current_account(store):
    record = store.load("account.json")
    if record is None:
        raise AuthError("hrns is not signed in")
    if record.get("reauthentication_required"):
        raise AuthError("ChatGPT session is no longer usable; sign in again")
    if record["expires_at"] > time.time() + 120:
        return record
    try:
        response = http_json("POST", TOKEN, data={
            "grant_type": "refresh_token", "refresh_token": record["refresh_token"],
            "client_id": record["client_id"], "resource": RESOURCE,
        })
    except IdentityHTTPError as error:
        terminal = {"invalid_grant", "invalid_refresh_token", "token_expired",
                    "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"}
        if 400 <= error.status < 500 and error.code in terminal:
            # Keep registration/identity for a new OAuth attempt, discard every token.
            store.save("account.json", {"client_id": record["client_id"], "subject": record["subject"],
                                       "reauthentication_required": True})
            raise AuthError("ChatGPT session is no longer usable; sign in again") from None
        raise
    claims = {"sub": record["subject"]}
    if "id_token" in response:
        claims = validate_id_token(response["id_token"], record["client_id"],
                                   expected_subject=record["subject"])
    updated = make_record(response, record["client_id"], record["ext_agent_host_id"],
                          claims, record)
    store.save("account.json", updated)
    return updated
