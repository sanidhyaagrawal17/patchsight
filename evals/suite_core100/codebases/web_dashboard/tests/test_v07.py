import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_status_filter_click_updates_rows_without_errors():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        assert not page_errors, f"page errors on load: {page_errors}"
        assert not console_errors, f"console errors on load: {console_errors}"
        page.click("#status-filter")
        page.wait_for_timeout(100)
        state = page.evaluate("""() => {
            const btn = document.getElementById('status-filter');
            const rows = Array.from(document.querySelectorAll('#services-tbody tr'));
            const visible = rows.filter(r => getComputedStyle(r).display !== 'none').length;
            return { text: btn.textContent, filter: btn.getAttribute('data-filter'), visible };
        }""")
        assert not page_errors, f"page errors after click: {page_errors}"
        assert not console_errors, f"console errors after click: {console_errors}"
        assert state["filter"] == "healthy", f"filter state did not update: {state}"
        assert state["visible"] == 2, f"expected 2 healthy rows visible, got {state}"
