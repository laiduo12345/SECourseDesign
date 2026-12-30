"""Fetch only explicitly approved public subscriptions. No proxy, cookies or auth."""

import socket
import ssl
from contextlib import closing
from http.client import HTTPConnection
from ipaddress import ip_address, ip_network
from urllib.parse import urljoin, urlsplit

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = 5


class Blocked(ValueError):
    pass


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
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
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


def _read(parts, port, address):
    host = parts.hostname
    with closing(HTTPConnection(host, port, timeout=TIMEOUT)) as connection:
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
