(() => {
  "use strict";

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  const state = {
    branches: {},
    branchOrder: [],
    activeBranchId: null,
    sandboxBackend: null,
    report: null,
    abortController: null,
    demos: [],
  };

  const els = {
    healthBadge: document.getElementById("healthBadge"),
    telModel: document.getElementById("telModel"),
    telTokens: document.getElementById("telTokens"),
    telCached: document.getElementById("telCached"),
    telCost: document.getElementById("telCost"),
    telDuration: document.getElementById("telDuration"),
    telStatus: document.getElementById("telStatus"),
    presetRow: document.getElementById("presetRow"),
    repairForm: document.getElementById("repairForm"),
    repoPath: document.getElementById("repoPath"),
    testCommand: document.getElementById("testCommand"),
    problemStatement: document.getElementById("problemStatement"),
    previewUrl: document.getElementById("previewUrl"),
    visualSpec: document.getElementById("visualSpec"),
    providerSelect: document.getElementById("providerSelect"),
    modelSelect: document.getElementById("modelSelect"),
    enableBranching: document.getElementById("enableBranching"),
    enableTavily: document.getElementById("enableTavily"),
    enableVision: document.getElementById("enableVision"),
    runBtn: document.getElementById("runBtn"),
    stopBtn: document.getElementById("stopBtn"),
    branchTabs: document.getElementById("branchTabs"),
    errorBanner: document.getElementById("errorBanner"),
    turnCount: document.getElementById("turnCount"),
    timeline: document.getElementById("timeline"),
    visualVerdictBadge: document.getElementById("visualVerdictBadge"),
    domMetrics: document.getElementById("domMetrics"),
    visualSummary: document.getElementById("visualSummary"),
    beforeShot: document.getElementById("beforeShot"),
    afterShot: document.getElementById("afterShot"),
    diffViewer: document.getElementById("diffViewer"),
    copyDiffBtn: document.getElementById("copyDiffBtn"),
    downloadJsonBtn: document.getElementById("downloadJsonBtn"),
  };

  const PROVIDER_DEFAULT_MODELS = {
    nebius: "nvidia/Nemotron-3.5-Super-VL",
    ollama: "qwen2.5-coder:7b",
    openrouter: "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    openai_compat: "nvidia/Nemotron-3.5-Super-VL",
  };

  function setStatusBadge(el, label, variant) {
    el.textContent = label;
    el.className = `badge badge-${variant}`;
  }

  function syncTopbarModel() {
    if (els.telModel && els.modelSelect) {
      els.telModel.textContent = els.modelSelect.value || "-";
    }
  }

  function ensureBranch(branchId, strategy = "") {
    if (!state.branches[branchId]) {
      state.branches[branchId] = {
        branch_id: branchId,
        strategy,
        status: "running",
        verified: null,
        turns: [],
        visuals: { before: null, after: null },
        verification: null,
        patch_diff: "",
        usage: null,
        sandbox_backend: state.sandboxBackend || null,
      };
      state.branchOrder.push(branchId);
      if (!state.activeBranchId) {
        state.activeBranchId = branchId;
      }
    } else if (strategy && !state.branches[branchId].strategy) {
      state.branches[branchId].strategy = strategy;
    }
    return state.branches[branchId];
  }

  function resetRunState() {
    state.branches = {};
    state.branchOrder = [];
    state.activeBranchId = null;
    state.sandboxBackend = null;
    state.report = null;
    els.errorBanner.classList.add("hidden");
    els.errorBanner.textContent = "";
    els.copyDiffBtn.disabled = true;
    els.downloadJsonBtn.disabled = true;
    els.diffViewer.innerHTML = `<span class="muted">Waiting for patch...</span>`;
    els.timeline.innerHTML = `<p class="empty-state">Running agent...</p>`;
    els.turnCount.textContent = "0 turns";
    els.domMetrics.innerHTML = "";
    els.visualSummary.textContent = "";
    setStatusBadge(els.visualVerdictBadge, "no capture", "neutral");
    els.beforeShot.innerHTML = "No before screenshot";
    els.afterShot.innerHTML = "No after screenshot";
    els.branchTabs.innerHTML = "";
    els.telTokens.textContent = "0";
    els.telCached.textContent = "0";
    els.telCost.textContent = "$0.000000";
    els.telDuration.textContent = "0.0s";
    setStatusBadge(els.telStatus, "running", "warn");
  }

  function renderBranchTabs() {
    if (state.branchOrder.length === 0) {
      els.branchTabs.innerHTML = "";
      return;
    }
    els.branchTabs.innerHTML = state.branchOrder
      .map((id) => {
        const b = state.branches[id];
        const activeClass = id === state.activeBranchId ? "active" : "";
        let badge = `<span class="badge badge-warn">run</span>`;
        if (b.verified === true) badge = `<span class="badge badge-pass">pass</span>`;
        else if (b.verified === false) badge = `<span class="badge badge-fail">fail</span>`;
        return `<button type="button" class="branch-tab ${activeClass}" data-branch="${escapeHtml(id)}">
          <span>${escapeHtml(id)}</span>${badge}
        </button>`;
      })
      .join("");

    els.branchTabs.querySelectorAll("[data-branch]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeBranchId = btn.getAttribute("data-branch");
        renderBranchTabs();
        renderActiveBranch();
      });
    });
  }

  function renderTimeline(branch) {
    const turns = branch ? branch.turns : [];
    const backendLabel = (branch && branch.sandbox_backend) || state.sandboxBackend || "";
    const backendSuffix = backendLabel ? ` · ${backendLabel}` : "";
    els.turnCount.textContent = `${turns.length} turn${turns.length === 1 ? "" : "s"}${backendSuffix}`;
    if (turns.length === 0) {
      els.timeline.innerHTML = `<p class="empty-state">No turns recorded for this branch yet.</p>`;
      return;
    }

    els.timeline.innerHTML = turns
      .map((turn) => {
        const calls = Array.isArray(turn.tool_calls) ? turn.tool_calls : [];
        const callsHtml = calls
          .map((call) => {
            const okBadge = call.ok
              ? `<span class="badge badge-pass">ok</span>`
              : `<span class="badge badge-fail">err</span>`;
            const argsText = JSON.stringify(call.arguments ?? {});
            const argsPreview = argsText.length > 90 ? `${argsText.slice(0, 90)}...` : argsText;
            const dur = Number(call.duration_ms ?? 0).toFixed(0);
            return `<details class="tool-call">
              <summary>
                <span class="tool-name">${escapeHtml(call.name)}</span>
                ${okBadge}
                <span class="muted">${escapeHtml(dur)}ms</span>
                <span class="tool-args">${escapeHtml(argsPreview)}</span>
              </summary>
              <pre class="tool-output">${escapeHtml(call.output_preview || "")}</pre>
            </details>`;
          })
          .join("");

        const thoughtHtml = turn.thought
          ? `<p class="turn-thought">${escapeHtml(turn.thought)}</p>`
          : "";
        const latency = Number(turn.latency_ms ?? 0).toFixed(0);
        return `<article class="turn-card">
          <div class="turn-meta">
            <span>Turn #${escapeHtml(turn.turn_index)} · ${escapeHtml(turn.model || "")}</span>
            <span>${escapeHtml(latency)}ms</span>
          </div>
          ${thoughtHtml}
          ${callsHtml}
        </article>`;
      })
      .join("");
  }

  function renderScreenshot(container, payload, fallbackLabel, altText) {
    if (!payload || !payload.screenshot_b64) {
      container.innerHTML = escapeHtml(fallbackLabel);
      return;
    }
    const cleanB64 = String(payload.screenshot_b64).replace(/[^A-Za-z0-9+/=]/g, "");
    container.innerHTML = `<img src="data:image/png;base64,${cleanB64}" alt="${escapeHtml(altText || fallbackLabel)}" />`;
  }

  function renderVisualEvidence(branch) {
    const before = branch ? branch.visuals.before : null;
    const after = branch ? branch.visuals.after : null;
    const verification = branch ? branch.verification : null;

    renderScreenshot(els.beforeShot, before, "No before screenshot", "Before repair screenshot");
    renderScreenshot(els.afterShot, after, "No after screenshot", "After repair screenshot");

    const active = after || before;
    const pills = [];
    if (active) {
      const consoleErrs = Array.isArray(active.console_errors) ? active.console_errors.length : 0;
      pills.push(
        `<span class="badge ${consoleErrs === 0 ? "badge-pass" : "badge-fail"}">Console errors: ${escapeHtml(consoleErrs)}</span>`
      );
      if (active.dom_metrics && typeof active.dom_metrics === "object") {
        const formatDomMetricValue = (v) => {
          if (Array.isArray(v)) return String(v.length);
          if (v !== null && typeof v === "object") return JSON.stringify(v);
          return String(v);
        };
        Object.entries(active.dom_metrics).forEach(([k, v]) => {
          pills.push(`<span class="badge badge-cyan">${escapeHtml(k)}: ${escapeHtml(formatDomMetricValue(v))}</span>`);
        });
      }
    }
    els.domMetrics.innerHTML = pills.join("");

    if (verification) {
      setStatusBadge(
        els.visualVerdictBadge,
        verification.passed ? "visual pass" : "visual fail",
        verification.passed ? "pass" : "fail"
      );
      const defects = Array.isArray(verification.defects_found) && verification.defects_found.length
        ? `\nDefects: ${verification.defects_found.join("; ")}`
        : "";
      els.visualSummary.textContent = `${verification.model_used || "Nemotron-3.5-Super-VL"}: ${verification.summary || ""}${defects}`;
    } else if (active) {
      setStatusBadge(els.visualVerdictBadge, "captured", "cyan");
      els.visualSummary.textContent = "Awaiting visual verification verdict...";
    } else {
      setStatusBadge(els.visualVerdictBadge, "no capture", "neutral");
      els.visualSummary.textContent = "";
    }
  }

  function renderDiff(diffText) {
    if (!diffText || !diffText.trim()) {
      els.diffViewer.innerHTML = `<span class="muted">No patch generated yet.</span>`;
      els.copyDiffBtn.disabled = true;
      return;
    }
    const lines = diffText.split("\n").map((line) => {
      let cls = "diff-line";
      if (line.startsWith("+++") || line.startsWith("---")) cls += " diff-meta";
      else if (line.startsWith("@@")) cls += " diff-hunk";
      else if (line.startsWith("+")) cls += " diff-add";
      else if (line.startsWith("-")) cls += " diff-del";
      return `<span class="${cls}">${escapeHtml(line)}</span>`;
    });
    els.diffViewer.innerHTML = lines.join("");
    els.copyDiffBtn.disabled = false;
  }

  function renderActiveBranch() {
    const branch = state.activeBranchId ? state.branches[state.activeBranchId] : null;
    renderTimeline(branch);
    renderVisualEvidence(branch);
    if (branch && branch.patch_diff && branch.patch_diff.trim()) {
      renderDiff(branch.patch_diff);
    } else if (
      branch &&
      state.report &&
      state.report.winning_branch_id &&
      state.report.winning_branch_id !== branch.branch_id
    ) {
      els.diffViewer.innerHTML = `<span class="muted">No patch generated on ${escapeHtml(branch.branch_id)} (winning patch is on ${escapeHtml(state.report.winning_branch_id)}).</span>`;
      els.copyDiffBtn.disabled = true;
    } else if (state.report && state.report.patch_diff) {
      renderDiff(state.report.patch_diff);
    } else {
      renderDiff("");
    }
  }

  function handleStreamEvent(event) {
    const type = event.type || "message";
    if (type === "run_started") {
      els.telModel.textContent = event.model || "-";
      if (event.sandbox_backend) {
        state.sandboxBackend = event.sandbox_backend;
        setStatusBadge(els.healthBadge, `ok · ${event.sandbox_backend}`, "pass");
      }
      setStatusBadge(els.telStatus, "running", "warn");
      return;
    }
    if (type === "branch_started") {
      ensureBranch(event.branch_id, event.strategy || "");
      renderBranchTabs();
      return;
    }
    if (type === "turn_completed") {
      const b = ensureBranch(event.branch_id || "branch-1");
      if (event.turn) {
        b.turns.push(event.turn);
      }
      if (state.activeBranchId === b.branch_id) {
        renderTimeline(b);
      }
      return;
    }
    if (type === "visual_captured") {
      const b = ensureBranch(event.branch_id || "branch-1");
      const stage = event.stage === "after" ? "after" : "before";
      b.visuals[stage] = {
        dom_metrics: event.dom_metrics || {},
        console_errors: event.console_errors || [],
        screenshot_b64: event.screenshot_b64 || null,
      };
      if (state.activeBranchId === b.branch_id) {
        renderVisualEvidence(b);
      }
      return;
    }
    if (type === "visual_verified") {
      const b = ensureBranch(event.branch_id || "branch-1");
      b.verification = event.verification || null;
      if (state.activeBranchId === b.branch_id) {
        renderVisualEvidence(b);
      }
      return;
    }
    if (type === "branch_completed") {
      const b = ensureBranch(event.branch_id || "branch-1");
      b.verified = Boolean(event.verified);
      b.status = b.verified ? "verified" : "failed";
      b.usage = event.usage || null;
      if (event.sandbox_backend) {
        b.sandbox_backend = event.sandbox_backend;
      }
      renderBranchTabs();
      renderActiveBranch();
      return;
    }
    if (type === "run_completed" && event.report) {
      const r = event.report;
      state.report = r;
      els.telModel.textContent = r.model || els.telModel.textContent;
      els.telTokens.textContent = Number(r.total_usage?.total_tokens ?? 0).toLocaleString();
      els.telCached.textContent = Number(r.total_usage?.cached_tokens ?? 0).toLocaleString();
      els.telCost.textContent = `$${Number(r.total_usage?.cost_usd ?? 0).toFixed(6)}`;
      els.telDuration.textContent = `${(Number(r.total_duration_ms ?? 0) / 1000).toFixed(2)}s`;
      setStatusBadge(
        els.telStatus,
        r.verified ? "verified" : (r.status || "failed"),
        r.verified ? "pass" : "fail"
      );
      if (Array.isArray(r.branches)) {
        r.branches.forEach((br) => {
          const local = ensureBranch(br.branch_id, br.strategy || "");
          local.verified = Boolean(br.verified);
          local.patch_diff = br.patch_diff || local.patch_diff;
          if (!local.turns.length && Array.isArray(br.turns)) {
            local.turns = br.turns;
          }
          if (!local.verification && br.visual_verification) {
            local.verification = br.visual_verification;
          }
          if (br.sandbox_result && br.sandbox_result.backend) {
            local.sandbox_backend = br.sandbox_result.backend;
          }
        });
      }
      if (r.winning_branch_id && state.branches[r.winning_branch_id]) {
        state.activeBranchId = r.winning_branch_id;
      }
      renderBranchTabs();
      renderActiveBranch();
      renderDiff(r.patch_diff || "");
      els.downloadJsonBtn.disabled = false;
      return;
    }
    if (type === "error") {
      els.errorBanner.textContent = event.error || "Unknown error occurred.";
      els.errorBanner.classList.remove("hidden");
      els.timeline.innerHTML = `<p class="empty-state">Run failed before completing.</p>`;
      els.diffViewer.innerHTML = `<span class="muted">No patch generated.</span>`;
      els.copyDiffBtn.disabled = true;
      setStatusBadge(els.telStatus, "error", "fail");
    }
  }

  async function loadHealth() {
    try {
      const resp = await fetch("/api/health");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setStatusBadge(
        els.healthBadge,
        `ok · ${data.sandbox_backend || "local"}`,
        data.nebius_configured ? "pass" : "warn"
      );
      if (data.primary_model) {
        els.telModel.textContent = data.primary_model;
      }
    } catch (_err) {
      setStatusBadge(els.healthBadge, "offline", "fail");
    }
  }

  async function loadDemos() {
    try {
      const resp = await fetch("/api/demos");
      if (!resp.ok) return;
      state.demos = await resp.json();
      els.presetRow.innerHTML = state.demos
        .map(
          (d, idx) =>
            `<button type="button" class="preset-pill" aria-pressed="false" data-demo-idx="${escapeHtml(idx)}">${escapeHtml(d.title)}</button>`
        )
        .join("");

      const presetButtons = els.presetRow.querySelectorAll("[data-demo-idx]");
      presetButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
          const demo = state.demos[Number(btn.getAttribute("data-demo-idx"))];
          if (!demo) return;
          presetButtons.forEach((other) => {
            other.classList.remove("active");
            other.setAttribute("aria-pressed", "false");
          });
          btn.classList.add("active");
          btn.setAttribute("aria-pressed", "true");
          els.repoPath.value = demo.repo_path || "";
          els.testCommand.value = demo.test_command || "";
          els.problemStatement.value = demo.problem_statement || "";
          els.previewUrl.value = demo.preview_url || "";
          els.visualSpec.value = demo.visual_spec || "";
          if (demo.provider) els.providerSelect.value = demo.provider;
          if (demo.model) els.modelSelect.value = demo.model;
          syncTopbarModel();
          els.enableBranching.checked = Boolean(demo.enable_branching);
          els.enableTavily.checked = Boolean(demo.enable_tavily);
          els.enableVision.checked = Boolean(demo.enable_vision);
        });
      });
    } catch (_err) {
      // Presets are optional.
    }
  }

  async function runStream(payload) {
    resetRunState();
    const controller = new AbortController();
    state.abortController = controller;
    els.runBtn.disabled = true;
    els.stopBtn.disabled = false;

    try {
      const resp = await fetch("/api/repair/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!resp.ok || !resp.body) {
        throw new Error(`Stream request failed: HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";
        for (const frame of frames) {
          const lines = frame.split("\n");
          let dataLine = "";
          for (const line of lines) {
            if (line.startsWith(":")) continue;
            if (line.startsWith("data:")) {
              dataLine += line.slice(5).trim();
            }
          }
          if (!dataLine) continue;
          try {
            handleStreamEvent(JSON.parse(dataLine));
          } catch (_parseErr) {
            // Skip malformed SSE payload chunk.
          }
        }
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setStatusBadge(els.telStatus, "cancelled", "warn");
      } else {
        els.errorBanner.textContent = String(err.message || err);
        els.errorBanner.classList.remove("hidden");
        els.timeline.innerHTML = `<p class="empty-state">Run failed before completing.</p>`;
        els.diffViewer.innerHTML = `<span class="muted">No patch generated.</span>`;
        els.copyDiffBtn.disabled = true;
        setStatusBadge(els.telStatus, "error", "fail");
      }
    } finally {
      state.abortController = null;
      els.runBtn.disabled = false;
      els.stopBtn.disabled = true;
    }
  }

  els.providerSelect.addEventListener("change", () => {
    const defaultModel = PROVIDER_DEFAULT_MODELS[els.providerSelect.value];
    if (
      defaultModel &&
      Array.from(els.modelSelect.options).some((opt) => opt.value === defaultModel)
    ) {
      els.modelSelect.value = defaultModel;
    }
    syncTopbarModel();
  });

  els.modelSelect.addEventListener("change", () => {
    syncTopbarModel();
  });

  els.repairForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const payload = {
      repo_path: els.repoPath.value.trim(),
      test_command: els.testCommand.value.trim(),
      problem_statement: els.problemStatement.value.trim(),
      preview_url: els.previewUrl.value.trim() || null,
      visual_spec: els.visualSpec.value.trim() || null,
      provider: els.providerSelect.value,
      model: els.modelSelect.value,
      max_turns: 12,
      enable_branching: els.enableBranching.checked,
      enable_tavily: els.enableTavily.checked,
      enable_vision: els.enableVision.checked,
    };
    runStream(payload);
  });

  els.stopBtn.addEventListener("click", () => {
    if (state.abortController) {
      state.abortController.abort();
    }
  });

  els.copyDiffBtn.addEventListener("click", async () => {
    const diff = state.report?.patch_diff || "";
    if (!diff) return;
    try {
      await navigator.clipboard.writeText(diff);
      const original = els.copyDiffBtn.textContent;
      els.copyDiffBtn.textContent = "✓ Copied";
      setTimeout(() => {
        els.copyDiffBtn.textContent = original;
      }, 1600);
    } catch (_err) {
      els.errorBanner.textContent = "Clipboard write failed.";
      els.errorBanner.classList.remove("hidden");
    }
  });

  els.downloadJsonBtn.addEventListener("click", () => {
    if (!state.report) return;
    const blob = new Blob([JSON.stringify(state.report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `patchsight-${state.report.run_id || "report"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  });

  loadHealth();
  loadDemos();
})();
