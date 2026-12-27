"""The internet tool's HTTP client, hardened against server-side request forgery.

A model chooses the URL, and a web page can talk a model into choosing one, so:
only http/https, no credentials, no private or local addresses (checked at connect
time and again on every redirect), bounded size, time and redirects.
"""
from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx

from .errors import AppError

MAX_BYTES = 2_000_000
MAX_REDIRECTS = 5
TOTAL_TIMEOUT = 25.0
MAX_URL = 2000
USER_AGENT = "AccessBridge-Audit/1.0 (accessibility checker)"
_ASK = "ask the user for a different public web address"


def _allow_private() -> set[str]:
    """host:port pairs a developer explicitly allows, e.g. the local practice page."""
    return {h.strip().lower() for h in os.getenv("A11Y_ALLOW_PRIVATE", "").split(",") if h.strip()}


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped:
        ip = mapped
    if ip.version == 6:
        # 6to4 and NAT64 addresses embed an IPv4 address that must also be public.
        if ip.sixtofour and not is_public_ip(str(ip.sixtofour)):
            return False
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            return is_public_ip(str(ipaddress.ip_address(int(ip) & 0xFFFFFFFF)))
    return ip.is_global and not ip.is_multicast


def check_url(url: str) -> tuple[str, str, int]:
    """Validate the text of a URL. Returns (normalised url, host, port)."""
    if not isinstance(url, str) or not url.strip():
        raise AppError("INVALID_URL", "The url is empty.", "pass a full address such as https://example.com/.")
    url = url.strip()
    if len(url) > MAX_URL:
        raise AppError("INVALID_URL", f"The url is longer than {MAX_URL} characters.", "use the page address without long query strings.")
    if any(c.isspace() or ord(c) < 32 for c in url) or "\\" in url:
        raise AppError("INVALID_URL", "The url contains spaces, control characters or backslashes.", "pass exactly one address such as https://example.com/.")
    try:
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        raise AppError("INVALID_URL", "The url could not be parsed.", "pass a full address such as https://example.com/.") from None
    if parts.scheme.lower() not in ("http", "https") or not host:
        raise AppError("INVALID_URL", "Only full http:// or https:// addresses can be fetched.", "add https:// in front of the site name, or " + _ASK + ".")
    if parts.username is not None or parts.password is not None:
        raise AppError("BLOCKED_URL", "The url contains a username or password.", "remove that part before the @ sign, or " + _ASK + ".")
    if port == 0:
        raise AppError("INVALID_URL", "Port 0 is not valid.", "remove the port number.")
    return url, host, port or (443 if parts.scheme.lower() == "https" else 80)


async def resolve_public(host: str, port: int) -> str:
    """Resolve a host and return one address, only if every address is public."""
    try:
        infos = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), 8
        )
    except (socket.gaierror, UnicodeError, asyncio.TimeoutError, OSError):
        raise AppError("DNS_FAILED", f"The host name '{host}' could not be found.", "check the spelling of the address with the user; do not retry the same address.", 502) from None
    addresses = [i[4][0] for i in infos]
    if f"{host}:{port}" not in _allow_private() and not all(is_public_ip(a) for a in addresses):
        raise AppError("BLOCKED_URL", f"'{host}' points to a private, local or reserved network address, which this tool never fetches.", _ASK + ".", 403)
    return addresses[0]


class _GuardedBackend(httpcore.AsyncNetworkBackend):
    """Connects to the address that was checked, so DNS cannot change in between."""

    def __init__(self):
        self._real = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        address = await resolve_public(host, port)
        return await self._real.connect_tcp(address, port, timeout, local_address, socket_options)

    async def connect_unix_socket(self, *a, **k):
        raise AppError("BLOCKED_URL", "Unix sockets are not allowed.", _ASK + ".")

    async def sleep(self, seconds):
        await self._real.sleep(seconds)


