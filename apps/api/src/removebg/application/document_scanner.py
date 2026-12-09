"""Bounded, local document perspective correction and image-only PDF export."""
import io
import math
import shutil
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from removebg.application.pdf_studio import MAX_OUTPUT_BYTES, MAX_PDF_BYTES, MAX_TOTAL_BYTES, inspect_pdf_upload
from removebg.config import OUTPUTS, prepare_dirs
from removebg.domain import Cancelled

MAX_SCAN_PAGES = 10
MAX_SCAN_PIXELS = 40_000_000
MODES = {"color", "gray", "bw"}


def source_image(path):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
    white = Image.new("RGB", image.size, "white")
    white.paste(image, mask=image.getchannel("A")); image.close()
    return white


def prepare_scan_upload(path, preview):
    try:
        details = inspect_pdf_upload(path)
        if details["format"] != "image":
            raise ValueError("Scan Dokumen menerima foto JPG, PNG atau WebP diam.")
        with source_image(path) as image:
            details.update(width=image.width, height=image.height)
            if min(image.size) < 64:
                raise ValueError("Foto dokumen minimal 64 piksel pada setiap sisi.")
            image.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
            image.save(preview, "WEBP", quality=90)
        return details
    except BaseException:
        Path(preview).unlink(missing_ok=True)
        raise


def scan_options(options, details):
    if not isinstance(options, dict):
        raise ValueError("Pengaturan scan tidak valid.")
    points = options.get("points")
    if not isinstance(points, list) or len(points) != 4:
        raise ValueError("Tentukan empat sudut berurutan: kiri atas, kanan atas, kanan bawah, kiri bawah.")
    clean = []
    for point in points:
        if not isinstance(point, list) or len(point) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in point):
            raise ValueError("Koordinat sudut harus berada di dalam foto.")
        clean.append(tuple(point))
    for index in range(4):
        a, b, c = (clean[(index + delta) % 4] for delta in range(3))
        cross = (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])
        if cross < .0001:
            raise ValueError("Sudut tidak boleh bersilangan atau terlalu berdekatan. Geser kembali empat sudut.")
    area = sum(clean[i][0]*clean[(i+1)%4][1] - clean[(i+1)%4][0]*clean[i][1] for i in range(4)) / 2
    if area < .01:
        raise ValueError("Area dokumen terlalu kecil; pilih minimal 1% dari foto.")
    mode, rotation = options.get("mode", "color"), options.get("rotation", 0)
    if not isinstance(mode, str) or mode not in MODES or type(rotation) is not int or rotation not in (0, 90, 180, 270):
        raise ValueError("Pilih mode warna/abu-abu/hitam putih dan rotasi 0/90/180/270°.")
    width, height = details["width"], details["height"]
    pixels = [(x*(width-1), y*(height-1)) for x,y in clean]
    edges = [math.dist(pixels[i], pixels[(i+1)%4]) for i in range(4)]
    if min(edges) < 32:
        raise ValueError("Setiap sisi dokumen minimal 32 piksel; gunakan foto lebih besar atau perluas sudut.")
    w, h = max(edges[0],edges[2]), max(edges[1],edges[3])
    scale = min(1, 3000/max(w,h))
    w, h = max(2, round(w*scale)), max(2, round(h*scale))
    return {"points": clean, "mode": mode, "rotation": rotation, "width": w, "height": h}


