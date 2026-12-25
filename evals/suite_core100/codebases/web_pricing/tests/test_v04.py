import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_billing_toggle_updates_prices_without_errors():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        page.click("#billing-toggle")
        page.wait_for_timeout(100)
        prices = page.evaluate("""() => ({
            starter: document.getElementById('price-starter').textContent.trim(),
            pro: document.getElementById('price-pro').textContent.trim(),
            enterprise: document.getElementById('price-enterprise').textContent.trim(),
            cycle: document.getElementById('billing-toggle').getAttribute('data-cycle'),
        })""")
        assert not page_errors, f"page errors on toggle: {page_errors}"
        assert not console_errors, f"console errors on toggle: {console_errors}"
        assert prices == {"starter": "$24", "pro": "$79", "enterprise": "$239", "cycle": "annual"}, prices