def _client() -> httpx.AsyncClient:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    if os.getenv("A11Y_USE_PROXY") == "1":
        # Behind a corporate proxy the proxy resolves names; only the literal checks apply.
        return httpx.AsyncClient(headers=headers, timeout=10, trust_env=True)
    transport = httpx.AsyncHTTPTransport(trust_env=False, limits=httpx.Limits(max_keepalive_connections=0))
    transport._pool._network_backend = _GuardedBackend()
    return httpx.AsyncClient(headers=headers, timeout=10, transport=transport, trust_env=False)


@dataclass
class Page:
    url: str
    final_url: str
    status: int
    html: str
    truncated: bool
    redirects: int


async def _fetch(url: str) -> Page:
    current, redirects = url, 0
    async with _client() as client:
        while True:
            current, host, port = check_url(current)
            try:
                literal = ipaddress.ip_address(host.split("%")[0])
            except ValueError:
                literal = None
            if (literal is not None or host == "localhost" or host.endswith((".localhost", ".local", ".internal"))) and f"{host}:{port}" not in _allow_private():
                if literal is None or not is_public_ip(host):
                    raise AppError("BLOCKED_URL", f"'{host}' is a private or local address, which this tool never fetches.", _ASK + ".", 403)
            async with client.stream("GET", current) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    redirects += 1
                    if not location or redirects > MAX_REDIRECTS:
                        raise AppError("TOO_MANY_REDIRECTS", "The page redirects too many times or to nowhere.", _ASK + ".", 502)
                    current = urljoin(current, location)
                    continue
                status = response.status_code
                if status >= 400:
                    hint = {401: "the page needs a login, so ask the user for a public page",
                            403: "the site refuses automated readers, so do not retry; tell the user",
                            404: "check the address with the user; the page does not exist",
                            429: "the site is rate limiting, so wait a few minutes before trying again"}.get(status, "tell the user the site failed and try again later")
                    raise AppError("HTTP_ERROR", f"The site answered HTTP {status}.", hint + ".", 502)
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type and content_type not in ("text/html", "application/xhtml+xml"):
                    raise AppError("NOT_HTML", f"The address returned '{content_type[:60]}', not a web page.", "pass the address of an HTML page, not a file, image or API.", 415)
                body, truncated = bytearray(), False
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        del body[MAX_BYTES:]
                        truncated = True
                        break
                if not body.strip():
                    raise AppError("EMPTY_PAGE", "The page came back empty.", _ASK + ", or tell the user the page has no content.", 502)
                if b"\x00" in body[:1000] and not body.startswith((b"\xff\xfe", b"\xfe\xff")):
                    raise AppError("NOT_HTML", "The address returned binary data, not a web page.", "pass the address of an HTML page.", 415)
                return Page(url, current, status, _decode(bytes(body), response.charset_encoding), truncated, redirects)


def _decode(body: bytes, charset: str | None) -> str:
    from bs4.dammit import EncodingDetector

    if body.startswith((b"\xff\xfe", b"\xfe\xff")):
        return body.decode("utf-16", "replace")
    declared = EncodingDetector.find_declared_encoding(body, is_html=True)
    for name in (charset, declared, "utf-8"):
        if not name:
            continue
        try:
            return body.decode(name, "replace")
        except (LookupError, ValueError):
            continue
    return body.decode("utf-8", "replace")


async def fetch_page(url: str) -> Page:
    """Fetch one public web page. Every failure is an AppError with a next step."""
    check_url(url)
    try:
        return await asyncio.wait_for(_fetch(url), TOTAL_TIMEOUT)
    except AppError:
        raise
    except (asyncio.TimeoutError, httpx.TimeoutException):
        raise AppError("TIMEOUT", "The site did not answer in time.", "try once more later; if it fails again, tell the user the site is not responding.", 504) from None
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as e:
        kind = "secure connection (TLS certificate) failed" if "CERTIFICATE" in str(e).upper() else "connection failed"
        raise AppError("FETCH_FAILED", f"The {kind}.", "check the address with the user; do not retry the same address more than once.", 502) from None
