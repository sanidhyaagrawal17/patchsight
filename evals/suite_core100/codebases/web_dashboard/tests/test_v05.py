import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def _lum(rgb_str: str) -> float:
    nums = [int(x) for x in re.findall(r"\d+", rgb_str)[:3]]
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(nums[0]) + 0.7152 * ch(nums[1]) + 0.0722 * ch(nums[2])


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = sorted([_lum(fg), _lum(bg)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_dark_mode_kpi_label_contrast():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        colors = page.evaluate("""() => {
            const label = document.querySelector('#kpi-card-1 .kpi-label');
            const card = document.getElementById('kpi-card-1');
            return {
                fg: getComputedStyle(label).color,
                bg: getComputedStyle(card).backgroundColor,
            };
        }""")
        ratio = _contrast(colors["fg"], colors["bg"])
        assert ratio >= 4.5, f"KPI label contrast ratio too low ({ratio:.2f}): {colors}"
