import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_sidebar_has_full_viewport_height():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        rect = page.evaluate("""() => {
            const r = document.getElementById('sidebar').getBoundingClientRect();
            return { height: r.height, width: r.width };
        }""")
        assert rect["height"] >= 600, f"sidebar collapsed or too short: {rect}"
        assert rect["width"] >= 200, f"sidebar width invalid: {rect}"
