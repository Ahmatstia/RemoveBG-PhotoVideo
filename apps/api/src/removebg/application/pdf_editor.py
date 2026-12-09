"""Add bounded text and one PNG signature to ordinary PDFs; originals stay intact."""
import io
import math
import re
import shutil
import threading
import uuid
from contextlib import closing
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

from removebg.application.pdf_studio import MAX_OUTPUT_BYTES, MAX_PDF_BYTES, pdfium_lock, read_pdf
from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled

MAX_SIGNATURE_BYTES = 5 * 1024**2
MAX_ELEMENTS = 100
FONT_NAME = "MyToolsPDFVera"
font_lock = threading.Lock()


def font_path():
    import reportlab
    return Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"


def font_config():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    with font_lock:
        if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(FONT_NAME, str(font_path())))
        face = pdfmetrics.getFont(FONT_NAME).face
        advances = {str(code): width for code, width in face.charWidths.items()
                    if code >= 32 and not 127 <= code < 160 and code & 0xFFFF not in {0xFFFE, 0xFFFF}}
        return {"family": FONT_NAME, "font_url": "/api/pdf-editor/font", "advances": advances,
                "padding_ratio": .2, "baseline_ratio": face.bbox[3] / 1000 + .03,
                "line_height_ratio": max(1.25, (face.bbox[3] - face.bbox[1]) / 1000 + .08)}


def page_geometry(page):
    boxes = [list(map(float, page.mediabox)), list(map(float, page.cropbox))]
    if any(not math.isfinite(v) or abs(v) > 1_000_000 for box in boxes for v in box):
        raise ValueError("Batas halaman PDF tidak didukung editor.")
    left, bottom = max(box[0] for box in boxes), max(box[1] for box in boxes)
    right, top = min(box[2] for box in boxes), min(box[3] for box in boxes)
    unit = float(page.get("/UserUnit", 1))
    rotation = int(page.get("/Rotate", 0)) % 360
    if not math.isfinite(unit) or not 0 < unit <= 14400 or rotation not in {0, 90, 180, 270}:
        raise ValueError("Skala atau rotasi halaman tidak didukung editor.")
    width, height = (right - left) * unit, (top - bottom) * unit
    if not 10 <= width <= 14400 or not 10 <= height <= 14400:
        raise ValueError("Halaman editor harus memiliki sisi 10–14.400 point.")
    if rotation in {90, 270}:
        width, height = height, width
    return {"width": width, "height": height, "left": left, "bottom": bottom,
            "right": right, "top": top, "unit": unit, "rotation": rotation}


def render_editor_page(path, page_index):
    import pypdfium2 as pdfium
    with pdfium_lock, pdfium.PdfDocument(str(path)) as document:
        if not 0 <= page_index < len(document):
            raise ValueError("Halaman tidak tersedia.")
        with closing(document[page_index]) as page:
            scale = min(2, 1400 / max(page.get_size()))
            with closing(page.render(scale=scale)) as bitmap:
                stream = io.BytesIO(); bitmap.to_pil().save(stream, "PNG")
                return stream.getvalue()


def signature_image(path):
    if not 0 < Path(path).stat().st_size <= MAX_SIGNATURE_BYTES:
        raise ValueError("PNG tanda tangan tidak boleh kosong dan maksimal 5 MB.")
    try:
        with Image.open(path) as source:
            if source.format != "PNG" or getattr(source, "is_animated", False):
                raise ValueError("Tanda tangan harus berupa PNG diam; PNG transparan disarankan.")
            if source.width * source.height > 4_000_000 or max(source.size) > 4096:
                raise ValueError("Tanda tangan maksimal 4 MP dan 4.096 piksel per sisi.")
            source.verify()
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
            if not image.getchannel("A").getbbox():
                raise ValueError("PNG seluruhnya transparan. Pilih gambar tanda tangan yang terlihat.")
            return image
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("PNG tanda tangan tidak dapat dibaca. Pilih file yang tidak rusak.") from error


