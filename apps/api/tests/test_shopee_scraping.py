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


@pytest.mark.parametrize("target", [100, 500, 1000])
def test_current_format_collects_exact_target_with_delay_across_six_row_pages(browser, target):
    _, _, page, section, button, events = browser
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

    def next_page(**kwargs):
        assert page.wait_for_timeout.call_args_list[-6:] == [
            ((500,), {}),
        ] * 6
        send_page(**kwargs)

    section.scroll_into_view_if_needed.side_effect = send_page
    button.click.side_effect = next_page
    messages = []
    rows = shopee.run_shopee_scraping_playwright(1, 2, target, 0, False, False, "",
                                               lambda _, message: messages.append(message), threading.Event())
    assert [row["review_id"] for row in rows] == list(range(1, target + 1))
    assert page_number == (target + 5) // 6
    assert button.click.call_count == page_number - 1
    assert sum("Jeda 3 detik" in message for message in messages) == page_number - 1
    assert any(f"tersimpan {target}," in message for message in messages)


@pytest.mark.parametrize("cancel_on_wait", [1, 6])
def test_browser_cancellation_during_page_delay_does_not_request_another_page(browser, cancel_on_wait):
    chrome, _, page, section, button, events = browser
    button.count.return_value = 1
    button.is_enabled.return_value = True
    cancel = threading.Event()
    section.scroll_into_view_if_needed.side_effect = lambda **_: events["response"](
        response(payload={"data": {"ratings": [
            {"cmtid": 1, "rating_star": 4, "comment": "contoh"},
        ]}}))

    pauses = []

    def wait(delay):
        if delay == 500:
            pauses.append(delay)
            if len(pauses) == cancel_on_wait:
                cancel.set()

    page.wait_for_timeout.side_effect = wait
    with pytest.raises(shopee.Cancelled):
        shopee.run_shopee_scraping_playwright(1, 2, 1000, 0, False, False, "",
                                            lambda *_: None, cancel)
    button.click.assert_not_called()
    chrome.close.assert_called_once()


def test_api_1000_reviews_pauses_between_requests_and_exports_exact_target(tmp_path, monkeypatch):
    import csv
    import json
    from pathlib import Path
    from urllib.parse import parse_qs, urlsplit

    session = Mock()
    session.get.side_effect = [
        Mock(status_code=200, json=Mock(return_value={"data": {"ratings": [
            {"cmtid": index, "rating_star": 5, "comment": "contoh"}
            for index in range(start, start + 50)
        ]}}))
        for start in range(1, 1001, 50)
    ]
    monkeypatch.setattr(shopee.requests, "Session", lambda: session)
    monkeypatch.setattr(shopee, "OUTPUTS", tmp_path)
    monkeypatch.setattr(shopee, "prepare_dirs", lambda: None)
    cancel = Mock(spec=threading.Event)
    cancel.is_set.return_value = False
    cancel.wait.return_value = False
    result = shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", max_reviews=1000, cancel=cancel)
    assert result["total_reviews"] == 1000
    records = list(csv.DictReader(Path(result["path_csv"]).read_text(encoding="utf-8-sig").splitlines()))
    assert [row["review_id"] for row in records] == list(map(str, range(1, 1001)))
    assert len(json.loads(Path(result["path_json"]).read_text(encoding="utf-8"))) == 1000
    assert [parse_qs(urlsplit(call.args[0]).query)["offset"] for call in session.get.call_args_list] == [
        [str(offset)] for offset in range(0, 1000, 50)
    ]
    assert cancel.wait.call_count == 19
    assert all(call.args == (3,) for call in cancel.wait.call_args_list)


@pytest.mark.parametrize("cancel_during_delay", [False, True])
def test_api_stops_on_rate_limit_or_cancellation_without_retry(monkeypatch, cancel_during_delay):
    session = Mock()
    session.get.side_effect = [
        Mock(status_code=200, json=Mock(return_value={"data": {"ratings": [
            {"cmtid": 1, "rating_star": 5, "comment": "contoh"},
        ]}})),
        Mock(status_code=429),
    ]
    monkeypatch.setattr(shopee.requests, "Session", lambda: session)
    cancel = Mock(spec=threading.Event)
    cancel.is_set.return_value = False
    cancel.wait.return_value = cancel_during_delay
    expected = shopee.Cancelled if cancel_during_delay else ValueError
    with pytest.raises(expected):
        shopee.run_shopee_scraping_api(1, 2, 1000, 0, False, False, "",
                                     lambda *_: None, cancel)
    assert session.get.call_count == (1 if cancel_during_delay else 2)
    cancel.wait.assert_called_once_with(3)


