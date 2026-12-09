import hashlib
import io
import json
import threading
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import torch
from PIL import Image

from test_audit_regressions import client
from test_pdf_studio import document
from removebg import api
from removebg.application import ocr_studio as ocr
from removebg.application.pdf_studio import inspect_pdf_upload
from removebg.domain import Cancelled
from removebg.infrastructure import ocr_engine as engine


@pytest.fixture
def fake_engine(monkeypatch):
    monkeypatch.setattr(engine, "ensure_models", lambda *_: None)
    monkeypatch.setattr(engine, "recognize", lambda image, *_: [{"text": f"Sample text {image.width}", "confidence": .9, "box": [[0, 0], [50, 0], [50, 20], [0, 20]]}])


@pytest.fixture
def source(tmp_path, monkeypatch):
    output = tmp_path / "outputs"; output.mkdir()
    monkeypatch.setattr(ocr, "OUTPUTS", output)
    monkeypatch.setattr(ocr, "prepare_dirs", lambda: None)
    path = tmp_path / "source.png"; Image.new("RGBA", (120, 80), (0, 0, 0, 0)).save(path)
    return {"path": path, "filename": path.name, "details": inspect_pdf_upload(path)}


def execute(item, **options):
    return ocr.run_ocr_studio(item, options, threading.Event(), lambda *_: None)


def test_image_ocr_preserves_original_produces_text_evidence_and_rotated_preview(source, fake_engine):
    before = source["path"].read_bytes()
    result = execute(source, language="id", rotation=90)
    data = json.loads(Path(result["files"]["json"]).read_text(encoding="utf-8"))
    assert data["pages"][0]["text"] == "Sample text 80"
    assert data["pages"][0]["width"] == 80 and data["pages"][0]["height"] == 120
    assert data["pages"][0]["blocks"][0]["confidence"] == .9
    assert "Sample text 80" in Path(result["files"]["txt"]).read_text()
    with Image.open(result["files"]["page_001"]) as preview:
        assert preview.size == (80, 120) and min(preview.getpixel((0, 0))) > 245
    assert result["pages"] == 1 and result["text_pages"] == 1
    assert source["path"].read_bytes() == before


def test_pdf_ocr_selected_page_order_and_empty_page_handling(source, fake_engine, monkeypatch):
    path = source["path"].with_suffix(".pdf"); path.write_bytes(document(3))
    item = {"path": path, "filename": "scan.pdf", "details": inspect_pdf_upload(path)}
    result = execute(item, language="en", pages="3,1", dpi=150)
    data = json.loads(Path(result["files"]["json"]).read_text())
    assert [page["page"] for page in data["pages"]] == [3, 1]
    assert result["pages"] == 2 and result["language"] == "en"
    monkeypatch.setattr(engine, "recognize", lambda *_: [])
    blank = execute(source)
    assert blank["text_pages"] == 0 and blank["characters"] == 0
    assert json.loads(Path(blank["files"]["json"]).read_text())["pages"][0]["text"] == ""


@pytest.mark.parametrize("options", [{"language": "xx"}, {"language": []}, {"pages": "0"}, {"pages": []}, {"dpi": 999}, {"rotation": []}, {"rotation": 1.5}])
def test_invalid_ocr_options_rejected_before_work(source, options):
    with pytest.raises(ValueError): ocr.validate_ocr_job(options, source)


def test_ocr_page_limit_before_model_download(source, monkeypatch):
    item = {**source, "details": {**source["details"], "pages": 21}}
    with pytest.raises(ValueError, match="20 halaman"): ocr.validate_ocr_job({}, item)
    monkeypatch.setattr(engine, "ensure_models", lambda *_: pytest.fail("model must not load"))
    with pytest.raises(ValueError): execute(item)


def test_cancel_inference_failure_and_disk_failure_clean_only_own_output(source, fake_engine, monkeypatch):
    event = threading.Event(); event.set()
    with pytest.raises(Cancelled): ocr.run_ocr_studio(source, {}, event, lambda *_: None)
    assert not list(ocr.OUTPUTS.iterdir())
    monkeypatch.setattr(engine, "recognize", lambda *_: (_ for _ in ()).throw(RuntimeError("synthetic inference failure")))
    with pytest.raises(RuntimeError): execute(source)
    assert not list(ocr.OUTPUTS.iterdir()) and source["path"].is_file()
    monkeypatch.setattr(engine, "recognize", lambda *_: [])
    original = Path.write_text
    def fail_text(path, *args, **kwargs):
        if path.suffix == ".json": raise OSError("synthetic full disk")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", fail_text)
    with pytest.raises(OSError): execute(source)
    assert not list(ocr.OUTPUTS.iterdir()) and source["path"].is_file()


