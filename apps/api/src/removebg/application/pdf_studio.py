"""Local PDF operations. Originals stay in staging until their job finishes."""
import io
import math
import re
import shutil
import threading
import uuid
import zipfile
from contextlib import closing
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled

MAX_PDF_BYTES = 25 * 1024**2
MAX_TOTAL_BYTES = 100 * 1024**2
MAX_PAGES = 200
MAX_FILES = 10
MAX_OUTPUT_BYTES = 200 * 1024**2
OPERATIONS = {"merge", "split", "extract", "organize", "delete", "rotate", "compress", "images-to-pdf", "pdf-to-images"}
pdfium_lock = threading.Lock()


def read_pdf(path):
    try:
        with Path(path).open("rb") as source:
            if b"%PDF-" not in source.read(1024):
                raise ValueError("File bukan PDF yang valid.")
        reader = PdfReader(path, strict=False)
        if reader.is_encrypted:
            raise ValueError("PDF terkunci belum didukung. Buka dan ekspor salinan tanpa password dengan izin pemiliknya.")
        if not 1 <= len(reader.pages) <= MAX_PAGES:
            raise ValueError(f"PDF harus berisi 1–{MAX_PAGES} halaman.")
        form = reader.root_object.get("/AcroForm")
        if form and (form.get_object().get("/Fields") or form.get_object().get("/XFA")):
            raise ValueError("PDF dengan formulir interaktif/tanda tangan digital belum didukung. Gunakan salinan PDF biasa.")
        for page in reader.pages:
            dimensions = (float(page.mediabox.width), float(page.mediabox.height), float(page.get("/UserUnit", 1)))
            if any(not math.isfinite(value) or value <= 0 or value > 14400 for value in dimensions):
                raise ValueError("Dimensi halaman PDF tidak didukung.")
        return reader
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("PDF tidak dapat dibaca. File mungkin rusak atau formatnya tidak didukung.") from error


def inspect_pdf_upload(path):
    path = Path(path)
    if path.stat().st_size > MAX_PDF_BYTES:
        raise ValueError("File PDF/gambar maksimal 25 MB.")
    if path.suffix.lower() == ".pdf":
        reader = read_pdf(path)
        return {"format": "pdf", "pages": len(reader.pages), "size": path.stat().st_size}
    try:
        with Image.open(path) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "is_animated", False):
                raise ValueError("Pilih JPG, PNG, atau WebP yang tidak beranimasi.")
            if image.width * image.height > 20_000_000 or max(image.size) > 8192:
                raise ValueError("Gambar maksimal 20 MP dan 8.192 piksel per sisi.")
            image.verify()
        return {"format": "image", "pages": 1, "size": path.stat().st_size}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Gambar tidak dapat dibaca. Pilih JPG, PNG, atau WebP yang valid.") from error


