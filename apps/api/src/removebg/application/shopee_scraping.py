import csv
import json
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

from removebg.application.service import safe_name
from removebg.config import OUTPUTS, SHOPEE_PAGE_DELAY_SECONDS, prepare_dirs
from removebg.domain import Cancelled, spreadsheet_row
from removebg.infrastructure.shopee_url import parse_shopee_url
from removebg.infrastructure.shopee_review import normalize_shopee_rating

SHOPEE_CDN_IMAGE = "https://down-id.img.susercontent.com/file/"


def review_progress(count, target):
    return min(0.95, 0.3 + count / target * 0.65) if target else 0.3


def read_ratings_response(status, response):
    if status in {401, 403}:
        raise ValueError(f"Shopee menolak akses ulasan (HTTP {status}). Buka produk di Shopee dan periksa status login atau permintaan verifikasi.")
    if status == 429:
        raise ValueError("Shopee membatasi frekuensi permintaan (HTTP 429). Tunggu sebelum mencoba kembali.")
    if status != 200:
        raise ValueError(f"Shopee merespons permintaan ulasan dengan HTTP {status}.")
    try:
        payload = response.json()
    except Exception as error:
        raise ValueError("Respons ulasan Shopee berupa halaman atau data non-JSON. Periksa apakah situs meminta login atau verifikasi.") from error
    if not isinstance(payload, dict):
        raise ValueError("Format respons ulasan Shopee berubah. Respons utama harus berupa objek JSON.")
    code = payload.get("error")
    if code not in (None, 0, "0", False):
        code_label = str(code) if re.fullmatch(r"[0-9]{1,20}", str(code)) else "tidak dikenal"
        raise ValueError(f"Shopee menolak permintaan ulasan (kode {code_label}). Periksa halaman Shopee untuk status login atau verifikasi.")
    data = payload.get("data")
    if not isinstance(data, dict) or "ratings" not in data or (data["ratings"] is not None and not isinstance(data["ratings"], list)):
        raise ValueError("Respons Shopee tidak memiliki daftar ratings. Format layanan atau status sesi perlu diperiksa.")
    ratings = data["ratings"] or []
    if not all(isinstance(item, dict) for item in ratings):
        raise ValueError("Format baris ulasan Shopee tidak sesuai. Daftar ratings harus berisi objek ulasan.")
    return [normalize_shopee_rating(rating) for rating in ratings]


