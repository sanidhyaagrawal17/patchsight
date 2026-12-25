import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_modal_close_button_within_mobile_viewport():
    with open_page((390, 844)) as (page, console_errors, page_errors):
        info = page.evaluate("""() => {
            const r = document.getElementById('modal-close-btn').getBoundingClientRect();
            return { left: r.left, right: r.right, top: r.top, viewportW: window.innerWidth };
        }""")
        assert info["right"] <= info["viewportW"] + 1, f"close button overflows mobile viewport: {info}"
        assert info["left"] >= 0 and info["top"] >= 0, f"close button clipped offscreen: {info}"