def test_real_api_ocr_job_corrections_restore_and_failed_save_are_consistent(client, fake_engine, monkeypatch, tmp_path):
    monkeypatch.setattr(ocr, "OUTPUTS", api.OUTPUTS)
    monkeypatch.setattr(ocr, "prepare_dirs", lambda: None)
    image = io.BytesIO(); Image.new("RGB", (120, 80), "white").save(image, "PNG")
    uploaded = client.post("/api/uploads", data={"kind": "ocr"}, files={"file": ("source.png", image.getvalue())})
    assert uploaded.status_code == 200, uploaded.text
    uid = uploaded.json()["id"]
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "ocr", "upload_id": uid, "language": "id"})})
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    for _ in range(200):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] == "completed" and uid not in api.uploads: break
        if job["state"] == "failed": pytest.fail(str(job))
        time.sleep(.02)
    original = client.get(f"/api/jobs/{job_id}/files/json").content
    path = f"/api/jobs/{job_id}/ocr-corrections"
    assert client.get(path).json() == {"texts": None}
    assert client.put(path, json={"texts": ["Teks koreksi"]}).status_code == 200
    assert client.get(path).json()["texts"] == ["Teks koreksi"]
    assert client.put(path, json={"texts": []}).status_code == 400
    assert client.put(path, json={"texts": ["x" * 200001]}).status_code == 413
    api.restore_jobs()
    assert client.get(path).json()["texts"] == ["Teks koreksi"]
    original_save = api.save_jobs_locked
    monkeypatch.setattr(api, "save_jobs_locked", lambda **_: (_ for _ in ()).throw(OSError("synthetic disk failure")))
    assert client.put(path, json={"texts": ["Should not be saved"]}).status_code == 507
    assert client.get(path).json()["texts"] == ["Teks koreksi"]
    assert client.get(f"/api/jobs/{job_id}/files/json").content == original
    assert client.get(f"/api/jobs/{job_id}/transcript-corrections").status_code == 409
    monkeypatch.setattr(api, "save_jobs_locked", original_save)
    assert client.delete("/api/jobs/" + job_id).status_code == 200
    assert client.get(path).status_code == 404


def test_engine_validates_results_color_order_and_removes_cancel_hooks(monkeypatch):
    class Reader:
        detector = torch.nn.Linear(1, 1)
        recognizer = torch.nn.Linear(1, 1)
        rows = [([[0, 0], [10, 0], [10, 10], [0, 10]], "text", .8)]
        def readtext(self, pixels, **_):
            assert pixels[0, 0].tolist() == [0, 0, 255]
            self.detector(torch.zeros((1, 1)))
            return self.rows
    reader = Reader(); monkeypatch.setattr(engine, "get_reader", lambda _: reader)
    image = Image.new("RGB", (20, 20), "red"); event = threading.Event()
    assert engine.recognize(image, "en", event)[0]["text"] == "text"
    assert not reader.detector._forward_pre_hooks and not reader.recognizer._forward_pre_hooks
    reader.rows = [(reader.rows[0][0], "text", float("nan"))]
    with pytest.raises(ValueError): engine.recognize(image, "en", event)
    def cancel_reader(_): event.set(); return reader
    monkeypatch.setattr(engine, "get_reader", cancel_reader)
    with pytest.raises(Cancelled): engine.recognize(image, "en", event)
    assert not reader.detector._forward_pre_hooks and not reader.recognizer._forward_pre_hooks


def test_model_download_is_atomic_verified_and_reuses_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "MODELS", tmp_path)
    content = b"synthetic model fixture"
    spec = {"filename": "fixture.pth", "url": "https://example.invalid/model.zip", "md5sum": hashlib.md5(content).hexdigest()}
    monkeypatch.setattr(engine, "model_specs", lambda _: [spec])
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as archive: archive.writestr("fixture.pth", content)
    response = MagicMock(); response.__enter__.return_value = response; response.iter_content.return_value = [zipped.getvalue()]
    download = MagicMock(return_value=response); monkeypatch.setattr(engine.requests, "get", download)
    engine.ensure_models("id", threading.Event(), lambda *_: None)
    assert (tmp_path / "easyocr/fixture.pth").read_bytes() == content
    download.reset_mock()
    engine.ensure_models("id", threading.Event(), lambda *_: None)
    download.assert_not_called()
    (tmp_path / "easyocr/fixture.pth").write_bytes(b"old damaged cache")
    response.iter_content.return_value = [b"not a zip"]
    with pytest.raises(ValueError, match="Model OCR belum siap"): engine.ensure_models("id", threading.Event(), lambda *_: None)
    assert (tmp_path / "easyocr/fixture.pth").read_bytes() == b"old damaged cache"
    assert not list((tmp_path / "easyocr").glob(".download-*"))
