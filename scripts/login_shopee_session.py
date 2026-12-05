"""Masuk melalui browser sementara dan simpan sesi Shopee atas permintaan pengguna."""

from pathlib import Path
from playwright.sync_api import sync_playwright

from removebg.infrastructure.shopee_session import COOKIES_FILE, save_cookie_string


def main():

    print("=" * 65)
    print("       SHOPEE SESSION INITIALIZER (LOGIN RESMI SEKALI SAJA)       ")
    print("=" * 65)
    print("[*] Membuka Google Chrome...")
    print("[*] CARA LOGIN CEPAT:")
    print("    1. Pada jendela Chrome yang terbuka, Anda bisa scan QR dengan aplikasi Shopee di HP")
    print("       atau masukkan nomor HP / email Shopee Anda.")
    print("    2. Setelah berhasil masuk ke Shopee (muncul nama akun Anda):")
    print("    3. Tekan ENTER di terminal ini.\n")

    with sync_playwright() as p:
        chrome_exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        use_chrome = chrome_exe.is_file()

        launch_kwargs = {
            "headless": False,
        }
        if use_chrome:
            launch_kwargs["channel"] = "chrome"

        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(viewport={"width": 1280, "height": 850})
        page = context.new_page()

        print("[*] Mengarahkan ke halaman login Shopee...")
        try:
            page.goto("https://shopee.co.id/buyer/login", wait_until="commit")
        except Exception:
            pass

        try:
            input("\n--> Tekan ENTER di sini setelah Anda selesai login di jendela Chrome... ")
        except (KeyboardInterrupt, EOFError):
            return

        # Ekstrak semua cookies
        cookies = context.cookies("https://shopee.co.id")
        context.close()

    cookie_parts = [f"{c['name']}={c['value']}" for c in cookies]
    cookie_str = "; ".join(cookie_parts)

    if not cookie_str:
        print("Tidak ada cookie Shopee untuk disimpan.")
        return
    save_cookie_string(cookie_str)

    has_login_token = any(c['name'] in ('SPC_EC', 'SPC_U', 'SPC_SI') for c in cookies)

    print("\n" + "=" * 65)
    print(f"[✓] Berhasil menyimpan {len(cookies)} cookies ke {COOKIES_FILE}!")
    if has_login_token:
        print("[✓] Status Sesi: TERVERIFIKASI LOGIN (SPC_EC / User ID ditemukan).")
    else:
        print("[!] Perhatian: Token login belum terdeteksi. Pastikan Anda telah menyelesaikan login di jendela browser.")
    print("[✓] Sekarang Anda bisa melakukan scraping Shopee dengan lancar di UI atau Terminal!")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
