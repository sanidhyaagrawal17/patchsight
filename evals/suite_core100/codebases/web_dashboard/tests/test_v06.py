import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_table_action_button_visible_within_viewport():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        info = page.evaluate("""() => {
            const btn = document.querySelector('.row-action-btn');
            const r = btn.getBoundingClientRect();
            return {
                left: r.left,
                right: r.right,
                width: r.width,
                viewportWidth: window.innerWidth,
            };
        }""")
        assert info["right"] <= info["viewportWidth"] + 1, f"table action button clipped off right edge: {info}"
        assert info["left"] >= 0 and info["width"] > 0, f"table action button offscreen or collapsed: {info}"
