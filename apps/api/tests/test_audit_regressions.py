import csv
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from removebg import api
from removebg.application import shopee_scraping as shopee
from removebg.infrastructure import public_network, shopee_session, shopee_url
from removebg.modules.decision_support.infrastructure import database as storage

BASE = "/api/v1/decision-support"


@pytest.fixture
def client(tmp_path, monkeypatch):
    output = tmp_path / "outputs"
    output.mkdir()
    for name, value in {"OUTPUTS": output, "UPLOAD_DIR": output / "uploads",
                        "JOB_STORE": tmp_path / "jobs.json", "jobs": {}, "uploads": {},
                        "writing_uploads": set(), "next_upload_sweep": 0}.items():
        monkeypatch.setattr(api, name, value)
    monkeypatch.setattr(api, "prepare_dirs", lambda: None)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "catalog.sqlite3")
    with TestClient(api.app, base_url="http://127.0.0.1") as http:
        token = http.get("/api/session-token").json()["token"]
        http.headers["X-MyTools-Token"] = token
        yield http


def import_csv(client, text, preview=False, **identity):
    path = BASE + ("/imports/preview" if preview else "/imports")
    return client.post(path, files={"file": ("demo.csv", text)}, data=identity)


@pytest.mark.parametrize("target", [0, 50, 1000])
def test_scraping_target_reaches_worker_without_network_requests(client, monkeypatch, target):
    import threading

    received = []
    started = threading.Event()

    def worker(job, payload):
        received.append(payload)
        started.set()

    monkeypatch.setattr(api, "run_job", worker)
    result = client.post("/api/jobs", data={"payload": json.dumps({
        "kind": "scraping", "url": "https://shopee.co.id/product/1/2",
        "limit": target, "use_browser": True,
    })})
    assert result.status_code == 200
    assert started.wait(2)
    assert received[0]["limit"] == target


@pytest.mark.parametrize("complete", [False, True])
def test_scraping_job_reports_partial_results_and_keeps_files_downloadable(client, monkeypatch, tmp_path, complete):
    csv_file, json_file = tmp_path / "result.csv", tmp_path / "result.json"
    csv_file.write_text("review_id,ulasan\n1,contoh\n", encoding="utf-8")
    json_file.write_text("[]")
    monkeypatch.setattr(api, "run_shopee_scrape", lambda **_: {
        "title": "contoh", "total_reviews": 1, "path_csv": str(csv_file), "path_json": str(json_file),
        "preview_rows": [], "all_reviews": True, "complete": complete,
        "stop_reason": "" if complete else "HTTP 429", "message": "Selesai" if complete else "Hasil parsial. HTTP 429",
    })
    response = client.post("/api/jobs", data={"payload": json.dumps({
        "kind": "scraping", "url": "https://shopee.co.id/product/1/2", "limit": 0, "use_browser": True,
    })})
    assert response.status_code == 200
    job_id = response.json()["id"]
    for _ in range(100):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] not in {"queued", "running"}:
            break
        time.sleep(.01)
    assert job["state"] == ("completed" if complete else "partial")
    assert job["result"]["complete"] is complete
    assert job["result"]["all_reviews"] is True
    assert client.get(job["result"]["files"]["csv"]["url"]).content == csv_file.read_bytes()