def run_shopee_scraping_api(
    shop_id: int,
    item_id: int,
    max_reviews: int | None,
    star_filter: int,
    with_media_only: bool,
    with_comment_only: bool,
    cookies: str,
    progress,
    cancel: threading.Event,
    *, review_sink=None,
):
    filter_type = 0
    if with_media_only:
        filter_type = 2
    elif with_comment_only:
        filter_type = 1

    session = requests.Session()
    canonical_url = f"https://shopee.co.id/product/{shop_id}/{item_id}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Referer": canonical_url,
        "Accept": "application/json",
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        "x-api-source": "rweb",
        "x-shopee-language": "id",
        "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    }
    if cookies and cookies.strip():
        headers["Cookie"] = cookies.strip()
        csrf_match = re.search(r"csrftoken=([a-zA-Z0-9_-]+)", cookies)
        if csrf_match:
            headers["x-csrftoken"] = csrf_match.group(1)

    all_reviews = review_sink if review_sink is not None else []
    received_ids = set()
    offset = 0
    limit = 50

    while max_reviews is None or len(all_reviews) < max_reviews:
        if cancel.is_set():
            raise Cancelled("Proses dibatalkan.")

        current_limit = limit if max_reviews is None else min(limit, max_reviews - len(all_reviews))
        api_url = (
            f"https://shopee.co.id/api/v2/item/get_ratings?"
            f"itemid={item_id}&shopid={shop_id}"
            f"&offset={offset}&limit={current_limit}"
            f"&type={star_filter}&filter={filter_type}&flag=1"
        )

        progress(
            review_progress(len(all_reviews), max_reviews),
            f"Mengambil ulasan Shopee ({len(all_reviews)}/{max_reviews or 'semua yang tersedia'})…",
        )

        try:
            response = session.get(api_url, headers=headers, timeout=15, allow_redirects=False)
        except Exception as exc:
            raise ValueError(f"Koneksi ke Shopee gagal: {exc}") from exc

        ratings = read_ratings_response(response.status_code, response)
        if not ratings:
            break

        previous_ids = len(received_ids)
        for r in ratings:
            review_id = r.get("cmmtid")
            if not isinstance(review_id, (int, str)) or not review_id:
                raise ValueError("Respons ulasan tidak memiliki cmtid/cmmtid yang valid.")
            if str(review_id) in received_ids:
                continue
            received_ids.add(str(review_id))
            variant = ""
            product_items = r.get("product_items") or []
            if product_items and isinstance(product_items, list):
                variant = product_items[0].get("model_name") or ""

            image_hashes = r.get("images") or []
            image_urls = [f"{SHOPEE_CDN_IMAGE}{h}" for h in image_hashes]

            video_urls = []
            for v in r.get("videos") or []:
                if isinstance(v, dict) and v.get("url"):
                    video_urls.append(v.get("url"))

            seller_reply = ""
            reply_obj = r.get("Item_rating_reply")
            if reply_obj and isinstance(reply_obj, dict):
                seller_reply = reply_obj.get("comment") or ""

            ctime = r.get("ctime")
            date_str = ""
            if ctime:
                try:
                    date_str = datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    date_str = str(ctime)

            review_item = {
                "review_id": r.get("cmmtid"),
                "username": r.get("author_username", "Anonim"),
                "rating_bintang": r.get("rating_star", 0),
                "tanggal": date_str,
                "varian": variant,
                "ulasan": (r.get("comment") or "").strip(),
                "jumlah_foto": len(image_urls),
                "link_foto": " | ".join(image_urls),
                "jumlah_video": len(video_urls),
                "link_video": " | ".join(video_urls),
                "respon_penjual": seller_reply.strip(),
                "like_count": r.get("like_count", 0),
            }
            if with_comment_only and not review_item["ulasan"]:
                continue
            if with_media_only and not (image_urls or video_urls):
                continue
            all_reviews.append(review_item)

            if max_reviews is not None and len(all_reviews) >= max_reviews:
                break

        if len(received_ids) == previous_ids:
            raise ValueError("Shopee mengembalikan halaman ulasan yang sama. Penelusuran terhenti sebelum akhir dapat dipastikan.")
        offset += len(ratings)
        if max_reviews is None or len(all_reviews) < max_reviews:
            progress(review_progress(len(all_reviews), max_reviews),
                     f"Jeda {SHOPEE_PAGE_DELAY_SECONDS} detik sebelum permintaan ulasan berikutnya…")
            if cancel.wait(SHOPEE_PAGE_DELAY_SECONDS):
                raise Cancelled("Proses dibatalkan.")

    return all_reviews


