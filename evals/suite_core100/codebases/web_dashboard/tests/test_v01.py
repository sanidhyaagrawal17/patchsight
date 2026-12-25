import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_no_horizontal_overflow_from_wide_log_pre():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        dims = page.evaluate("""() => ({
            docScroll: document.documentElement.scrollWidth,
            docClient: document.documentElement.clientWidth,
            mainScroll: document.getElementById('main-content').scrollWidth,
            mainClient: document.getElementById('main-content').clientWidth,
            minWidth: getComputedStyle(document.getElementById('main-content')).minWidth,
        })""")
        assert dims["mainScroll"] <= dims["mainClient"] + 1, f"main-content overflowed: {dims}"
        assert dims["docScroll"] <= dims["docClient"] + 1, f"document overflowed: {dims}"
        assert dims["minWidth"] == "0px", f"expected min-width: 0px on .main-content, got {dims['minWidth']}"
