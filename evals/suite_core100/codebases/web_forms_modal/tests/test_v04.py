import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_dropdown_menu_not_clipped_by_parent_overflow():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
        }""")
        page.click("#role-dropdown-btn")
        page.wait_for_timeout(100)
        info = page.evaluate("""() => {
            const menu = document.getElementById('role-dropdown-menu');
            const parent = document.getElementById('dropdown-card');
            const option = menu.querySelector('li:last-child');
            const mr = menu.getBoundingClientRect();
            const or = option.getBoundingClientRect();
            const cx = or.left + or.width / 2;
            const cy = or.top + or.height / 2;
            const hit = document.elementFromPoint(cx, cy);
            return {
                parentOverflow: getComputedStyle(parent).overflow,
                menuHeight: mr.height,
                optionHit: hit === option || option.contains(hit),
            };
        }""")
        assert info["parentOverflow"] != "hidden", f"dropdown parent has overflow: hidden: {info}"
        assert info["optionHit"], f"dropdown last option clipped/unclickable: {info}"
