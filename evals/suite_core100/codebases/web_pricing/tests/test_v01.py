import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_pricing_grid_fits_1280_viewport():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        dims = page.evaluate("""() => ({
            scrollW: document.documentElement.scrollWidth,
            clientW: document.documentElement.clientWidth,
            gridRight: document.getElementById('pricing-grid').getBoundingClientRect().right,
        })""")
        assert dims["scrollW"] <= dims["clientW"] + 1, f"pricing page overflowed 1280px: {dims}"
        assert dims["gridRight"] <= dims["clientW"] + 1, f"pricing grid exceeded viewport: {dims}"