def run_shopee_scraping_playwright(
    shop_id: int,
    item_id: int,
    max_reviews: int | None,
    star_filter: int,
    with_media_only: bool,
    with_comment_only: bool,
    cookies: str,
    progress,
    cancel: threading.Event,
    *, review_sink=None,
):
    try:
        from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeout, sync_playwright
    except ImportError:
        raise ValueError("Playwright belum terpasang.")

    canonical_url = f"https://shopee.co.id/product/{shop_id}/{item_id}"

    progress(0.05, "Membuka browser Playwright terisolasi…")
    collected_reviews = review_sink if review_sink is not None else []
    seen_ids = set()

    with sync_playwright() as p:
        chrome_exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        use_chrome_channel = chrome_exe.is_file()

        launch_kwargs = {
            "headless": False,
        }
        if use_chrome_channel:
            launch_kwargs["channel"] = "chrome"

        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            viewport={"width": 1280, "height": 850},
        )

        # Inject cookie jika ada
        if cookies and cookies.strip():
            cookie_list = []
            for part in cookies.split(";"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k:
                        cookie_list.append({
                            "name": k,
                            "value": v,
                            "domain": ".shopee.co.id",
                            "path": "/",
                        })
            if cookie_list:
                try:
                    context.add_cookies(cookie_list)
                except Exception as exc:
                    browser.close()
                    raise ValueError("Cookie tidak berhasil dipasang di browser. Salin ulang seluruh nilai header Cookie.") from exc

        page = context.new_page()

        received_ids = set()
        received_rows = filtered_rows = missing_ids = 0
        received_columns = set()

        def parse_ratings_list(ratings):
            nonlocal received_rows, filtered_rows, missing_ids
            added = 0
            received_rows += len(ratings)
            for r in ratings:
                received_columns.update(key for key in r if re.fullmatch(r"[a-zA-Z0-9_]{1,40}", key))
                cmmtid = r.get("cmmtid")
                if not isinstance(cmmtid, (int, str)) or not cmmtid:
                    missing_ids += 1
                    continue
                received_ids.add(str(cmmtid))
                # Apply filter jika dispesifikasikan
                star = r.get("rating_star", 0)
                if star_filter > 0 and star != star_filter:
                    filtered_rows += 1
                    continue
                
                comment = (r.get("comment") or "").strip()
                if with_comment_only and not comment:
                    filtered_rows += 1
                    continue

                image_hashes = r.get("images") or []
                image_urls = [f"{SHOPEE_CDN_IMAGE}{h}" for h in image_hashes]
                video_urls = [v.get("url") for v in (r.get("videos") or []) if isinstance(v, dict) and v.get("url")]

                if with_media_only and not (image_urls or video_urls):
                    filtered_rows += 1
                    continue

                if str(cmmtid) not in seen_ids:
                    seen_ids.add(str(cmmtid))
                    variant = ""
                    product_items = r.get("product_items") or []
                    if product_items and isinstance(product_items, list):
                        variant = product_items[0].get("model_name") or ""

                    seller_reply = ""
                    reply_obj = r.get("Item_rating_reply")
                    if reply_obj and isinstance(reply_obj, dict):
                        seller_reply = reply_obj.get("comment") or ""

                    ctime = r.get("ctime")
                    date_str = ""
                    if ctime:
                        try:
                            date_str = datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M:%S")
                        except Exception:
                            date_str = str(ctime)

                    collected_reviews.append({
                        "review_id": cmmtid,
                        "username": r.get("author_username", "Anonim"),
                        "rating_bintang": star,
                        "tanggal": date_str,
                        "varian": variant,
                        "ulasan": comment,
                        "jumlah_foto": len(image_urls),
                        "link_foto": " | ".join(image_urls),
                        "jumlah_video": len(video_urls),
                        "link_video": " | ".join(video_urls),
                        "respon_penjual": seller_reply.strip(),
                        "like_count": r.get("like_count", 0),
                    })
                    added += 1
                    if max_reviews is not None and len(collected_reviews) >= max_reviews:
                        break
            return added

        ratings_responses = 0
        response_error = None
        page_has_new_reviews = False
        last_page_rows = 0

        def handle_response(response):
            nonlocal ratings_responses, response_error, page_has_new_reviews, last_page_rows
            parsed = urlsplit(response.url)
            if parsed.hostname not in {"shopee.co.id", "www.shopee.co.id"} or "get_ratings" not in parsed.path:
                return
            ratings_responses += 1
            try:
                previous_ids = len(received_ids)
                ratings = read_ratings_response(response.status, response)
                last_page_rows = len(ratings)
                parse_ratings_list(ratings)
                page_has_new_reviews = len(received_ids) > previous_ids
                progress(
                    review_progress(len(collected_reviews), max_reviews),
                    f"Respons ulasan {ratings_responses} diterima. Halaman ini {len(ratings)} baris, total mentah {received_rows}, tersimpan {len(collected_reviews)}, tersaring {filtered_rows}, ID hilang {missing_ids}.",
                )
                if missing_ids:
                    columns = ", ".join(sorted(received_columns)[:15])
                    raise ValueError(f"Shopee mengirim {missing_ids} baris ulasan tanpa cmmtid yang valid. Parser perlu disesuaikan dengan struktur respons. Nama kolom yang diterima — {columns}.")
            except ValueError as error:
                response_error = str(error)
            except (TypeError, AttributeError):
                response_error = "Format baris ulasan Shopee tidak dapat dibaca. Struktur layanan perlu diperiksa."

        def wait_for_ratings(previous, *, interactive=False):
            attempts = 240 if interactive else 30
            for _ in range(attempts):
                if cancel.is_set():
                    raise Cancelled("Proses dibatalkan.")
                if response_error:
                    raise ValueError(response_error)
                if ratings_responses > previous:
                    return
                try:
                    page.wait_for_timeout(500)
                except PlaywrightError as error:
                    raise ValueError("Jendela browser Shopee ditutup atau koneksinya terputus sebelum ulasan diterima.") from error
            seconds = attempts // 2
            raise ValueError(f"Browser belum menerima respons ulasan get_ratings setelah {seconds} detik. Buka bagian Penilaian/Ulasan pada jendela Chrome MyTools. Jika ulasan terlihat tetapi tetap gagal, format layanan perlu diperiksa.")

        page.on("response", handle_response)

        try:
            progress(0.15, "Membuka halaman produk Shopee…")
            try:
                response = page.goto(canonical_url, wait_until="domcontentloaded", timeout=30000)
            except PlaywrightError as error:
                raise ValueError("Halaman produk gagal dimuat di browser. Periksa koneksi dan akses halaman Shopee.") from error
            if response and response.status >= 400:
                raise ValueError(f"Halaman produk Shopee membalas HTTP {response.status}.")
            page.wait_for_timeout(1000)
            needs_login = any(part in urlsplit(page.url).path.lower() for part in ("/login", "/verify", "/captcha"))
            if response_error:
                raise ValueError(response_error)
            if needs_login:
                progress(0.25, "Selesaikan login atau verifikasi langsung di jendela Chrome MyTools, lalu buka bagian Penilaian/Ulasan. Menunggu maksimal 120 detik…")
            else:
                progress(0.25, "Menggulir ke bagian ulasan pembeli…")
                try:
                    page.locator(".product-ratings").scroll_into_view_if_needed(timeout=10000)
                except PlaywrightTimeout:
                    for _ in range(8):
                        if cancel.is_set():
                            raise Cancelled("Proses dibatalkan.")
                        if response_error:
                            raise ValueError(response_error)
                        page.mouse.wheel(0, 600)
                        page.wait_for_timeout(700)
                if not ratings_responses:
                    progress(0.25, "Buka bagian Penilaian/Ulasan di jendela Chrome MyTools. Periksa apakah halaman meminta login atau verifikasi. Menunggu maksimal 120 detik…")

            wait_for_ratings(0, interactive=True)

            page_i = 1
            while max_reviews is None or len(collected_reviews) < max_reviews:
                if cancel.is_set():
                    raise Cancelled("Proses dibatalkan.")
                if response_error:
                    raise ValueError(response_error)
                progress(
                    review_progress(len(collected_reviews), max_reviews),
                    f"Mengambil ulasan Shopee ({len(collected_reviews)}/{max_reviews or 'semua yang tersedia'})…",
                )
                if not page_has_new_reviews:
                    if max_reviews is None and last_page_rows:
                        raise ValueError("Shopee mengembalikan halaman ulasan berulang. Penelusuran terhenti sebelum akhir dapat dipastikan.")
                    break
                next_button = page.locator(".shopee-page-controller button.shopee-icon-button--right").first
                if not next_button.count():
                    next_button = page.locator(".shopee-page-controller").get_by_role("button", name=str(page_i + 1), exact=True).first
                if not next_button.count():
                    if max_reviews is None:
                        raise ValueError("Kontrol halaman ulasan tidak ditemukan. Akhir penelusuran belum dapat dipastikan.")
                    break
                if not next_button.is_enabled():
                    break
                progress(review_progress(len(collected_reviews), max_reviews),
                         f"Jeda {SHOPEE_PAGE_DELAY_SECONDS} detik sebelum halaman ulasan berikutnya…")
                for _ in range(SHOPEE_PAGE_DELAY_SECONDS * 2):
                    if cancel.is_set():
                        raise Cancelled("Proses dibatalkan.")
                    if response_error:
                        raise ValueError(response_error)
                    try:
                        page.wait_for_timeout(500)
                    except PlaywrightError as error:
                        raise ValueError("Jendela browser Shopee ditutup saat jeda antarhalaman.") from error
                if cancel.is_set():
                    raise Cancelled("Proses dibatalkan.")
                if response_error:
                    raise ValueError(response_error)
                if max_reviews is not None and len(collected_reviews) >= max_reviews:
                    break
                previous = ratings_responses
                try:
                    next_button.click(timeout=10000)
                except PlaywrightError as error:
                    raise ValueError("Tombol halaman ulasan belum dapat diklik. Halaman mungkin tertutup dialog atau meminta verifikasi.") from error
                page_i += 1
                wait_for_ratings(previous)

            if response_error:
                raise ValueError(response_error)
            if not collected_reviews and max_reviews is not None:
                if received_rows == 0:
                    raise ValueError(f"Shopee mengirim daftar ratings kosong dalam {ratings_responses} respons. Tidak ada baris ulasan yang tersedia untuk diproses. Periksa apakah ulasan terlihat pada jendela Chrome MyTools.")
                raise ValueError(f"Shopee mengirim {received_rows} baris ulasan, tetapi {filtered_rows} baris tersaring oleh pilihan rating, teks, atau media.")

        finally:
            browser.close()

    return collected_reviews[:max_reviews]


def run_shopee_scrape(
    url: str,
    max_reviews: int | None = 50,
    star_filter: int = 0,
    with_media_only: bool = False,
    with_comment_only: bool = False,
    cookies: str = "",
    use_browser: bool = False,
    output_name: str = "",
    progress = None,
    cancel: threading.Event = None,
):
    if progress is None:
        progress = lambda fraction, description: None
    if cancel is None:
        cancel = threading.Event()

    shop_id, item_id = parse_shopee_url(url)
    if not shop_id or not item_id:
        raise ValueError("URL Shopee tidak valid. Pastikan link produk memuat Shop ID dan Item ID.")

    if isinstance(max_reviews, bool):
        raise ValueError("Target ulasan harus bilangan positif atau 0 untuk semua ulasan.")
    if max_reviews == 0:
        max_reviews = None
    if max_reviews is not None and (not isinstance(max_reviews, int) or max_reviews < 1):
        raise ValueError("Target ulasan harus bilangan positif atau 0 untuk semua ulasan.")
    if max_reviews is None:
        star_filter, with_media_only, with_comment_only = 0, False, False
    effective_cookie = (cookies or "").strip()
    prepare_dirs()
    progress(0.02, "Memeriksa tautan produk Shopee…")
    scraper = run_shopee_scraping_playwright if use_browser else run_shopee_scraping_api
    reviews = []
    complete, stop_reason = True, ""
    try:
        reviews = scraper(
            shop_id=shop_id,
            item_id=item_id,
            max_reviews=max_reviews,
            star_filter=star_filter,
            with_media_only=with_media_only,
            with_comment_only=with_comment_only,
            cookies=effective_cookie,
            progress=progress,
            cancel=cancel,
            review_sink=reviews,
        )
    except Exception as error:
        if not reviews:
            raise
        # Preserve received reviews when a later page fails.
        complete, stop_reason = False, str(error)
    if not reviews and max_reviews is not None:
        raise ValueError("Tidak ada ulasan yang dikembalikan atau memenuhi filter pilihan. Periksa jumlah ulasan produk dan filter rating, teks, serta media.")

    job_dir = OUTPUTS / uuid.uuid4().hex[:12]
    job_dir.mkdir(parents=True, exist_ok=True)
    title = safe_name(output_name, f"ulasan-shopee-{shop_id}-{item_id}")
    csv_path = job_dir / f"{title}.csv"
    json_path = job_dir / f"{title}.json"

    fieldnames = [
        "review_id", "username", "rating_bintang", "tanggal", "varian",
        "ulasan", "jumlah_foto", "link_foto", "jumlah_video", "link_video",
        "respon_penjual", "like_count", "source_url",
    ]
    for review in reviews:
        review["source_url"] = f"https://shopee.co.id/product/{shop_id}/{item_id}"

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(spreadsheet_row(row) for row in reviews)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(reviews, f, ensure_ascii=False, indent=2)

    if complete:
        message = f"Penelusuran halaman yang tersedia selesai. {len(reviews)} ulasan diekspor." if max_reviews is None else f"Selesai. Berhasil mengekstrak {len(reviews)} ulasan."
    else:
        message = f"Hasil parsial. {len(reviews)} ulasan berhasil disimpan. {stop_reason}"
    progress(1.0 if complete else review_progress(len(reviews), max_reviews), message)

    return {
        "title": title,
        "total_reviews": len(reviews),
        "complete": complete,
        "all_reviews": max_reviews is None,
        "message": message,
        "stop_reason": stop_reason,
        "path_csv": str(csv_path),
        "path_json": str(json_path),
        "preview_rows": reviews[:10],
    }