@pytest.mark.parametrize(("id_field", "reply_field"), [
    ("cmmtid", "Item_rating_reply"), ("cmtid", "ItemRatingReply"),
])
def test_shopee_csv_to_catalog_with_combined_filters(client, tmp_path, monkeypatch, id_field, reply_field):
    monkeypatch.setattr(shopee, "OUTPUTS", tmp_path)
    monkeypatch.setattr(shopee, "prepare_dirs", lambda: None)
    ratings = [{id_field: n, reply_field: {"comment": "terima kasih"}, "rating_star": 4, "comment": comment, "images": images}
               for n, (comment, images) in enumerate([("", ["pic"]), ("teks", []), ("+bagus", ["pic"])], 1)]
    responses = [Mock(status_code=200, text="ok"), Mock(status_code=200, text="ok")]
    responses[0].json.return_value = {"data": {"ratings": ratings}}
    responses[1].json.return_value = {"data": {"ratings": []}}
    session = Mock()
    session.get.side_effect = responses
    monkeypatch.setattr(shopee.requests, "Session", lambda: session)
    result = shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", 5,
                                     with_comment_only=True, with_media_only=True)
    raw = Path(result["path_csv"]).read_bytes()
    exported = next(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert exported["ulasan"] == "'+bagus"
    assert exported["review_id"] == "3"
    assert exported["respon_penjual"] == "terima kasih"
    exported_json = json.loads(Path(result["path_json"]).read_text())[0]
    assert exported_json["ulasan"] == "+bagus"
    assert exported_json["review_id"] == 3
    assert exported_json["respon_penjual"] == "terima kasih"
    assert import_csv(client, raw, preview=True).status_code == 400
    identity = {"category": "kamera", "brand": "A", "model": "B"}
    assert import_csv(client, raw, True, **identity).json()["accepted"] == 1
    assert client.get(BASE + "/products", params={"category": "kamera"}).json()["total"] == 0
    assert import_csv(client, raw, **identity).json()["reviews_added"] == 1
    product = client.get(BASE + "/products/1").json()
    assert (product["reviews"][0]["text"], product["reviews"][0]["rating"]) == ("+bagus", 4)
    assert product["reviews"][0]["source_url"] == "https://shopee.co.id/product/1/2"


def test_import_reports_only_categories_with_new_data(client):
    header = "category,brand,model\n"
    assert import_csv(client, header + "kamera,A,K\n").json()["category_keys"] == ["kamera"]
    rows = header + "kamera,A,K\naudio,A,T\nlaptop,,L\n"
    preview = import_csv(client, rows, preview=True).json()
    assert (preview["accepted"], preview["duplicates"], preview["rejected"]) == (1, 1, 1)
    assert preview["category_keys"] == ["audio"]
    assert client.get(BASE + "/products?category=audio").json()["total"] == 0
    result = import_csv(client, rows).json()
    assert result["category_keys"] == preview["category_keys"]
    assert import_csv(client, rows).json()["category_keys"] == []


def test_independent_observations_and_history(client):
    head = "category,brand,model,review_text,rating,price,spec_ram,observed_at,source_name\n"
    latest = head + "demo,A,B,baik,4,12,16,2026-01-01,Baru\n"
    older = head + "demo,A,B,baik,4,10,8,2025-01-01,Lama\n"
    assert import_csv(client, latest).json()["accepted"] == 1
    assert import_csv(client, older).json()["prices_added"] == 1
    with ThreadPoolExecutor(2) as pool:
        assert all(r.json()["accepted"] == 0 for r in pool.map(lambda _: import_csv(client, older), range(2)))
    with storage.database() as db:
        assert db.execute("SELECT count(*) FROM import_batches").fetchone()[0] == 2
    assert import_csv(client, head + "demo,A,B,,2,,,,Survei\n").json()["reviews_added"] == 1
    with storage.database() as db:
        db.execute("""UPDATE products SET specs_json='{"ram":"8","legacy":"yes"}'""")
        db.commit()
    row = client.get(BASE + "/products?category=demo").json()["products"][0]
    assert (row["latest_price"], row["average_rating"], row["review_count"]) == (12, 3, 2)
    assert row["specs"] == {"ram": "16", "legacy": "yes"}
    detail = client.get(BASE + "/products/1").json()
    assert detail["specs"] == row["specs"]
    for key in ("latest_price", "currency", "price_observed_at", "average_rating", "review_count"):
        assert detail[key] == row[key]
    source = detail["specification_sources"][0]
    assert (source["value"], source["source_name"], len(detail["prices"])) == ("16", "Baru", 2)
    raw = head + "demo,A,B,,,14,32,,Undated\n"
    assert import_csv(client, raw).json()["prices_added"] == 1
    assert import_csv(client, raw, True).json()["duplicates"] == 1


def test_paginated_catalog_and_empty_search(client):
    rows = "".join(f"demo,A,{i:03}\n" for i in range(302))
    assert import_csv(client, "category,brand,model\n" + rows).json()["products_added"] == 302
    result = client.get(BASE + "/products?category=demo&offset=300&limit=50").json()
    assert result["total"] == 302 and not result["has_more"]
    assert [row["model"] for row in result["products"]] == ["300", "301"]
    assert client.get(BASE + "/products?category=demo&search=missing").json()["total"] == 0


def test_mutation_guard_and_forget(client, tmp_path, monkeypatch):
    credentials = tmp_path / "sample-session.json"
    monkeypatch.setattr(shopee_session, "COOKIES_FILE", credentials)
    shopee_session.save_cookie_string("sample=synthetic")
    path = "/api/shopee/session"
    assert client.delete(path, headers={"Origin": "https://example.test"}).status_code == 403
    assert client.delete(path, headers={"X-MyTools-Token": ""}).status_code == 403
    assert client.get("/api/session-token", headers={"Host": "example.test"}).status_code == 403
    assert credentials.exists()
    assert client.delete(path).status_code == 200 and not credentials.exists()


def test_disk_failure_preserves_previous_corrections(client, monkeypatch):
    job = {"id": "one", "kind": "transcription", "state": "completed", "result": {"sentences": 1},
           "corrections": ["before"], "progress": 1, "message": "", "error": None, "logs": [], "files": {},
           "created_at": 1, "started_at": 1, "finished_at": 1, "progress_updated_at": 1}
    api.jobs["one"] = job
    api.save_jobs_locked()
    old = api.JOB_STORE.read_bytes()
    def fail_replace(*_):
        raise OSError("synthetic disk error")
    monkeypatch.setattr(Path, "replace", fail_replace)
    response = client.put("/api/jobs/one/transcript-corrections", json={"texts": ["after"]})
    assert response.status_code == 507
    assert job["corrections"] == ["before"] and api.JOB_STORE.read_bytes() == old


def test_upload_expiry_and_reservation(client):
    api.UPLOAD_DIR.mkdir()
    expired, active, writing = ("a"*32, "b"*32, "c"*32)
    for stem in [expired, active, writing, "keep-me"]:
        path = api.UPLOAD_DIR / (stem + ".wav")
        path.write_bytes(b"fixture")
        os.utime(path, (1, 1))
    api.uploads[active] = {"path": api.UPLOAD_DIR / (active + ".wav"), "in_use": True}
    api.writing_uploads.add(writing)
    api.expire_uploads(startup=True)
    assert {p.stem for p in api.UPLOAD_DIR.iterdir()} == {active, writing, "keep-me"}
    assert client.delete("/api/uploads/" + active).status_code == 409


@pytest.mark.parametrize(("successes", "status"), [(0, "failed"), (1, "partial"), (2, "completed")])
def test_batch_status_names_and_clean_sources(client, monkeypatch, successes, status):
    api.UPLOAD_DIR.mkdir()
    for index in range(2):
        uid = str(index)
        path = api.UPLOAD_DIR / uid
        path.write_bytes(b"source")
        api.uploads[uid] = {"kind": "video", "path": path, "filename": f"clip{index}.mp4", "details": {}}
    def process(path, *args, **kwargs):
        if int(Path(path).name) >= successes:
            raise ValueError("synthetic item failure")
        files = [api.OUTPUTS / f"{Path(path).name}-{key}.mp4" for key in ["result", "preview"]]
        for file in files:
            file.write_bytes(b"output")
        return *map(str, files), {}
    monkeypatch.setattr(api, "run_video", process)
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "video", "upload_ids": ["0", "1"]})})
    job = response.json()
    for _ in range(100):
        job = client.get("/api/jobs/" + job["id"]).json()
        if job["state"] not in {"queued", "running"}:
            break
        time.sleep(.01)
    assert job["state"] == status
    assert [i["filename"] for i in job["result"]["items"]] == ["clip0.mp4", "clip1.mp4"]
    assert len(job["result"]["files"]) == successes * 2


