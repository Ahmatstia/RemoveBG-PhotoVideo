"""Real local API + Next proxy and run.ps1 Use startup, with isolated synthetic data.

Run build:local and build first. Uses isolated free ports; never stops an existing service.
"""
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import requests
from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def wait_ready(url, process, log):
    until = time.monotonic() + 120
    while time.monotonic() < until:
        assert process.poll() is None, log.read_text(encoding="utf-8", errors="replace")[-3000:]
        try:
            response = requests.get(url, timeout=2)
            if response.ok:
                return response
        except requests.RequestException:
            pass
        time.sleep(.5)
    raise AssertionError("Local service not ready: " + url)


def main():
    with socket.socket() as api_probe, socket.socket() as web_probe:
        api_probe.bind(("127.0.0.1", 0)); web_probe.bind(("127.0.0.1", 0))
        api_port=api_probe.getsockname()[1]; web_port=web_probe.getsockname()[1]
    api_url=f"http://127.0.0.1:{api_port}"; web_url=f"http://127.0.0.1:{web_port}"
    stage = Path(tempfile.mkdtemp(prefix="mytools-startup-")); print("Artifacts: " + str(stage), flush=True)
    (stage / "apps/web").mkdir(parents=True)
    shutil.copy2(ROOT / "run.ps1", stage / "run.ps1")
    shutil.copy2(ROOT / "apps/web/package.json", stage / "apps/web/package.json")
    shutil.copytree(ROOT / "apps/web/out", stage / "apps/web/out")
    web_dir=stage / "apps/web"
    shutil.copytree(ROOT / "apps/web/.next", web_dir / ".next", ignore=shutil.ignore_patterns("cache", "dev", "standalone"))
    (web_dir / "node_modules").symlink_to(ROOT / "apps/web/node_modules", target_is_directory=True)
    # Only temporary build manifests change port; validate the shipped proxy target first.
    manifest=web_dir / ".next/routes-manifest.json"
    routes=json.loads(manifest.read_text(encoding="utf-8"))
    assert any(rule.get("destination")=="http://127.0.0.1:7860/api/:path*" for rules in routes["rewrites"].values() for rule in rules)
    for name in ("routes-manifest.json", "required-server-files.json"):
        path=web_dir / ".next" / name
        path.write_text(path.read_text(encoding="utf-8").replace("http://127.0.0.1:7860/api/", api_url+"/api/"), encoding="utf-8")
    shutil.copytree(ROOT / "apps/api/src/removebg", stage / "apps/api/src/removebg", ignore=shutil.ignore_patterns("__pycache__"))
    (stage / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    scratch = stage / "temp"; scratch.mkdir()
    env = {**os.environ, "MYTOOLS_PORT": str(api_port), "MYTOOLS_OPEN_BROWSER": "0", "PYTHONPATH": str(stage / "apps/api/src"),
           "TMP": str(scratch), "TEMP": str(scratch), "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1"}
    processes = []
    try:
        api_log = stage / "api.log"; web_log = stage / "web.log"
        with api_log.open("w", encoding="utf-8") as api_out, web_log.open("w", encoding="utf-8") as web_out:
            api = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(stage / "run.ps1"), "-Mode", "Use"], cwd=stage, env=env, stdout=api_out, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            processes.append(api)
            direct = wait_ready(api_url+"/api/health", api, api_log)
            redactor = requests.get(api_url+"/sensor-data-pribadi/", timeout=5)
            assert redactor.ok and "Sensor Data Pribadi" in redactor.text
            web = subprocess.Popen(["node", str(ROOT / "apps/web/node_modules/next/dist/bin/next"), "start", "-H", "127.0.0.1", "-p", str(web_port)], cwd=web_dir, env=env, stdout=web_out, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            processes.append(web); wait_ready(web_url+"/", web, web_log)
            proxied = requests.get(web_url+"/api/health", timeout=10)
            assert proxied.ok and proxied.json() == direct.json() and proxied.json().get("mode") != "web-preview"
            token = requests.get(web_url+"/api/session-token", timeout=10).json()["token"]
            assert token and token not in ("local-web-session", "synthetic")
            buffer = io.BytesIO(); Image.new("RGB", (80, 60), "green").save(buffer, "PNG")
            headers = {"X-MyTools-Token": token, "Origin": "http://127.0.0.1:3000"}
            upload = requests.post(web_url+"/api/uploads", headers=headers,
                                   data={"kind": "photo"}, files={"file": ("synthetic.png", buffer.getvalue(), "image/png")}, timeout=30)
            assert upload.ok, upload.text
            value = upload.json(); preview = requests.get(web_url + value["preview_url"], timeout=10)
            assert preview.ok and preview.headers["content-type"].startswith("image/")
            assert requests.delete(web_url+"/api/uploads/" + value["id"], headers=headers, timeout=10).ok
            with sync_playwright() as pw, pw.chromium.launch(channel="chrome", headless=True) as browser:
                for url in (api_url, web_url):
                    page = browser.new_page(); errors=[]; page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(url + "/"); page.locator('[data-tool="video-studio"] .tc-open').click()
                    page.locator(".studio-sidebar").get_by_role("link", name="Hapus latar video", exact=True).click()
                    expect(page.get_by_role("heading", name="Hapus latar video", exact=True)).to_be_visible()
                    expect(page.locator('.upload-box input[type=file]')).to_be_enabled()
                    assert not errors, errors; page.close()
            print("Use startup + actual Next proxy: genuine Python health/token, POST upload, preview GET, DELETE and first video click on both origins OK; no GPU job or user data", flush=True)
    finally:
        for process in reversed(processes):
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    main()
