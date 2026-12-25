import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_brand_logo_image_loads():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        img = page.evaluate("""() => {
            const el = document.getElementById('brand-logo');
            return { complete: el.complete, naturalWidth: el.naturalWidth, src: el.getAttribute('src') };
        }""")
        assert img["complete"] and img["naturalWidth"] > 0, f"brand logo failed to load: {img}"