def test_short_url_stops_at_unchanged_or_unapproved_destination(monkeypatch):
    url = "https://shope.ee/demo"
    for dest in [url, "https://example.test/product/1/2"]:
        head = Mock(return_value=Mock(is_redirect=True, headers={"Location": dest}))
        monkeypatch.setattr(shopee_url.requests, "head", head)
        assert shopee_url.parse_shopee_url(url) == (None, None)
        assert head.call_count == 1 and not head.call_args.kwargs["allow_redirects"]
    assert shopee_url.parse_shopee_url("https://shopee.co.id/demo-i.12.23") == (12, 23)


def test_public_destination_uses_validated_address(monkeypatch):
    host = "media.example.test"
    addr = ("93.184.216.34", 443)
    dns = Mock(return_value=[(2, 1, 6, "", addr)])
    sock = Mock()
    monkeypatch.setattr(public_network.socket, "getaddrinfo", dns)
    monkeypatch.setattr(public_network.socket, "socket", Mock(return_value=sock))
    assert public_network.connect_public(host, 443) is sock
    assert dns.call_count == 1
    sock.connect.assert_called_once_with(addr)


def test_odd_mp4_rejected_before_source_is_consumed(client):
    api.uploads["odd"] = {"kind": "video", "details": {"width": 65, "height": 47}}
    for export in ["mp4_green", "mp4_black"]:
        response = client.post("/api/jobs", data={"payload": json.dumps(
            {"kind": "video", "upload_id": "odd", "export": export})})
        assert response.status_code == 400 and "genap" in response.json()["detail"]
    assert not api.jobs and not api.uploads["odd"].get("in_use")


