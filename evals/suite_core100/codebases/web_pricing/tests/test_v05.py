import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_compare_table_no_mobile_overflow():
    with open_page((390, 844)) as (page, console_errors, page_errors):
        dims = page.evaluate("""() => ({
            docScroll: document.documentElement.scrollWidth,
            docClient: document.documentElement.clientWidth,
            wrapScroll: document.getElementById('compare-wrap').scrollWidth,
            wrapClient: document.getElementById('compare-wrap').clientWidth,
        })""")
        assert dims["docScroll"] <= dims["docClient"] + 1, f"mobile document overflow: {dims}"
        assert dims["wrapScroll"] <= dims["wrapClient"] + 1, f"mobile table wrap overflow: {dims}"
