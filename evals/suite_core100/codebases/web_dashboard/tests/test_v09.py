import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_mobile_header_badge_does_not_overflow():
    with open_page((390, 844)) as (page, console_errors, page_errors):
        info = page.evaluate("""() => {
            const badge = document.getElementById('env-badge').getBoundingClientRect();
            const topbar = document.getElementById('topbar').getBoundingClientRect();
            return {
                badgeRight: badge.right,
                topbarRight: topbar.right,
                viewportWidth: window.innerWidth,
                docScroll: document.documentElement.scrollWidth,
            };
        }""")
        assert info["badgeRight"] <= info["viewportWidth"] + 1, f"mobile env badge overflows viewport: {info}"
        assert info["docScroll"] <= info["viewportWidth"] + 1, f"mobile horizontal overflow: {info}"