def test_repeated_rating_only_rows_keep_distribution(client):
    text = "category,brand,model,rating\ndemo,A,B,5\ndemo,A,B,5\ndemo,A,B,2\n"
    assert import_csv(client, text).json()["reviews_added"] == 3
    assert import_csv(client, text).json()["reviews_added"] == 0
    assert client.get(BASE + "/products?category=demo").json()["products"][0]["average_rating"] == 4


def test_private_session_is_default_and_remember_is_explicit(client, monkeypatch, tmp_path):
    saved = tmp_path / "cookie.json"
    monkeypatch.setattr(shopee_session, "COOKIES_FILE", saved)
    shopee_session.save_cookie_string("account=old")
    received = []
    def capture(job, data):
        received.append(data["cookie"])
    monkeypatch.setattr(api, "run_job", capture)
    for supplied, remember in [("", False), ("account=new", False), ("", True), ("account=opt-in", True)]:
        payload = {"kind": "scraping", "url": "https://shopee.co.id/product/1/2",
                   "cookie": supplied, "use_saved_cookie": remember}
        assert client.post("/api/jobs", data={"payload": json.dumps(payload)}).status_code == 200
    assert received == ["", "account=new", "account=old", "account=opt-in"]
    assert shopee_session.get_saved_cookie_string() == "account=opt-in"


def test_source_webp_is_separate_from_preview_and_restart_removes_fresh_orphans(client):
    image = io.BytesIO()
    Image.new("RGB", (1100, 100), "blue").save(image, format="WEBP")
    response = client.post("/api/uploads", data={"kind": "photo"}, files={"file": ("demo.webp", image.getvalue())})
    uid = response.json()["id"]
    item = api.uploads[uid]
    assert item["path"].read_bytes() == image.getvalue()
    assert Image.open(item["preview"]).width == 900
    api.uploads.clear()
    api.expire_uploads(startup=True)
    assert not item["path"].exists() and not item["preview"].exists()
