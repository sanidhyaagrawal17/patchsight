import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_cta_buttons_vertically_aligned_across_columns():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        tops = page.evaluate("""() => ({
            starter: document.getElementById('cta-starter').getBoundingClientRect().top,
            pro: document.getElementById('cta-pro').getBoundingClientRect().top,
            enterprise: document.getElementById('cta-enterprise').getBoundingClientRect().top,
        })""")
        vals = list(tops.values())
        assert max(vals) - min(vals) <= 2, f"CTA buttons misaligned across columns: {tops}"
