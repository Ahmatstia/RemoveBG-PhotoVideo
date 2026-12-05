import csv
import hashlib
import io
import math
import json
import re
from datetime import datetime, timezone

from removebg.modules.decision_support.domain.text import normalize_text

MAX_CSV_BYTES = 20 * 1024 * 1024
MAX_ROWS = 20_000


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_timestamp(value, default=None):
    if not value:
        return default or utc_now()
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        parsed_date = datetime.strptime(raw, "%Y-%m-%d").date()
        parsed = datetime.combine(parsed_date, datetime.min.time(), timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_csv(content, identity=None):
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("CSV harus memakai encoding UTF-8.") from error
    reader = csv.DictReader(io.StringIO(text))
    headers = {str(item or "").strip().lower() for item in (reader.fieldnames or [])}
    missing = {"category", "brand", "model"} - headers
    shopee = {"ulasan", "rating_bintang", "review_id"} <= headers
    if shopee and missing:
        if not identity or not all(str(identity.get(k) or "").strip() for k in missing):
            raise ValueError("Lengkapi kategori, merek, dan model untuk CSV Shopee.")
    elif missing:
        raise ValueError("Kolom wajib tidak ditemukan: " + ", ".join(sorted(missing)))
    rows = []
    rating_counts = {}
    for index, raw in enumerate(reader, 2):
        if index > MAX_ROWS + 1:
            raise ValueError(f"Maksimal {MAX_ROWS} baris per import.")
        row = {str(key or "").strip().lower(): str(value or "").strip() for key, value in raw.items()}
        if shopee:
            # CSV exports escape spreadsheet formula cells with a leading apostrophe.
            for key, value in row.items():
                if value.startswith("'") and value[1:].lstrip().startswith(("=", "+", "-", "@", "'")):
                    row[key] = value[1:]
            row.update({key: identity[key].strip() for key in missing})
            row.update(review_text=row.get("ulasan", ""), rating=row.get("rating_bintang", ""),
                       review_date=row.get("tanggal", ""), variant=row.get("varian", ""),
                       source_name="Shopee")
        brand, model = row.get("brand", ""), row.get("model", "")
        problems = []
        if not brand or not model:
            problems.append("brand dan model wajib diisi")
        try:
            price = float(row["price"].replace(",", "")) if row.get("price") else None
            if price is not None and (not math.isfinite(price) or price <= 0):
                raise ValueError
        except ValueError:
            price, problems = None, problems + ["price harus angka positif"]
        try:
            rating = float(row["rating"]) if row.get("rating") else None
            if rating is not None and (not math.isfinite(rating) or not 0 <= rating <= 5):
                raise ValueError
        except ValueError:
            rating, problems = None, problems + ["rating harus antara 0 dan 5"]
        review_text = row.get("review_text", "")
        if len(review_text) > 10_000:
            problems.append("review_text maksimal 10.000 karakter")
        raw_category = row.get("category", "").lower()
        category = re.sub(r"[^a-z0-9_-]", "", raw_category)
        if not category:
            problems.append("category wajib diisi, misalnya tws, laptop, atau kamera")
        if raw_category and not re.fullmatch(r"[a-z0-9_-]+", raw_category):
            problems.append("category hanya boleh memakai huruf kecil, angka, _ atau -")
        if len(category) > 50:
            problems.append("category maksimal 50 karakter")
        raw_currency = row.get("currency", "IDR")
        if raw_currency and not re.fullmatch(r"[A-Za-z]{3}", raw_currency):
            problems.append("currency harus berupa kode tiga huruf seperti IDR")
        try:
            observed_at = normalize_timestamp(row.get("observed_at"))
            if shopee and row.get("review_date"):
                row["review_date"] = datetime.fromisoformat(row["review_date"]).astimezone().isoformat()
            review_date = normalize_timestamp(row.get("review_date"), default="") if row.get("review_date") else ""
        except ValueError:
            observed_at, review_date = utc_now(), ""
            problems.append("observed_at/review_date harus berupa tanggal ISO seperti 2026-10-31")
        specs = {key[5:]: value for key, value in row.items() if key.startswith("spec_") and len(key) > 5 and value}
        fingerprint = hashlib.sha256(normalize_text(review_text).encode("utf-8")).hexdigest() if review_text else ""
        if shopee and row.get("review_id"):
            fingerprint = "shopee:" + row["review_id"]
        elif rating is not None and not review_text:
            identity_key = [row.get("source_name", ""), row.get("source_url", ""), review_date, rating]
            digest = hashlib.sha256(json.dumps(identity_key).encode()).hexdigest()
            group = (category, brand.casefold(), model.casefold(), row.get("variant", "").casefold(), digest)
            count = rating_counts.get(group, 0)
            fingerprint = f"rating:{digest}:{count}"
            if not problems:
                rating_counts[group] = count + 1
        rows.append({
            "line": index, "category": category, "brand": brand[:120], "model": model[:180],
            "variant": row.get("variant", "")[:120], "price": price,
            "currency": (raw_currency or "IDR").upper()[:3], "rating": rating,
            "review_text": review_text, "review_date": review_date[:40],
            "source_name": (row.get("source_name") or "CSV import")[:160],
            "source_url": row.get("source_url", "")[:2000], "observed_at": observed_at,
            "explicit_date": bool(row.get("observed_at")), "specs": specs, "fingerprint": fingerprint, "problems": problems,
        })
    return rows
