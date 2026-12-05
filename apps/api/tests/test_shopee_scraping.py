import threading
from unittest.mock import MagicMock, Mock

import pytest
from playwright import sync_api

from removebg.application import shopee_scraping as shopee


def response(status=200, payload=None):
    return Mock(status=status, url="https://shopee.co.id/api/v2/item/get_ratings",
                json=Mock(return_value=payload))


@pytest.mark.parametrize(("reply", "message"), [
    (response(403), "HTTP 403"),
    (response(429), "HTTP 429"),
    (response(500), "HTTP 500"),
    (response(payload={"error": 90309999, "data": None}), "90309999"),
    (response(payload={"data": None}), "daftar ratings"),
    (response(payload={"data": {"ratings": [None]}}), "objek ulasan"),
    (response(payload=[]), "objek JSON"),
])
def test_ratings_response_reports_actual_failure(reply, message):
    with pytest.raises(ValueError, match=message):
        shopee.read_ratings_response(reply.status, reply)


def test_html_response_and_empty_ratings_are_distinguished():
    reply = response()
    reply.json.side_effect = ValueError("fixture HTML")
    with pytest.raises(ValueError, match="non-JSON"):
        shopee.read_ratings_response(200, reply)
    for ratings in ([], None):
        assert shopee.read_ratings_response(200, response(payload={"data": {"ratings": ratings}})) == []


@pytest.fixture
def browser(monkeypatch):
    manager = MagicMock()
    engine = manager.__enter__.return_value
    chrome = engine.chromium.launch.return_value
    context = chrome.new_context.return_value
    page = context.new_page.return_value
    page.url = "https://shopee.co.id/product/1/2"
    page.goto.return_value = Mock(status=200)
    section, button, controller = MagicMock(), MagicMock(), MagicMock()
    button.count.return_value = 0
    controller.first = button
    controller.get_by_role.return_value.first = button
    page.locator.side_effect = lambda selector: section if selector == ".product-ratings" else controller
    events = {}
    page.on.side_effect = lambda name, callback: events.update({name: callback})
    monkeypatch.setattr(sync_api, "sync_playwright", lambda: manager)
    return chrome, context, page, section, button, events


def scrape(progress=lambda *_: None):
    return shopee.run_shopee_scraping_playwright(1, 2, 2, 0, False, False, "",
                                               progress, threading.Event())


def test_browser_reports_service_error_and_closes(browser):
    chrome, _, _, section, _, events = browser
    section.scroll_into_view_if_needed.side_effect = lambda **_: events["response"](
        response(payload={"error": 90309999, "data": None}))
    with pytest.raises(ValueError, match="90309999"):
        scrape()
    chrome.close.assert_called_once()


def test_browser_waits_for_delayed_ratings_and_pagination(browser):
    chrome, _, page, _, button, events = browser
    button.count.return_value = 1
    button.is_enabled.return_value = True
    waits = []

    def wait(delay):
        waits.append(delay)
        if len(waits) == 5:
            events["response"](response(payload={"data": {"ratings": [
                {"cmmtid": 1, "comment": "pertama", "rating_star": 4},
            ]}}))

    page.wait_for_timeout.side_effect = wait
    button.click.side_effect = lambda **_: events["response"](response(payload={"data": {"ratings": [
        {"cmmtid": 2, "comment": "kedua", "rating_star": 5},
    ]}}))
    result = scrape()
    assert [row["review_id"] for row in result] == [1, 2]
    assert len(waits) >= 5
    button.click.assert_called_once()
    chrome.close.assert_called_once()


def test_browser_missing_response_has_specific_diagnostic(browser):
    chrome, _, _, _, _, _ = browser
    with pytest.raises(ValueError, match="belum menerima respons ulasan get_ratings"):
        scrape()
    chrome.close.assert_called_once()


