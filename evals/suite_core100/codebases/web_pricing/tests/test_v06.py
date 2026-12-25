import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vis import open_page


def test_enterprise_cta_button_visible():
    with open_page((1280, 720)) as (page, console_errors, page_errors):
        info = page.evaluate("""() => {
            const btn = document.getElementById('cta-enterprise');
            const st = getComputedStyle(btn);
            const r = btn.getBoundingClientRect();
            return { opacity: parseFloat(st.opacity), visibility: st.visibility, display: st.display, height: r.height };
        }""")
        assert info["opacity"] >= 0.9, f"Enterprise CTA hidden/translucent: {info}"
        assert info["visibility"] == "visible" and info["display"] != "none" and info["height"] > 20, info
