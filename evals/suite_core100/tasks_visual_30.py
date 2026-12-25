"""30 real headless Chromium Playwright visual/UI regression benchmark tasks."""

from evals.schema import EvalTask

TASKS_VISUAL_30: list[EvalTask] = [
    # ------------------------------------------------------------------
    # web_dashboard (10 tasks: vis-dash-01 .. vis-dash-10)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="vis-dash-01",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/layout.css": [
                (
                    ".main-content {\n  min-width: 0;\n  padding: 20px;",
                    ".main-content {\n  min-width: auto;\n  padding: 20px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v01.py",
        problem_statement="Wide log line inside <pre> forces the CSS Grid main pane wider than the 1280px viewport, causing horizontal overflow.",
        target_files=["styles/layout.css"],
        visual_entry="index.html",
        visual_spec="At 1280x720, the dashboard fits horizontally with zero document scrollbar; the log <pre> scrolls internally within its card.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-02",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/layout.css": [
                (
                    "  padding: 16px 12px;\n  min-height: 100vh;\n  display: flex;",
                    "  padding: 0 12px;\n  height: 0;\n  overflow: hidden;\n  display: flex;",
                )
            ]
        },
        test_command="pytest -q tests/test_v02.py",
        problem_statement="The left navigation sidebar collapses to 0px height instead of spanning the viewport height.",
        target_files=["styles/layout.css"],
        visual_entry="index.html",
        visual_spec="Left dark sidebar spans the full viewport height (720px+) cleanly with brand logo and navigation links visible.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-03",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/layout.css": [
                (
                    "  padding: 20px;\n  padding-top: 76px;",
                    "  padding: 20px;\n  padding-top: 8px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v03.py",
        problem_statement="The fixed topbar overlaps and obscures the top of the first KPI card row.",
        target_files=["styles/layout.css"],
        visual_entry="index.html",
        visual_spec="Topbar sits above the main content with clear vertical breathing room so the entire first KPI card row is unobstructed.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-04",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/components.css": [
                (
                    ".chart-svg {\n  width: 100%;\n  height: 180px;\n  display: block;\n}",
                    ".chart-svg {\n  width: 1400px;\n  height: 320px;\n  display: block;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v04.py",
        problem_statement="Throughput trend SVG chart overflows outside its parent card container bounds.",
        target_files=["styles/components.css"],
        visual_entry="index.html",
        visual_spec="The throughput SVG line chart scales cleanly to fit inside the card width and 180px height without clipping.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-05",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/components.css": [
                (
                    ".kpi-label {\n  font-size: 13px;\n  color: #e4e4e7;",
                    ".kpi-label {\n  font-size: 13px;\n  color: #111111;",
                )
            ]
        },
        test_command="pytest -q tests/test_v05.py",
        problem_statement="KPI card labels in dark mode are rendered with #111111 text on #18181b background, making them unreadable.",
        target_files=["styles/components.css"],
        visual_entry="index.html",
        visual_spec="KPI card labels have crisp light-gray contrast (>= 4.5:1 WCAG AA) against the dark #18181b card surface.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-06",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/components.css": [
                (
                    ".table-wrap {\n  width: 100%;\n  overflow-x: auto;\n}\n\n.data-table {\n  width: 100%;",
                    ".table-wrap {\n  width: 100%;\n  overflow: visible;\n}\n\n.data-table {\n  min-width: 1650px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v06.py",
        problem_statement="The Services table action button ('Inspect') is pushed off the right edge of the 1280px viewport.",
        target_files=["styles/components.css"],
        visual_entry="index.html",
        visual_spec="All columns including the right-aligned 'Inspect' action button are completely visible within the 1280px viewport.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-07",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_dashboard",
        bug_mutations={
            "scripts/dashboard.js": [
                (
                    'const statusEl = document.getElementById("status-filter");',
                    'const statusEl = document.getElementById("status-filter-missing");',
                )
            ]
        },
        test_command="pytest -q tests/test_v07.py",
        problem_statement="Clicking the status filter button fails to filter rows and throws a runtime TypeError due to a mismatched element ID.",
        target_files=["scripts/dashboard.js"],
        visual_entry="index.html",
        visual_spec="Clicking 'Filter: All' cycles to 'Filter: Healthy' and hides degraded rows with zero console or page errors.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-08",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_dashboard",
        bug_mutations={
            "index.html": [
                (
                    'src="assets/logo.svg"',
                    'src="assets/missing-logo.svg"',
                )
            ]
        },
        test_command="pytest -q tests/test_v08.py",
        problem_statement="Brand logo image in the sidebar shows a broken image icon because its asset path is incorrect.",
        target_files=["index.html"],
        visual_entry="index.html",
        visual_spec="The PulseOps SVG logo icon renders cleanly next to the brand name with naturalWidth > 0.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-dash-09",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/layout.css": [
                (
                    "  .env-badge {\n    max-width: 100%;\n    white-space: normal;\n  }",
                    "  .env-badge {\n    min-width: 480px;\n    white-space: nowrap;\n  }",
                )
            ]
        },
        test_command="pytest -q tests/test_v09.py",
        problem_statement="On a 390px mobile viewport, the environment status badge in the topbar overflows past the right edge of the screen.",
        target_files=["styles/layout.css"],
        visual_entry="index.html",
        visual_spec="At 390x844 mobile width, the header environment badge wraps or constrains cleanly inside the viewport with zero horizontal overflow.",
        viewport=(390, 844),
    ),
    EvalTask(
        task_id="vis-dash-10",
        category="visual_ui",
        difficulty="hard",
        codebase_dir="web_dashboard",
        bug_mutations={
            "styles/layout.css": [
                (
                    ".app-shell.sidebar-collapsed {\n  grid-template-columns: 64px 1fr;\n}",
                    ".app-shell.sidebar-collapsed {\n  grid-template-columns: 240px 1fr;\n}",
                ),
                (
                    ".app-shell.sidebar-collapsed .topbar {\n  left: 64px;\n}",
                    ".app-shell.sidebar-collapsed .topbar {\n  left: 180px;\n}",
                ),
            ]
        },
        test_command="pytest -q tests/test_v10.py",
        problem_statement="After toggling the sidebar collapse button, the main content pane and fixed topbar stay misaligned instead of snapping flush to the collapsed 64px sidebar.",
        target_files=["styles/layout.css"],
        visual_entry="index.html",
        visual_spec="When sidebar is collapsed, main content and topbar align flush against the right edge of the 64px sidebar with no gap or overlap.",
        viewport=(1280, 720),
    ),
    # ------------------------------------------------------------------
    # web_pricing (10 tasks: vis-pricing-01 .. vis-pricing-10)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="vis-pricing-01",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/grid.css": [
                (
                    "grid-template-columns: repeat(3, minmax(0, 1fr));",
                    "grid-template-columns: repeat(3, 480px);",
                )
            ]
        },
        test_command="pytest -q tests/test_v01.py",
        problem_statement="Fixed 480px column tracks cause the 3-column pricing grid to overflow horizontally past the 1280px viewport.",
        target_files=["styles/grid.css"],
        visual_entry="index.html",
        visual_spec="All three pricing cards fit cleanly side-by-side inside the 1280px viewport with zero horizontal overflow.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-02",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    ".plan-card {\n  background: #ffffff;\n  border: 1px solid #cbd5e1;\n  border-radius: 14px;\n  padding: 24px;\n  display: flex;\n  flex-direction: column;\n  justify-content: space-between;\n  position: relative;\n  min-height: 390px;",
                    ".plan-card {\n  background: #ffffff;\n  border: 1px solid #cbd5e1;\n  border-radius: 14px;\n  padding: 24px;\n  display: flex;\n  flex-direction: column;\n  justify-content: space-between;\n  position: relative;\n  height: 290px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v02.py",
        problem_statement="A rigid 290px height on .plan-card clips/pushes the Pro card CTA button outside the bottom border of the card.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="Every plan card expands to enclose its full feature list and bottom CTA button inside the card border.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-03",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    ".popular-ribbon {\n  display: inline-block;",
                    ".popular-ribbon {\n  position: absolute;\n  top: 26px;\n  left: 22px;\n  display: inline-block;",
                )
            ]
        },
        test_command="pytest -q tests/test_v03.py",
        problem_statement="The 'Popular' ribbon badge is absolutely positioned directly over the 'Pro' card heading text.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="The 'Popular' pill sits neatly above or opposite the 'Pro' title with zero bounding-box overlap.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-04",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_pricing",
        bug_mutations={
            "scripts/billing.js": [
                (
                    "const nextPrice = el.getAttribute(\"data-\" + next);",
                    "const nextPrice = el.dataset.missingMethod(next);",
                )
            ]
        },
        test_command="pytest -q tests/test_v04.py",
        problem_statement="Toggling Monthly/Annual billing throws a runtime TypeError and leaves all plan prices stuck at monthly rates.",
        target_files=["scripts/billing.js"],
        visual_entry="index.html",
        visual_spec="Clicking the billing switch updates prices to $24, $79, and $239 with zero JS console or page errors.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-05",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/grid.css": [
                (
                    "  .compare-table {\n    width: 100%;\n    table-layout: fixed;\n  }",
                    "  .compare-table {\n    min-width: 720px;\n  }",
                )
            ]
        },
        test_command="pytest -q tests/test_v05.py",
        problem_statement="On mobile 390px screens, the feature comparison table forces horizontal overflow wider than the viewport.",
        target_files=["styles/grid.css"],
        visual_entry="index.html",
        visual_spec="At 390x844, the feature comparison table fits cleanly inside the viewport with zero horizontal overflow.",
        viewport=(390, 844),
    ),
    EvalTask(
        task_id="vis-pricing-06",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    "#cta-enterprise {\n  opacity: 1;\n}",
                    "#cta-enterprise {\n  opacity: 0;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v06.py",
        problem_statement="The Enterprise 'Contact Sales' CTA button is invisible because its computed opacity is 0.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="The Enterprise 'Contact Sales' button is fully opaque and clearly readable at the bottom of the Enterprise card.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-07",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    "  display: flex;\n  flex-direction: column;\n  justify-content: space-between;\n  position: relative;\n  min-height: 390px;",
                    "  display: flex;\n  flex-direction: column;\n  justify-content: flex-start;\n  position: relative;\n  min-height: 390px;",
                ),
                (
                    ".card-top {\n  flex: 1 1 auto;\n}",
                    ".card-top {\n  flex: 0 0 auto;\n}",
                ),
                (
                    "  border: 1px solid #cbd5e1;\n  margin-top: auto;",
                    "  border: 1px solid #cbd5e1;\n  margin-top: 8px;",
                ),
            ]
        },
        test_command="pytest -q tests/test_v07.py",
        problem_statement="CTA buttons across the Starter, Pro, and Enterprise cards are vertically misaligned because cards don't push CTAs to the bottom.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="All three CTA buttons sit aligned along the exact same horizontal baseline at the bottom of the pricing cards.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-08",
        category="visual_ui",
        difficulty="hard",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    ".plan-card:has(.info-tooltip.visible) {\n  z-index: 50;\n}",
                    ".plan-card:has(.info-tooltip.visible) {\n  z-index: 0;\n}",
                ),
                (
                    "  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.25);\n  z-index: 100;",
                    "  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.25);\n  z-index: -1;",
                ),
            ]
        },
        test_command="pytest -q tests/test_v08.py",
        problem_statement="The Starter plan retention info tooltip renders behind the adjacent Pro pricing card, blocking visibility and hit-testing.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="When the '?' button is clicked, the dark info tooltip floats cleanly on top of the neighboring Pro card.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-09",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/cards.css": [
                (
                    ".promo-badge {\n  display: inline-block;\n  background: #e0f2fe;\n  color: #0369a1;",
                    ".promo-badge {\n  display: inline-block;\n  background: #e0f2fe;\n  color: #bae6fd;",
                )
            ]
        },
        test_command="pytest -q tests/test_v09.py",
        problem_statement="The promotional savings pill badge uses pale blue text on a pale blue background, failing WCAG AA contrast.",
        target_files=["styles/cards.css"],
        visual_entry="index.html",
        visual_spec="The 'Save 20% with annual billing' pill badge has crisp dark-blue text on light-blue background (>= 4.5:1 contrast).",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-pricing-10",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_pricing",
        bug_mutations={
            "styles/grid.css": [
                (
                    ".faq-panel.open {\n  max-height: 240px;\n  padding: 0 16px 16px;\n}",
                    ".faq-panel.open {\n  max-height: 0;\n  padding: 0 16px;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v10.py",
        problem_statement="Clicking the FAQ accordion question sets aria-expanded=true, but the answer panel remains stuck at 0px height.",
        target_files=["styles/grid.css"],
        visual_entry="index.html",
        visual_spec="Clicking the FAQ button smoothly expands the answer panel to reveal the full paragraph text.",
        viewport=(1280, 720),
    ),
    # ------------------------------------------------------------------
    # web_forms_modal (10 tasks: vis-forms-01 .. vis-forms-10)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="vis-forms-01",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/modal.css": [
                (
                    ".modal-backdrop {\n  display: none;\n  position: fixed;\n  inset: 0;\n  background: rgba(15, 23, 42, 0.55);\n  z-index: 100;\n}",
                    ".modal-backdrop {\n  display: none;\n  position: fixed;\n  inset: 0;\n  background: rgba(15, 23, 42, 0.55);\n  z-index: 300;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v01.py",
        problem_statement="The modal backdrop has a higher z-index than the modal dialog, intercepting pointer events and blocking clicks on 'Send Invite'.",
        target_files=["styles/modal.css"],
        visual_entry="index.html",
        visual_spec="The invite modal dialog floats clearly above its dimmed backdrop and the 'Send Invite' button is directly clickable.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-02",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/modal.css": [
                (
                    ".modal-close {\n  position: relative;\n  right: 0;",
                    ".modal-close {\n  position: fixed;\n  right: -120px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v02.py",
        problem_statement="On a 390px mobile screen, the modal close ('x') button is positioned outside the right edge of the viewport.",
        target_files=["styles/modal.css"],
        visual_entry="index.html",
        visual_spec="The modal close button sits cleanly inside the top-right corner of the modal header within the 390px viewport.",
        viewport=(390, 844),
    ),
    EvalTask(
        task_id="vis-forms-03",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    ".validation-banner.visible {\n  display: block;\n}",
                    ".validation-banner.visible {\n  display: block;\n  position: fixed;\n  bottom: 14px;\n  right: 16px;\n  width: 260px;\n  z-index: 150;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v03.py",
        problem_statement="When visible, the validation error banner overlaps on top of the 'Save Settings' button in the sticky footer.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="The red validation error banner displays cleanly inline inside the form card without overlapping the 'Save Settings' button.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-04",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    ".dropdown-section {\n  position: relative;\n  overflow: visible;\n}",
                    ".dropdown-section {\n  position: relative;\n  overflow: hidden;\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v04.py",
        problem_statement="The Default Role dropdown menu is clipped by its parent container's overflow: hidden, hiding the 'Viewer' option.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="Opening the role dropdown shows all three options (Admin, Editor, Viewer) fully visible and clickable.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-05",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "scripts/form.js": [
                (
                    'if (!val || !val.includes("@")) {',
                    'if (!missingValRef || !val.includes("@")) {',
                )
            ]
        },
        test_command="pytest -q tests/test_v05.py",
        problem_statement="Submitting the settings form with an empty email throws an uncaught ReferenceError instead of displaying the validation banner.",
        target_files=["scripts/form.js"],
        visual_entry="index.html",
        visual_spec="Submitting an empty form cleanly shows the validation error banner with zero JS console or page errors.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-06",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    ".container {\n  max-width: 760px;\n  margin: 0 auto;\n  padding: 28px 20px 104px;\n}",
                    ".container {\n  max-width: 760px;\n  margin: 0 auto;\n  padding: 28px 20px 0;\n}",
                ),
                (
                    ".sticky-footer {\n  position: fixed;\n  bottom: 0;\n  left: 0;\n  right: 0;\n  height: 64px;",
                    ".sticky-footer {\n  position: fixed;\n  bottom: 0;\n  left: 0;\n  right: 0;\n  height: 320px;",
                ),
            ]
        },
        test_command="pytest -q tests/test_v06.py",
        problem_statement="The fixed bottom footer covers the last form input ('Notification Webhook URL') even when scrolled to the bottom.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="Scrolling to the bottom leaves clear space above the sticky footer so the last input field is completely visible.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-07",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    ".custom-check-box {\n  display: inline-block;\n  width: 18px;\n  height: 18px;",
                    ".custom-check-box {\n  display: inline-block;\n  width: 0;\n  height: 0;",
                )
            ]
        },
        test_command="pytest -q tests/test_v07.py",
        problem_statement="The custom security policy checkbox box has width: 0 and height: 0, rendering completely invisible next to its label.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="An 18x18px bordered checkbox square renders cleanly to the left of the security policy label text.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-08",
        category="visual_ui",
        difficulty="medium",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    ".toast {\n  display: none;\n  position: fixed;\n  top: 16px;\n  right: 16px;\n  max-width: calc(100vw - 32px);",
                    ".toast {\n  display: none;\n  position: fixed;\n  top: 16px;\n  right: -120px;\n  width: 440px;",
                )
            ]
        },
        test_command="pytest -q tests/test_v08.py",
        problem_statement="On mobile 390px screens, the success toast notification overflows beyond the right edge of the viewport.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="At 390x844, the green success toast fits cleanly within the viewport with 16px margin on both sides.",
        viewport=(390, 844),
    ),
    EvalTask(
        task_id="vis-forms-09",
        category="visual_ui",
        difficulty="easy",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "scripts/form.js": [
                (
                    "    saveBtn.disabled = !valid;",
                    "    saveBtn.disabled = true;",
                )
            ]
        },
        test_command="pytest -q tests/test_v09.py",
        problem_statement="The 'Save Settings' button remains permanently disabled even after entering a valid email address.",
        target_files=["scripts/form.js"],
        visual_entry="index.html",
        visual_spec="Entering 'ada@example.org' immediately enables the 'Save Settings' button so the user can click it.",
        viewport=(1280, 720),
    ),
    EvalTask(
        task_id="vis-forms-10",
        category="visual_ui",
        difficulty="hard",
        codebase_dir="web_forms_modal",
        bug_mutations={
            "styles/forms.css": [
                (
                    "@media (max-width: 600px) {\n  .form-grid {\n    grid-template-columns: 1fr;\n  }\n}",
                    "@media (max-width: 600px) {\n  .form-grid {\n    grid-template-columns: 80px 80px;\n    gap: 0;\n  }\n  .form-grid .field input[type=\"text\"] {\n    width: 220px;\n  }\n}",
                )
            ]
        },
        test_command="pytest -q tests/test_v10.py",
        problem_statement="At 390px mobile width, First Name and Last Name inputs stay in two cramped columns and collide horizontally.",
        target_files=["styles/forms.css"],
        visual_entry="index.html",
        visual_spec="At 390x844, First Name and Last Name stack cleanly in a single column with zero overlap or horizontal overflow.",
        viewport=(390, 844),
    ),
]
