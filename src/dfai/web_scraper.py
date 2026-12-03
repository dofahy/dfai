"""Safely fetch public web pages and extract their readable content."""

import http.client
import ipaddress
import socket
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 10
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".test",
    ".invalid",
    ".onion",
    ".home.arpa",
)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 "
    "Safari/537.36"
)


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """HTTP connection that connects to a previously validated IP address."""

    def __init__(self, host, port=None, *, pinned_ip, **kwargs):
        self.pinned_ip = pinned_ip
        super().__init__(host, port, **kwargs)

    def connect(self):
        self.sock = socket.create_connection(
            (self.pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection pinned to an IP while retaining hostname TLS checks."""

    def __init__(self, host, port=None, *, pinned_ip, **kwargs):
        self.pinned_ip = pinned_ip
        super().__init__(host, port, **kwargs)

    def connect(self):
        raw_socket = socket.create_connection(
            (self.pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )
        try:
            self.sock = self._context.wrap_socket(
                raw_socket,
                server_hostname=self.host,
            )
        except BaseException:
            raw_socket.close()
            raise


class WebScraper:
    """Fetch HTTP(S) pages without allowing requests to private networks."""

    def __init__(self, timeout=REQUEST_TIMEOUT_SECONDS):
        self.timeout = timeout

    @staticmethod
    def _parse_url(url):
        if not isinstance(url, str) or not url:
            raise ValueError("A valid HTTP or HTTPS URL is required.")

        if any(character.isspace() or ord(character) < 32 for character in url):
            raise ValueError(
                "Whitespace and control characters are not allowed in URLs."
            )

        parsed_url = urlsplit(url)
        scheme = parsed_url.scheme.lower()
        if scheme not in {"http", "https"}:
            raise ValueError("Only HTTP and HTTPS URLs are supported.")

        if not parsed_url.netloc or parsed_url.username is not None:
            raise ValueError("The URL must contain a hostname and no credentials.")

        hostname = parsed_url.hostname
        if not hostname or "\\" in parsed_url.netloc or "%" in hostname:
            raise ValueError("The URL contains an invalid hostname.")

        try:
            explicit_port = parsed_url.port
            port = (
                explicit_port
                if explicit_port is not None
                else (443 if scheme == "https" else 80)
            )
        except ValueError as exc:
            raise ValueError("The URL contains an invalid port.") from exc

        if not 1 <= port <= 65535:
            raise ValueError("The URL contains an invalid port.")

        hostname = hostname.rstrip(".").encode("idna").decode("ascii").lower()
        if (
            not hostname
            or hostname == "localhost"
            or hostname.endswith(BLOCKED_HOST_SUFFIXES)
        ):
            raise ValueError("Local and internal hostnames are not permitted.")

        return parsed_url, hostname, port

    @staticmethod
    def _is_public_address(address):
        return (
            address.is_global
            and not address.is_private
            and not address.is_loopback
            and not address.is_link_local
            and not address.is_multicast
            and not address.is_reserved
            and not address.is_unspecified
        )

    @classmethod
    def _resolve_public_addresses(cls, hostname, port):
        """Resolve once, reject mixed/private answers, and pin the connection."""
        try:
            literal_address = ipaddress.ip_address(hostname)
        except ValueError:
            literal_address = None

        if literal_address is not None:
            if not cls._is_public_address(literal_address):
                raise ValueError("The URL resolves to a non-public IP address.")
            return [literal_address.compressed]

        # Single-label names can be expanded by local DNS search domains.
        if "." not in hostname:
            raise ValueError("Single-label and internal hostnames are not permitted.")

        try:
            records = socket.getaddrinfo(
                hostname,
                port,
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise ValueError("The URL hostname could not be resolved.") from exc

        addresses = []
        for record in records:
            try:
                raw_address = record[4][0]
                if "%" in raw_address:
                    raise ValueError("Scoped IP addresses are not permitted.")
                address = ipaddress.ip_address(raw_address)
            except (IndexError, ValueError) as exc:
                raise ValueError("The URL resolved to an invalid IP address.") from exc

            if not cls._is_public_address(address):
                # Reject the entire answer set if any result is private. This
                # also prevents a public/private DNS answer mix from being used.
                raise ValueError("The URL resolves to a non-public IP address.")

            candidate = address.compressed
            if candidate not in addresses:
                addresses.append(candidate)

        if not addresses:
            raise ValueError("The URL hostname did not resolve to an IP address.")

        return addresses

    @staticmethod
    def _host_header(hostname, port, scheme):
        host = f"[{hostname}]" if ":" in hostname else hostname
        default_port = 443 if scheme == "https" else 80
        return host if port == default_port else f"{host}:{port}"

    def _request_once(self, parsed_url, hostname, port, pinned_ip):
        scheme = parsed_url.scheme.lower()
        connection_type = (
            _PinnedHTTPSConnection if scheme == "https" else _PinnedHTTPConnection
        )
        connection = connection_type(
            hostname,
            port,
            pinned_ip=pinned_ip,
            timeout=self.timeout,
        )

        path = quote(
            parsed_url.path or "/",
            safe="/%:@!$&'()*+,;=-._~",
        )
        if parsed_url.query:
            path += "?" + quote(
                parsed_url.query,
                safe="/?%:@!$&'()*+,;=:-._~[]",
            )

        try:
            connection.putrequest("GET", path, skip_host=True)
            connection.putheader(
                "Host",
                self._host_header(hostname, port, scheme),
            )
            connection.putheader("User-Agent", USER_AGENT)
            connection.putheader(
                "Accept",
                "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
            )
            # Avoid compressed bodies so the response-size limit applies to
            # the bytes received and no decompression bomb can bypass it.
            connection.putheader("Accept-Encoding", "identity")
            connection.putheader("Connection", "close")
            connection.endheaders()

            response = connection.getresponse()
            headers = {key.lower(): value for key, value in response.getheaders()}

            if response.status in REDIRECT_STATUSES:
                return response.status, headers, b""

            if not 200 <= response.status < 300:
                raise ValueError(f"The remote server returned HTTP {response.status}.")

            content_encoding = headers.get("content-encoding", "identity").lower()
            if content_encoding not in {"", "identity"}:
                raise ValueError("The remote server returned an unsupported encoding.")

            content_length = headers.get("content-length")
            if content_length is not None:
                try:
                    parsed_content_length = int(content_length)
                except ValueError as exc:
                    raise ValueError(
                        "The remote server returned an invalid content length."
                    ) from exc
                if parsed_content_length > MAX_RESPONSE_BYTES:
                    raise ValueError("The webpage exceeds the permitted size limit.")

            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError("The webpage exceeds the permitted size limit.")

            return response.status, headers, body
        finally:
            connection.close()

    def _fetch_response(self, parsed_url, hostname, port):
        addresses = self._resolve_public_addresses(hostname, port)
        last_connection_error = None

        for address in addresses:
            try:
                return self._request_once(parsed_url, hostname, port, address)
            except (OSError, http.client.HTTPException) as exc:
                last_connection_error = exc

        if last_connection_error is not None:
            raise last_connection_error

        raise OSError("Unable to connect to the resolved public address.")

    def fetch_content_from_url(self, url):
        """Fetch and extract page text, validating every redirect destination."""
        current_url = url
        visited_urls = set()

        try:
            for redirect_count in range(MAX_REDIRECTS + 1):
                parsed_url, hostname, port = self._parse_url(current_url)
                normalized_url = parsed_url._replace(fragment="").geturl()
                if normalized_url in visited_urls:
                    raise ValueError("The remote server created a redirect loop.")
                visited_urls.add(normalized_url)

                status, headers, body = self._fetch_response(
                    parsed_url,
                    hostname,
                    port,
                )

                if status in REDIRECT_STATUSES:
                    location = headers.get("location")
                    if not location:
                        raise ValueError(
                            "The remote server returned a redirect without a location."
                        )
                    if redirect_count >= MAX_REDIRECTS:
                        raise ValueError("The webpage exceeded the redirect limit.")

                    next_url = urljoin(current_url, location)
                    next_parsed_url, _next_hostname, _next_port = self._parse_url(
                        next_url
                    )
                    if (
                        parsed_url.scheme.lower() == "https"
                        and next_parsed_url.scheme.lower() == "http"
                    ):
                        raise ValueError("HTTPS-to-HTTP redirects are not permitted.")
                    current_url = next_url
                    continue

                soup = BeautifulSoup(body, "html.parser")
                if hostname == "wikipedia.org" or hostname.endswith(".wikipedia.org"):
                    tables = soup.find_all("table", class_="infobox")
                    table_texts = []
                    for table in tables:
                        rows = table.find_all("tr")
                        for row in rows:
                            cells = row.find_all(["th", "td"])
                            row_data = []
                            for cell in cells:
                                try:
                                    colspan = int(cell.get("colspan", 1))
                                except TypeError, ValueError:
                                    colspan = 1
                                row_data.extend([cell.get_text()] * max(colspan, 1))
                            table_texts.append("\n".join(row_data))
                    return "\n\n".join(table_texts)

                paragraphs = soup.find_all("p")
                return "\n\n".join(paragraph.get_text() for paragraph in paragraphs)

            raise ValueError("The webpage exceeded the redirect limit.")
        except TimeoutError:
            return "The request timed out."
        except (http.client.HTTPException, OSError, ValueError) as exc:
            return f"Failed to retrieve the URL. Error: {exc}"
