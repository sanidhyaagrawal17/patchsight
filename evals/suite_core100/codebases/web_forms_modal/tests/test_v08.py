import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_toast_notification_fits_within_viewport():
    with open_page((390, 844)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
            document.getElementById('toast').classList.add('visible');
        }""")
        page.wait_for_timeout(100)
        info = page.evaluate("""() => {
            const r = document.getElementById('toast').getBoundingClientRect();
            return { left: r.left, right: r.right, viewportW: window.innerWidth };
        }""")
        assert info["right"] <= info["viewportW"] + 1, f"toast overflows right edge: {info}"
        assert info["left"] >= 0, f"toast overflows left edge: {info}"
