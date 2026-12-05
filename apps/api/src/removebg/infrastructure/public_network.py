"""Per-operation loopback proxy. Resolve and check the address used by each new connection."""
import base64
import ipaddress
import secrets
import select
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, urlunsplit


def resolve_public(host, port):
    if not host or host.rstrip(".").lower().endswith((".localhost", ".local")) or host.rstrip(".").lower() == "localhost":
        raise ValueError("Link umum hanya menerima alamat website publik.")
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise ValueError("Domain tidak bisa ditemukan melalui DNS.") from error
    if not records:
        raise ValueError("Domain tidak mempunyai alamat DNS.")
    for *_, address in records:
        ip = ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError("Tujuan jaringan harus berupa alamat IP publik.")
    return records


def connect_public(host, port):
    last = None
    for family, kind, proto, _, address in resolve_public(host, port):
        conn = socket.socket(family, kind, proto)
        try:
            conn.settimeout(30)
            conn.connect(address)
            return conn
        except OSError as error:
            conn.close()
            last = error
    raise last


class PublicRequest(BaseHTTPRequestHandler):
    # No buffered read-ahead: the stream is relayed after its first headers.
    rbufsize = 0
    timeout = 30

    def log_message(self, *args):
        pass  # Media URLs and proxy credentials are private.

    def forward(self):
        auth = self.headers.get("Proxy-Authorization", "").encode()
        if not secrets.compare_digest(auth, self.server.authorization):
            self.send_response(407)
            self.send_header("Proxy-Authenticate", 'Basic realm="MyTools"')
            self.end_headers()
            return
        tunnel = self.command == "CONNECT"
        try:
            target = urlsplit("//" + self.path if tunnel else self.path)
            if target.username or target.password or (not tunnel and target.scheme != "http"):
                raise ValueError("Unsupported destination")
            if tunnel and (target.path or target.query or target.fragment):
                raise ValueError("Invalid tunnel authority")
            upstream = connect_public(target.hostname, target.port or (443 if tunnel else 80))
        except (ValueError, OSError):
            self.send_error(403, "Destination unavailable or disallowed")
            return
        with upstream:
            try:
                if tunnel:
                    self.send_response_only(200, "Connection established")
                    self.end_headers()
                else:
                    path = urlunsplit(("", "", target.path or "/", target.query, ""))
                    headers = [f"{self.command} {path} HTTP/1.1", f"Host: {target.netloc}", "Connection: close"]
                    headers.extend(f"{k}: {v}" for k, v in self.headers.items()
                                   if k.lower() not in {"host", "connection", "proxy-authorization", "proxy-connection"})
                    upstream.sendall(("\r\n".join(headers) + "\r\n\r\n").encode("latin-1"))
                streams = (self.connection, upstream)
                while not self.server.stopped.is_set():
                    ready, _, _ = select.select(streams, (), (), 1)
                    for src in ready:
                        chunk = src.recv(65536)
                        if not chunk:
                            return
                        dest = upstream if src is self.connection else self.connection
                        dest.sendall(chunk)
            except OSError:
                return

    do_CONNECT = do_GET = do_HEAD = do_POST = do_OPTIONS = do_PUT = forward


class ProxySettings:
    def __init__(self, port, password):
        self.server = f"http://127.0.0.1:{port}"
        self.url = f"http://mytools:{password}@127.0.0.1:{port}"
        self.requests = {"http": self.url, "https": self.url}
        self.browser = {"server": self.server, "username": "mytools", "password": password,
                        "bypass": "<-loopback>"}


@contextmanager
def public_proxy():
    password = secrets.token_urlsafe(32)
    with ThreadingHTTPServer(("127.0.0.1", 0), PublicRequest) as server:
        server.authorization = b"Basic " + base64.b64encode(("mytools:" + password).encode())
        server.stopped = threading.Event()
        worker = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
        worker.start()
        try:
            yield ProxySettings(server.server_port, password)
        finally:
            server.stopped.set()
            server.shutdown()
            worker.join()
