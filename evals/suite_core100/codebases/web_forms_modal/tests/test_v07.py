import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_custom_checkbox_box_is_visible():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
        }""")
        box = page.evaluate("""() => {
            const el = document.getElementById('custom-check-box');
            const r = el.getBoundingClientRect();
            const st = getComputedStyle(el);
            return { width: r.width, height: r.height, display: st.display, opacity: parseFloat(st.opacity) };
        }""")
        assert box["width"] >= 14 and box["height"] >= 14, f"custom checkbox invisible/collapsed: {box}"
        assert box["display"] != "none" and box["opacity"] > 0.5, f"custom checkbox hidden: {box}"
