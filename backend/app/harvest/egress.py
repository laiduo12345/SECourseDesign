"""Fetch only explicitly approved public subscriptions. No proxy, cookies or auth."""

import socket
import ssl
from concurrent.futures import Future
from contextlib import closing
from http.client import HTTPConnection, HTTPResponse
from ipaddress import ip_address, ip_network
from threading import BoundedSemaphore, Thread
from urllib.parse import urljoin, urlsplit

MAX_BYTES = 2 * 1024 * 1024
MAX_METADATA_BYTES = 256 * 1024
MAX_REDIRECTS = 3
TIMEOUT = 5
_DNS_SLOTS = BoundedSemaphore(2)


class Blocked(Exception):
    pass


def _resolve(host, port):
    # libc DNS can postpone Python's SIGALRM until it returns. A timed-out
    # lookup may finish in the background but can never initiate a connection.
    answer = Future()

    def lookup():
        if not _DNS_SLOTS.acquire(blocking=False):
            answer.set_exception(TimeoutError())
            return
        try:
            answer.set_result(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except Exception as exc:
            answer.set_exception(exc)
        finally:
            _DNS_SLOTS.release()

    Thread(target=lookup, daemon=True).start()
    return answer.result(timeout=TIMEOUT)


def _destination(url: str, hosts: frozenset[str]):
    if not url.isascii() or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url) or "\\" in url:
        raise Blocked()
    try:
        parts = urlsplit(url)
        port = {"http": 80, "https": 443}[parts.scheme]
    except (KeyError, ValueError) as exc:
        raise Blocked() from exc
    host = parts.hostname
    if not host or host not in hosts or parts.netloc.lower() not in (host, f"{host}:{port}"):
        raise Blocked()
    # Reject a mixed answer as a whole. Pin one vetted numeric IP, preserving the
    # original name for the Host header, TLS SNI and certificate verification.
    addresses = _resolve(host, port)
    for _, _, _, _, addr in addresses:
        ip = ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or (
            ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or
                                 ip in ip_network("64:ff9b::/96"))
        ):
            raise Blocked()
    if not addresses:
        raise Blocked()
    return parts, port, addresses[0][4][0]


class _ResponseStream:
    """Bound framing read by http.client separately from the decoded body."""

    def __init__(self, stream):
        self.stream = stream
        self.flush = stream.flush
        self.close = stream.close
        self.remaining = MAX_METADATA_BYTES

    def readline(self, limit):
        # Includes interim and final headers, chunk-size lines and trailers.
        line = self.stream.readline(min(limit, self.remaining + 1))
        self.remaining -= len(line)
        if self.remaining < 0:
            raise Blocked()
        return line

    def read(self, size):
        if size < 0:
            raise Blocked()
        return self.stream.read(size)


class _Response(HTTPResponse):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fp = _ResponseStream(self.fp)


def _read(parts, port, address):
    host = parts.hostname
    with closing(HTTPConnection(host, port, timeout=TIMEOUT)) as connection:
        connection.response_class = _Response
        connection.auto_open = False
        connection.sock = socket.create_connection((address, port), timeout=TIMEOUT)
        if parts.scheme == "https":
            connection.sock = ssl.create_default_context().wrap_socket(
                connection.sock, server_hostname=host
            )
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        connection.request("GET", path, headers={"Host": host, "Connection": "close"})
        with connection.getresponse() as response:
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location:
                    raise Blocked()
                return location
            if response.status != 200:
                raise OSError()
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise Blocked()
            size = response.length
            if size is not None and size > MAX_BYTES:
                raise Blocked()
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES or (size is not None and len(data) != size):
                raise Blocked()
            return data


def fetch(url: str, hosts: frozenset[str]) -> bytes:
    for _ in range(MAX_REDIRECTS + 1):
        parts, port, address = _destination(url, hosts)
        result = _read(parts, port, address)
        if isinstance(result, bytes):
            return result
        url = urljoin(url, result)
        if parts.scheme == "https" and urlsplit(url).scheme != "https":
            raise Blocked()
    raise Blocked()