def test_visible_browser_waits_for_manual_login_and_reviews(browser):
    chrome, _, page, section, _, events = browser
    page.url = "https://shopee.co.id/buyer/login"
    messages = []
    waits = []

    def wait(delay):
        waits.append(delay)
        if len(waits) == 40:
            page.url = "https://shopee.co.id/product/1/2"
            events["response"](response(payload={"data": {"ratings": [
                {"cmmtid": 1, "comment": "contoh", "rating_star": 5},
                {"cmmtid": 2, "comment": "contoh kedua", "rating_star": 4},
            ]}}))

    page.wait_for_timeout.side_effect = wait
    assert len(scrape(lambda _, message: messages.append(message))) == 2
    assert any("Selesaikan login" in message for message in messages)
    section.scroll_into_view_if_needed.assert_not_called()
    chrome.new_context.assert_called_once()
    chrome.close.assert_called_once()


def test_manual_wait_can_be_cancelled_and_browser_is_closed(browser):
    chrome, _, page, _, _, _ = browser
    cancel = threading.Event()
    page.wait_for_timeout.side_effect = lambda _: cancel.set()
    with pytest.raises(shopee.Cancelled):
        shopee.run_shopee_scraping_playwright(1, 2, 2, 0, False, False, "",
                                            lambda *_: None, cancel)
    chrome.close.assert_called_once()


def test_browser_accepts_empty_list_and_reports_navigation_failure(browser):
    chrome, _, page, section, _, events = browser
    section.scroll_into_view_if_needed.side_effect = lambda **_: events["response"](
        response(payload={"data": {"ratings": []}}))
    with pytest.raises(ValueError, match="Shopee mengirim daftar ratings kosong dalam 1 respons"):
        scrape()
    page.goto.side_effect = sync_api.Error("fixture navigation failed")
    with pytest.raises(ValueError, match="Halaman produk gagal dimuat"):
        scrape()
    assert chrome.close.call_count == 2


def test_visible_rows_without_expected_id_are_reported_instead_of_silently_skipped(browser):
    chrome, _, _, section, button, events = browser
    messages = []
    section.scroll_into_view_if_needed.side_effect = lambda **_: events["response"](
        response(payload={"data": {"ratings": [
            {"rating_id": 41, "comment": "contoh", "rating_star": 5},
        ]}}))
    with pytest.raises(ValueError, match="tanpa cmmtid yang valid") as failure:
        scrape(lambda _, message: messages.append(message))
    assert "rating_id" in str(failure.value)
    assert "contoh" not in str(failure.value)
    assert any("total mentah 1" in message and "ID hilang 1" in message for message in messages)
    button.click.assert_not_called()
    chrome.close.assert_called_once()


def test_repeated_ratings_page_stops_pagination(browser):
    _, _, _, section, button, events = browser
    button.count.return_value = 1
    button.is_enabled.return_value = True
    reply = response(payload={"data": {"ratings": [
        {"cmmtid": 1, "comment": "sama", "rating_star": 4},
    ]}})
    section.scroll_into_view_if_needed.side_effect = lambda **_: events["response"](reply)
    button.click.side_effect = lambda **_: events["response"](reply)
    assert len(scrape()) == 1
    button.click.assert_called_once()


def test_current_format_collects_500_reviews_across_six_row_pages(browser):
    _, _, _, section, button, events = browser
    button.count.return_value = 1
    button.is_enabled.return_value = True
    page_number = 0

    def send_page(**_):
        nonlocal page_number
        first_id = page_number * 6 + 1
        page_number += 1
        events["response"](response(payload={"data": {"ratings": [
            {"cmtid": row_id, "rating_star": 5, "comment": "contoh"}
            for row_id in range(first_id, first_id + 6)
        ]}}))

    section.scroll_into_view_if_needed.side_effect = send_page
    button.click.side_effect = send_page
    rows = shopee.run_shopee_scraping_playwright(1, 2, 500, 0, False, False, "",
                                               lambda *_: None, threading.Event())
    assert [row["review_id"] for row in rows] == list(range(1, 501))
    assert page_number == 84


