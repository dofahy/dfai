import socket
from unittest.mock import Mock, patch

import pytest

from dfai.web_scraper import (
    MAX_RESPONSE_BYTES,
    WebScraper,
    _PinnedHTTPConnection,
    _PinnedHTTPSConnection,
)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://10.0.0.10/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[fe80::1]/",
        "http://localhost/",
        "http://service.internal/",
    ],
)
def test_private_and_internal_destinations_are_rejected(url):
    scraper = WebScraper()

    result = scraper.fetch_content_from_url(url)

    assert result.startswith("Failed to retrieve the URL.")


def test_dns_answer_containing_private_address_is_rejected():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 80),
    )
    private_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("10.0.0.8", 80),
    )

    with patch(
        "dfai.web_scraper.socket.getaddrinfo",
        return_value=[public_record, private_record],
    ):
        with pytest.raises(ValueError, match="non-public IP"):
            scraper._resolve_public_addresses("public.example", 80)


def test_public_dns_answer_is_pinned_before_connecting():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 80),
    )

    with (
        patch("dfai.web_scraper.socket.getaddrinfo", return_value=[public_record]),
        patch.object(
            scraper,
            "_request_once",
            return_value=(200, {"content-type": "text/html"}, b"<p>safe</p>"),
        ) as request_once,
    ):
        response = scraper._fetch_response(
            scraper._parse_url("http://public.example/")[0],
            "public.example",
            80,
        )

    assert response[0] == 200
    request_once.assert_called_once()
    assert request_once.call_args.args[3] == "93.184.216.34"


def test_http_connection_uses_pinned_ip_instead_of_resolving_hostname():
    connection = _PinnedHTTPConnection(
        "public.example",
        80,
        pinned_ip="93.184.216.34",
    )
    fake_socket = Mock()

    with patch(
        "dfai.web_scraper.socket.create_connection",
        return_value=fake_socket,
    ) as connect:
        connection.connect()

    connect.assert_called_once_with(
        ("93.184.216.34", 80),
        connection.timeout,
        connection.source_address,
    )
    assert connection.host == "public.example"
    assert connection.sock is fake_socket
    connection.close()


def test_https_connection_pins_ip_but_keeps_hostname_for_tls():
    connection = _PinnedHTTPSConnection(
        "public.example",
        443,
        pinned_ip="93.184.216.34",
    )
    raw_socket = Mock()
    tls_socket = Mock()

    with (
        patch("dfai.web_scraper.socket.create_connection", return_value=raw_socket),
        patch.object(
            connection._context,
            "wrap_socket",
            return_value=tls_socket,
        ) as wrap,
    ):
        connection.connect()

    wrap.assert_called_once_with(raw_socket, server_hostname="public.example")
    assert connection.sock is tls_socket
    connection.close()


def test_redirect_to_private_address_is_rejected_before_second_request():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 80),
    )

    with (
        patch("dfai.web_scraper.socket.getaddrinfo", return_value=[public_record]),
        patch.object(
            scraper,
            "_request_once",
            return_value=(302, {"location": "http://127.0.0.1/admin"}, b""),
        ) as request_once,
    ):
        result = scraper.fetch_content_from_url("http://public.example/")

    assert result.startswith("Failed to retrieve the URL.")
    request_once.assert_called_once()


def test_redirect_hostname_is_resolved_and_checked_again():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 80),
    )
    private_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("10.0.0.8", 80),
    )

    with (
        patch(
            "dfai.web_scraper.socket.getaddrinfo",
            side_effect=[[public_record], [private_record]],
        ),
        patch.object(
            scraper,
            "_request_once",
            return_value=(
                302,
                {"location": "http://private.example/admin"},
                b"",
            ),
        ) as request_once,
    ):
        result = scraper.fetch_content_from_url("http://public.example/")

    assert result.startswith("Failed to retrieve the URL.")
    request_once.assert_called_once()


def test_https_to_http_redirect_is_rejected():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 443),
    )

    with (
        patch("dfai.web_scraper.socket.getaddrinfo", return_value=[public_record]),
        patch.object(
            scraper,
            "_request_once",
            return_value=(302, {"location": "http://public.example/plain"}, b""),
        ) as request_once,
    ):
        result = scraper.fetch_content_from_url("https://public.example/")

    assert result.startswith("Failed to retrieve the URL.")
    request_once.assert_called_once()


def test_response_size_limit_is_enforced():
    scraper = WebScraper()

    class OversizedResponse:
        status = 200

        @staticmethod
        def getheaders():
            return [("Content-Length", str(MAX_RESPONSE_BYTES + 1))]

    class FakeConnection:
        def __init__(self, *args, **kwargs):
            self.closed = False

        @staticmethod
        def putrequest(*args, **kwargs):
            pass

        @staticmethod
        def putheader(*args, **kwargs):
            pass

        @staticmethod
        def endheaders():
            pass

        @staticmethod
        def getresponse():
            return OversizedResponse()

        def close(self):
            self.closed = True

    with patch("dfai.web_scraper._PinnedHTTPConnection", FakeConnection):
        with pytest.raises(ValueError, match="size limit"):
            scraper._request_once(
                scraper._parse_url("http://public.example/")[0],
                "public.example",
                80,
                "93.184.216.34",
            )


def test_successful_fetch_extracts_paragraph_text():
    scraper = WebScraper()
    public_record = (
        socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        ("93.184.216.34", 80),
    )

    with (
        patch("dfai.web_scraper.socket.getaddrinfo", return_value=[public_record]),
        patch.object(
            scraper,
            "_request_once",
            return_value=(
                200,
                {"content-type": "text/html"},
                b"<html><body><p>Fetched paragraph</p></body></html>",
            ),
        ),
    ):
        result = scraper.fetch_content_from_url("http://public.example/")

    assert result == "Fetched paragraph"
