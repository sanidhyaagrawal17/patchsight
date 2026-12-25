import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_topbar_does_not_overlap_first_kpi_card():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        rects = page.evaluate("""() => {
            const topbar = document.getElementById('topbar').getBoundingClientRect();
            const card = document.getElementById('kpi-card-1').getBoundingClientRect();
            return { topbarBottom: topbar.bottom, cardTop: card.top };
        }""")
        assert rects["topbarBottom"] <= rects["cardTop"], f"topbar overlaps first KPI card: {rects}"
