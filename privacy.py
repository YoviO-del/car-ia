"""Application-level protection for production sessions and saved profile data."""
import json
import os
from hashlib import blake2b

from cryptography.fernet import Fernet, InvalidToken
from itsdangerous import BadSignature
from sqlalchemy import JSON, TypeDecorator
from starlette.middleware.sessions import SessionMiddleware


def account_key(uid):
    # Lookup requires a stable key, independent of the encryption key.
    key = os.environ.get("PROFILE_INDEX_KEY")
    if not key:
        return uid
    return blake2b(uid.encode(), key=key.encode(), digest_size=16).hexdigest()


class PrivateProfile(TypeDecorator):
    """Local development retains its existing JSON schema unless explicitly configured."""

    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        key = os.getenv("PROFILE_DATA_KEY")
        if not key:
            return value
        body = json.dumps(value, ensure_ascii=False).encode()
        return {"encrypted": Fernet(key).encrypt(body).decode("ascii")}

    def process_result_value(self, value, dialect):
        key = os.getenv("PROFILE_DATA_KEY")
        if not key:
            if isinstance(value, dict) and "encrypted" in value:
                raise RuntimeError("Encrypted profile storage requires a key")
            return value
        return json.loads(Fernet(key).decrypt(value["encrypted"].encode("ascii")))


class CookieSigner:
    """Keep Starlette's signature and expiry checks around an encrypted payload."""

    def __init__(self, signer, key):
        self.signer = signer
        self.cipher = Fernet(key)

    def sign(self, data):
        return self.signer.sign(self.cipher.encrypt(data))

    def unsign(self, value, max_age=None):
        data = self.signer.unsign(value, max_age=max_age)
        try:
            return self.cipher.decrypt(data)
        except InvalidToken:
            raise BadSignature("Invalid session") from None


class PrivateSessions(SessionMiddleware):
    def __init__(self, app, **kwargs):
        super().__init__(app, **kwargs)
        if key := os.getenv("SESSION_ENCRYPTION_KEY"):
            self.signer = CookieSigner(self.signer, key)
