"""One origin per process. Named mode requires a signed Access assertion even on loopback."""

import os
import re
import threading
import time
from collections import defaultdict
from urllib.parse import urlsplit

import jwt


class Access:
    def __init__(self, mode, port):
        self.mode = mode
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self.lock = threading.Lock()
        self.windows = defaultdict(int)
        if mode == "named":
            self.base = os.environ["AGRIINTEL_PUBLIC_URL"].rstrip("/")
            self.issuer = os.environ["CF_ACCESS_ISSUER"].rstrip("/")
            self.audience = os.environ["CF_ACCESS_AUD"]
            if not (
                self.audience
                and re.fullmatch(r"https://[a-z0-9.-]+", self.base)
                and re.fullmatch(
                    r"https://[a-z0-9-]+\.cloudflareaccess\.com", self.issuer
                )
            ):
                raise ValueError("Invalid Access configuration")
            self.managers = set(os.environ["AGRIINTEL_MANAGERS"].lower().split(","))
            self.viewers = set(os.getenv("AGRIINTEL_VIEWERS", "").lower().split(","))
            self.keys = jwt.PyJWKClient(
                self.issuer + "/cdn-cgi/access/certs", timeout=4
            )

    def identify(self, headers):
        host = headers.get("Host", "")
        if self.mode == "named":
            if host != urlsplit(self.base).netloc:
                raise PermissionError
            token = headers.get("Cf-Access-Jwt-Assertion", "")
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub", "email"]},
            )
            email = claims["email"].lower()
            if not email or email not in self.managers | self.viewers:
                raise PermissionError
            return email, "regional_manager" if email in self.managers else "viewer"
        if self.mode == "temporary" and re.fullmatch(
            r"[a-z0-9-]+\.trycloudflare\.com", host
        ):
            return "public preview", "viewer"
        if (
            host not in {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
            or headers.get("CF-Ray")
            or headers.get("X-Forwarded-For")
        ):
            raise PermissionError
        return (
            ("public preview", "viewer")
            if self.mode == "temporary"
            else ("local demo", "regional_manager")
        )

    def allow(self, headers, path):
        user = self.identify(headers)
        if self.mode == "temporary" and path != "dashboard":
            raise PermissionError
        if user[1] == "viewer" and path != "dashboard":
            raise PermissionError
        expected = ("https://" if self.mode == "named" else "http://") + headers["Host"]
        if (
            headers.get("Origin")
            and headers.get("Origin") != expected
            and not (
                self.mode == "temporary"
                and headers.get("Origin") == "https://" + headers["Host"]
            )
        ):
            raise PermissionError
        with self.lock:
            bucket = int(time.monotonic() // 60)
            if self.windows.get("bucket") != bucket:
                self.windows.clear()
                self.windows["bucket"] = bucket
            self.windows[user] += 1
            if self.windows[user] > 240:
                raise PermissionError
        return user
