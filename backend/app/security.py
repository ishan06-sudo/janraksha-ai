import hmac
import secrets
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request

COOKIE = "janraksha_session"
SESSION_SECONDS = 86400


@dataclass(frozen=True)
class Access:
    owner: str
    csrf: str
    expires: int


class Sessions:
    def __init__(self, secret: str):
        self.key = secret.encode() if secret else secrets.token_bytes(48)

    def digest(self, namespace: str, value: str) -> str:
        return hmac.digest(self.key, f"{namespace}:{value}".encode(), "sha256").hex()

    def create(self) -> str:
        content = f"{secrets.token_hex(24)}.{int(time.time()) + SESSION_SECONDS}"
        return f"{content}.{self.digest('cookie', content)}"

    def parse(self, cookie: str) -> Access | None:
        try:
            identifier, expiration, signature = cookie.split(".")
            expires = int(expiration)
        except ValueError:
            return None
        raw = f"{identifier}.{expiration}"
        if len(identifier) != 48 or expires <= time.time() or not signature.isascii():
            return None
        if not hmac.compare_digest(signature, self.digest("cookie", raw)):
            return None
        return Access(self.digest("owner", identifier), self.digest("csrf", raw), expires)

    def require(self, request: Request, mutation: bool = False) -> Access:
        access = self.parse(request.cookies.get(COOKIE, ""))
        if access is None:
            raise HTTPException(401, "Open the reporting page to start a private session.")
        if mutation:
            token = request.headers.get("x-csrf-token", "")
            if request.headers.get("sec-fetch-site") == "cross-site" or not token.isascii():
                raise HTTPException(403, "The report could not be submitted from this page.")
            if not hmac.compare_digest(token, access.csrf):
                raise HTTPException(403, "Refresh the page before trying again.")
        return access
