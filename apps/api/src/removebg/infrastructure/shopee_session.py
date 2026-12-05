import json
import os
import uuid

from removebg.config import ROOT

COOKIES_FILE = ROOT / "data" / "shopee_cookies.json"


def get_saved_cookie_string() -> str:
    if COOKIES_FILE.is_file():
        try:
            with open(COOKIES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return (data.get("cookie_string") or "").strip()
        except Exception:
            pass
    return ""


def save_cookie_string(cookie_str: str):
    if not cookie_str or not cookie_str.strip():
        return
    try:
        COOKIES_FILE.parent.mkdir(parents=True, exist_ok=True)
        cookies_list = []
        for part in cookie_str.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                k = k.strip()
                v = v.strip()
                if k:
                    cookies_list.append({"name": k, "value": v, "domain": ".shopee.co.id", "path": "/"})
        temporary = COOKIES_FILE.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as f:
                json.dump({"cookies": cookies_list, "cookie_string": cookie_str.strip(), "total": len(cookies_list)}, f)
            os.replace(temporary, COOKIES_FILE)
        finally:
            temporary.unlink(missing_ok=True)
    except Exception as e:
        raise OSError("Cookie belum berhasil disimpan.") from e
