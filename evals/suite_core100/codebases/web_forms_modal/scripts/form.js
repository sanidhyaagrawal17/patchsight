(function () {
  const openBtn = document.getElementById("open-modal-btn");
  const closeBtn = document.getElementById("modal-close-btn");
  const backdrop = document.getElementById("modal-backdrop");
  const modal = document.getElementById("invite-modal");
  const modalSubmit = document.getElementById("modal-submit-btn");

  function setModalOpen(open) {
    if (!backdrop || !modal) return;
    backdrop.classList.toggle("open", open);
    modal.classList.toggle("open", open);
    backdrop.setAttribute("aria-hidden", open ? "false" : "true");
  }

  if (openBtn) openBtn.addEventListener("click", () => setModalOpen(true));
  if (closeBtn) closeBtn.addEventListener("click", () => setModalOpen(false));
  if (backdrop) backdrop.addEventListener("click", () => setModalOpen(false));

  const toast = document.getElementById("toast");
  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("visible");
  }

  if (modalSubmit) {
    modalSubmit.addEventListener("click", () => {
      showToast("Invitation sent successfully!");
      setModalOpen(false);
    });
  }

  const dropBtn = document.getElementById("role-dropdown-btn");
  const dropMenu = document.getElementById("role-dropdown-menu");
  if (dropBtn && dropMenu) {
    dropBtn.addEventListener("click", () => {
      const open = dropMenu.classList.toggle("open");
      dropBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    dropMenu.querySelectorAll("li").forEach((item) => {
      item.addEventListener("click", () => {
        dropBtn.textContent = item.getAttribute("data-role") + " ▾";
        dropMenu.classList.remove("open");
        dropBtn.setAttribute("aria-expanded", "false");
      });
    });
  }

  const emailInput = document.getElementById("work-email");
  const saveBtn = document.getElementById("save-settings-btn");
  const banner = document.getElementById("validation-banner");

  function updateSaveState() {
    if (!emailInput || !saveBtn) return;
    const valid = emailInput.value.trim().includes("@");
    saveBtn.disabled = !valid;
    if (banner && valid) {
      banner.classList.remove("visible");
    }
  }

  if (emailInput) {
    emailInput.addEventListener("input", updateSaveState);
  }

  const form = document.getElementById("settings-form");
  function handleFormSubmit() {
    const val = emailInput ? emailInput.value.trim() : "";
    if (!val || !val.includes("@")) {
      if (banner) {
        banner.textContent = "Please enter a valid work email before saving.";
        banner.classList.add("visible");
      }
      return;
    }
    if (banner) banner.classList.remove("visible");
    showToast("Settings saved successfully for production workspace!");
  }

  if (saveBtn) {
    saveBtn.addEventListener("click", handleFormSubmit);
  }
  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      handleFormSubmit();
    });
  }
})();
