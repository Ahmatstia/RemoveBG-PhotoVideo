import io
import json
import threading
import time
import zipfile
from contextlib import closing

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from test_audit_regressions import client
from removebg import api
from removebg.application import pdf_studio as pdf
from removebg.domain import Cancelled


def document(count=3):
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for index in range(count):
        page = writer.add_blank_page(width=240 + index * 10, height=320)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"0.8 0.2 0.1 rg 20 30 {40 + index * 10} 60 re f\nBT /F1 14 Tf 20 280 Td (Page {index + 1}) Tj ET\n".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO(); writer.write(output)
    return output.getvalue()


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf, "OUTPUTS", tmp_path / "outputs")
    monkeypatch.setattr(pdf, "prepare_dirs", lambda: (tmp_path / "outputs").mkdir(exist_ok=True))
    result = []
    for index, count in enumerate([3, 2]):
        path = tmp_path / f"input{index}.pdf"; path.write_bytes(document(count))
        result.append({"path": path, "filename": path.name, "details": pdf.inspect_pdf_upload(path)})
    return result


def run(items, **options):
    return pdf.run_pdf_studio(items, options, threading.Event(), lambda *_: None)


def test_merge_extract_organize_delete_rotate_preserve_page_content(inputs):
    merged = run(inputs, operation="merge")
    reader = PdfReader(merged["path"])
    assert [float(page.mediabox.width) for page in reader.pages] == [240, 250, 260, 240, 250]
    assert b"re f" in reader.pages[0].get_contents().get_data()
    assert [page.extract_text().strip() for page in reader.pages] == ["Page 1", "Page 2", "Page 3", "Page 1", "Page 2"]
    extracted = PdfReader(run(inputs[:1], operation="extract", pages="3,1")["path"])
    assert [float(page.mediabox.width) for page in extracted.pages] == [260, 240]
    assert [page.extract_text().strip() for page in extracted.pages] == ["Page 3", "Page 1"]
    ordered = PdfReader(run(inputs[:1], operation="organize", pages="3,1,2")["path"])
    assert [float(page.mediabox.width) for page in ordered.pages] == [260, 240, 250]
    deleted = PdfReader(run(inputs[:1], operation="delete", pages="2")["path"])
    assert [float(page.mediabox.width) for page in deleted.pages] == [240, 260]
    rotated = PdfReader(run(inputs[:1], operation="rotate", pages="2", rotation=90)["path"])
    assert [page.rotation for page in rotated.pages] == [0, 90, 0]
    assert len(PdfReader(inputs[0]["path"]).pages) == 3


def test_split_and_render_images_are_valid_zip_files(inputs):
    split = run(inputs[:1], operation="split", pages="1-2,3")
    with zipfile.ZipFile(split["path"]) as archive:
        assert len(archive.namelist()) == 2
        assert [len(PdfReader(io.BytesIO(archive.read(name))).pages) for name in archive.namelist()] == [2, 1]
    for extension in ["png", "jpg"]:
        rendered = run(inputs[:1], operation="pdf-to-images", pages="2", dpi=72, image_format=extension)
        with zipfile.ZipFile(rendered["path"]) as archive:
            assert archive.namelist() == ["halaman-002." + extension]
            with Image.open(io.BytesIO(archive.read(archive.namelist()[0]))) as image:
                assert image.size == (250, 320)
                assert image.getpixel((25, 275))[0] > 150


@pytest.mark.parametrize("mode", ["lossless", "balanced"])
def test_compression_keeps_page_graphics_and_never_returns_larger_pdf(inputs, mode):
    result = run(inputs[:1], operation="compress", compression=mode)
    assert result["output_bytes"] <= result["input_bytes"]
    reader = PdfReader(result["path"])
    assert len(reader.pages) == 3
    assert b"re f" in reader.pages[0].get_contents().get_data()


def test_image_to_pdf_uses_order_and_white_alpha_background(inputs, tmp_path):
    images = []
    for index, color in enumerate([(255, 0, 0, 255), (0, 0, 0, 0)]):
        path = tmp_path / f"photo{index}.png"; Image.new("RGBA", (200, 100), color).save(path)
        images.append({"path": path, "details": pdf.inspect_pdf_upload(path)})
    result = run(images, operation="images-to-pdf")
    reader = PdfReader(result["path"])
    assert len(reader.pages) == 2
    import pypdfium2 as pdfium
    with pdf.pdfium_lock, pdfium.PdfDocument(result["path"]) as document:
        for index, expected in enumerate([(255, 0, 0), (255, 255, 255)]):
            with closing(document[index]) as page, closing(page.render()) as bitmap:
                actual = bitmap.to_pil().convert("RGB").getpixel((10, 10))
                assert all(abs(a - b) <= 3 for a, b in zip(actual, expected))


@pytest.mark.parametrize("value", ["0", "4", "3-1", "1,1", "1-2,2-3", "1,,2", "abc", "1-9999"])
def test_invalid_ranges_are_rejected(value):
    with pytest.raises(ValueError): pdf.parse_pages(value, 3)


def test_encrypted_corrupt_empty_and_forms_are_rejected(tmp_path):
    writer = PdfWriter(); writer.add_blank_page(width=100, height=100); writer.encrypt("synthetic-password")
    path = tmp_path / "locked.pdf"; writer.write(path)
    with pytest.raises(ValueError, match="terkunci"): pdf.inspect_pdf_upload(path)
    path.write_bytes(b"not a pdf")
    with pytest.raises(ValueError): pdf.inspect_pdf_upload(path)
    writer = PdfWriter(); writer.write(path)
    with pytest.raises(ValueError, match="halaman"): pdf.inspect_pdf_upload(path)
    writer = PdfWriter(); writer.add_blank_page(width=100, height=100)
    from pypdf.generic import ArrayObject
    writer.root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): ArrayObject([DictionaryObject()])})
    writer.write(path)
    with pytest.raises(ValueError, match="formulir"): pdf.inspect_pdf_upload(path)


