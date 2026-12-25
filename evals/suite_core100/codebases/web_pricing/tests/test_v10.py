import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_faq_accordion_expands_on_click():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.click("#faq-btn-1")
        page.wait_for_timeout(200)
        info = page.evaluate("""() => {
            const panel = document.getElementById('faq-panel-1');
            return {
                height: panel.getBoundingClientRect().height,
                expanded: document.getElementById('faq-btn-1').getAttribute('aria-expanded'),
            };
        }""")
        assert info["expanded"] == "true", f"FAQ aria-expanded not true: {info}"
        assert info["height"] > 20, f"FAQ panel stuck collapsed: {info}"
