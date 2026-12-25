import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_validation_banner_does_not_overlap_save_button():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
            document.getElementById('validation-banner').classList.add('visible');
        }""")
        page.wait_for_timeout(100)
        area = page.evaluate("""() => {
            const a = document.getElementById('validation-banner').getBoundingClientRect();
            const b = document.getElementById('save-settings-btn').getBoundingClientRect();
            const ox = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
            const oy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
            return { overlapArea: ox * oy, banner: a.toJSON(), button: b.toJSON() };
        }""")
        assert area["overlapArea"] == 0, f"validation banner overlaps submit button: {area}"