def parse_pages(value, count, *, all_if_empty=True):
    if not isinstance(value, str) or len(value) > 2000:
        raise ValueError("Pilihan halaman tidak valid.")
    if not value.strip():
        if all_if_empty:
            return list(range(count))
        raise ValueError("Isi nomor halaman terlebih dahulu.")
    result = []
    for group in value.split(","):
        match = re.fullmatch(r"\s*([0-9]{1,4})(?:\s*-\s*([0-9]{1,4}))?\s*", group)
        if not match:
            raise ValueError("Gunakan nomor/rentang halaman, misalnya 1-3,5,7.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"Nomor halaman harus dalam rentang 1–{count}, dengan awal tidak melebihi akhir.")
        result.extend(range(first - 1, last))
        if len(result) > count:
            raise ValueError("Halaman berulang tidak diizinkan.")
    if len(set(result)) != len(result):
        raise ValueError("Halaman berulang tidak diizinkan.")
    return result


def validate_pdf_job(payload, items):
    operation = payload.get("operation")
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("Pilih operasi PDF yang tersedia.")
    if not isinstance(payload.get("pages", ""), str):
        raise ValueError("Pilihan halaman harus berupa teks nomor/rentang.")
    if not 1 <= len(items) <= MAX_FILES:
        raise ValueError("Pilih 1–10 file.")
    if sum(item["details"]["size"] for item in items) > MAX_TOTAL_BYTES:
        raise ValueError("Ukuran gabungan maksimal 100 MB.")
    if operation == "images-to-pdf":
        if any(item["details"]["format"] != "image" for item in items):
            raise ValueError("Gambar ke PDF hanya menerima JPG, PNG, atau WebP.")
    elif any(item["details"]["format"] != "pdf" for item in items):
        raise ValueError("Operasi ini hanya menerima file PDF.")
    if operation == "merge" and len(items) < 2:
        raise ValueError("Gabung PDF memerlukan minimal dua file.")
    if operation not in {"merge", "images-to-pdf"} and len(items) != 1:
        raise ValueError("Pilih satu PDF untuk operasi ini.")
    count = sum(item["details"]["pages"] for item in items)
    if count > MAX_PAGES:
        raise ValueError("Maksimal 200 halaman per pekerjaan.")
    if operation in {"extract", "delete", "organize", "rotate", "pdf-to-images"}:
        selected = parse_pages(payload.get("pages", ""), count, all_if_empty=operation != "delete")
        if operation == "delete" and len(selected) == count:
            raise ValueError("Sisakan minimal satu halaman.")
        if operation == "organize" and len(selected) != count:
            raise ValueError("Atur urutan harus memuat setiap halaman tepat satu kali. Gunakan Hapus halaman untuk mengurangi halaman.")
    if operation == "split" and payload.get("pages", "").strip():
        parse_pages(payload["pages"], count)
    if not isinstance(payload.get("rotation", 90), int) or payload.get("rotation", 90) not in {90, 180, 270}:
        raise ValueError("Rotasi harus 90, 180, atau 270 derajat.")
    if not isinstance(payload.get("compression", "lossless"), str) or payload.get("compression", "lossless") not in {"lossless", "balanced"}:
        raise ValueError("Pilihan kompresi tidak valid.")
    if not isinstance(payload.get("dpi", 120), int) or payload.get("dpi", 120) not in {72, 120, 150, 200} or not isinstance(payload.get("image_format", "png"), str) or payload.get("image_format", "png") not in {"png", "jpg"}:
        raise ValueError("Pengaturan gambar PDF tidak valid.")
    return count


def render_preview(source, target):
    import pypdfium2 as pdfium
    with pdfium_lock, pdfium.PdfDocument(str(source)) as document, closing(document[0]) as page:
        scale = min(1, 900 / max(page.get_size()))
        with closing(page.render(scale=scale)) as bitmap:
            bitmap.to_pil().save(target)


def prepare_pdf_upload(source, preview):
    try:
        details = inspect_pdf_upload(source)
        if details["format"] == "pdf":
            render_preview(source, preview)
        else:
            with Image.open(source) as image:
                thumb = ImageOps.exif_transpose(image).convert("RGBA")
                thumb.thumbnail((900, 900))
                thumb.save(preview)
        return details
    except BaseException:
        Path(preview).unlink(missing_ok=True)
        raise


def run_pdf_studio(items, options, cancel, progress):
    validate_pdf_job(options, items)
    prepare_dirs()
    folder = OUTPUTS / uuid.uuid4().hex[:12]
    folder.mkdir()

    def checkpoint(value, message):
        if cancel.is_set():
            raise Cancelled("Pemrosesan PDF dibatalkan.")
        progress(value, message)

    def output_size():
        if sum(path.stat().st_size for path in folder.iterdir() if path.is_file()) > MAX_OUTPUT_BYTES:
            raise ValueError("Hasil terlalu besar. Kurangi halaman atau resolusi, lalu ulangi.")

    def write_pdf(writer, name):
        checkpoint(.75, "Menyimpan PDF hasil…")
        path = folder / name
        writer.write(path)
        output_size()
        return path

    def selected_writer(reader, indices):
        writer = PdfWriter()
        # append preserves page references/links better than copying raw dictionaries.
        writer.append(reader, pages=indices, import_outline=False)
        return writer

    try:
        if shutil.disk_usage(folder).free < 512 * 1024**2:
            raise ValueError("Sediakan minimal 512 MB ruang disk untuk memproses PDF.")
        checkpoint(.08, "Memeriksa file dan halaman…")
        operation = options["operation"]
        total = sum(item["details"]["pages"] for item in items)
        original_bytes = sum(Path(item["path"]).stat().st_size for item in items)
        note = "File sumber tetap utuh."
        if operation == "images-to-pdf":
            writer = PdfWriter()
            for index, item in enumerate(items):
                checkpoint(.12 + .55 * index / len(items), f"Memasukkan gambar {index + 1}/{len(items)}…")
                with Image.open(item["path"]) as source:
                    image = ImageOps.exif_transpose(source).convert("RGBA")
                    white = Image.new("RGB", image.size, "white")
                    white.paste(image, mask=image.getchannel("A"))
                    stream = io.BytesIO()
                    white.save(stream, "PDF", resolution=150)
                    stream.seek(0)
                    writer.append(PdfReader(stream))
            result = write_pdf(writer, "gambar-ke-pdf.pdf")
            note = "Satu gambar per halaman; transparansi memakai latar putih, ukuran halaman mengikuti gambar pada 150 DPI."
        else:
            readers = [read_pdf(item["path"]) for item in items]
            reader = readers[0]
            indices = parse_pages(options.get("pages", ""), total)
            if operation == "merge":
                writer = PdfWriter()
                for index, source in enumerate(readers):
                    checkpoint(.15 + .45 * index / len(readers), f"Menggabungkan PDF {index + 1}/{len(readers)}…")
                    writer.append(source, import_outline=False)
                result = write_pdf(writer, "gabungan.pdf")
            elif operation == "split":
                groups = [parse_pages(group, total) for group in options["pages"].split(",")] if options.get("pages", "").strip() else [[index] for index in range(total)]
                result = folder / "pdf-terpisah.zip"
                with zipfile.ZipFile(result, "w", zipfile.ZIP_STORED) as archive:
                    for index, group in enumerate(groups):
                        checkpoint(.15 + .65 * index / len(groups), f"Memisahkan bagian {index + 1}/{len(groups)}…")
                        stream = io.BytesIO(); selected_writer(reader, group).write(stream)
                        archive.writestr(f"bagian-{index + 1:03}.pdf", stream.getvalue())
                        output_size()
                total = len(indices)
            elif operation == "pdf-to-images":
                import pypdfium2 as pdfium
                dpi, extension = options.get("dpi", 120), options.get("image_format", "png")
                scale = dpi / 72
                result = folder / "halaman-gambar.zip"
                with pdfium_lock, pdfium.PdfDocument(str(items[0]["path"])) as document:
                    pixels = 0
                    for index in indices:
                        with closing(document[index]) as page:
                            width, height = (math.ceil(value * scale) for value in page.get_size())
                            pixels += width * height
                            if width * height > 16_000_000 or max(width, height) > 8192 or pixels > 80_000_000:
                                raise ValueError("Render maksimal 16 MP per halaman dan 80 MP total. Kurangi DPI atau pilih lebih sedikit halaman.")
                    with zipfile.ZipFile(result, "w", zipfile.ZIP_STORED) as archive:
                        for position, index in enumerate(indices):
                            checkpoint(.15 + .65 * position / len(indices), f"Merender halaman {index + 1}…")
                            with closing(document[index]) as page, closing(page.render(scale=scale)) as bitmap:
                                stream = io.BytesIO()
                                image = bitmap.to_pil().convert("RGB")
                                image.save(stream, "JPEG" if extension == "jpg" else "PNG", **({"quality": 90} if extension == "jpg" else {}))
                                archive.writestr(f"halaman-{index + 1:03}.{extension}", stream.getvalue())
                                if position == 0:
                                    image.thumbnail((900, 900)); image.save(folder / "preview.png")
                            output_size()
                total = len(indices)
            elif operation == "compress":
                writer = PdfWriter(clone_from=reader)
                skipped = 0
                for index, page in enumerate(writer.pages):
                    checkpoint(.15 + .45 * index / total, f"Mengoptimalkan halaman {index + 1}/{total}…")
                    page.compress_content_streams(level=6)
                    if options.get("compression") == "balanced":
                        for image in page.images:
                            checkpoint(.15 + .45 * index / total, "Mengoptimalkan gambar dalam halaman…")
                            try:
                                if image.indirect_reference is not None and image.image.mode in {"RGB", "L"} and image.image.width * image.image.height <= 20_000_000:
                                    image.replace(image.image, quality=75)
                                else:
                                    skipped += 1
                            except (ValueError, OSError, NotImplementedError):
                                skipped += 1
                writer.compress_identical_objects()
                result = write_pdf(writer, "pdf-kompres.pdf")
                note = "Optimasi struktur/stream tanpa rasterisasi halaman."
                if options.get("compression") == "balanced":
                    note += f" Kualitas gambar tertentu diturunkan ke 75; {skipped} gambar dilewati."
                if result.stat().st_size >= original_bytes:
                    shutil.copyfile(items[0]["path"], result)
                    note = "PDF sudah efisien; file asli diberikan karena hasil optimasi tidak lebih kecil."
            else:
                if operation == "delete":
                    indices = [index for index in range(total) if index not in set(indices)]
                writer = selected_writer(reader, list(range(total)) if operation == "rotate" else indices)
                if operation == "rotate":
                    for index in indices:
                        writer.pages[index].rotate(options.get("rotation", 90))
                result = write_pdf(writer, "hasil.pdf")
                total = len(writer.pages)
        checkpoint(.9, "Memeriksa file hasil…")
        preview = folder / "preview.png"
        if result.suffix == ".pdf":
            verified = read_pdf(result)
            total = len(verified.pages)
            render_preview(result, preview)
        output_size()
        checkpoint(1, "PDF selesai diproses.")
        return {"path": str(result), "preview": str(preview) if preview.exists() else None,
                "pages": total, "input_bytes": original_bytes, "output_bytes": result.stat().st_size,
                "operation": operation, "note": note}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