def test_cookie_install_failure_stops_before_navigation(browser):
    chrome, context, page, _, _, _ = browser
    context.add_cookies.side_effect = sync_api.Error("fixture rejected cookie")
    with pytest.raises(ValueError, match="Cookie tidak berhasil dipasang"):
        shopee.run_shopee_scraping_playwright(1, 2, 2, 0, False, False, "demo=value",
                                            lambda *_: None, threading.Event())
    page.goto.assert_not_called()
    chrome.close.assert_called_once()


@pytest.mark.parametrize("use_browser", [False, True])
def test_empty_results_and_service_failures_do_not_switch_method_or_create_output(tmp_path, monkeypatch, use_browser):
    monkeypatch.setattr(shopee, "OUTPUTS", tmp_path)
    monkeypatch.setattr(shopee, "prepare_dirs", lambda: None)
    api, browser = Mock(return_value=[]), Mock(return_value=[])
    monkeypatch.setattr(shopee, "run_shopee_scraping_api", api)
    monkeypatch.setattr(shopee, "run_shopee_scraping_playwright", browser)
    active, inactive = (browser, api) if use_browser else (api, browser)
    with pytest.raises(ValueError, match="memenuhi filter"):
        shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", use_browser=use_browser)
    active.side_effect = ValueError("Shopee membatasi frekuensi (HTTP 429)")
    with pytest.raises(ValueError, match="HTTP 429"):
        shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", use_browser=use_browser)
    inactive.assert_not_called()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("id_field", ["cmmtid", "cmtid"])
def test_real_browser_scrolls_to_distant_reviews_and_waits_for_next_page(monkeypatch, id_field):
    from removebg.infrastructure.browser_capture import find_chrome

    executable = find_chrome()
    if not executable:
        pytest.skip("Chrome/Edge diperlukan untuk menguji interaksi halaman fixture")
    launch = sync_api.BrowserType.launch
    new_context = sync_api.Browser.new_context
    pages_requested = []
    html = """<div style="height:12000px">Produk contoh</div>
        <section class="product-ratings">Ulasan
          <div class="shopee-page-controller"><button class="shopee-icon-button--right">Next</button></div>
        </section>
        <script>
        let pageNumber = 0;
        async function load() {
          await fetch('/api/v2/item/get_ratings?page=' + (++pageNumber));
          if (pageNumber === 2) document.querySelector('button').disabled = true;
        }
        const observer = new IntersectionObserver(entries => {
          if (entries.some(entry => entry.isIntersecting)) { observer.disconnect(); setTimeout(load, 100); }
        });
        observer.observe(document.querySelector('.product-ratings'));
        document.querySelector('button').onclick = () => setTimeout(load, 100);
        </script>"""

    def route(request):
        if "/api/v2/item/get_ratings?" in request.request.url:
            pages_requested.append(request.request.url)
            request.fulfill(json={"data": {"ratings": [
                {id_field: len(pages_requested), "comment": "contoh", "rating_star": 4,
                 "ItemRatingReply": {"comment": "terima kasih"}},
            ]}})
        elif request.request.url == "https://shopee.co.id/product/1/2":
            request.fulfill(content_type="text/html", body=html)
        else:
            request.abort()

    def local_context(browser, *args, **kwargs):
        context = new_context(browser, *args, **kwargs)
        context.route("**/*", route)
        return context

    def local_launch(browser_type, **kwargs):
        assert kwargs["headless"] is False
        kwargs["headless"] = True
        kwargs.pop("channel", None)
        return launch(browser_type, **kwargs, executable_path=executable)

    monkeypatch.setattr(sync_api.BrowserType, "launch", local_launch)
    monkeypatch.setattr(sync_api.Browser, "new_context", local_context)
    reviews = scrape()
    assert [item["review_id"] for item in reviews] == [1, 2]
    assert all(item["respon_penjual"] == "terima kasih" for item in reviews)
    assert len(pages_requested) == 2