def test_cancel_and_output_failure_clean_only_own_work_folder(inputs, monkeypatch):
    before = set(pdf.OUTPUTS.iterdir()) if pdf.OUTPUTS.exists() else set()
    cancelled = threading.Event(); cancelled.set()
    with pytest.raises(Cancelled): pdf.run_pdf_studio(inputs, {"operation": "merge"}, cancelled, lambda *_: None)
    assert set(pdf.OUTPUTS.iterdir()) == before
    monkeypatch.setattr(PdfWriter, "write", lambda *_: (_ for _ in ()).throw(OSError("synthetic disk failure")))
    with pytest.raises(OSError): run(inputs, operation="merge")
    assert set(pdf.OUTPUTS.iterdir()) == before
    assert all(item["path"].is_file() for item in inputs)


def test_real_api_upload_job_result_reservation_and_delete(client, monkeypatch):
    monkeypatch.setattr(pdf, "OUTPUTS", api.OUTPUTS)
    monkeypatch.setattr(pdf, "prepare_dirs", lambda: None)
    ids = []
    for index in range(2):
        response = client.post("/api/uploads", data={"kind": "pdf"}, files={"file": (f"input{index}.pdf", document(2), "application/pdf")})
        assert response.status_code == 200, response.text
        data = response.json(); ids.append(data["id"])
        assert data["details"]["pages"] == 2 and client.get(data["preview_url"]).status_code == 200
    response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "pdf", "operation": "merge", "upload_ids": ids})})
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    for _ in range(200):
        job = client.get("/api/jobs/" + job_id).json()
        if job["state"] not in {"queued", "running"}: break
        time.sleep(.02)
    assert job["state"] == "completed", job
    output = client.get(job["result"]["files"]["result"]["url"])
    assert len(PdfReader(io.BytesIO(output.content)).pages) == 4
    for _ in range(100):
        if not any(uid in api.uploads for uid in ids): break
        time.sleep(.01)
    for uid in ids:
        assert uid not in api.uploads
    assert client.delete("/api/jobs/" + job_id).status_code == 200
    assert client.get("/api/jobs/" + job_id + "/files/result").status_code == 404


@pytest.mark.parametrize("changes", [{"operation": []}, {"pages": []}, {"rotation": []}, {"dpi": []}, {"compression": []}, {"image_format": []}, {"operation": "delete", "pages": "1-3"}, {"operation": "organize", "pages": "1"}])
def test_invalid_job_options_fail_without_creating_work(inputs, changes):
    with pytest.raises(ValueError): pdf.validate_pdf_job({"operation": "extract", **changes}, inputs[:1])


def test_page_file_and_render_limits_reject_before_large_allocations(inputs, tmp_path):
    with pytest.raises(ValueError): pdf.validate_pdf_job({"operation": "merge"}, inputs[:1])
    with pytest.raises(ValueError): pdf.validate_pdf_job({"operation": "extract"}, inputs)
    many = tmp_path / "many.pdf"; many.write_bytes(document(201))
    with pytest.raises(ValueError, match="halaman"): pdf.inspect_pdf_upload(many)
    writer = PdfWriter(); writer.add_blank_page(width=14400, height=14400)
    large = tmp_path / "large-page.pdf"; writer.write(large)
    item = {"path": large, "details": pdf.inspect_pdf_upload(large)}
    before = set(pdf.OUTPUTS.iterdir()) if pdf.OUTPUTS.exists() else set()
    with pytest.raises(ValueError, match="Render maksimal"): run([item], operation="pdf-to-images", dpi=200)
    assert set(pdf.OUTPUTS.iterdir()) == before


def test_upload_byte_limit_and_corrupt_input_cleanup(client, monkeypatch):
    response = client.post("/api/uploads", data={"kind": "pdf"}, files={"file": ("broken.pdf", b"not a PDF")})
    assert response.status_code == 400
    assert not api.uploads and not list(api.UPLOAD_DIR.iterdir())
    monkeypatch.setattr(api, "MAX_PDF_BYTES", 8)
    response = client.post("/api/uploads", data={"kind": "pdf"}, files={"file": ("limit.pdf", b"123456789")})
    assert response.status_code == 413
    assert not list(api.UPLOAD_DIR.iterdir())


def test_queued_pdf_job_can_cancel_and_cannot_delete_active_sources(client):
    response = client.post("/api/uploads", data={"kind": "pdf"}, files={"file": ("source.pdf", document())})
    uid = response.json()["id"]
    api.work_lock.acquire()
    try:
        response = client.post("/api/jobs", data={"payload": json.dumps({"kind": "pdf", "operation": "extract", "upload_ids": [uid]})})
        assert response.status_code == 200
        job_id = response.json()["id"]
        assert client.delete("/api/uploads/" + uid).status_code == 409
        assert client.delete("/api/jobs/" + job_id).status_code == 409
        assert client.post("/api/jobs/" + job_id + "/cancel").status_code == 200
        for _ in range(200):
            if api.jobs[job_id]["state"] == "cancelled" and uid not in api.uploads: break
            time.sleep(.01)
        assert api.jobs[job_id]["state"] == "cancelled" and uid not in api.uploads
    finally:
        api.work_lock.release()