def prepare_editor_upload(path, preview):
    try:
        if Path(path).suffix.lower() == ".pdf":
            if Path(path).stat().st_size > MAX_PDF_BYTES:
                raise ValueError("PDF maksimal 25 MB.")
            reader = read_pdf(path)
            sizes = [{key: geo[key] for key in ("width", "height")} for geo in map(page_geometry, reader.pages)]
            with Image.open(io.BytesIO(render_editor_page(path, 0))) as image:
                image.save(preview, "WEBP")
            return {"format": "pdf", "pages": len(sizes), "page_sizes": sizes, "size": Path(path).stat().st_size}
        with signature_image(path) as image:
            width, height = image.size
            image.thumbnail((900, 900)); image.save(preview, "WEBP", lossless=True)
        return {"format": "signature", "width": width, "height": height, "size": Path(path).stat().st_size}
    except BaseException:
        Path(preview).unlink(missing_ok=True)
        raise


def numeric(value, low, high, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{label} harus berupa angka {low}–{high}.")
    return float(value)


def text_layout(text, size, config):
    if not isinstance(text, str) or not text.strip() or len(text) > 500 or len(text.split("\n")) > 10:
        raise ValueError("Teks harus berisi 1–500 karakter dan maksimal 10 baris.")
    if any(ch != "\n" and str(ord(ch)) not in config["advances"] for ch in text):
        raise ValueError("Ada karakter yang belum didukung font editor. Gunakan huruf Latin/Indonesia, angka dan tanda baca umum.")
    lines = text.split("\n")
    width = max(sum(config["advances"][str(ord(ch))] for ch in line) for line in lines) / 1000 * size
    return width + 2 * config["padding_ratio"] * size, len(lines) * config["line_height_ratio"] * size


def validate_pdf_editor_job(payload, items):
    if not 1 <= len(items) <= 2 or items[0]["details"]["format"] != "pdf" or (len(items) == 2 and items[1]["details"]["format"] != "signature"):
        raise ValueError("Pilih satu PDF dan opsional satu PNG tanda tangan.")
    source, signature = items[0], items[1] if len(items) == 2 else None
    elements = payload.get("elements")
    if not isinstance(elements, list) or not 1 <= len(elements) <= MAX_ELEMENTS:
        raise ValueError("Tambahkan 1–100 elemen teks/tanda tangan sebelum ekspor.")
    config, ids, total_text = font_config(), set(), 0
    normalized = []
    for element in elements:
        if not isinstance(element, dict):
            raise ValueError("Elemen PDF tidak valid.")
        identity, kind, page = element.get("id"), element.get("type"), element.get("page")
        if not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identity) or identity in ids:
            raise ValueError("Identitas elemen harus berbeda dan valid.")
        ids.add(identity)
        if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= source["details"]["pages"]:
            raise ValueError("Nomor halaman elemen tidak tersedia.")
        x, y = numeric(element.get("x"), 0, 1, "Posisi kiri"), numeric(element.get("y"), 0, 1, "Posisi atas")
        geometry = source["details"]["page_sizes"][page - 1]
        clean = {"id": identity, "type": kind, "page": page, "x": x, "y": y}
        if kind == "text":
            size = numeric(element.get("font_size"), 6, 96, "Ukuran teks")
            text, color = element.get("text"), element.get("color")
            if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValueError("Warna teks harus berupa warna RGB enam digit.")
            width, height = text_layout(text, size, config)
            width, height = width / geometry["width"], height / geometry["height"]
            total_text += len(text)
            clean.update(text=text, font_size=size, color=color.lower())
        elif kind == "signature":
            if signature is None:
                raise ValueError("Pilih PNG tanda tangan sebelum menambahkannya ke PDF.")
            width = numeric(element.get("width"), .01, 1, "Lebar tanda tangan")
            height = width * geometry["width"] * signature["details"]["height"] / signature["details"]["width"] / geometry["height"]
            clean["width"] = width
        else:
            raise ValueError("Jenis elemen PDF tidak didukung.")
        if x + width > 1 + 1e-8 or y + height > 1 + 1e-8:
            raise ValueError("Elemen keluar dari halaman. Kecilkan ukuran/teks atau geser kembali ke dalam halaman.")
        clean.update(box_width=width, box_height=height)
        normalized.append(clean)
    if total_text > 10000:
        raise ValueError("Jumlah teks maksimal 10.000 karakter per dokumen.")
    return source, signature, normalized


