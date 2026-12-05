"""Exercise browser event dispatch and downloader redirects against synthetic media only."""
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import imageio_ffmpeg
import pytest
from playwright.sync_api import BrowserType

from removebg.infrastructure import browser_capture, public_network, youtube_video


@pytest.fixture
def media_site(tmp_path, monkeypatch):
    clip = tmp_path / "source.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=blue:s=64x48:d=0.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
    content = clip.read_bytes()
    hosts = []

    class Origin(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/clip.mp4":
                self.send_response(302)
                self.send_header("Location", "http://media.example.test/file.mp4")
                self.end_headers()
                return
            if self.path == "/":
                body = b"<script>setTimeout(()=>fetch('/clip.mp4'),700)</script>"
                mime = "text/html"
            else:
                body, mime = content, "video/mp4"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def fixture_connection(host, port):
            if host not in {"page.example.test", "media.example.test"} or port != 80:
                raise ValueError("Fixture only")
            hosts.append(host)
            return socket.create_connection(server.server_address, timeout=5)

        monkeypatch.setattr(public_network, "connect_public", fixture_connection)
        try:
            yield content, hosts
        finally:
            server.shutdown()
            thread.join()


def test_redirected_download_uses_guard_for_both_destinations(media_site, tmp_path):
    content, hosts = media_site
    path, _ = youtube_video.download_video("http://page.example.test/clip.mp4", "Link umum", "Terbaik",
                                           tmp_path / "result", lambda *_: None, threading.Event())
    assert path.read_bytes() == content
    assert {"page.example.test", "media.example.test"} <= set(hosts)


def test_late_browser_media_is_delivered_while_waiting(media_site, monkeypatch):
    if not browser_capture.find_chrome():
        pytest.skip("Chrome/Edge diperlukan untuk memeriksa pengiriman event browser")
    launch = BrowserType.launch

    def headless(browser, *args, **options):
        options["headless"] = True
        return launch(browser, *args, **options)

    monkeypatch.setattr(BrowserType, "launch", headless)
    monkeypatch.setattr(browser_capture, "resolve_public", lambda *_: None)
    session = {}
    cancel = threading.Event()
    errors = []

    def capture():
        try:
            browser_capture.run_browser_capture("http://page.example.test/", session, cancel)
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=capture, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not session.get("candidates") and not errors and time.monotonic() < deadline:
            time.sleep(.05)
        assert not errors
        assert session.get("candidates") == [
            {"url": "http://media.example.test/file.mp4", "type": "video/mp4", "status": 200}]
    finally:
        cancel.set()
        thread.join(5)
    assert not thread.is_alive()
