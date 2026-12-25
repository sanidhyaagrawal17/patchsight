"""Shared Playwright visual inspection harness for UI benchmark tasks."""

from __future__ import annotations

import functools
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator


class _QuietHTTPRequestHandler(SimpleHTTPRequestHandler):
    """HTTP static file handler with request logging silenced."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


@contextmanager
def serve_directory(directory: Path) -> Iterator[tuple[str, ThreadingHTTPServer]]:
    """Serve ``directory`` on an ephemeral localhost port until context exit.

    Yields ``(base_url, server)``.
    """
    root = Path(directory).resolve()
    handler = functools.partial(_QuietHTTPRequestHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    host, port = server.server_address[:2]
    base_url = f"http://{host}:{port}"

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield base_url, server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def launch_chromium(playwright: Any) -> Any:
    """Launch headless Chromium, falling back to system Chrome if needed."""
    try:
        return playwright.chromium.launch(headless=True)
    except Exception:
        return playwright.chromium.launch(headless=True, channel="chrome")


def inspect_page(
    directory: Path,
    entry: str = "index.html",
    viewport: tuple[int, int] = (1280, 720),
    wait_ms: int = 200,
    custom_js: str | None = None,
) -> dict[str, Any]:
    """Render ``entry`` inside ``directory`` with Playwright and collect health metrics."""
    from playwright.sync_api import sync_playwright

    width, height = viewport
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []

    with serve_directory(directory) as (base_url, _server):
        url = f"{base_url}/{entry.lstrip('/')}"
        with sync_playwright() as p:
            browser = launch_chromium(p)
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text)
                    if msg.type == "error"
                    else None,
                )
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                page.on(
                    "requestfailed",
                    lambda req: failed_requests.append(
                        f"{req.method} {req.url} ({req.failure})"
                    ),
                )

                page.goto(url, wait_until="load")
                if wait_ms > 0:
                    page.wait_for_timeout(wait_ms)

                metrics: dict[str, Any] = page.evaluate(
                    """() => {
                        const docEl = document.documentElement;
                        const scrollWidth = docEl ? docEl.scrollWidth : 0;
                        const clientWidth = docEl ? docEl.clientWidth : 0;
                        const imgs = Array.from(document.querySelectorAll('img'));
                        const brokenImages = imgs
                            .filter(img => !img.complete || img.naturalWidth === 0)
                            .map(img => img.getAttribute('src') || '');
                        return {
                            scroll_width: scrollWidth,
                            client_width: clientWidth,
                            horizontal_overflow: scrollWidth > clientWidth,
                            broken_images: brokenImages,
                        };
                    }"""
                )

                custom_result = None
                if custom_js:
                    custom_result = page.evaluate(custom_js)

                return {
                    "url": url,
                    "console_errors": console_errors,
                    "page_errors": page_errors,
                    "failed_requests": failed_requests,
                    "scroll_width": metrics["scroll_width"],
                    "client_width": metrics["client_width"],
                    "horizontal_overflow": metrics["horizontal_overflow"],
                    "broken_images": metrics["broken_images"],
                    "custom_js": custom_result,
                }
            finally:
                browser.close()