def render_scan(path, options, details, *, preview=False):
    setting = scan_options(options, details)
    width, height = setting["width"], setting["height"]
    if preview:
        scale = min(1, 1000/max(width,height))
        width, height = max(2,round(width*scale)), max(2,round(height*scale))
    with source_image(path) as source:
        # Pillow maps output pixels to input: solve the inverse projective transform.
        matrix, target = [], []
        for (u,v),(x,y) in zip([(0,0),(width-1,0),(width-1,height-1),(0,height-1)], setting["points"]):
            x, y = x*(source.width-1), y*(source.height-1)
            matrix.extend([[u,v,1,0,0,0,-x*u,-x*v], [0,0,0,u,v,1,-y*u,-y*v]])
            target.extend([x,y])
        try:
            coefficients = np.linalg.solve(np.asarray(matrix,dtype=float), np.asarray(target,dtype=float))
        except np.linalg.LinAlgError as error:
            raise ValueError("Sudut tidak dapat diluruskan. Atur ulang sudut dokumen.") from error
        image = source.transform((width,height), Image.Transform.PERSPECTIVE, coefficients, Image.Resampling.BICUBIC, fillcolor="white")
    if setting["mode"] != "color":
        gray = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=.5)
        image.close(); image = gray
        if setting["mode"] == "bw":
            # Local threshold retains dark text under uneven lighting; output stays bilevel.
            blurred = gray.filter(ImageFilter.GaussianBlur(max(3,min(width,height)/40)))
            difference = ImageChops.subtract(gray, blurred, offset=128)
            threshold = difference.point(lambda value: 0 if value < 119 else 255, mode="1").convert("L")
            dark = gray.point(lambda value: 0 if value < 90 else 255)
            image = ImageChops.darker(threshold, dark)
            threshold.close(); dark.close(); blurred.close(); difference.close(); gray.close()
    if setting["rotation"]:
        rotated = image.rotate(-setting["rotation"], expand=True)
        image.close(); image = rotated
    return image


def validate_scan_job(payload, items):
    if not 1 <= len(items) <= MAX_SCAN_PAGES:
        raise ValueError("Pilih 1–10 foto dokumen.")
    if any(item["details"]["format"] != "image" or item["details"]["size"] > MAX_PDF_BYTES for item in items) or sum(item["details"]["size"] for item in items) > MAX_TOTAL_BYTES:
        raise ValueError("Foto maksimal 25 MB per file dan 100 MB total.")
    pages = payload.get("pages")
    if not isinstance(pages, list) or len(pages) != len(items):
        raise ValueError("Pengaturan harus tersedia untuk setiap halaman.")
    clean = [scan_options(page,item["details"]) for page,item in zip(pages,items)]
    if sum(page["width"]*page["height"] for page in clean) > MAX_SCAN_PIXELS:
        raise ValueError("Hasil maksimal 40 MP total. Kurangi halaman atau perkecil area dokumen.")
    return clean


def run_document_scan(items, options, cancel, progress):
    validate_scan_job(options, items)
    prepare_dirs()
    if shutil.disk_usage(OUTPUTS).free < 512*1024**2:
        raise ValueError("Sediakan minimal 512 MB disk kosong sebelum mengekspor.")
    folder = OUTPUTS / ("scan-"+uuid.uuid4().hex); folder.mkdir()
    def checkpoint(value, message):
        if cancel.is_set():
            raise Cancelled("Scan dokumen dibatalkan.")
        progress(value,message)
    try:
        path, preview = folder/"dokumen-scan.pdf", folder/"preview.png"
        canvas = Canvas(str(path), pageCompression=1)
        dimensions = []
        for index,(item,setting) in enumerate(zip(items,options["pages"])):
            checkpoint(.05+.8*index/len(items), f"Meluruskan halaman {index+1}/{len(items)}…")
            with render_scan(item["path"],setting,item["details"]) as image:
                dimensions.append({"width": image.width,"height": image.height})
                page = (image.width*72/150, image.height*72/150)
                canvas.setPageSize(page)
                encoded = io.BytesIO()
                with image.convert("RGB") as rgb:
                    rgb.save(encoded,"JPEG",quality=92,subsampling=0)
                encoded.seek(0)
                canvas.drawImage(ImageReader(encoded),0,0,width=page[0],height=page[1])
                canvas.showPage()
                if index == 0:
                    image.thumbnail((1000,1000),Image.Resampling.LANCZOS); image.save(preview,"PNG")
            checkpoint(.08+.8*(index+1)/len(items),"Menyusun halaman PDF…")
        canvas.save()
        if path.stat().st_size+preview.stat().st_size > MAX_OUTPUT_BYTES:
            raise ValueError("Hasil melebihi 200 MB. Kurangi jumlah halaman.")
        checkpoint(1,"PDF scan selesai. Periksa sebelum digunakan.")
        return {"path":path,"preview":preview,"pages":len(items),"dimensions":dimensions,
                "source_names":[item["filename"] for item in items],"output_bytes":path.stat().st_size,
                "note":"PDF berisi gambar pada 150 DPI, tanpa lapisan teks OCR. Foto asli tetap utuh. Periksa tulisan dan potongan sebelum digunakan."}
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise
