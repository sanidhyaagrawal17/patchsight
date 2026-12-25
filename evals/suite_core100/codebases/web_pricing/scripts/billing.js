(function () {
  const toggleBtn = document.getElementById("billing-toggle");
  const priceEls = document.querySelectorAll(".price[data-monthly]");

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      const current = toggleBtn.getAttribute("data-cycle") || "monthly";
      const next = current === "monthly" ? "annual" : "monthly";
      toggleBtn.setAttribute("data-cycle", next);
      toggleBtn.setAttribute("aria-checked", next === "annual" ? "true" : "false");
      priceEls.forEach(function (el) {
        const nextPrice = el.getAttribute("data-" + next);
        if (nextPrice) {
          el.textContent = nextPrice;
        }
      });
    });
  }

  const infoTrigger = document.getElementById("info-trigger");
  const infoTooltip = document.getElementById("info-tooltip");
  if (infoTrigger && infoTooltip) {
    infoTrigger.addEventListener("click", function () {
      infoTooltip.classList.toggle("visible");
    });
  }

  const faqBtn = document.getElementById("faq-btn-1");
  const faqPanel = document.getElementById("faq-panel-1");
  if (faqBtn && faqPanel) {
    faqBtn.addEventListener("click", function () {
      const expanded = faqPanel.classList.toggle("open");
      faqBtn.setAttribute("aria-expanded", expanded ? "true" : "false");
    });
  }
})();
