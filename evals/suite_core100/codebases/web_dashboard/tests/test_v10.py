import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_collapsed_sidebar_aligns_with_main_pane():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.click("#sidebar-toggle")
        page.wait_for_timeout(100)
        rects = page.evaluate("""() => {
            const sb = document.getElementById('sidebar').getBoundingClientRect();
            const main = document.getElementById('main-area').getBoundingClientRect();
            const topbar = document.getElementById('topbar').getBoundingClientRect();
            return {
                sbRight: sb.right,
                sbWidth: sb.width,
                mainLeft: main.left,
                topbarLeft: topbar.left,
            };
        }""")
        assert abs(rects["mainLeft"] - rects["sbRight"]) <= 2, f"main pane misaligned with collapsed sidebar: {rects}"
        assert abs(rects["topbarLeft"] - rects["sbRight"]) <= 2, f"topbar misaligned with collapsed sidebar: {rects}"
