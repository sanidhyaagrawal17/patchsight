import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_popular_ribbon_does_not_overlap_pro_title():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        area = page.evaluate("""() => {
            const a = document.getElementById('popular-ribbon').getBoundingClientRect();
            const b = document.getElementById('pro-title').getBoundingClientRect();
            const ox = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
            const oy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
            return { overlapArea: ox * oy, ribbon: a.toJSON(), title: b.toJSON() };
        }""")
        assert area["overlapArea"] == 0, f"Popular ribbon overlaps Pro title: {area}"
