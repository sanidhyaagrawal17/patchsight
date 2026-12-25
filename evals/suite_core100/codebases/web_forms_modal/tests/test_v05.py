import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_empty_form_submit_shows_validation_without_js_error():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
            document.getElementById('settings-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
        }""")
        page.wait_for_timeout(100)
        visible = page.evaluate("() => document.getElementById('validation-banner').classList.contains('visible')")
        assert not page_errors, f"uncaught JS error on empty submit: {page_errors}"
        assert not console_errors, f"console error on empty submit: {console_errors}"
        assert visible, "validation banner did not become visible on empty submit"
