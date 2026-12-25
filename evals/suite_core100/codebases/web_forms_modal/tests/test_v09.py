import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_save_button_enables_after_valid_email_input():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.evaluate("""() => {
            document.getElementById('modal-backdrop').classList.remove('open');
            document.getElementById('invite-modal').classList.remove('open');
        }""")
        page.fill("#work-email", "ada@example.org")
        page.wait_for_timeout(100)
        disabled = page.evaluate("() => document.getElementById('save-settings-btn').disabled")
        assert not disabled, "save button stuck disabled after entering valid email"
