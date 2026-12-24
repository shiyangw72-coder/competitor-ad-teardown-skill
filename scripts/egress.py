"""Host-configured transport for a fixed set of public HTTPS ad sources."""
import base64
from dataclasses import dataclass, field
import http.client
import io
import ipaddress
import os
import re
import socket
import ssl
from urllib.parse import unquote_to_bytes, urlsplit
from urllib.request import proxy_bypass_environment

from resources import VERSION as BUILD

HOSTS = frozenset(("graph.facebook.com","adsapi.snapchat.com","open.tiktokapis.com","socialtap.dev","openadlibrary.com","www.facebook.com","bigspy.com","huggingface.co","www.adsrepository.com", "mediaadslibrary.com", "ads.tiktok.com", "www.sprites.ai", "whatscales.io", "socialpeta.com", "www.pipiads.com"))
PORTS = {"http": 80, "https": 443, "socks5": 1080, "socks5h": 1080}



@dataclass(frozen=True)
class Route:
    kind: str
    protocol: str = ""
    issue: str = ""
    host: str = field(default="", repr=False)
    port: int = field(default=0, repr=False)
    auth: tuple = field(default=(), repr=False)

    def info(self):
        return dict(protocol=self.protocol or "none", authentication=bool(self.auth),
                    issue=self.issue or None)


def _env(name):
    return os.environ.get(name.lower(), os.environ.get(name, ""))


def select(host, requested=False):
    if host not in HOSTS:
        raise ValueError("Unexpected public host")
    if proxy_bypass_environment(host + ":443", {"no": _env("NO_PROXY")}):
        return Route("no_proxy")
    address = _env("HTTPS_PROXY") or _env("ALL_PROXY")
    if not address:
        return Route("missing_proxy" if requested else "direct")

    def reject(issue):
        return Route("unsupported_proxy", protocol, issue)

    protocol = ""
    try:
        address = address.strip()
        if not address or len(address) > 8192 or re.search(r"[\\\s\x00-\x1f\x7f]", address):
            return reject("invalid_characters")
        bare = "://" not in address
        parsed = urlsplit("http://" + address if bare else address)
        if parsed.scheme not in PORTS:
            return reject("unsupported_scheme")
        protocol = parsed.scheme
        if parsed.path not in ("", "/") or "?" in address or "#" in address:
            return reject("path_or_query")
        authority = parsed.netloc.rsplit("@", 1)[-1]
        if (not parsed.hostname or parsed.port == 0 or (bare and parsed.port is None)
                or not re.fullmatch(r"(?:[a-zA-Z0-9._-]+|\[[a-fA-F0-9:.]+\])(?::[0-9]+)?", authority)):
            return reject("host_or_port")
        auth = ()
        if parsed.username is not None:
            userinfo = parsed.netloc.rsplit("@", 1)[0]
            if "@" in userinfo or re.search(r"%(?![0-9a-fA-F]{2})", userinfo):
                return reject("invalid_userinfo")
            auth = (unquote_to_bytes(parsed.username), unquote_to_bytes(parsed.password or ""))
            if (any(re.search(rb"[\x00-\x1f\x7f]", value) for value in auth)
                    or not any(auth) or (protocol in ("http", "https") and b":" in auth[0])
                    or (protocol.startswith("socks") and not all(1 <= len(v) <= 255 for v in auth))):
                return reject("invalid_userinfo")
        return Route("https_proxy", protocol, "", parsed.hostname, parsed.port or PORTS[protocol], auth)
    except (ValueError, UnicodeError):
        return reject("host_or_port")


