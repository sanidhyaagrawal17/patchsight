"""Playwright layout regression tests for the pricing card demo page."""

from __future__ import annotations

from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

APP_ROOT = Path(__file__).resolve().parent.parent


class _QuietHandler(SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        return


@contextmanager
def serve_app(root: Path = APP_ROOT):
    handler = partial(_QuietHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def launch_browser(playwright):
    try:
        return playwright.chromium.launch(headless=True)
    except Exception:
        return playwright.chromium.launch(headless=True, channel="chrome")


@contextmanager
def open_page(viewport: tuple[int, int] = (1280, 720)):
    with serve_app() as base_url:
        with sync_playwright() as p:
            browser = launch_browser(p)
            context = browser.new_context(
                viewport={"width": viewport[0], "height": viewport[1]}
            )
            page = context.new_page()
            console_errors: list[str] = []
            page_errors: list[str] = []
            page.on(
                "console",
                lambda msg: console_errors.append(msg.text)
                if msg.type == "error"
                else None,
            )
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(150)
            try:
                yield page, console_errors, page_errors
            finally:
                context.close()
                browser.close()


def test_pricing_cards_not_clipped_and_aligned() -> None:
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        assert console_errors == [], f"Console errors: {console_errors}"
        assert page_errors == [], f"Page errors: {page_errors}"

        grid_box = page.locator(".pricing-grid").bounding_box()
        assert grid_box is not None
        grid_bottom = grid_box["y"] + grid_box["height"]

        cards = page.locator(".pricing-grid .card")
        assert cards.count() == 3

        tops = []
        for idx in range(3):
            card = cards.nth(idx)
            card_box = card.bounding_box()
            btn_box = card.locator(".cta").bounding_box()
            assert card_box is not None
            assert btn_box is not None
            tops.append(card_box["y"])
            assert btn_box["y"] + btn_box["height"] <= grid_bottom + 1, (
                f"Card {idx} CTA button clipped below .pricing-grid "
                f"(btn_bottom={btn_box['y'] + btn_box['height']:.1f}, grid_bottom={grid_bottom:.1f})"
            )

        assert max(tops) - min(tops) <= 2, f"Cards not top-aligned: {tops}"


def test_no_horizontal_overflow_at_1280x720() -> None:
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        assert console_errors == [], f"Console errors: {console_errors}"
        assert page_errors == [], f"Page errors: {page_errors}"

        dims = page.evaluate(
            "() => ({ scrollWidth: document.documentElement.scrollWidth, "
            "clientWidth: document.documentElement.clientWidth })"
        )
        assert dims["scrollWidth"] <= dims["clientWidth"], (
            f"Horizontal overflow detected: scrollWidth={dims['scrollWidth']} "
            f"> clientWidth={dims['clientWidth']}"
        )
