import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_sticky_footer_does_not_cover_last_form_input():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
            window.scrollTo(0, document.body.scrollHeight);
        }""")
        page.wait_for_timeout(100)
        rects = page.evaluate("""() => {
            const input = document.getElementById('webhook-url').getBoundingClientRect();
            const footer = document.getElementById('sticky-footer').getBoundingClientRect();
            return { inputBottom: input.bottom, footerTop: footer.top };
        }""")
        assert rects["inputBottom"] <= rects["footerTop"] + 1, f"sticky footer covers last input: {rects}"
