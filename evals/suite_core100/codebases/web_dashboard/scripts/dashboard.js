(function () {
  const appShell = document.getElementById("app-shell");
  const sidebarToggle = document.getElementById("sidebar-toggle");
  if (sidebarToggle && appShell) {
    sidebarToggle.addEventListener("click", function () {
      appShell.classList.toggle("sidebar-collapsed");
    });
  }

  const filterModes = ["all", "healthy", "degraded"];
  let filterIdx = 0;

  const statusEl = document.getElementById("status-filter");
  const tbody = document.getElementById("services-tbody");

  statusEl.addEventListener("click", function () {
    filterIdx = (filterIdx + 1) % filterModes.length;
    const mode = filterModes[filterIdx];
    statusEl.setAttribute("data-filter", mode);
    statusEl.textContent = "Filter: " + mode.charAt(0).toUpperCase() + mode.slice(1);
    if (tbody) {
      const rows = tbody.querySelectorAll("tr");
      rows.forEach(function (row) {
        const st = row.getAttribute("data-status");
        row.style.display = mode === "all" || st === mode ? "" : "none";
      });
    }
  });
})();
