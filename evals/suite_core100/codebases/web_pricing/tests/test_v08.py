import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_tooltip_overlay_not_covered_by_sibling_card():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.click("#info-trigger")
        page.wait_for_timeout(100)
        hit = page.evaluate("""() => {
            const tip = document.getElementById('info-tooltip');
            const r = tip.getBoundingClientRect();
            const cx = r.left + r.width / 2;
            const cy = r.top + r.height / 2;
            const el = document.elementFromPoint(cx, cy);
            return {
                tipVisible: getComputedStyle(tip).display !== 'none',
                hitId: el ? el.id : null,
                hitIsTooltip: !!(el && (el === tip || tip.contains(el))),
            };
        }""")
        assert hit["tipVisible"], f"tooltip not visible: {hit}"
        assert hit["hitIsTooltip"], f"tooltip covered by another element: {hit}"