def _exact(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise OSError("Proxy closed connection")
        data.extend(part)
    return bytes(data)


def _socks(sock, route, host, destination):
    sock.sendall(b"\x05\x02\x00\x02" if route.auth else b"\x05\x01\x00")
    reply = _exact(sock, 2)
    if reply == b"\x05\x02" and route.auth:
        user, password = route.auth
        sock.sendall(bytes([1, len(user)]) + user + bytes([len(password)]) + password)
        if _exact(sock, 2) != b"\x01\x00":
            raise OSError("Tunnel connection failed: 407")
    elif reply != b"\x05\x00":
        raise OSError("Tunnel connection failed: 407")
    if route.protocol == "socks5h":
        dest = bytes([3, len(host)]) + host.encode("ascii")
    else:
        ip = ipaddress.ip_address(destination)
        dest = bytes([1 if ip.version == 4 else 4]) + ip.packed
    sock.sendall(b"\x05\x01\x00" + dest + (443).to_bytes(2, "big"))
    version, code, reserved, kind = _exact(sock, 4)
    if version != 5 or reserved or code or kind not in (1, 3, 4):
        raise OSError("Tunnel connection failed: 502")
    length = _exact(sock, 1)[0] if kind == 3 else (4 if kind == 1 else 16)
    _exact(sock, length + 2)


class _Reader(io.RawIOBase):
    def __init__(self, stream):
        self.stream = stream

    def readable(self):
        return True

    def readinto(self, buf):
        return self.stream.readinto(buf)

    def close(self):
        if not self.closed:
            self.stream.release()
        super().close()


class _NestedTLS:
    """TLS to the site over an already verified TLS connection to the gateway."""
    def __init__(self, outer, context, host):
        self.outer = outer
        self.refs = 1
        self.rx, self.tx = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.tls = context.wrap_bio(self.rx, self.tx, server_hostname=host)
        self._step(self.tls.do_handshake)

    def _step(self, op, *args):
        while True:
            try:
                return op(*args)
            except ssl.SSLWantReadError:
                pass
            finally:
                while self.tx.pending:
                    self.outer.sendall(self.tx.read())
            data = self.outer.recv(65536)
            if not data:
                self.rx.write_eof()
                raise ssl.SSLEOFError("TLS transport closed")
            self.rx.write(data)

    def sendall(self, data):
        buf = memoryview(data)
        while buf:
            buf = buf[self._step(self.tls.write, buf):]

    def readinto(self, buf):
        return self._step(self.tls.read, len(buf), buf) if len(buf) else 0

    def makefile(self, mode):
        if mode != "rb":
            raise ValueError("Read only")
        self.refs += 1
        return io.BufferedReader(_Reader(self))

    def release(self):
        self.refs -= 1
        if self.refs == 0:
            self.outer.close()

    close = release


class PublicConnection(http.client.HTTPSConnection):
    def __init__(self, host, route, timeout, context, destination=None):
        if host not in HOSTS or route.kind != "https_proxy" or route.protocol not in PORTS:
            raise ValueError("Invalid public route")
        super().__init__(host, 443, timeout=timeout, context=context)
        self.route, self.destination, self.context = route, destination, context

    def connect(self):
        r = self.route
        sock = socket.create_connection((r.host, r.port), self.timeout)
        try:
            if r.protocol.startswith("socks"):
                _socks(sock, r, self.host, self.destination)
            else:
                if r.protocol == "https":
                    sock = self.context.wrap_socket(sock, server_hostname=r.host)
                dest = self.host.encode("ascii") + b":443"
                request = b"CONNECT " + dest + b" HTTP/1.1\r\nHost: " + dest + b"\r\n"
                if r.auth:
                    request += b"Proxy-Authorization: Basic " + base64.b64encode(b":".join(r.auth)) + b"\r\n"
                sock.sendall(request + b"\r\n")
                with http.client.HTTPResponse(sock, method="CONNECT") as tunnel:
                    tunnel.begin()
                    if tunnel.status != 200:
                        raise OSError("Tunnel connection failed: %d" % tunnel.status)
            if r.protocol == "https":
                self.sock = _NestedTLS(sock, self.context, self.host)
            else:
                self.sock = self.context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise
