"""Fetch explicitly authorized public static article text; pin public DNS results.
No proxies, personal cookies, credentials, JavaScript, access-control circumvention or subresources.
"""

import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from urllib.parse import urljoin, urlsplit, urlunsplit

from fastapi import HTTPException

MAX_RESPONSE = 2 * 1024 * 1024
MAX_REDIRECTS = 3
DNS_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="article-dns")
DNS_SLOTS = threading.BoundedSemaphore(4)
FETCH_SLOTS = threading.BoundedSemaphore(3)


def blocked(address):
    ip = ipaddress.ip_address(address)
    if getattr(ip, "ipv4_mapped", None):
        return True
    if ip.version == 6 and (
        ip.sixtofour
        or ip.teredo
        or ip in ipaddress.ip_network("64:ff9b::/96")
        or ip in ipaddress.ip_network("64:ff9b:1::/48")
    ):
        return True
    return (
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_link_local
        or ip.is_loopback
        or ip.is_unspecified
    )


def target(url):
    if (
        not 1 <= len(url) <= 2000
        or any(ord(c) <= 32 or ord(c) == 127 for c in url)
        or "\\" in url
    ):
        raise HTTPException(422, "Invalid article URL.")
    try:
        parsed = urlsplit(url)
        port = parsed.port
        host = parsed.hostname
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or "%" in host
            or port not in (None, 443 if parsed.scheme == "https" else 80)
        ):
            raise ValueError()
        host = host.encode("idna").decode("ascii").lower()
        # No literal addresses, local/single-label names or trailing-dot aliases.
        if not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
            host,
        ):
            raise ValueError()
        if host.endswith(
            (
                ".local",
                ".localhost",
                ".internal",
                ".home",
                ".onion",
                ".test",
                ".invalid",
                ".example",
            )
        ):
            raise ValueError()
        netloc = host
        if not parsed.path.isascii() or any(
            ord(ch) <= 32 or ord(ch) == 127 for ch in parsed.path
        ):
            raise ValueError()
        return (
            urlunsplit((parsed.scheme, netloc, parsed.path or "/", "", "")),
            host,
            parsed.scheme,
            parsed.path or "/",
        )
    except (ValueError, UnicodeError):
        raise HTTPException(
            422,
            "Use a canonical public HTTP(S) article URL without credentials, query, fragment or custom port.",
        ) from None


def public_ips(host, port, remaining):
    if remaining <= 0 or not DNS_SLOTS.acquire(blocking=False):
        raise HTTPException(503, "Article DNS capacity or time limit reached.")
    try:
        future = DNS_POOL.submit(
            socket.getaddrinfo, host, port, socket.AF_UNSPEC, socket.SOCK_STREAM
        )
    except Exception:
        DNS_SLOTS.release()
        raise
    future.add_done_callback(lambda _: DNS_SLOTS.release())
    try:
        rows = future.result(timeout=min(2, remaining))
        ips = list(dict.fromkeys(r[4][0] for r in rows))
        if not ips or len(ips) > 32 or any(blocked(ip) for ip in ips):
            raise HTTPException(
                422, "Article host resolves to a non-public or unsafe destination."
            )
        return ips
    except (TimeoutError, socket.gaierror, ValueError):
        raise HTTPException(
            422, "Article DNS resolution failed or timed out."
        ) from None


class DirectHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self.ip = ip

    def connect(self):
        self.sock = socket.create_connection((self.ip, self.port), timeout=self.timeout)
        if blocked(self.sock.getpeername()[0]) or ipaddress.ip_address(
            self.sock.getpeername()[0]
        ) != ipaddress.ip_address(self.ip):
            self.sock.close()
            raise OSError("Unsafe peer")


class DirectHTTPS(DirectHTTP):
    def connect(self):
        super().connect()
        self.sock = ssl.create_default_context().wrap_socket(
            self.sock, server_hostname=self.host
        )


def fetch(url):
    if not FETCH_SLOTS.acquire(blocking=False):
        raise HTTPException(503, "Article import capacity reached.")
    deadline = time.monotonic() + 15
    try:
        for hop in range(MAX_REDIRECTS + 1):
            canonical, host, scheme, path = target(url)
            port = 443 if scheme == "https" else 80
            ips = public_ips(host, port, deadline - time.monotonic())
            time_left = deadline - time.monotonic()
            if time_left <= 0:
                raise HTTPException(504, "Article import timed out.")
            con = (DirectHTTPS if scheme == "https" else DirectHTTP)(
                host, port, ips[0], min(4, time_left)
            )
            timer = None
            try:
                con.request(
                    "GET",
                    path,
                    headers={
                        "Accept": "text/html,text/plain,application/xhtml+xml",
                        "Accept-Encoding": "identity",
                        "User-Agent": "Shruti-editorial-import/1.0",
                        "Connection": "close",
                    },
                )
                active_socket = con.sock

                def terminate(sock=active_socket):
                    if sock:
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass

                timer = threading.Timer(max(0, deadline - time.monotonic()), terminate)
                timer.daemon = True
                timer.start()
                response = con.getresponse()
                if response.status in (301, 302, 303, 307, 308):
                    loc = response.getheader("Location")
                    if not loc or hop >= MAX_REDIRECTS:
                        raise HTTPException(
                            422, "Article redirect could not be safely followed."
                        )
                    redirected = urljoin(canonical, loc)
                    if scheme == "https" and urlsplit(redirected).scheme != "https":
                        raise HTTPException(422, "HTTPS downgrade blocked.")
                    url = redirected
                    continue
                if response.status != 200:
                    raise HTTPException(
                        422,
                        "Article is not publicly retrievable; access restrictions were not bypassed.",
                    )
                content_type = response.getheader("Content-Type", "")
                mime = content_type.split(";")[0].strip().lower()
                if (
                    mime not in {"text/html", "application/xhtml+xml", "text/plain"}
                    or response.getheader("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    raise HTTPException(
                        415,
                        "Only uncompressed static public article text is supported.",
                    )
                content_length = response.getheader("Content-Length")
                if content_length and (
                    not content_length.isdecimal() or int(content_length) > MAX_RESPONSE
                ):
                    raise HTTPException(413, "Article response exceeds the size limit.")
                encoding = "utf-8"
                charset = re.search(
                    r"charset\s*=\s*[\"']?([\w-]+)", content_type, re.IGNORECASE
                )
                if charset:
                    encoding = charset.group(1).lower()
                if encoding not in {
                    "utf-8",
                    "utf8",
                    "us-ascii",
                    "ascii",
                    "iso-8859-1",
                    "latin-1",
                    "windows-1252",
                }:
                    raise HTTPException(415, "Unsupported article character encoding.")
                data = bytearray()
                # read1() bounds blocking and each chunk checks elapsed wall time.
                while True:
                    if time.monotonic() >= deadline:
                        raise HTTPException(504, "Article import timed out.")
                    chunk = response.read1(min(65536, MAX_RESPONSE + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > MAX_RESPONSE:
                        raise HTTPException(
                            413, "Article response exceeds the size limit."
                        )
                if time.monotonic() >= deadline:
                    raise HTTPException(504, "Article import timed out.")
                if content_length and len(data) != int(content_length):
                    raise HTTPException(422, "Article response was incomplete.")
                if not data:
                    raise HTTPException(422, "Article returned an empty response.")
                return canonical, mime, encoding, bytes(data)
            except (OSError, http.client.HTTPException, ssl.SSLError, ValueError):
                raise HTTPException(
                    422,
                    "Unable to retrieve the authorized public article within safe limits.",
                ) from None
            finally:
                if timer:
                    timer.cancel()
                con.close()
        raise HTTPException(422, "Article redirect limit exceeded.")
    finally:
        FETCH_SLOTS.release()
