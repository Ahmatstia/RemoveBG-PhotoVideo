import json
import math
import shutil
import uuid
from contextlib import closing

from PIL import Image, ImageOps

from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled
from removebg.application.pdf_studio import parse_pages, read_pdf, pdfium_lock
from removebg.infrastructure import ocr_engine

MAX_OCR_PAGES = 20


def validate_ocr_job(options, item):
    if options.get("language", "id") not in ("id", "en"):
        raise ValueError("Pilih bahasa Indonesia/campuran Inggris atau Inggris.")
    if type(options.get("dpi", 200)) is not int or options.get("dpi", 200) not in (150, 200, 300) or type(options.get("rotation", 0)) is not int or options.get("rotation", 0) not in (0, 90, 180, 270):
        raise ValueError("Pilihan resolusi atau rotasi OCR tidak valid.")
    indices = parse_pages(options.get("pages", ""), item["details"]["pages"])
    if len(indices) > MAX_OCR_PAGES:
        raise ValueError("OCR maksimal 20 halaman per pekerjaan. Pilih rentang yang lebih kecil.")
    return indices


def run_ocr_studio(item, options, cancel, progress):
    indices = validate_ocr_job(options, item)
    language, dpi, rotation = options.get("language", "id"), options.get("dpi", 200), options.get("rotation", 0)
    prepare_dirs()
    folder = OUTPUTS / uuid.uuid4().hex[:12]
    folder.mkdir()
    pages, files = [], {}
    characters, blocks_count = 0, 0

    def checkpoint(value, message):
        if cancel.is_set():
            raise Cancelled("OCR dibatalkan.")
        progress(value, message)

    def process(image, original_page):
        nonlocal characters, blocks_count
        checkpoint(.3 + .55 * len(pages) / len(indices), f"Membaca teks halaman {original_page} ({len(pages) + 1}/{len(indices)})…")
        if rotation:
            image = image.rotate(-rotation, expand=True, fillcolor="white")
        blocks = ocr_engine.recognize(image, language, cancel)
        text = "\n".join(block["text"] for block in blocks)
        characters += len(text); blocks_count += len(blocks)
        if characters > 2_000_000 or blocks_count > 10_000 or len(text) > 200_000:
            raise ValueError("Teks hasil terlalu besar. Pilih lebih sedikit halaman.")
        key = f"page_{original_page:03}"
        preview = folder / f"{key}.jpg"
        thumb = image.copy(); thumb.thumbnail((1600, 1600)); thumb.save(preview, "JPEG", quality=90)
        files[key] = preview
        pages.append({"page": original_page, "text": text, "blocks": blocks, "width": image.width,
                      "height": image.height, "preview_key": key})

    try:
        if shutil.disk_usage(folder).free < 512 * 1024**2:
            raise ValueError("Sediakan minimal 512 MB ruang disk untuk OCR dan model.")
        checkpoint(.05, "Memeriksa sumber dan menyiapkan OCR lokal…")
        if item["details"]["format"] == "pdf":
            import pypdfium2 as pdfium
            read_pdf(item["path"])
            scale, pixels = dpi / 72, 0
            with pdfium_lock, pdfium.PdfDocument(str(item["path"])) as document:
                for index in indices:
                    with closing(document[index]) as page:
                        width, height = (math.ceil(value * scale) for value in page.get_size())
                        pixels += width * height
                        if width * height > 16_000_000 or max(width, height) > 8192 or pixels > 80_000_000:
                            raise ValueError("Render OCR maksimal 16 MP/halaman dan 80 MP total. Kurangi resolusi atau jumlah halaman.")
            ocr_engine.ensure_models(language, cancel, progress)
            for index in indices:
                checkpoint(.29 + .55 * len(pages) / len(indices), "Menyiapkan gambar halaman PDF…")
                with pdfium_lock, pdfium.PdfDocument(str(item["path"])) as document, closing(document[index]) as page, closing(page.render(scale=scale)) as bitmap:
                    image = bitmap.to_pil().convert("RGB")
                process(image, index + 1)
        else:
            ocr_engine.ensure_models(language, cancel, progress)
            with Image.open(item["path"]) as source:
                source = ImageOps.exif_transpose(source).convert("RGBA")
                image = Image.new("RGB", source.size, "white"); image.paste(source, mask=source.getchannel("A"))
            process(image, 1)
        checkpoint(.9, "Menyimpan teks, preview, dan bukti OCR…")
        data = {"pages": pages, "language": language, "dpi": dpi, "rotation": rotation,
                "engine": ocr_engine.ENGINE_VERSION, "source_name": item.get("filename", "dokumen")}
        original = folder / "ocr-asli.json"
        original.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        text_file = folder / "ocr-asli.txt"
        text_file.write_text("\n\n".join(f"=== Halaman {page['page']} ===\n{page['text']}" for page in pages) + "\n", encoding="utf-8")
        files.update(json=original, txt=text_file)
        if sum(path.stat().st_size for path in files.values()) > 100 * 1024**2:
            raise ValueError("Hasil OCR terlalu besar. Kurangi halaman dan ulangi.")
        checkpoint(1, "OCR selesai. Periksa teks terhadap sumber sebelum digunakan.")
        return {"files": files, "pages": len(pages), "characters": characters, "text_pages": sum(bool(page["text"].strip()) for page in pages),
                "language": language, "engine": ocr_engine.ENGINE_VERSION,
                "note": "Urutan baca, ejaan, tabel dan tulisan tangan perlu diperiksa; skor model bukan ukuran akurasi."}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