def overlay_transform(geometry):
    l, b, r, t, u = (geometry[key] for key in ("left", "bottom", "right", "top", "unit"))
    return {0: (1/u, 0, 0, 1/u, l, b), 90: (0, 1/u, -1/u, 0, r, b),
            180: (-1/u, 0, 0, -1/u, r, t), 270: (0, -1/u, 1/u, 0, l, t)}[geometry["rotation"]]


def run_pdf_editor(items, payload, cancel, progress):
    source, signature, elements = validate_pdf_editor_job(payload, items)
    config = font_config()
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < 512 * 1024**2:
        raise ValueError("Sediakan minimal 512 MB ruang disk untuk ekspor PDF.")
    folder = OUTPUTS / ("pdf-editor-" + uuid.uuid4().hex)
    folder.mkdir()
    image = None
    try:
        def checkpoint(value, message):
            if cancel.is_set():
                raise Cancelled("Ekspor PDF dibatalkan.")
            progress(value, message)

        checkpoint(.05, "Memeriksa PDF dan elemen…")
        reader = read_pdf(source["path"])
        writer = PdfWriter(clone_from=reader)
        if signature:
            from reportlab.lib.utils import ImageReader
            image = signature_image(signature["path"])
            stamp = ImageReader(image)
        pages = sorted({element["page"] for element in elements})
        from reportlab.pdfgen.canvas import Canvas
        stream = io.BytesIO()
        canvas = Canvas(stream, pageCompression=1, invariant=1)
        geometries = []
        for position, number in enumerate(pages):
            checkpoint(.1 + .65 * position / len(pages), f"Menambahkan elemen pada halaman {number}…")
            geometry = page_geometry(writer.pages[number - 1])
            width, height = geometry["width"], geometry["height"]
            geometries.append(geometry)
            canvas.setPageSize((width, height))
            for element in (entry for entry in elements if entry["page"] == number):
                checkpoint(.1 + .65 * position / len(pages), "Menempatkan teks/tanda tangan…")
                x, y = element["x"] * width, element["y"] * height
                if element["type"] == "text":
                    size = element["font_size"]
                    color = element["color"][1:]
                    canvas.setFillColorRGB(*(int(color[at:at + 2], 16) / 255 for at in (0, 2, 4)))
                    canvas.setFont(FONT_NAME, size)
                    for index, line in enumerate(element["text"].split("\n")):
                        baseline = height - y - (config["baseline_ratio"] + index * config["line_height_ratio"]) * size
                        canvas.drawString(x + config["padding_ratio"] * size, baseline, line)
                else:
                    w, h = element["box_width"] * width, element["box_height"] * height
                    canvas.drawImage(stamp, x, height - y - h, width=w, height=h, mask="auto")
            canvas.showPage()
        canvas.save(); stream.seek(0)
        overlay = PdfReader(stream)
        for position, number in enumerate(pages):
            checkpoint(.78, "Menggabungkan elemen dengan halaman sumber…")
            writer.pages[number - 1].merge_transformed_page(overlay.pages[position], overlay_transform(geometries[position]), over=True, expand=False)
        checkpoint(.83, "Menyimpan PDF baru…")
        target = folder / "dokumen-diisi.pdf"
        writer.write(target)
        if target.stat().st_size > MAX_OUTPUT_BYTES:
            raise ValueError("Hasil PDF melebihi batas 200 MB.")
        verified = read_pdf(target)
        if len(verified.pages) != len(reader.pages):
            raise ValueError("Jumlah halaman hasil tidak sesuai sumber; hasil tidak disimpan.")
        checkpoint(.93, "Memeriksa pratinjau hasil…")
        preview = folder / "preview.png"; preview.write_bytes(render_editor_page(target, pages[0] - 1))
        if target.stat().st_size + preview.stat().st_size > MAX_OUTPUT_BYTES:
            raise ValueError("Hasil PDF dan pratinjau melebihi 200 MB.")
        checkpoint(1, "PDF selesai diisi.")
        return {"path": target, "preview": preview, "pages": len(verified.pages), "preview_page": pages[0],
                "elements": len(elements), "edited_pages": pages, "source_name": source["filename"],
                "input_bytes": sum(item["details"]["size"] for item in items), "output_bytes": target.stat().st_size,
                "note": "Teks dan gambar ditambahkan pada PDF baru. Tanda tangan berupa gambar, tanpa sertifikat digital. File asli tetap utuh."}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        if image is not None:
            image.close()
