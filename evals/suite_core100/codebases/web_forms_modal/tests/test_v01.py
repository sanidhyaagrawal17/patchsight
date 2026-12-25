import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_modal_submit_button_clickable_above_backdrop():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        hit = page.evaluate("""() => {
            const btn = document.getElementById('modal-submit-btn');
            const r = btn.getBoundingClientRect();
            const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return { hitId: el ? el.id : null, isSubmit: el === btn || btn.contains(el) };
        }""")
        assert hit["isSubmit"], f"modal submit button blocked by backdrop/overlay: {hit}"
