"""HTTP-Abruf mit SSRF-Schutz, robots.txt, Rate-Limit, Größenlimit."""
from __future__ import annotations

import ipaddress
import socket
import time
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import httpx


class FetchError(Exception):
    pass


class Blocked(FetchError):
    pass


def _ip_ok(ip: str) -> bool:
    a = ipaddress.ip_address(ip)
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_reserved
                or a.is_multicast or a.is_unspecified)


def check_url(url: str, allowed_hosts: list[str], resolver=socket.getaddrinfo) -> None:
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise Blocked("scheme")
    if p.username or p.password:
        raise Blocked("credentials in url")
    host = (p.hostname or "").lower()
    if not host or host.endswith(".invalid") or host == "localhost":
        raise Blocked("host")
    if host not in [h.lower() for h in allowed_hosts]:
        raise Blocked("host not allowed")
    try:
        infos = resolver(host, p.port or (443 if p.scheme == "https" else 80))
    except OSError as e:
        raise FetchError(f"dns: {e}") from e
    for info in infos:
        if not _ip_ok(info[4][0]):
            raise Blocked("private address")


class Fetcher:
    def __init__(self, user_agent: str, rate_limit: float = 3.0, max_bytes: int = 2_000_000,
                 transport: httpx.BaseTransport | None = None, resolver=socket.getaddrinfo, sleep=time.sleep):
        self.ua, self.rate, self.max_bytes = user_agent, rate_limit, max_bytes
        self.client = httpx.Client(timeout=20, follow_redirects=False, transport=transport,
                                   headers={"User-Agent": user_agent, "Accept-Encoding": "identity"})
        self.resolver, self.sleep = resolver, sleep
        self._last: dict[str, float] = {}
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    def _wait(self, host: str):
        wait = self._last.get(host, 0) + self.rate - time.monotonic()
        if wait > 0:
            self.sleep(wait)
        self._last[host] = time.monotonic()

    def _allowed_by_robots(self, url: str, allowed_hosts: list[str]) -> bool:
        p = urlsplit(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            rp = robotparser.RobotFileParser()
            try:
                r = self._get(origin + "/robots.txt", allowed_hosts, robots=False)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self._robots[origin] = rp
                elif r.status_code in (401, 403):
                    self._robots[origin] = None  # None = alles verboten
                else:
                    rp.parse([])
                    self._robots[origin] = rp
            except FetchError:
                self._robots[origin] = None
        rp = self._robots[origin]
        return rp is not None and rp.can_fetch(self.ua, url)

    def _get(self, url: str, allowed_hosts: list[str], robots: bool = True, headers=None, max_bytes: int | None = None) -> httpx.Response:
        limit = max_bytes or self.max_bytes
        for _ in range(6):
            check_url(url, allowed_hosts, self.resolver)
            if robots and not self._allowed_by_robots(url, allowed_hosts):
                raise Blocked("robots.txt")
            self._wait(urlsplit(url).hostname or "")
            attempt = 0
            while True:
                try:
                    with self.client.stream("GET", url, headers=headers) as r:
                        buf = bytearray()
                        for chunk in r.iter_bytes():
                            buf += chunk
                            if len(buf) > limit:
                                raise FetchError("response too large")
                        resp = httpx.Response(r.status_code, headers=r.headers, content=bytes(buf), request=r.request)
                except httpx.HTTPError as e:
                    attempt += 1
                    if attempt >= 3:
                        raise FetchError(f"network: {type(e).__name__}") from e
                    self.sleep(2 ** attempt)
                    continue
                if resp.status_code in (500, 502, 503, 504) and attempt < 2:
                    attempt += 1
                    self.sleep(min(float(resp.headers.get("retry-after", 2 ** attempt)), 30))
                    continue
                break
            if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                url = urljoin(url, resp.headers["location"])
                continue
            return resp
        raise FetchError("too many redirects")

    def get(self, url: str, allowed_hosts: list[str], max_bytes: int | None = None) -> httpx.Response:
        r = self._get(url, allowed_hosts, max_bytes=max_bytes)
        if r.status_code in (401, 403, 429):
            raise FetchError(f"http {r.status_code}")  # keine Umgehung
        if r.status_code >= 400:
            raise FetchError(f"http {r.status_code}")
        return r
