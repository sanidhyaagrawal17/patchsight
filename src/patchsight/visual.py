"""Playwright visual evidence capture and lightweight screenshot diff scoring."""

from __future__ import annotations

import base64
import io
import tempfile
from pathlib import Path

from patchsight.models import VisualEvidence


_DOM_HEALTH_JS = """
() => {
  const docEl = document.documentElement;
  const vw = window.innerWidth || docEl.clientWidth;
  const vh = window.innerHeight || docEl.clientHeight;
  const horizontalOverflow = docEl.scrollWidth > docEl.clientWidth;

  const isVisible = (el) => {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) === 0) {
      return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };

  const clippedElements = [];
  const interactive = Array.from(document.querySelectorAll('button, a, input, select, textarea, [role="button"]'))
    .filter(isVisible);

  for (const el of interactive) {
    const r = el.getBoundingClientRect();
    if (r.right > vw + 1 || r.left < -1 || r.bottom > Math.max(vh, docEl.scrollHeight) + 1) {
      clippedElements.push({
        tag: el.tagName.toLowerCase(),
        text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 40),
        left: Math.round(r.left),
        right: Math.round(r.right),
      });
    }
  }

  let zeroHeightContainers = 0;
  for (const el of document.querySelectorAll('main, section, article, [role="main"]')) {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.height === 0) zeroHeightContainers += 1;
  }

  const overlappingElements = [];
  const limit = Math.min(interactive.length, 40);
  for (let i = 0; i < limit; i++) {
    const a = interactive[i];
    const ra = a.getBoundingClientRect();
    for (let j = i + 1; j < limit; j++) {
      const b = interactive[j];
      if (a.contains(b) || b.contains(a)) continue;
      const rb = b.getBoundingClientRect();
      const overlapX = Math.max(0, Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left));
      const overlapY = Math.max(0, Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top));
      if (overlapX > 2 && overlapY > 2) {
        overlappingElements.push({
          a: a.tagName.toLowerCase(),
          b: b.tagName.toLowerCase(),
          overlapArea: Math.round(overlapX * overlapY),
        });
      }
    }
  }

  const brokenImages = [];
  for (const img of document.querySelectorAll('img')) {
    if (img.complete && img.naturalWidth === 0) {
      brokenImages.push(img.getAttribute('src') || '<empty>');
    }
  }

  return {
    horizontal_overflow: horizontalOverflow,
    scroll_width: docEl.scrollWidth,
    client_width: docEl.clientWidth,
    scroll_height: docEl.scrollHeight,
    client_height: docEl.clientHeight,
    clipped_elements: clippedElements.slice(0, 20),
    zero_height_containers: zeroHeightContainers,
    overlapping_elements: overlappingElements.slice(0, 20),
    broken_images: brokenImages.slice(0, 20),
  };
}
"""


def _resolve_target_url(url_or_html: str) -> tuple[str, Path | None]:
    """Normalize a URL, local HTML path, or raw HTML snippet into a Playwright URL."""
    stripped = url_or_html.strip()
    if stripped.startswith(("http://", "https://", "file://")):
        return stripped, None

    candidate = Path(stripped)
    if candidate.exists() and candidate.is_file():
        return candidate.resolve().as_uri(), None

    tmp = tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".html",
        prefix="patchsight_visual_",
        encoding="utf-8",
        delete=False,
    )
    tmp.write(url_or_html)
    tmp.close()
    tmp_path = Path(tmp.name)
    return tmp_path.resolve().as_uri(), tmp_path


async def capture_page_evidence(
    url_or_html: str,
    viewport: tuple[int, int] = (1280, 720),
    output_path: Path | None = None,
    wait_ms: int = 500,
) -> VisualEvidence:
    """Capture a screenshot, runtime errors, and deterministic DOM health metrics."""
    try:
        from playwright.async_api import async_playwright  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Install with: "
            "pip install -e '.[visual]' && playwright install chromium"
        ) from exc

    target_url, temp_html = _resolve_target_url(url_or_html)
    console_errors: list[str] = []
    failed_requests: list[str] = []

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                page = await browser.new_page(
                    viewport={"width": viewport[0], "height": viewport[1]}
                )
                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text)
                    if msg.type == "error"
                    else None,
                )
                page.on("pageerror", lambda err: console_errors.append(f"pageerror: {err}"))
                page.on(
                    "response",
                    lambda resp: failed_requests.append(f"{resp.status} {resp.url}")
                    if resp.status >= 400
                    else None,
                )

                await page.goto(target_url, wait_until="networkidle")
                if wait_ms > 0:
                    await page.wait_for_timeout(wait_ms)

                dom_metrics = await page.evaluate(_DOM_HEALTH_JS)
                png_bytes: bytes = await page.screenshot(full_page=False, type="png")
            finally:
                await browser.close()
    finally:
        if temp_html is not None and temp_html.exists():
            temp_html.unlink(missing_ok=True)

    saved_path: str | None = None
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(png_bytes)
        saved_path = str(out.resolve())

    return VisualEvidence(
        screenshot_path=saved_path,
        base64_png=base64.b64encode(png_bytes).decode("ascii"),
        console_errors=console_errors,
        failed_requests=failed_requests,
        dom_metrics=dom_metrics,
        viewport={"width": viewport[0], "height": viewport[1]},
    )


def compute_visual_diff_score(before_png: bytes, after_png: bytes) -> float:
    """Compute a normalized pixel-change ratio in ``[0.0, 1.0]`` between two PNG images."""
    if before_png == after_png:
        return 0.0
    if not before_png or not after_png:
        return 1.0

    try:
        from PIL import Image, ImageChops  # type: ignore[import-not-found]

        img_a = Image.open(io.BytesIO(before_png)).convert("RGBA")
        img_b = Image.open(io.BytesIO(after_png)).convert("RGBA")
        if img_a.size != img_b.size:
            img_b = img_b.resize(img_a.size)

        diff = ImageChops.difference(img_a, img_b)
        raw = diff.tobytes()
        total_pixels = img_a.size[0] * img_a.size[1]
        if total_pixels == 0:
            return 0.0

        changed = 0
        for idx in range(0, len(raw), 4):
            if raw[idx] or raw[idx + 1] or raw[idx + 2] or raw[idx + 3]:
                changed += 1
        return round(changed / total_pixels, 6)
    except ImportError:
        # Lightweight byte-chunk fallback when Pillow is not installed.
        chunk = 64
        max_len = max(len(before_png), len(after_png))
        if max_len == 0:
            return 0.0
        chunks = (max_len + chunk - 1) // chunk
        differing = 0
        for offset in range(0, max_len, chunk):
            if before_png[offset : offset + chunk] != after_png[offset : offset + chunk]:
                differing += 1
        return round(differing / chunks, 6)
