"""#137: exercise egress policy without any public network traffic."""

import socket
from io import BytesIO
from threading import Event
from unittest.mock import Mock

import pytest

from backend.app.harvest import egress

HOSTS = frozenset(("a.example.org", "b.example.org"))
URL = "https://a.example.org/path?q=ab"


def dns(*ips):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips]


@pytest.mark.parametrize("url", [
    "ftp://a.example.org/rss", "https://blocked.example.org/", "https://a.example.org:8000/",
    "https://password@a.example.org/", "https://a.example.org:80/", "http://a.example.org:443/",
    "https://a.example.org\\@b.example.org", "https://a.example.org/\r\nX-Special: abc",
])
def test_reject_unapproved_targets_before_dns(monkeypatch, url):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_kw: pytest.fail("unexpected DNS"))
    with pytest.raises(egress.Blocked):
        egress.fetch(url, HOSTS)


@pytest.mark.parametrize("address", [
    "127.0.0.1", "169.254.1.2", "10.2.3.4", "100.64.1.2", "224.0.0.1",
    "::1", "::ffff:127.0.0.1", "fe80::1", "fc00::1", "64:ff9b::7f00:1",
])
def test_redirect_validates_all_records_and_pins_public_ip(monkeypatch, address):
    resolve = Mock(side_effect=[dns("8.8.8.8"), dns("8.8.8.8", address)])
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    read = Mock(return_value="/next")
    monkeypatch.setattr(egress, "_read", read)
    with pytest.raises(egress.Blocked):
        egress.fetch(URL, HOSTS)
    assert resolve.call_count == 2
    assert read.call_count == 1 and read.call_args.args[2] == "8.8.8.8"


def test_redirect_limits_and_downgrade(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", Mock(return_value=dns("8.8.8.8")))
    for location in ("//no.example.org/", "http://a.example.org/", "/loop"):
        read = Mock(return_value=location)
        monkeypatch.setattr(egress, "_read", read)
        with pytest.raises(egress.Blocked):
            egress.fetch(URL, HOSTS)
        assert read.call_count == (4 if location == "/loop" else 1)


def test_stalled_dns_returns_control_and_never_connects_late(monkeypatch):
    release = Event()
    returned = Event()

    def resolve(host, *args, **kwargs):
        if host == "a.example.org":
            release.wait(timeout=3)
            returned.set()
        return dns("8.8.8.8")

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(egress, "TIMEOUT", 0.2)
    read = Mock(return_value=b"ok")
    monkeypatch.setattr(egress, "_read", read)
    try:
        with pytest.raises(TimeoutError):
            egress.fetch(URL, HOSTS)
        assert egress.fetch("https://b.example.org/", HOSTS) == b"ok"
    finally:
        release.set()
    assert returned.wait(timeout=2)
    assert read.call_count == 1 and read.call_args.args[0].hostname == "b.example.org"


def test_http_transport_and_limits(monkeypatch):
    # Simulate replies below http.client so real header parsing and read limits run.
    resolve = Mock(return_value=dns("8.8.8.8"))
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    connect = Mock()
    monkeypatch.setattr(socket, "create_connection", connect)
    context = Mock()
    monkeypatch.setattr(egress.ssl, "create_default_context", lambda: context)
    tls = context.wrap_socket.return_value

    def reply(raw):
        tls.makefile.return_value = BytesIO(b"HTTP/1.1 200 OK\r\n" + raw)
        return egress.fetch(URL, HOSTS)

    assert reply(b"Content-Length: 3\r\n\r\nabc") == b"abc"
    assert resolve.call_count == 1
    connect.assert_called_once_with(("8.8.8.8", 443), timeout=egress.TIMEOUT)
    context.wrap_socket.assert_called_once_with(connect.return_value, server_hostname="a.example.org")
    request = tls.sendall.call_args.args[0]
    assert b"GET /path?q=ab HTTP/1.1" in request and b"Host: a.example.org" in request
    monkeypatch.setattr(egress, "MAX_BYTES", 3)
    monkeypatch.setattr(egress, "MAX_METADATA_BYTES", 100)
    chunked = b"Transfer-Encoding: chunked\r\n\r\n"
    assert reply(chunked + b"1\r\na\r\n2\r\nbc\r\n0\r\n\r\n") == b"abc"
    for raw in (b"Content-Length: 4\r\n\r\nabcd", b"\r\nabcd",
                chunked + b"4\r\nabcd\r\n0\r\n\r\n",
                chunked + b"1;ext=" + b"z" * 60 + b"\r\na\r\n0\r\n\r\n",
                chunked + b"1\r\na\r\n0\r\nX-Extra: " + b"z" * 60 + b"\r\n\r\n",
                chunked + b"-1\r\nabc",
                b"Content-Length: 3\r\n\r\na", b"Content-Encoding: gzip\r\n\r\nabc"):
        with pytest.raises(egress.Blocked):
            reply(raw)
