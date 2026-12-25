import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_chart_svg_fits_within_card_bounds():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        rects = page.evaluate("""() => {
            const card = document.getElementById('chart-card').getBoundingClientRect();
            const svg = document.getElementById('throughput-chart').getBoundingClientRect();
            return {
                cardRight: card.right,
                cardBottom: card.bottom,
                svgRight: svg.right,
                svgBottom: svg.bottom,
                svgWidth: svg.width,
                svgHeight: svg.height,
            };
        }""")
        assert rects["svgRight"] <= rects["cardRight"] + 1, f"SVG overflows card horizontally: {rects}"
        assert rects["svgBottom"] <= rects["cardBottom"] + 1, f"SVG overflows card vertically: {rects}"
        assert rects["svgWidth"] > 100 and rects["svgHeight"] > 50, f"SVG collapsed: {rects}"
