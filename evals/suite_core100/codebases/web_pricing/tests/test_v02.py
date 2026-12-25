import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_pro_cta_button_inside_card_bounds():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        rects = page.evaluate("""() => {
            const card = document.getElementById('card-pro').getBoundingClientRect();
            const cta = document.getElementById('cta-pro').getBoundingClientRect();
            return { cardBottom: card.bottom, ctaBottom: cta.bottom };
        }""")
        assert rects["ctaBottom"] <= rects["cardBottom"] + 1, f"Pro CTA overflows below card: {rects}"
