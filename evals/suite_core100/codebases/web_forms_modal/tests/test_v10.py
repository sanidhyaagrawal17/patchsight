import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_mobile_form_inputs_do_not_collide():
    with open_page((390, 844)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
        }""")
        info = page.evaluate("""() => {
            const a = document.getElementById('first-name').getBoundingClientRect();
            const b = document.getElementById('last-name').getBoundingClientRect();
            const ox = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
            const oy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
            return { overlapArea: ox * oy, first: a.toJSON(), second: b.toJSON(), scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth };
        }""")
        assert info["overlapArea"] == 0, f"form inputs collide at 390px: {info}"
        assert info["scrollW"] <= info["clientW"] + 1, f"horizontal overflow at 390px: {info}"