@pytest.mark.parametrize("ending", ["disabled", "empty", "repeat", "rate_limit", "cancel", "missing_control", "browser_closed"])
def test_all_browser_reviews_export_complete_or_partial_with_explicit_reason(browser, tmp_path, monkeypatch, ending):
    import csv
    import json
    from pathlib import Path

    _, _, page, section, button, events = browser
    monkeypatch.setattr(shopee, "OUTPUTS", tmp_path)
    monkeypatch.setattr(shopee, "prepare_dirs", lambda: None)
    requested = []
    cancel = threading.Event()
    pages = 205 if ending in {"disabled", "empty"} else 1

    def send_page(**_):
        requested.append(len(requested) + 1)
        number = requested[-1]
        if ending == "rate_limit" and number > 1:
            events["response"](response(429))
            return
        rows = []
        if number <= pages or ending == "repeat":
            offset = (min(number, pages) - 1) * 6
            rows = [{"cmtid": offset + n + 1, "comment": "contoh" if n % 2 else "",
                     "rating_star": n % 5 + 1} for n in range(6)]
        events["response"](response(payload={"data": {"ratings": rows}}))

    button.count.return_value = 0 if ending == "missing_control" else 1
    if ending == "browser_closed":
        button.count.side_effect = sync_api.Error("fixture closed browser")
    button.is_enabled.side_effect = lambda: ending != "disabled" or len(requested) < pages
    button.click.side_effect = send_page
    section.scroll_into_view_if_needed.side_effect = send_page
    if ending == "cancel":
        page.wait_for_timeout.side_effect = lambda delay: cancel.set() if delay == 500 else None
    result = shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", max_reviews=0,
                                    star_filter=5, with_comment_only=True, with_media_only=True,
                                    use_browser=True, cancel=cancel)
    complete = ending in {"disabled", "empty"}
    expected_count = 1230 if complete else 6
    assert result["all_reviews"] is True
    assert result["complete"] is complete
    assert result["total_reviews"] == expected_count
    data = json.loads(Path(result["path_json"]).read_text(encoding="utf-8"))
    assert len(list(csv.DictReader(Path(result["path_csv"]).read_text(encoding="utf-8-sig").splitlines()))) == expected_count
    assert [row["review_id"] for row in data] == list(range(1, expected_count + 1))
    assert any(not row["ulasan"] and row["rating_bintang"] != 5 for row in data)
    assert bool(result["stop_reason"]) is not complete
    if not complete:
        assert "Hasil parsial" in result["message"]
        assert len(requested) <= 2
    else:
        assert len(requested) == pages + (ending == "empty")


@pytest.mark.parametrize("ending", ["empty", "repeat", "rate_limit"])
def test_all_api_reviews_deduplicate_and_preserve_partial_exports(tmp_path, monkeypatch, ending):
    from pathlib import Path
    import json
    from urllib.parse import parse_qs, urlsplit

    first = [{"cmtid": n, "rating_star": 4, "comment": ""} for n in range(1, 4)]
    replies = [Mock(status_code=200, json=Mock(return_value={"data": {"ratings": first}}))]
    if ending == "empty":
        replies += [
            Mock(status_code=200, json=Mock(return_value={"data": {"ratings": [
                {"cmtid": n, "rating_star": 4, "comment": ""} for n in range(3, 6)
            ]}})),
            Mock(status_code=200, json=Mock(return_value={"data": {"ratings": []}})),
        ]
    elif ending == "repeat":
        replies.append(Mock(status_code=200, json=Mock(return_value={"data": {"ratings": first}})))
    else:
        replies.append(Mock(status_code=429))
    session = Mock()
    session.get.side_effect = replies
    monkeypatch.setattr(shopee.requests, "Session", lambda: session)
    monkeypatch.setattr(shopee, "OUTPUTS", tmp_path)
    monkeypatch.setattr(shopee, "prepare_dirs", lambda: None)
    cancel = Mock(spec=threading.Event)
    cancel.is_set.return_value = False
    cancel.wait.return_value = False
    result = shopee.run_shopee_scrape("https://shopee.co.id/product/1/2", max_reviews=0,
                                    with_comment_only=True, with_media_only=True, cancel=cancel)
    assert result["complete"] is (ending == "empty")
    rows = json.loads(Path(result["path_json"]).read_text(encoding="utf-8"))
    assert [row["review_id"] for row in rows] == list(range(1, 6 if ending == "empty" else 4))
    for call in session.get.call_args_list:
        query = parse_qs(urlsplit(call.args[0]).query)
        assert query["limit"] == ["50"] and query["filter"] == ["0"] and query["type"] == ["0"]
    assert session.get.call_count == len(replies)


def test_standalone_cli_all_mode_keeps_rating_only_rows_and_ends_on_empty_page(monkeypatch):
    from scripts.shopee_scraper import ShopeeReviewScraper

    session = Mock()
    session.get.side_effect = [
        Mock(status_code=200, json=Mock(return_value={"data": {"ratings": [
            {"cmtid": 1, "comment": "", "rating_star": 2},
            {"cmtid": 2, "comment": "contoh", "rating_star": 5},
        ]}})),
        Mock(status_code=200, json=Mock(return_value={"data": {"ratings": []}})),
    ]
    monkeypatch.setattr(shopee.requests, "Session", lambda: session)
    rows = ShopeeReviewScraper().scrape(1, 2, max_reviews=0, star_filter=5,
                                       with_media_only=True, with_comment_only=True, delay_per_page=0)
    assert [row["review_id"] for row in rows] == [1, 2]
    assert session.get.call_count == 2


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
@pytest.mark.parametrize("all_mode", [False, True])
def test_real_browser_scrolls_to_distant_reviews_and_waits_for_next_page(monkeypatch, id_field, all_mode):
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
    reviews = shopee.run_shopee_scraping_playwright(1, 2, None if all_mode else 2, 0, False, False, "",
                                                  lambda *_: None, threading.Event())
    assert [item["review_id"] for item in reviews] == [1, 2]
    assert all(item["respon_penjual"] == "terima kasih" for item in reviews)
    assert len(pages_requested) == 2
