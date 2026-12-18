// AI Project Intelligence & Risk Advisor — Enterprise Corporate Frontend
// Infosys Professional Theme | Strict Document Grounding | No Emojis

// ═══════════════════════════════════════════════════
//  GLOBAL STATE
// ═══════════════════════════════════════════════════
let currentAnalysis = null;
let currentDocumentation = null;
let currentDocTab = "stories";
let editingDocKey = null;
let chatHistory = [];
let chatSessionId = null;

// ═══════════════════════════════════════════════════
//  APPLICATION INITIALIZATION
// ═══════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", () => {
  initNav();
  initUpload();
  initButtons();
  loadStatus();
  loadDocuments();
  loadAnalysisHistory();
  // Clean dynamic start: only load cached analysis if explicitly requested or present
  checkExistingAnalysis();
});

// ═══════════════════════════════════════════════════
//  NAVIGATION
// ═══════════════════════════════════════════════════
function initNav() {
  document.querySelectorAll(".nav-item").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      const target = document.getElementById(btn.dataset.page);
      if (target) target.classList.add("active");
    });
  });
}

function navigateTo(pageId) {
  const btn = document.querySelector(`.nav-item[data-page="${pageId}"]`);
  if (btn) btn.click();
}

function focusHealthDimensions() {
  navigateTo("page-overview");
  const panel = document.getElementById("dim-bars");
  if (panel) {
    panel.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  const detail = document.getElementById("health-dimension-detail");
  if (detail) {
    detail.style.borderLeftColor = "var(--accent)";
    setTimeout(() => { detail.style.borderLeftColor = "var(--primary)"; }, 1200);
  }
}

function openActionsFromDashboard() {
  navigateTo("page-documentation");
  const actionTabBtn = Array.from(document.querySelectorAll("#page-documentation button")).find(
    b => /action items/i.test(b.textContent || "")
  );
  if (actionTabBtn) actionTabBtn.click();
}

async function focusAndAnalyzeDoc(docId) {
  const sel = document.getElementById("analysis-doc-select");
  if (sel && docId) sel.value = docId;
  if (typeof analyzeSingleDoc === "function") {
    return analyzeSingleDoc(docId);
  }
}

async function refreshProjectHealth(forceRefresh = false) {
  const sel = document.getElementById("analysis-doc-select");
  const docId = sel ? sel.value : "";
  const params = new URLSearchParams();
  if (docId) params.append("document_ids", docId);
  if (forceRefresh) params.set("refresh", "true");

  const btn = document.getElementById("btn-health-check");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Computing...";
  }
  try {
    const r = await fetch(`/api/health/score?${params.toString()}`);
    if (!r.ok) {
      const errText = await r.text();
      throw new Error(errText || `HTTP ${r.status}`);
    }
    const health = await r.json();
    const latestResp = await fetch("/api/agents/latest");
    if (latestResp.ok) {
      const latest = await latestResp.json();
      if (latest && latest.health_report) {
        latest.health_report = health;
        currentAnalysis = latest;
        if (typeof renderAnalysis === "function") {
          renderAnalysis(latest);
        }
      }
    } else if (typeof renderHealthDimensions === "function") {
      renderHealthDimensions(health);
      renderExecSummary(health);
    }
    loadAnalysisHistory();
    toast(`Project Health: ${Math.round(health.overall_score || 0)}/100 (${health.overall_tier || "Computed"})`, "success");
  } catch (e) {
    toast("Project Health check failed: " + e.message, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Health Score";
    }
  }
}

function renderDashboardSnapshot(data) {
  const health = data.health_report || {};
  const risks = Array.isArray(data.risks) ? data.risks : [];
  const blockers = Array.isArray(data.blockers) ? data.blockers : [];
  const actions = Array.isArray(data.action_items) ? data.action_items : [];
  const decisions = Array.isArray(data.documentation?.pending_decisions) ? data.documentation.pending_decisions : [];

  const tierEl = document.getElementById("kpi-health-tier-note");
  if (tierEl) {
    const tier = health.overall_tier || "Needs attention";
    tierEl.textContent = `${tier} • Click dimensions`;
    tierEl.style.color = tier === "Healthy" ? "var(--success)" : tier === "Needs attention" ? "var(--warning)" : "var(--danger)";
  }

  const actionsNote = document.getElementById("kpi-actions-note");
  if (actionsNote) {
    const openActions = actions.filter(a => !/done|completed|closed/i.test(a.status || "")).length;
    actionsNote.textContent = decisions.length
      ? `${openActions} open • ${decisions.length} pending decision${decisions.length !== 1 ? "s" : ""}`
      : `${openActions} open • ${actions.length - openActions} completed`;
  }

  const sevRank = { critical: 0, high: 1, medium: 2, low: 3 };
  const risksEl = document.getElementById("dash-top-risks");
  if (risksEl) {
    if (!risks.length) {
      risksEl.innerHTML = `<div class="dash-empty-note">No project risks extracted for this corpus.</div>`;
    } else {
      const topRisks = [...risks]
        .sort((a, b) => (sevRank[(a.severity || "").toLowerCase()] ?? 4) - (sevRank[(b.severity || "").toLowerCase()] ?? 4))
        .slice(0, 3);
      risksEl.innerHTML = topRisks.map(rk => {
        const sev = (rk.severity || "medium").toLowerCase();
        const badgeCls = sev === "high" || sev === "critical" ? "badge-red" : sev === "medium" ? "badge-amber" : "badge-green";
        return `
          <div class="dash-item">
            <div class="dash-item-top">
              <div class="dash-item-title">${escHtml(rk.risk_title || "Untitled Risk")}</div>
              <span class="badge ${badgeCls}">${escHtml((rk.severity || "medium").toUpperCase())}</span>
            </div>
            <div class="dash-item-meta">
              <span>Owner: ${escHtml(rk.owner || "Not specified")}</span>
              ${rk.source_reference ? `<span class="source-tag">${escHtml(rk.source_reference)}</span>` : ""}
            </div>
          </div>`;
      }).join("");
    }
  }

  const blockersEl = document.getElementById("dash-top-blockers");
  if (blockersEl) {
    const openBlockers = blockers.filter(b => !/resolved|closed/i.test(b.status || ""));
    if (!openBlockers.length) {
      blockersEl.innerHTML = `<div class="dash-empty-note">No active blockers detected.</div>`;
    } else {
      const topBlockers = [...openBlockers]
        .sort((a, b) => (sevRank[(a.severity || "").toLowerCase()] ?? 4) - (sevRank[(b.severity || "").toLowerCase()] ?? 4))
        .slice(0, 3);
      blockersEl.innerHTML = topBlockers.map(bl => {
        const sev = (bl.severity || "medium").toLowerCase();
        const badgeCls = sev === "critical" || sev === "high" ? "badge-red" : sev === "medium" ? "badge-amber" : "badge-blue";
        const ageLabel = bl.age_days != null ? `${bl.age_days}d open` : "";
        return `
          <div class="dash-item">
            <div class="dash-item-top">
              <div class="dash-item-title">${escHtml(bl.title || "Untitled Blocker")}</div>
              <span class="badge ${badgeCls}">${escHtml((bl.severity || "medium").toUpperCase())}</span>
            </div>
            <div class="dash-item-meta">
              <span>Owner: ${escHtml(bl.assigned_owner || "Not specified")}</span>
              ${ageLabel ? `<span class="badge badge-gray">${escHtml(ageLabel)}</span>` : ""}
              ${bl.source_reference ? `<span class="source-tag">${escHtml(bl.source_reference)}</span>` : ""}
            </div>
          </div>`;
      }).join("");
    }
  }

  const actionsEl = document.getElementById("dash-top-actions");
  if (actionsEl) {
    const previewRows = [
      ...actions.slice(0, 2).map(a => ({
        title: a.task_description || "Action Item",
        meta: `Owner: ${a.assignee || "Not specified"} • Due: ${a.due_date || "Not specified"}`,
        tag: a.status || "Pending",
        badgeCls: /done|completed/i.test(a.status || "") ? "badge-green" : "badge-blue",
      })),
      ...decisions.slice(0, 2).map(d => ({
        title: `Decision: ${d.decision_needed || "Pending decision"}`,
        meta: `Decider: ${d.decision_maker || "Not specified"}`,
        tag: d.status || "Pending",
        badgeCls: "badge-amber",
      })),
    ].slice(0, 3);

    if (!previewRows.length) {
      actionsEl.innerHTML = `<div class="dash-empty-note">No action items or pending decisions found.</div>`;
    } else {
      actionsEl.innerHTML = previewRows.map(item => `
        <div class="dash-item">
          <div class="dash-item-top">
            <div class="dash-item-title">${escHtml(item.title)}</div>
            <span class="badge ${item.badgeCls}">${escHtml(item.tag)}</span>
          </div>
          <div class="dash-item-meta"><span>${escHtml(item.meta)}</span></div>
        </div>`).join("");
    }
  }
}

// ═══════════════════════════════════════════════════
//  TOAST NOTIFICATIONS
// ═══════════════════════════════════════════════════
function toast(msg, type = "info") {
  const wrap = document.getElementById("toasts");
  if (!wrap) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.3s";
    setTimeout(() => el.remove(), 300);
  }, 3500);
}

// ═══════════════════════════════════════════════════
//  SYSTEM & PROVIDER STATUS
// ═══════════════════════════════════════════════════
async function loadStatus() {
  try {
    const r = await fetch("/api/export/status");
    if (!r.ok) return;
    const d = await r.json();
    const label = document.getElementById("hdr-llm-label");
    if (label) {
      const provider = d.active_provider || "Local Heuristic Engine";
      label.textContent = `Provider: ${provider}`;
      label.style.color = (d.gemini_configured || d.openai_configured) ? "var(--success)" : "var(--text-muted)";
    }
    renderSysStatus(d);
  } catch (e) {
    console.error("loadStatus error:", e);
  }
}

function renderSysStatus(d) {
  const el = document.getElementById("sys-status-panel");
  if (!el) return;
  el.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(180px, 1fr));gap:12px">
      <div class="card card-sm">
        <div class="card-label">Active Provider</div>
        <div style="font-weight:600;margin-top:4px;color:var(--text)">${escHtml(d.active_provider || "Local Heuristic Engine")}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">Gemini API Status (${escHtml(d.gemini_model || "gemini-3.8-flash")})</div>
        <div style="margin-top:4px">${d.gemini_configured ? '<span class="badge badge-green">Configured</span>' : '<span class="badge badge-gray">Not Set</span>'}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">OpenAI Status</div>
        <div style="margin-top:4px">${d.openai_configured ? '<span class="badge badge-green">Configured</span>' : '<span class="badge badge-gray">Not Set</span>'}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">Vector Storage</div>
        <div style="margin-top:4px"><span class="badge badge-blue">${escHtml(d.vector_index_type || "Numpy Dense")}</span></div>
      </div>
    </div>
    ${d.last_error ? `<div style="margin-top:12px;padding:10px 12px;border-radius:var(--radius-sm);border:1px solid rgba(239,68,68,0.4);background:rgba(239,68,68,0.1);color:#fecaca;font-size:12px"><strong>Last LLM Error:</strong> ${escHtml(d.last_error)}</div>` : ""}`;
}

// ═══════════════════════════════════════════════════
//  DOCUMENT MANAGEMENT (INGESTION & SAMPLES)
// ═══════════════════════════════════════════════════
async function loadDocuments() {
  try {
    const r = await fetch("/api/ingest/documents");
    if (!r.ok) return;
    const docs = await r.json();
    const listEl = document.getElementById("doc-list");
    const sbChunks = document.getElementById("sb-chunks");
    const sbDocs   = document.getElementById("sb-docs");

    const totalChunks = docs.reduce((s, d) => s + (d.chunks_count || 0), 0);
    if (sbChunks) sbChunks.textContent = totalChunks;
    if (sbDocs)   sbDocs.textContent   = `${docs.length} document${docs.length !== 1 ? "s" : ""} indexed`;

    renderDocSourceSelector(docs);
    renderAnalysisDocSelector(docs);

    if (!docs.length) {
      if (listEl) listEl.innerHTML = `<div class="empty"><p>No documents indexed yet. Upload project files or load sample data.</p></div>`;
      return;
    }

    if (listEl) {
      listEl.innerHTML = `
        <div class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>Document Name</th>
                <th>Mentioned Owners</th>
                <th>Format</th>
                <th>Chunks</th>
                <th>Size</th>
                <th style="text-align:right">Action</th>
              </tr>
            </thead>
            <tbody>
              ${docs.map(d => `
                <tr>
                  <td>
                    <div style="font-weight:600;color:var(--text)">${escHtml(d.file_name)}</div>
                    <div style="font-size:11px;color:var(--text-dim)">ID: ${escHtml(d.document_id)}</div>
                  </td>
                  <td>
                    ${(d.mentioned_owners && d.mentioned_owners.length)
                      ? d.mentioned_owners.map(owner => `<span class="badge badge-gray" style="margin:2px">${escHtml(owner)}</span>`).join("")
                      : `<span style="color:var(--text-dim)">No owner names found</span>`}
                  </td>
                  <td><span class="badge badge-blue">${escHtml(d.file_type.toUpperCase())}</span></td>
                  <td><span style="font-weight:600">${d.chunks_count}</span> chunks</td>
                  <td style="color:var(--text-muted)">${(d.total_chars / 1000).toFixed(1)} KB</td>
                  <td style="text-align:right;white-space:nowrap">
                    <button class="btn btn-primary btn-sm" onclick="focusAndAnalyzeDoc('${escHtml(d.document_id)}')" style="margin-right:6px">Analyze</button>
                    <button class="btn btn-danger btn-sm" onclick="deleteDoc('${escHtml(d.document_id)}')">Remove</button>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    }
  } catch (e) {
    console.error("loadDocuments error:", e);
  }
}

async function deleteDoc(id) {
  if (!confirm("Remove this document from the vector knowledge base?")) return;
  try {
    const r = await fetch(`/api/ingest/documents/${id}`, { method: "DELETE" });
    if (r.ok) {
      toast("Document removed from knowledge base", "info");
      loadDocuments();
    } else {
      toast("Failed to remove document", "error");
    }
  } catch (e) {
    toast("Deletion error: " + e.message, "error");
  }
}

function initUpload() {
  const zone  = document.getElementById("upload-zone");
  const input = document.getElementById("file-input");
  if (!zone || !input) return;

  zone.addEventListener("click", () => input.click());
  zone.addEventListener("dragover", e => { e.preventDefault(); zone.classList.add("drag-over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
  zone.addEventListener("drop", e => {
    e.preventDefault();
    zone.classList.remove("drag-over");
    if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files);
  });
  input.addEventListener("change", () => {
    if (input.files.length) uploadFiles(input.files);
  });
}

async function uploadFiles(files) {
  const resultsEl = document.getElementById("upload-results");
  if (resultsEl) {
    resultsEl.innerHTML = `
      <div style="display:flex;align-items:center;gap:8px;padding:12px;background:var(--surface2);border-radius:4px">
        <span class="spin"></span>
        <span style="font-size:12.5px;color:var(--text-muted)">Ingesting and chunking ${files.length} document(s)...</span>
      </div>`;
  }

  const form = new FormData();
  Array.from(files).forEach(f => form.append("files", f));

  try {
    const r = await fetch("/api/ingest/upload", { method: "POST", body: form });
    if (!r.ok) throw new Error(await r.text());
    const results = await r.json();

    if (resultsEl) {
      resultsEl.innerHTML = results.map(res => `
        <div style="display:flex;align-items:center;justify-content:space-between;padding:8px 12px;background:var(--surface2);border-radius:4px;margin-bottom:6px;border:1px solid var(--border)">
          <div>
            <div style="font-weight:600;font-size:12.5px">${escHtml(res.file_name)}</div>
            <div style="font-size:11px;color:var(--text-muted)">${escHtml(res.message)}</div>
          </div>
          <span class="badge ${res.status === 'success' ? 'badge-green' : 'badge-red'}">${res.status.toUpperCase()}</span>
        </div>`).join("");
    }

    const successDocs = results.filter(res => res.status === "success");
    toast(`${successDocs.length} document(s) uploaded and indexed`, "success");
    await loadDocuments();
    if (successDocs.length) {
      currentAnalysis = null;
      resetViewsToEmpty();
      loadAnalysisHistory();
      toast("Knowledge base updated. Run analysis again to refresh project insights.", "info");
    }
  } catch (e) {
    if (resultsEl) {
      resultsEl.innerHTML = `<div style="padding:10px;background:rgba(239,68,68,0.1);color:var(--danger);border-radius:4px;font-size:12px">Upload failed: ${escHtml(e.message)}</div>`;
    }
    toast("Upload failed", "error");
  }
}

async function loadSamples() {
  toast("Loading enterprise sample project artifacts...", "info");
  try {
    const r = await fetch("/api/ingest/load-samples", { method: "POST" });
    if (!r.ok) throw new Error(await r.text());
    const results = await r.json();
    const newSamples = results.some(res =>
      res.status === "success" && res.message.startsWith("Successfully indexed sample")
    );
    if (newSamples) {
      currentAnalysis = null;
      resetViewsToEmpty();
      loadAnalysisHistory();
      toast("Sample knowledge base updated. Run analysis to refresh project insights.", "info");
    } else {
      toast(`${results.length} sample artifacts already indexed`, "info");
    }
    await loadDocuments();
  } catch (e) {
    toast("Could not load samples: " + e.message, "error");
  }
}

async function clearAllDocs() {
  if (!confirm("Are you sure you want to clear all indexed documents from the knowledge base?")) return;
  try {
    const r = await fetch("/api/ingest/clear", { method: "POST" });
    if (r.ok) {
      currentAnalysis = null;
      toast("Knowledge base cleared. Starting fresh.", "info");
      loadDocuments();
      resetViewsToEmpty();
    }
  } catch (e) {
    toast("Error clearing knowledge base: " + e.message, "error");
  }
}

function resetViewsToEmpty() {
  renderEngineBanner(null, null);
  setText("home-source-file", "Not specified");
  setText("home-doc-type", "Awaiting analysis");
  setText("home-intel-status", "Ready");
  // Reset KPI cards
  setText("kpi-health", "—");
  setText("kpi-grade", "Analysis pending");
  setText("kpi-health-tier-note", "Click to inspect dimensions");
  const tierEl = document.getElementById("kpi-health-tier-note");
  if (tierEl) tierEl.style.color = "";
  const healthRing = document.getElementById("kpi-health-ring");
  if (healthRing) {
    healthRing.style.setProperty("--score-angle", "0deg");
    healthRing.style.setProperty("--score-color", "#4da6ff");
  }
  setText("kpi-risks", "—");
  setText("kpi-high-risks", "0 high severity");
  setText("kpi-blockers", "—");
  setText("kpi-crit-blockers", "0 critical");
  setText("kpi-actions", "—");
  setText("kpi-actions-note", "Extracted from artifacts");

  const dashRisks = document.getElementById("dash-top-risks");
  if (dashRisks) dashRisks.innerHTML = `<div class="dash-empty-note">Run analysis to view prioritized project risks.</div>`;
  const dashBlockers = document.getElementById("dash-top-blockers");
  if (dashBlockers) dashBlockers.innerHTML = `<div class="dash-empty-note">Run analysis to view open delivery blockers.</div>`;
  const dashActions = document.getElementById("dash-top-actions");
  if (dashActions) dashActions.innerHTML = `<div class="dash-empty-note">Run analysis to view pending actions and decisions.</div>`;
  const dimDetail = document.getElementById("health-dimension-detail");
  if (dimDetail) dimDetail.innerHTML = "";
  const execSum = document.getElementById("exec-summary");
  if (execSum) execSum.innerHTML = `<div style="color:var(--text-muted);font-size:13px">Executive summary will populate once analysis completes.</div>`;

  // Reset panels
  const dimBars = document.getElementById("dim-bars");
  if (dimBars) dimBars.innerHTML = `<div class="empty"><p>No health metrics computed. Upload documents and run analysis.</p></div>`;

  const forecast = document.getElementById("forecast-panel");
  if (forecast) forecast.innerHTML = `<div class="empty"><p>No delivery forecast available. Run analysis to compute milestone predictions.</p></div>`;

  const rfForecast = document.getElementById("risk-forecast-panel");
  if (rfForecast) rfForecast.innerHTML = `<div class="empty"><p>Upload project documents and run analysis to view delivery forecast.</p></div>`;

  const healthDetail = document.getElementById("health-dimension-detail");
  if (healthDetail) healthDetail.textContent = "Select a health dimension to view its evidence and improvement guidance.";
  const healthHistory = document.getElementById("health-history-chart");
  if (healthHistory) healthHistory.innerHTML = `<div class="empty"><p>Run analysis more than once to see how project health changes over time.</p></div>`;

  const exec = document.getElementById("exec-summary");
  if (exec) exec.innerHTML = `Upload project artifacts (proposals, SRS, sprint notes, task backlog) and execute the multi-agent pipeline to generate an executive intelligence summary.`;

  const risksEl = document.getElementById("risks-panel");
  if (risksEl) risksEl.innerHTML = `<div class="empty"><p>No risks analyzed yet. Run analysis to populate the risk register.</p></div>`;

  const objTextEl = document.getElementById("scope-objective-text");
  if (objTextEl) objTextEl.innerHTML = `Upload project specifications or proposals and run analysis to extract the core project objective and target audience.`;

  const inScope = document.getElementById("scope-in-panel");
  if (inScope) inScope.innerHTML = `<div class="empty"><p>Run analysis to view in-scope items.</p></div>`;

  const deliv = document.getElementById("scope-deliv-panel");
  if (deliv) deliv.innerHTML = `<div class="empty"><p>Run analysis to view deliverables and milestones.</p></div>`;

  const scopeVisuals = document.getElementById("scope-visual-summary");
  if (scopeVisuals) scopeVisuals.innerHTML = `<div class="empty"><p>Run analysis to visualize scope coverage and deliverable status.</p></div>`;

  const outScope = document.getElementById("scope-out-panel");
  if (outScope) outScope.innerHTML = `<div class="empty"><p>Run analysis to view out-of-scope boundaries.</p></div>`;

  const blk = document.getElementById("blockers-panel");
  if (blk) blk.innerHTML = `<div class="empty"><p>Run analysis to view detected blockers.</p></div>`;

  const act = document.getElementById("actions-panel");
  if (act) act.innerHTML = `<div class="empty"><p>Run analysis to view assigned action items.</p></div>`;

  const st = document.getElementById("stories-panel");
  if (st) st.innerHTML = `<div class="empty"><p>Run analysis to generate user stories.</p></div>`;

  currentDocumentation = null;
  renderDocumentationReview(null);
}

// ═══════════════════════════════════════════════════
//  MULTI-AGENT EXECUTION PIPELINE
// ═══════════════════════════════════════════════════
function renderAnalysisDocSelector(docs) {
  const sel = document.getElementById("analysis-doc-select");
  if (!sel) return;
  const prev = sel.value;
  if (!docs || !docs.length) {
    sel.innerHTML = `<option value="">All Documents (0)</option>`;
    return;
  }
  sel.innerHTML = `<option value="">All Documents (${docs.length}; may mix projects)</option>` +
    docs.map(d => `<option value="${escHtml(d.document_id)}">${escHtml(d.file_name)}</option>`).join("");
  if (prev && docs.some(d => d.document_id === prev)) {
    sel.value = prev;
  }
}

async function analyzeSingleDoc(docId) {
  const sel = document.getElementById("analysis-doc-select");
  const previousSelection = sel?.value || "";
  if (sel) sel.value = docId;
  await runPipeline(docId);
  if (sel) sel.value = previousSelection;
  navigateTo("page-scope");
}

async function runPipeline(explicitDocId = null) {
  const btnHeader = document.getElementById("btn-run-pipeline");
  const btnAgents = document.getElementById("btn-agents-run");
  [btnHeader, btnAgents].forEach(b => {
    if (b) {
      b.disabled = true;
      b.innerHTML = `<span class="spin"></span> Analyzing...`;
    }
  });

  const selVal = typeof explicitDocId === "string" && explicitDocId ? explicitDocId : document.getElementById("analysis-doc-select")?.value;
  const payload = selVal ? { document_ids: [selVal] } : {};

  toast(selVal ? "Analyzing selected document..." : "Executing 4-agent collaborative intelligence pipeline...", "info");
  try {
    const r = await fetch("/api/agents/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Pipeline failed");
    }
    const data = await r.json();
    currentAnalysis = data;
    renderAnalysis(data);
    loadAnalysisHistory();
    loadStatus();
    if (data.llm_error) {
      toast(`LLM failed; produced by ${data.engine_used || "Local Heuristic Engine"}: ${data.llm_error}`, "error");
    } else {
      toast(`Analysis complete (${data.engine_used || data.agent_summary?.active_llm || "Local Heuristic Engine"})`, "success");
    }
  } catch (e) {
    toast("Analysis failed: " + e.message, "error");
  } finally {
    if (btnHeader) { btnHeader.disabled = false; btnHeader.textContent = "Run Analysis"; }
    if (btnAgents) { btnAgents.disabled = false; btnAgents.textContent = "Run Full Pipeline"; }
  }
}

async function checkExistingAnalysis() {
  try {
    const r = await fetch("/api/agents/latest");
    if (r.ok) {
      const data = await r.json();
      if (data && data.health_report && data.status !== "empty") {
        currentAnalysis = data;
        renderAnalysis(data);
        return;
      }
      if (data && data.documentation && data.status === "partial") {
        currentDocumentation = data.documentation;
        renderDocumentationReview(data.documentation);
        return;
      }
    }
    const dr = await fetch("/api/agents/documentation");
    if (dr.ok) {
      const d = await dr.json();
      if (d && d.status !== "empty") {
        currentDocumentation = d;
        renderDocumentationReview(d);
      }
    }
  } catch (e) {
    console.error("checkExistingAnalysis error:", e);
  }
}

async function loadLatestAnalysis() {
  toast("Refreshing latest analysis...", "info");
  try {
    const r = await fetch("/api/agents/latest");
    if (!r.ok) return;
    const data = await r.json();
    if (data && data.health_report && data.status !== "empty") {
      currentAnalysis = data;
      renderAnalysis(data);
      toast("Dashboard refreshed", "success");
    } else {
      toast("No prior analysis found. Please run analysis.", "info");
    }
  } catch (e) {
    toast("Refresh failed: " + e.message, "error");
  }
}

async function loadAnalysisHistory() {
  try {
    const r = await fetch("/api/agents/history");
    if (!r.ok) return;
    const history = await r.json();
    renderHealthHistory(history || []);
    const select = document.getElementById("analysis-history-select");
    if (!select) return;

    if (!history || !history.length) {
      select.style.display = "none";
      return;
    }

    select.style.display = "inline-block";
    select.innerHTML = `<option value="">Analysis History (${history.length})</option>` +
      history.slice().reverse().map(h => `
        <option value="${escHtml(h.id)}">${escHtml(h.timestamp.slice(11, 16))}: ${escHtml(h.project_title.slice(0, 24))} (${h.overall_score}/100)</option>
      `).join("");

    select.onchange = async () => {
      const val = select.value;
      if (!val) return;
      toast("Loading past analysis from history...", "info");
      try {
        const resp = await fetch(`/api/agents/history/${val}`);
        if (resp.ok) {
          const item = await resp.json();
          currentAnalysis = item;
          renderAnalysis(item);
          toast("Loaded past analysis: " + val, "success");
        }
      } catch (err) {
        toast("Could not load historical run", "error");
      }
    };
  } catch (e) {
    console.error("loadAnalysisHistory error:", e);
  }
}

function renderHealthHistory(history) {
  const el = document.getElementById("health-history-chart");
  if (!el) return;
  const points = (history || [])
    .filter(item => Number.isFinite(Number(item.overall_score)))
    .slice(-10);
  if (!points.length) {
    el.innerHTML = `<div class="empty"><p>Run analysis more than once to see how project health changes over time.</p></div>`;
    return;
  }

  const width = 720;
  const height = 190;
  const pad = { left: 38, right: 24, top: 18, bottom: 32 };
  const chartWidth = width - pad.left - pad.right;
  const chartHeight = height - pad.top - pad.bottom;
  const x = index => pad.left + (points.length === 1 ? chartWidth / 2 : index * chartWidth / (points.length - 1));
  const y = score => pad.top + (100 - Math.max(0, Math.min(100, Number(score)))) * chartHeight / 100;
  const grid = [0, 25, 50, 75, 100].map(score => `
    <line x1="${pad.left}" y1="${y(score)}" x2="${width - pad.right}" y2="${y(score)}" stroke="#2d3748"/>
    <text x="${pad.left - 8}" y="${y(score) + 3}" text-anchor="end">${score}</text>`).join("");
  const path = points.map((point, index) => `${index ? "L" : "M"} ${x(index)} ${y(point.overall_score)}`).join(" ");
  const markers = points.map((point, index) => `
    <circle cx="${x(index)}" cy="${y(point.overall_score)}" r="4" fill="#4da6ff" stroke="#111827" stroke-width="2">
      <title>${escHtml(point.project_title || "Project")} — ${point.overall_score}/100 (${escHtml(point.timestamp || "")})</title>
    </circle>
    <text x="${x(index)}" y="${height - 8}" text-anchor="middle">${escHtml((point.timestamp || "").slice(5, 10))}</text>`).join("");

  el.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;color:var(--text-muted);font-size:11.5px">
      <span>Last ${points.length} analysis runs</span>
      <span>Latest: <strong style="color:var(--text)">${points[points.length - 1].overall_score}/100</strong></span>
    </div>
    <svg class="health-history-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="Project health score trend">
      ${grid}
      <path d="${path}" fill="none" stroke="#4da6ff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
      ${markers}
    </svg>`;
}

async function runSingleAgent(agentType) {
  toast(`Running ${agentType} agent...`, "info");
  try {
    const selVal = document.getElementById("analysis-doc-select")?.value;
    const payload = selVal ? { document_ids: [selVal] } : {};
    const r = await fetch(`/api/agents/${agentType}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Agent execution failed");
    }
    const res = await r.json();
    renderEngineBanner(res.engine_used, res.llm_error);
    loadStatus();
    if (res.llm_error) {
      toast(`${agentType.toUpperCase()} fallback (${res.engine_used || "Local Heuristic Engine"}): ${res.llm_error}`, "error");
    } else {
      toast(`${agentType.toUpperCase()} agent completed (${res.engine_used || "Local Heuristic Engine"})`, "success");
    }

    if (agentType === "scope") {
      renderScope(res);
      navigateTo("page-scope");
    } else if (agentType === "risks") {
      renderRisks(res.risks, res.delivery_forecast);
      navigateTo("page-risks");
    } else if (agentType === "blockers") {
      renderBlockers(res.blockers);
      renderActions(res.action_items);
      navigateTo("page-blockers");
    } else if (agentType === "documentation") {
      currentDocumentation = res;
      renderStories(res.user_stories);
      renderDocumentationReview(res);
      navigateTo("page-documentation");
    }
  } catch (e) {
    toast(`Agent error: ${e.message}`, "error");
  }
}

// ═══════════════════════════════════════════════════
//  RENDER ANALYSIS ACROSS ALL PAGES
// ═══════════════════════════════════════════════════
function renderEngineBanner(engineUsed, llmError) {
  const banner = document.getElementById("llm-error-banner");
  if (!banner) return;
  if (llmError) {
    banner.style.display = "block";
    banner.innerHTML = `<strong>LLM Call Failed — Fallback Result Produced</strong><br><span>Engine Used: <strong>${escHtml(engineUsed || "Local Heuristic Engine")}</strong></span><br><span>Error: ${escHtml(llmError)}</span>`;
  } else {
    banner.style.display = "none";
    banner.innerHTML = "";
  }
}

function renderAnalysis(data) {
  if (!data) return;
  renderEngineBanner(data.engine_used || data.agent_summary?.engine_used, data.llm_error || data.agent_summary?.llm_error);
  renderHomeProjectDetails(data);
  renderKPIs(data);
  renderHealthDimensions(data.health_report);
  renderForecast(data.delivery_forecast);
  renderExecSummary(data.health_report);
  renderScope(data.scope_report, data.corpus?.source_names || []);
  renderRisks(data.risks, data.delivery_forecast);
  renderBlockers(data.blockers);
  renderActions(data.action_items);
  renderStories(data.documentation?.user_stories);
  if (data.documentation) {
    currentDocumentation = data.documentation;
    renderDocumentationReview(data.documentation);
  }
}

// 0. Active Home Project Details
function renderHomeProjectDetails(data) {
  const scope = data.scope_report || {};
  const risks = data.risks || [];
  const sFile = document.getElementById("home-source-file");
  const dType = document.getElementById("home-doc-type");
  const iStat = document.getElementById("home-intel-status");
  const engine = data.engine_used || data.agent_summary?.active_llm || "Local Heuristic Engine";
  const llmError = data.llm_error || data.agent_summary?.llm_error;

  const corpus = data.corpus || {};
  const sourceNames = Array.isArray(corpus.source_names) ? corpus.source_names.filter(Boolean) : [];
  const docCount = Array.isArray(corpus.document_ids) ? corpus.document_ids.length : sourceNames.length;
  if (sFile) {
    const src = sourceNames.length
      ? (sourceNames.length <= 2 ? sourceNames.join(", ") : `${sourceNames.slice(0, 2).join(", ")} +${sourceNames.length - 2} more`)
      : (risks[0]?.source_reference || scope.in_scope_items?.[0]?.source_reference || "Not specified");
    sFile.textContent = src;
    if (sourceNames.length) sFile.title = sourceNames.join("\n");
  }
  if (dType) {
    const ts = corpus.analyzed_at ? new Date(corpus.analyzed_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
    dType.textContent = docCount
      ? `${docCount} Document${docCount !== 1 ? "s" : ""} Indexed${ts ? ` • ${ts}` : ""}`
      : "Parsed & Vector Indexed";
  }
  renderDashboardSnapshot(data);
  if (iStat) {
    iStat.textContent = llmError ? `Fallback: ${engine}` : `Engine: ${engine}`;
    iStat.style.color = llmError ? "var(--warning)" : "var(--success)";
  }
}

// 1. KPIs
function renderKPIs(data) {
  const h = data.health_report || {};
  const risks = data.risks || [];
  const blockers = data.blockers || [];
  const actions = data.action_items || [];

  const kpiHealth = document.getElementById("kpi-health");
  const kpiGrade  = document.getElementById("kpi-grade");
  if (kpiHealth) {
    kpiHealth.textContent = h.overall_score !== undefined ? `${h.overall_score}/100` : "—";
    const score = Number(h.overall_score || 0);
    const scoreColor = score >= 80 ? "var(--success)"
      : h.overall_score >= 65 ? "#4da6ff"
      : h.overall_score >= 50 ? "var(--warning)"
      : "var(--danger)";
    kpiHealth.style.color = scoreColor;
    const ring = document.getElementById("kpi-health-ring");
    if (ring) {
      ring.style.setProperty("--score-angle", `${Math.max(0, Math.min(100, score)) * 3.6}deg`);
      ring.style.setProperty("--score-color", scoreColor);
    }
  }
  if (kpiGrade) {
    const tier = h.overall_tier ? `${h.overall_tier} • ` : "";
    kpiGrade.textContent = h.health_grade ? `${tier}Grade: ${h.health_grade}` : "Analysis complete";
  }

  setText("kpi-risks", risks.length);
  const highRisks = risks.filter(r => r.severity_score >= 15).length;
  setText("kpi-high-risks", `${highRisks} critical severity (score >= 15)`);

  setText("kpi-blockers", blockers.length);
  const critBlockers = blockers.filter(b => b.severity === "critical").length;
  setText("kpi-crit-blockers", `${critBlockers} critical severity`);

  setText("kpi-actions", actions.length);
}

// 2. Health Dimensions (Quantitative + Qualitative Breakdown)
function renderHealthDimensions(h) {
  const el = document.getElementById("dim-bars");
  if (!el) return;
  if (!h || !h.categories || !h.categories.length) {
    el.innerHTML = `<div class="empty"><p>No dimension scores available.</p></div>`;
    return;
  }

  const tier = h.overall_tier || (h.overall_score >= 80 ? "Healthy" : h.overall_score >= 55 ? "Needs attention" : "Several issues");
  const tierBadge = tier === "Healthy" ? "badge-green" : tier === "Needs attention" ? "badge-amber" : "badge-red";
  const breakdown = (h.dimension_breakdown && h.dimension_breakdown.length)
    ? h.dimension_breakdown
    : h.categories.map(c => ({
        dimension: c.category_name,
        category_name: c.category_name,
        score: c.score,
        status: c.status,
        qualitative_status: c.qualitative_status || c.status,
        explanation: c.explanation || (c.findings || []).join(" • "),
        findings: c.findings || [],
        improvement_advice: c.improvement_advice || "",
      }));

  const labels = breakdown.map(d => {
    const name = d.dimension || d.category_name || "Dimension";
    return name
      .replace("Planning & Scope Definition", "Planning")
      .replace("Timeline & Schedule Adherence", "Timeline")
      .replace("Risk Exposure & Mitigation", "Risk")
      .replace("Documentation Completeness", "Documentation")
      .replace("Blocker & Impediment Resolution", "Blockers");
  });
  const centerX = 150;
  const centerY = 112;
  const radius = 72;
  const pointAt = (index, value = 100) => {
    const angle = (-90 + index * (360 / breakdown.length)) * Math.PI / 180;
    const r = radius * value / 100;
    return `${centerX + r * Math.cos(angle)},${centerY + r * Math.sin(angle)}`;
  };
  const axes = breakdown.map((_, i) => `<line x1="${centerX}" y1="${centerY}" x2="${pointAt(i).split(",")[0]}" y2="${pointAt(i).split(",")[1]}" stroke="#3a4a60" stroke-width="1"/>`).join("");
  const grid = [20, 40, 60, 80, 100].map(level => {
    const points = breakdown.map((_, i) => pointAt(i, level)).join(" ");
    return `<polygon points="${points}" fill="none" stroke="#2d3748" stroke-width="1"/>`;
  }).join("");
  const scorePolygon = breakdown.map((d, i) => pointAt(i, Number(d.score || 0))).join(" ");
  const labelText = labels.map((label, i) => {
    const angle = (-90 + i * (360 / breakdown.length)) * Math.PI / 180;
    const lx = centerX + (radius + 24) * Math.cos(angle);
    const ly = centerY + (radius + 24) * Math.sin(angle);
    const anchor = lx < centerX - 8 ? "end" : lx > centerX + 8 ? "start" : "middle";
    return `<text x="${lx}" y="${ly + 3}" text-anchor="${anchor}">${escHtml(label)}</text>`;
  }).join("");
  const scoreDots = breakdown.map((d, i) => {
    const [x, y] = pointAt(i, Number(d.score || 0)).split(",");
    return `<circle cx="${x}" cy="${y}" r="4" fill="#4da6ff" stroke="#111827" stroke-width="2"/>`;
  }).join("");

  el.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;padding-bottom:8px;border-bottom:1px solid var(--border)">
      <span style="font-size:11.5px;color:var(--text-muted)">Current Condition Tier</span>
      <span class="badge ${tierBadge}">${escHtml(tier)}</span>
    </div>
    <svg class="health-radar" viewBox="0 0 300 220" role="img" aria-label="Project health dimension radar chart">
      ${grid}
      ${axes}
      <polygon points="${scorePolygon}" fill="rgba(77,166,255,.22)" stroke="#4da6ff" stroke-width="2"/>
      ${scoreDots}
      ${labelText}
    </svg>
    ${breakdown.map(dim => {
      const score = dim.score || 0;
      const color = score >= 80 ? "var(--success)" : score >= 60 ? "var(--warning)" : "var(--danger)";
      const qStatus = dim.qualitative_status || dim.status || "";
      const qLower = qStatus.toLowerCase();
      const qBadge = (qLower === "clear" || qLower === "healthy" || qLower === "on track")
        ? "badge-green"
        : (qLower === "watch" || qLower === "needs attention")
          ? "badge-amber"
          : "badge-red";
      return `
        <div class="qual-dim-card" data-health-index="${breakdown.indexOf(dim)}" tabindex="0" role="button">
          <div class="dim-row" style="margin-bottom:6px">
            <div class="dim-label" style="color:var(--text);font-weight:600">${escHtml(dim.dimension || dim.category_name)}</div>
            <div class="dim-track">
              <div class="dim-fill" style="width:${score}%;background:${color}"></div>
            </div>
            <div class="dim-pct" style="color:${color}">${score}%</div>
            <span class="badge ${qBadge}">${escHtml(qStatus)}</span>
          </div>
          <div style="font-size:11.5px;color:var(--text-muted);line-height:1.45">${escHtml(dim.explanation || (dim.findings || []).join(" • "))}</div>
        </div>`;
    }).join("")}`;

  const detail = document.getElementById("health-dimension-detail");
  const cards = el.querySelectorAll(".qual-dim-card");
  const showDimensionDetail = (card, dim) => {
    cards.forEach(item => item.classList.remove("active"));
    card.classList.add("active");
    if (!detail) return;
    const findings = (dim.findings || []).map(finding => escHtml(finding));
    const weightPct = dim.weight_pct ?? (dim.weight != null ? Math.round(dim.weight * 100) : null);
    const weightedPts = dim.weighted_contribution ?? (dim.weight != null ? Number((dim.score || 0) * dim.weight).toFixed(1) : null);
    const qualStatus = dim.qualitative_status || "";
    const cascades = Array.isArray(dim.dependency_cascades) ? dim.dependency_cascades : [];
    const blockerMeta = (dim.open_count != null)
      ? `<span class="badge badge-gray">${dim.open_count} open (${dim.critical_count || 0} critical)</span>` + (dim.age_summary ? `<span class="badge badge-gray">${escHtml(dim.age_summary)}</span>` : "")
      : "";
    detail.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:4px">
        <strong style="color:var(--text)">${escHtml(dim.dimension || dim.category_name)}</strong>
        <span class="badge ${dim.score >= 80 ? "badge-green" : dim.score >= 60 ? "badge-amber" : "badge-red"}">${Number(dim.score || 0).toFixed(dim.score % 1 ? 1 : 0)} / 100</span>
      </div>
      <div class="dim-meta-row">
        ${qualStatus ? `<span class="badge ${/clear|healthy/i.test(qualStatus) ? "badge-green" : /watch|attention/i.test(qualStatus) ? "badge-amber" : "badge-red"}">${escHtml(qualStatus)}</span>` : ""}
        ${weightPct != null ? `<span class="badge badge-blue">Weight ${weightPct}% &rarr; +${weightedPts} pts</span>` : ""}
        ${blockerMeta}
      </div>
      ${dim.explanation ? `<div style="margin-bottom:6px;color:var(--text-muted)">${escHtml(dim.explanation)}</div>` : ""}
      ${findings.length ? `<div>${findings.join("<br>")}</div>` : ""}
      ${cascades.length ? `<div style="margin-top:6px;color:var(--warning)"><strong>Dependency Cascade:</strong> ${escHtml(cascades.join(" | "))}</div>` : ""}
      ${dim.improvement_advice ? `<div style="margin-top:7px;color:var(--text)"><strong>Recommended action:</strong> ${escHtml(dim.improvement_advice)}</div>` : ""}`;
  };

  cards.forEach((card, index) => {
    const activate = () => showDimensionDetail(card, breakdown[index]);
    card.addEventListener("click", activate);
    card.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate();
      }
    });
  });
  if (cards.length) showDimensionDetail(cards[0], breakdown[0]);
}

// 3. Delivery Forecast
function renderForecast(f) {
  const el = document.getElementById("forecast-panel");
  const rfEl = document.getElementById("risk-forecast-panel");
  if (!f) return;

  const statusColor = f.forecast_status === "On Track" ? "var(--success)"
    : f.forecast_status === "At Risk" ? "var(--warning)" : "var(--danger)";

  const content = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid var(--border)">
      <div>
        <div style="font-size:11px;font-weight:700;color:var(--text-dim);text-transform:uppercase">Schedule Status</div>
        <div style="font-size:20px;font-weight:700;color:${statusColor}">${escHtml(f.forecast_status || "Undetermined")}</div>
      </div>
      <div style="text-align:right">
        <div style="font-size:11px;font-weight:700;color:var(--text-dim);text-transform:uppercase">Predicted Variance</div>
        <div style="font-size:18px;font-weight:700;color:var(--text)">${f.predicted_delay_days || 0} Days Delay</div>
      </div>
    </div>
    <div style="font-size:12.5px;line-height:1.6;color:var(--text);margin-bottom:12px">
      ${escHtml(f.forecast_narrative || "No forecast narrative generated.")}
    </div>
    ${(f.critical_path_factors || []).length ? `
      <div style="font-size:11px;font-weight:700;color:var(--text-dim);text-transform:uppercase;margin-bottom:6px">Critical Path Bottlenecks</div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${f.critical_path_factors.map(cp => `
          <div style="font-size:12px;color:var(--text-muted);padding:4px 8px;background:var(--surface2);border-radius:3px;border-left:2px solid var(--warning)">
            ${escHtml(cp)}
          </div>`).join("")}
      </div>` : ""}`;

  if (el) el.innerHTML = content;
  if (rfEl) rfEl.innerHTML = content;
}

// 4. Executive Summary
function renderExecSummary(h) {
  const el = document.getElementById("exec-summary");
  if (!el || !h) return;
  const actions = Array.isArray(h.recommended_immediate_actions) ? h.recommended_immediate_actions.filter(Boolean) : [];
  el.innerHTML = `
    <div style="font-size:13.5px;color:var(--text);line-height:1.7;margin-bottom:14px">
      ${escHtml(h.executive_summary || "Executive summary unavailable.")}
    </div>
    ${actions.length ? `
      <div class="health-actions-strip">
        <div class="health-actions-title">Recommended Immediate Actions</div>
        <ul class="health-actions-list">
          ${actions.map((act, idx) => `<li><span class="health-action-idx">${idx + 1}</span><span>${escHtml(act)}</span></li>`).join("")}
        </ul>
      </div>` : ""}
    <div class="g2" style="margin-top:10px">
      ${(h.top_positives || []).length ? `
        <div style="background:var(--surface2);padding:12px 14px;border-radius:4px;border-left:3px solid var(--success)">
          <div style="font-size:11px;font-weight:700;color:var(--success);text-transform:uppercase;margin-bottom:6px">Project Strengths</div>
          ${h.top_positives.map(p => `<div style="font-size:12px;color:var(--text-muted);margin-bottom:3px">[+] ${escHtml(p)}</div>`).join("")}
        </div>` : ""}
      ${(h.top_vulnerabilities || []).length ? `
        <div style="background:var(--surface2);padding:12px 14px;border-radius:4px;border-left:3px solid var(--danger)">
          <div style="font-size:11px;font-weight:700;color:var(--danger);text-transform:uppercase;margin-bottom:6px">Key Vulnerabilities</div>
          ${h.top_vulnerabilities.map(v => `<div style="font-size:12px;color:var(--text-muted);margin-bottom:3px">[-] ${escHtml(v)}</div>`).join("")}
        </div>` : ""}
    </div>`;
}

// 5. Scope & Objectives (Strict Layout Order: Objective First, In-Scope, Deliverables, Out-of-Scope)
function renderScope(s, sourceNames = []) {
  if (!s) return;

  // Avoid presenting details from unrelated projects as one objective.
  const objTextEl = document.getElementById("scope-objective-text");
  if (objTextEl) {
    const sourceSelector = document.getElementById("analysis-doc-select");
    const sourceCount = sourceNames.length || (sourceSelector?.value
      ? 1
      : Math.max(0, (sourceSelector?.options.length || 0) - 1));
    if (sourceCount > 1) {
      objTextEl.innerHTML = `
        <div style="font-size:13px;color:var(--warning);line-height:1.6">
          Analysis includes ${sourceCount} documents, which may describe different projects. To avoid combining unrelated objectives, select one project document in the Project Health dashboard and rerun analysis.
        </div>`;
    } else {
      objTextEl.innerHTML = `
        <div style="font-size:15px;font-weight:700;color:#fff;margin-bottom:4px">
          ${escHtml(s.project_title || "Project title not specified")}
        </div>
        <div style="font-size:13px;color:var(--text);line-height:1.6;margin-bottom:8px">
          ${escHtml(s.project_objective || "Not specified in the selected documents.")}
        </div>
        <div style="font-size:11.5px;color:var(--text-dim)">
          <strong>Target Stakeholders:</strong> ${escHtml(s.target_audience || "Not specified")}
        </div>`;
    }
  }

  renderScopeVisuals(s);

  // 2. In-Scope Items Table
  const inScopeEl = document.getElementById("scope-in-panel");
  if (inScopeEl) {
    const items = s.in_scope_items || [];
    if (!items.length) {
      inScopeEl.innerHTML = `<div class="empty"><p>No in-scope items detected.</p></div>`;
    } else {
      inScopeEl.innerHTML = `
        <div class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th style="width:70px">ID</th>
                <th>Requirement / Feature</th>
                <th>Category</th>
                <th>Source Document</th>
              </tr>
            </thead>
            <tbody>
              ${items.map(item => `
                <tr>
                  <td style="color:var(--text-dim);font-family:monospace">${escHtml(item.id)}</td>
                  <td>
                    <div style="font-weight:600;color:var(--text)">${escHtml(item.title)}</div>
                    <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px">${escHtml(item.description || "")}</div>
                  </td>
                  <td><span class="badge badge-blue">${escHtml(item.category || "core_feature")}</span></td>
                  <td><span class="source-tag">${escHtml(item.source_reference || "System Specification")}</span></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    }

  }

  // 3. Key Deliverables Table
  const delivEl = document.getElementById("scope-deliv-panel");
  if (delivEl) {
    const delivs = s.key_deliverables || [];
    if (!delivs.length) {
      delivEl.innerHTML = `<div class="empty"><p>No deliverables recorded.</p></div>`;
    } else {
      delivEl.innerHTML = `
        <div class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th style="width:70px">ID</th>
                <th>Deliverable Description</th>
                <th>Milestone</th>
                <th>Target Date</th>
                <th>Type</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${delivs.map(d => {
                const statusBadge = d.status === "completed" ? "badge-green" : d.status === "in_progress" ? "badge-blue" : "badge-gray";
                return `
                  <tr>
                    <td style="color:var(--text-dim);font-family:monospace">${escHtml(d.id)}</td>
                    <td>
                      <div style="font-weight:600;color:var(--text)">${escHtml(d.title)}</div>
                      <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px">${escHtml(d.description || "")}</div>
                    </td>
                    <td><span class="badge badge-gray">${escHtml(d.milestone && d.milestone !== "Not specified" ? d.milestone : "Not specified")}</span></td>
                    <td style="font-weight:500">${escHtml(d.target_date && d.target_date !== "Not specified" ? d.target_date : "Not specified")}</td>
                    <td><span class="badge badge-blue">${escHtml(d.deliverable_type || "feature")}</span></td>
                    <td><span class="badge ${statusBadge}">${escHtml((d.status || "pending").toUpperCase())}</span></td>
                  </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>`;
    }
  }

  // 4. Out-of-Scope Constraints Table
  const outEl = document.getElementById("scope-out-panel");
  if (outEl) {
    const outItems = s.out_of_scope_items || [];
    if (!outItems.length) {
      outEl.innerHTML = `<div class="empty"><p>No formal out-of-scope boundaries were stated in the selected documents.</p></div>`;
    } else {
      outEl.innerHTML = `
        <div class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th style="width:70px">ID</th>
                <th>Constraint / Excluded Scope</th>
                <th>Rationale / Guardrail</th>
                <th>Source Document</th>
              </tr>
            </thead>
            <tbody>
              ${outItems.map(item => `
                <tr>
                  <td style="color:var(--text-dim);font-family:monospace">${escHtml(item.id)}</td>
                  <td style="font-weight:600;color:var(--text)">${escHtml(item.title)}</td>
                  <td style="font-size:12px;color:var(--text-muted)">${escHtml(item.description || "Excluded from current release")}</td>
                  <td><span class="source-tag">${escHtml(item.source_reference || "Scope Guardrails")}</span></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    }
    const limitations = s.known_limitations || [];
    if (limitations.length) {
      outEl.insertAdjacentHTML("beforeend", `
        <div style="margin-top:16px">
          <div class="card-label">Known limitations stated in the documents (${limitations.length})</div>
          <div class="scope-limitation-list">
            ${limitations.map(item => `
              <article class="scope-limitation">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
                  <strong style="color:var(--text)">${escHtml(item.title)}</strong>
                  <span class="source-tag">${escHtml(item.source_reference || "Source not specified")}</span>
                </div>
                <div style="margin-top:5px;color:var(--text-muted);font-size:12px">${escHtml(item.description)}</div>
              </article>`).join("")}
          </div>
        </div>`);
    }
  }
}

function renderScopeVisuals(scope) {
  const el = document.getElementById("scope-visual-summary");
  if (!el) return;
  const inScope = scope.in_scope_items || [];
  const outScope = scope.out_of_scope_items || [];
  const deliverables = scope.key_deliverables || [];
  const statuses = [
    { key: "completed", label: "Completed", color: "var(--success)" },
    { key: "in_progress", label: "In progress", color: "#4da6ff" },
    { key: "at_risk", label: "At risk", color: "var(--danger)" },
    { key: "pending", label: "Pending", color: "var(--warning)" },
  ];
  const counts = Object.fromEntries(statuses.map(status => [
    status.key,
    deliverables.filter(item => (item.status || "pending").toLowerCase() === status.key).length,
  ]));
  const total = deliverables.length || 1;
  const roadmap = deliverables.slice(0, 6);
  el.innerHTML = `
    <div class="scope-metric">
      <div class="scope-metric-label">In-scope capabilities</div>
      <div class="scope-metric-value">${inScope.length}</div>
      <div style="font-size:11px;color:var(--text-muted)">Requirements identified</div>
    </div>
    <div class="scope-metric">
      <div class="scope-metric-label">Tracked deliverables</div>
      <div class="scope-metric-value">${deliverables.length}</div>
      <div style="font-size:11px;color:var(--text-muted)">Milestones and work items</div>
    </div>
    <div class="scope-metric">
      <div class="scope-metric-label">Out-of-scope boundaries</div>
      <div class="scope-metric-value" style="color:${outScope.length ? "var(--warning)" : "var(--text-muted)"}">${outScope.length}</div>
      <div style="font-size:11px;color:var(--text-muted)">${outScope.length ? "Explicit exclusions found" : "None stated in selected documents"}</div>
    </div>
    <div class="scope-metric">
      <div class="scope-metric-label">Delivery status mix</div>
      <div class="scope-status-track" title="${statuses.map(status => `${status.label}: ${counts[status.key]}`).join(", ")}">
        ${statuses.map(status => `<span style="width:${counts[status.key] / total * 100}%;background:${status.color}" title="${status.label}: ${counts[status.key]}"></span>`).join("")}
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px">
        ${statuses.filter(status => counts[status.key]).map(status => `<span style="font-size:10px;color:var(--text-muted)"><span style="color:${status.color}">●</span> ${status.label} ${counts[status.key]}</span>`).join("")}
      </div>
    </div>
    ${roadmap.length ? `
      <div class="scope-roadmap">
        <div class="scope-metric-label" style="margin-bottom:2px">Deliverable roadmap</div>
        ${roadmap.map(item => {
          const status = (item.status || "pending").toLowerCase();
          const tone = status === "completed" ? "var(--success)" : status === "at_risk" ? "var(--danger)" : status === "in_progress" ? "#4da6ff" : "var(--warning)";
          const progress = status === "completed" ? 100 : status === "in_progress" ? 58 : status === "at_risk" ? 34 : 14;
          return `<div class="scope-roadmap-item">
            <span title="${escHtml(item.title)}" style="color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(item.title || "Deliverable")}</span>
            <div class="scope-roadmap-track"><span style="width:${progress}%;background:${tone}"></span></div>
            <span style="color:${tone};text-align:right">${escHtml(status.replace("_", " "))}</span>
          </div>`;
        }).join("")}
      </div>` : ""}`;
}

// 6. Risk Register & 5x5 Matrix (with Source File Column)
function renderRisks(risks, forecast) {
  renderRiskMatrixGrid(risks);
  const el = document.getElementById("risks-panel");
  if (!el) return;
  if (!risks || !risks.length) {
    el.innerHTML = `<div class="empty"><p>No project risks analyzed yet. Run analysis to populate.</p></div>`;
    return;
  }

  el.innerHTML = `
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th style="width:65px">ID</th>
            <th>Risk Title &amp; Description</th>
            <th>Source Document</th>
            <th>Category</th>
            <th>Prob.</th>
            <th>Impact</th>
            <th>Severity (P x I)</th>
            <th>Status</th>
            <th>Mitigation Strategy</th>
          </tr>
        </thead>
        <tbody>
          ${risks.map(r => {
            const score = r.severity_score || 10;
            const sevClass = score >= 15 ? "sev-high" : score >= 8 ? "sev-medium" : "sev-low";
            const sevLabel = score >= 15 ? "HIGH" : score >= 8 ? "MEDIUM" : "LOW";
            return `
              <tr>
                <td style="font-family:monospace;color:var(--text-dim)">${escHtml(r.id || "RSK")}</td>
                <td>
                  <div style="font-weight:600;color:var(--text)">${escHtml(r.risk_title)}</div>
                  <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px">${escHtml(r.description || "")}</div>
                  ${r.cause && r.cause !== "Not specified" ? `<div style="font-size:11px;color:var(--text-dim);margin-top:2px"><strong>Cause:</strong> ${escHtml(r.cause)}</div>` : ""}
                  ${r.owner && r.owner !== "Not specified" ? `<div style="font-size:11px;color:var(--text-dim)"><strong>Owner:</strong> ${escHtml(r.owner)}</div>` : ""}
                </td>
                <td><span class="source-tag">${escHtml(r.source_reference || "Not specified")}</span></td>
                <td><span class="badge badge-gray">${escHtml(r.category || "General")}</span></td>
                <td style="font-size:11.5px">${escHtml(r.probability || "Not specified")}</td>
                <td style="font-size:11.5px">${escHtml(r.impact || "Not specified")}</td>
                <td>
                  <span class="sev-pill ${sevClass}">${score} (${sevLabel})</span>
                </td>
                <td><span class="badge badge-blue">${escHtml((r.status || "identified").toUpperCase())}</span></td>
                <td style="font-size:12px;color:var(--text);line-height:1.4">${escHtml(r.mitigation_strategy || "Not specified")}</td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>`;
}

function renderRiskMatrixGrid(risks) {
  const container = document.getElementById("risk-matrix-grid-container");
  if (!container) return;
  if (!risks || !risks.length) {
    container.innerHTML = `<div class="empty"><p>Analyze project artifacts to view mapped 5x5 severity matrix.</p></div>`;
    return;
  }

  // Map probability & impact strings or numbers to 1-5
  function toRank(val) {
    if (typeof val === "number") return Math.min(5, Math.max(1, Math.round(val)));
    const s = String(val || "").toLowerCase();
    if (s.includes("crit") || s.includes("very high") || s === "5") return 5;
    if (s.includes("high") || s === "4") return 4;
    if (s.includes("med") || s === "3") return 3;
    if (s.includes("low-med") || s === "2") return 2;
    return 1;
  }

  // Group risks by (prob, impact)
  const cellRisks = {};
  risks.forEach(r => {
    const p = toRank(r.probability);
    const i = toRank(r.impact);
    const key = `${p}_${i}`;
    if (!cellRisks[key]) cellRisks[key] = [];
    cellRisks[key].push(r);
  });

  // Build 5x5 Grid (Rows = Prob 5 down to 1, Cols = Impact 1 up to 5)
  let gridHtml = `
    <div style="display:flex;gap:20px;flex-wrap:wrap;align-items:flex-start">
      <div style="flex:1;min-width:320px;max-width:540px;background:var(--surface2);border:1px solid var(--border);border-radius:var(--radius);padding:14px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
          <span style="font-size:10px;font-weight:700;color:var(--text-dim);text-transform:uppercase">Probability (1-5) &darr; vs Impact (1-5) &rarr;</span>
          <span style="font-size:11px;color:var(--primary-lt);font-weight:600">${risks.length} Mapped Risks</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(5, 1fr);gap:4px;text-align:center">`;

  for (let p = 5; p >= 1; p--) {
    for (let i = 1; i <= 5; i++) {
      const score = p * i;
      const key = `${p}_${i}`;
      const mapped = cellRisks[key] || [];
      const hasRisks = mapped.length > 0;

      let bg = "rgba(34,197,94,0.12)";
      let color = "#86efac";
      let border = "1px solid rgba(34,197,94,0.2)";

      if (score >= 15) {
        bg = hasRisks ? "rgba(239,68,68,0.35)" : "rgba(239,68,68,0.15)";
        color = "#fca5a5";
        border = hasRisks ? "1px solid #ef4444" : "1px solid rgba(239,68,68,0.25)";
      } else if (score >= 8) {
        bg = hasRisks ? "rgba(245,158,11,0.3)" : "rgba(245,158,11,0.12)";
        color = "#fde047";
        border = hasRisks ? "1px solid #f59e0b" : "1px solid rgba(245,158,11,0.25)";
      } else {
        if (hasRisks) {
          bg = "rgba(34,197,94,0.3)";
          border = "1px solid #22c55e";
        }
      }

      const riskBadge = hasRisks 
        ? `<div style="margin-top:2px;font-size:10px;font-weight:700;background:rgba(0,0,0,0.5);border-radius:3px;padding:1px 3px;color:#fff">${mapped.map(m => escHtml(m.id)).join(", ")}</div>`
        : "";

      gridHtml += `
        <div style="background:${bg};border:${border};color:${color};border-radius:4px;padding:6px 2px;min-height:48px;display:flex;flex-direction:column;justify-content:center;align-items:center" title="P:${p} x I:${i} = ${score}${hasRisks ? ' | ' + mapped.map(m => m.risk_title).join(', ') : ''}">
          <div style="font-size:11px;font-weight:700">${score}</div>
          ${riskBadge}
        </div>`;
    }
  }

  gridHtml += `
        </div>
        <div style="display:flex;justify-content:space-between;margin-top:8px;font-size:10.5px;color:var(--text-dim)">
          <span>Impact 1 (Low)</span>
          <span>Impact 3 (Medium)</span>
          <span>Impact 5 (Critical)</span>
        </div>
      </div>
      <div style="flex:1;min-width:280px">
        <div style="font-size:12px;font-weight:600;color:var(--text);margin-bottom:8px">Active Risk Severity Breakdown</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${risks.map(r => {
            const sc = r.severity_score || 10;
            const sevColor = sc >= 15 ? "var(--danger)" : sc >= 8 ? "var(--warning)" : "var(--success)";
            return `
              <div style="display:flex;align-items:center;justify-content:space-between;padding:8px 10px;background:var(--surface2);border-left:3px solid ${sevColor};border-radius:var(--radius-sm)">
                <div>
                  <div style="font-weight:600;font-size:12px;color:var(--text)"><span style="font-family:monospace;color:var(--text-dim)">${escHtml(r.id)}:</span> ${escHtml(r.risk_title)}</div>
                  <div style="font-size:11px;color:var(--text-muted)">Source: ${escHtml(r.source_reference || "Document")} | Cat: ${escHtml(r.category || "General")}</div>
                </div>
                <div style="font-size:12px;font-weight:700;color:${sevColor}">${sc} (P:${r.probability || 'M'} &times; I:${r.impact || 'M'})</div>
              </div>`;
          }).join("")}
        </div>
      </div>
    </div>`;

  container.innerHTML = gridHtml;
}

// 7. Blockers & Action Items
function renderBlockers(blockers) {
  const el = document.getElementById("blockers-panel");
  if (!el) return;
  if (!blockers || !blockers.length) {
    el.innerHTML = `<div class="empty"><p>No blockers or documented unresolved limitations were found in the selected documents.</p></div>`;
    return;
  }
  el.innerHTML = `
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th style="width:65px">ID</th>
            <th>Blocker Description</th>
            <th>Source Document</th>
            <th>Severity</th>
            <th>Assigned Owner</th>
            <th>Resolution Plan</th>
          </tr>
        </thead>
        <tbody>
          ${blockers.map(b => {
            const badgeClass = b.severity === "critical" ? "badge-red" : b.severity === "high" ? "badge-amber" : "badge-blue";
            return `
              <tr>
                <td style="font-family:monospace;color:var(--text-dim)">${escHtml(b.id || "BLK")}</td>
                <td>
                  <div style="font-weight:600;color:var(--text)">${escHtml(b.title)}</div>
                  <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px">${escHtml(b.description || "")}</div>
                </td>
                <td><span class="source-tag">${escHtml(b.source_reference || "Meeting Notes")}</span></td>
                <td><span class="badge ${badgeClass}">${escHtml((b.severity || "medium").toUpperCase())}</span></td>
                <td style="font-weight:500;color:var(--text)">${escHtml(b.assigned_owner || "Unassigned")}</td>
                <td style="font-size:12px;color:var(--text-muted)">${escHtml(b.suggested_resolution || "Under review")}</td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>`;
}

function renderActions(actions) {
  const el = document.getElementById("actions-panel");
  if (!el) return;
  if (!actions || !actions.length) {
    el.innerHTML = `<div class="empty"><p>No action items extracted from documents.</p></div>`;
    return;
  }
  el.innerHTML = `
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th style="width:65px">ID</th>
            <th>Task Description</th>
            <th>Assignee</th>
            <th>Priority</th>
            <th>Due Date</th>
            <th>Status</th>
            <th>Source Document</th>
          </tr>
        </thead>
        <tbody>
          ${actions.map(a => {
            const pBadge = a.priority === "Urgent" || a.priority === "high" ? "badge-red"
              : a.priority === "Medium" ? "badge-amber" : "badge-blue";
            return `
              <tr>
                <td style="font-family:monospace;color:var(--text-dim)">${escHtml(a.id || "ACT")}</td>
                <td style="font-weight:500;color:var(--text)">${escHtml(a.task_description)}</td>
                <td style="color:var(--text)">${escHtml(a.assignee || "Not specified")}</td>
                <td><span class="badge ${pBadge}">${escHtml((a.priority || "Not specified").toUpperCase())}</span></td>
                <td style="color:var(--text-muted);font-size:11.5px">${escHtml(a.due_date || "Not specified")}</td>
                <td><span class="badge badge-gray">${escHtml((a.status || "Pending").toUpperCase())}</span></td>
                <td><span class="source-tag">${escHtml(a.source_reference || "Not specified")}</span></td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>`;
}

// 8. User Stories
function renderStories(stories) {
  const el = document.getElementById("stories-panel");
  if (!el) return;
  if (!stories || !stories.length) {
    el.innerHTML = `<div class="empty"><p>No user stories generated yet.</p></div>`;
    return;
  }
  el.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:14px">
      ${stories.map(s => `
        <div class="card card-sm" style="border-left:3px solid var(--primary);background:var(--surface2)">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px">
            <div style="display:flex;gap:8px;align-items:center">
              <span style="font-family:monospace;font-size:11px;font-weight:700;background:rgba(0,102,204,0.15);color:var(--primary-lt);border:1px solid rgba(0,102,204,0.3);padding:2px 6px;border-radius:4px">${escHtml(s.id)}</span>
              <span style="font-weight:700;font-size:13.5px;color:var(--text)">${escHtml(s.title)}</span>
            </div>
            <div style="display:flex;gap:6px;align-items:center">
              <span class="badge badge-gray" style="font-family:monospace">${escHtml(s.epic_tag || "Feature")}</span>
              ${s.estimated_story_points ? `<span class="badge badge-blue">${escHtml(s.estimated_story_points)} pts</span>` : ""}
              <span class="badge badge-amber">${escHtml(s.priority || "Not specified")}</span>
            </div>
          </div>
          <div style="background:var(--surface);padding:10px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);font-size:12.5px;margin-bottom:10px;line-height:1.6">
            <div style="margin-bottom:2px"><strong style="color:var(--text-muted)">As a</strong> <span style="color:var(--text);font-weight:600">${escHtml(s.as_a)}</span>,</div>
            <div style="margin-bottom:2px"><strong style="color:var(--text-muted)">I want to</strong> <span style="color:#60a5fa">${escHtml(s.i_want_to)}</span>,</div>
            <div><strong style="color:var(--text-muted)">So that</strong> <span style="color:var(--success)">${escHtml(s.so_that)}</span>.</div>
          </div>
          ${s.source_reference ? `<div style="font-size:11px;color:var(--text-dim);margin-bottom:6px">Source: <span class="source-tag">${escHtml(s.source_reference)}</span></div>` : ""}
          <div>
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:var(--text-dim);margin-bottom:6px">Gherkin Acceptance Criteria:</div>
            <ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:5px">
              ${(s.acceptance_criteria || []).map(ac => `
                <li style="display:flex;gap:8px;align-items:flex-start;font-size:12px;line-height:1.5;color:var(--text)">
                  <span style="color:var(--primary-lt);font-weight:700">&bull;</span>
                  <span>${escHtml(ac)}</span>
                </li>`).join("")}
            </ul>
          </div>
        </div>`).join("")}
    </div>`;
}

// ═══════════════════════════════════════════════════
//  DOCUMENTATION GENERATION & REVIEW SCREEN
// ═══════════════════════════════════════════════════
function renderDocSourceSelector(docs) {
  const container = document.getElementById("doc-selector-list");
  if (!container) return;
  if (!docs || !docs.length) {
    container.innerHTML = `<span style="font-size:12px;color:var(--text-dim)">No indexed documents yet.</span>`;
    return;
  }
  container.innerHTML = docs.map(d => `
    <label class="doc-select-pill">
      <input type="checkbox" class="doc-src-cb" value="${escHtml(d.document_id)}">
      <span>${escHtml(d.file_name)}</span>
      <span style="font-size:10px;color:var(--text-dim)">(${d.chunks_count || 0})</span>
    </label>
  `).join("");
}

function getSelectedDocIds() {
  const cbs = Array.from(document.querySelectorAll(".doc-src-cb:checked"));
  return cbs.map(cb => cb.value).filter(Boolean);
}

async function generateDocumentation() {
  const btn = document.getElementById("btn-generate-docs");
  const topBtn = document.getElementById("btn-generate-docs-top");
  const selectedIds = getSelectedDocIds();
  if (!selectedIds.length) {
    toast("Select one or more source documents from a single project before generating.", "info");
    return;
  }
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spin"></span> Generating...`;
  }
  if (topBtn) {
    topBtn.disabled = true;
    topBtn.innerHTML = `<span class="spin"></span> Generating...`;
  }
  toast("Running Documentation Generation workflow...", "info");
  try {
    const r = await fetch("/api/agents/documentation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_ids: selectedIds }),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Documentation generation failed");
    }
    const doc = await r.json();
    currentDocumentation = doc;
    renderEngineBanner(doc.engine_used, doc.llm_error);
    renderStories(doc.user_stories);
    renderDocumentationReview(doc);
    if (doc.llm_error) {
      toast(`Documentation fallback (${doc.engine_used || "Local Heuristic Engine"}): ${doc.llm_error}`, "error");
    } else {
      toast(`Documentation generated (${doc.engine_used || "Local Heuristic Engine"})`, "success");
    }
  } catch (e) {
    toast("Documentation error: " + e.message, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Generate Documentation";
    }
    if (topBtn) {
      topBtn.disabled = false;
      topBtn.textContent = "Generate All";
    }
  }
}

function switchDocTab(tabName) {
  currentDocTab = tabName;
  document.querySelectorAll("#doc-review-tabs .doc-tab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  ["stories", "risks", "actions"].forEach(t => {
    const panel = document.getElementById(`doc-tab-${t}`);
    if (panel) panel.classList.toggle("active", t === tabName);
  });
}

function _reviewBadgeHtml(status) {
  const st = (status || "draft").toLowerCase();
  if (st === "approved") return `<span class="badge badge-green">APPROVED</span>`;
  if (st === "rejected") return `<span class="badge badge-red">REJECTED</span>`;
  return `<span class="badge badge-amber">DRAFT</span>`;
}

function _reviewButtonsHtml(itemType, itemId, status) {
  const st = (status || "draft").toLowerCase();
  return `
    <div class="review-actions">
      <button type="button" class="btn btn-outline btn-sm" data-doc-action="edit" data-item-type="${escHtml(itemType)}" data-item-id="${escHtml(itemId)}">Edit</button>
      <button type="button" class="btn btn-outline btn-sm" style="${st === "approved" ? "border-color:var(--success);color:var(--success)" : ""}" data-doc-action="approve" data-item-type="${escHtml(itemType)}" data-item-id="${escHtml(itemId)}">Approve</button>
      <button type="button" class="btn btn-danger btn-sm" data-doc-action="reject" data-item-type="${escHtml(itemType)}" data-item-id="${escHtml(itemId)}">Reject</button>
    </div>`;
}

function _documentationRiskScore(risk) {
  const scoreFor = value => {
    const label = String(value || "").replace(/^Suggested:\s*/i, "").trim().toLowerCase();
    return ({ low: 1, medium: 2, high: 3 })[label] || null;
  };
  const likelihood = Number.isInteger(risk.likelihood_score) ? risk.likelihood_score : scoreFor(risk.probability);
  const impact = Number.isInteger(risk.impact_score) ? risk.impact_score : scoreFor(risk.impact);
  if (!likelihood || !impact) return "Not specified";
  const score = Number.isInteger(risk.risk_score) ? risk.risk_score : likelihood * impact;
  const band = risk.risk_band || (score <= 2 ? "Low" : score <= 4 ? "Medium" : score <= 8 ? "High" : "Critical");
  return `${likelihood} × ${impact} = ${score}/9 (${band})`;
}

function _supportingFooterHtml(item) {
  const src = escHtml(item.source_reference || "Not specified");
  const sent = escHtml(item.supporting_sentence || "Not specified");
  return `
    <div class="supporting-quote">
      <div style="margin-bottom:3px"><strong>Source File:</strong> <span class="source-tag">${src}</span></div>
      <div><strong>Supporting Sentence:</strong> &ldquo;${sent}&rdquo;</div>
    </div>`;
}

function renderDocumentationReview(doc) {
  const stories = doc?.user_stories || [];
  const risks = doc?.risk_register || [];
  const actions = doc?.action_items || [];

  setText("cnt-doc-stories", stories.length);
  setText("cnt-doc-risks", risks.length);
  setText("cnt-doc-actions", actions.length);

  const msgEl = document.getElementById("doc-generation-message");
  if (msgEl) {
    if (doc?.message) {
      msgEl.style.display = "block";
      msgEl.textContent = doc.message;
    } else {
      msgEl.style.display = "none";
      msgEl.textContent = "";
    }
  }

  const storiesPanel = document.getElementById("doc-tab-stories");
  if (storiesPanel) {
    if (!stories.length) {
      storiesPanel.innerHTML = `<div class="empty"><p>${escHtml(doc?.message || "No user stories generated yet.")}</p></div>`;
    } else {
      storiesPanel.innerHTML = `
        <div class="tbl-wrap doc-story-table-wrap">
          <table class="tbl doc-story-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Feature / Module</th>
                <th>Role</th>
                <th>User Story</th>
                <th>Acceptance Criteria</th>
                <th>Priority</th>
                <th>Status</th>
                <th>Evidence</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              ${stories.map(s => {
                const key = `user_stories:${s.id}`;
                const st = (s.review_status || "draft").toLowerCase();
                const isEditing = editingDocKey === key;
                const criteria = (s.acceptance_criteria || []).length
                  ? `<ul class="doc-story-criteria">${s.acceptance_criteria.map(criterion => `<li>${escHtml(criterion)}</li>`).join("")}</ul>`
                  : `<span class="doc-story-muted">Not specified</span>`;
                return `
                  <tr class="doc-story-row ${escHtml(st)}">
                    <td class="doc-story-id">${escHtml(s.id)}</td>
                    <td>
                      <strong>${escHtml(s.epic_tag || s.title)}</strong>
                      <div class="doc-story-muted">${escHtml(s.title)}</div>
                    </td>
                    <td>${escHtml(s.as_a || "Not specified")}</td>
                    <td class="doc-story-text">
                      <strong>As a</strong> ${escHtml(s.as_a || "User")},
                      <strong>I want</strong> ${escHtml(s.i_want_to)},
                      <strong>so that</strong> ${escHtml(s.so_that)}.
                    </td>
                    <td>${criteria}</td>
                    <td><span class="badge badge-blue">${escHtml(s.priority || "Not specified")}</span></td>
                    <td>
                      <span class="badge badge-gray">${escHtml(s.status || "Draft")}</span>
                      <div style="margin-top:5px">${_reviewBadgeHtml(st)}</div>
                    </td>
                    <td>
                      <details class="doc-story-evidence">
                        <summary>Evidence</summary>
                        ${_supportingFooterHtml(s)}
                      </details>
                    </td>
                    <td>${_reviewButtonsHtml("user_stories", s.id, st)}</td>
                  </tr>
                  ${isEditing ? `
                    <tr class="doc-story-edit-row">
                      <td colspan="9">
                        <form class="review-edit-form" data-doc-form="user_stories" data-item-id="${escHtml(s.id)}">
                          <label>Title <input name="title" value="${escHtml(s.title)}"></label>
                          <label>As a (Role) <input name="as_a" value="${escHtml(s.as_a)}"></label>
                          <label>I want (Feature) <input name="i_want_to" value="${escHtml(s.i_want_to)}"></label>
                          <label>So that (Benefit) <input name="so_that" value="${escHtml(s.so_that)}"></label>
                          <label>Priority <input name="priority" value="${escHtml(s.priority || "Not specified")}"></label>
                          <label>Status <input name="status" value="${escHtml(s.status || "Draft")}"></label>
                          <div style="display:flex;gap:8px">
                            <button type="submit" class="btn btn-primary btn-sm">Save Edits</button>
                            <button type="button" class="btn btn-outline btn-sm" data-doc-action="cancel-edit">Cancel</button>
                          </div>
                        </form>
                      </td>
                    </tr>` : ""}
                `;
              }).join("")}
            </tbody>
          </table>
        </div>`;
    }
  }

  const risksPanel = document.getElementById("doc-tab-risks");
  if (risksPanel) {
    if (!risks.length) {
      risksPanel.innerHTML = `<div class="empty"><p>No risk register items extracted yet.</p></div>`;
    } else {
      risksPanel.innerHTML = risks.map(r => {
        const key = `risk_register:${r.id}`;
        const st = (r.review_status || "draft").toLowerCase();
        const isEditing = editingDocKey === key;
        return `
          <div class="review-card ${escHtml(st)}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;margin-bottom:8px">
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <span style="font-family:monospace;font-size:11px;font-weight:700;color:var(--primary-lt)">${escHtml(r.id)}</span>
                <strong style="font-size:13.5px;color:var(--text)">${escHtml(r.risk_title)}</strong>
                ${_reviewBadgeHtml(st)}
                <span class="badge badge-blue">Score &amp; Severity: ${escHtml(_documentationRiskScore(r))}</span>
              </div>
              ${_reviewButtonsHtml("risk_register", r.id, st)}
            </div>
            <div style="font-size:12px;color:var(--text-muted);display:grid;gap:4px">
              <div><strong>Category:</strong> ${escHtml(r.category || "Not specified")}</div>
              <div><strong>Cause:</strong> ${escHtml(r.cause || "Not specified")}</div>
              <div><strong>Impact:</strong> ${escHtml(r.impact || "Not specified")} &bull; <strong>Probability:</strong> ${escHtml(r.probability || "Not specified")} &bull; <strong>Status:</strong> ${escHtml(r.status || "identified")} &bull; <strong>Owner:</strong> ${escHtml(r.owner || "Not specified")}</div>
              <div><strong>Mitigation:</strong> ${escHtml(r.mitigation_strategy || "Not specified")}</div>
            </div>
            ${_supportingFooterHtml(r)}
            ${isEditing ? `
              <form class="review-edit-form" data-doc-form="risk_register" data-item-id="${escHtml(r.id)}">
                <label>Risk Title <input name="risk_title" value="${escHtml(r.risk_title)}"></label>
                <label>Cause <input name="cause" value="${escHtml(r.cause || "Not specified")}"></label>
                <label>Owner <input name="owner" value="${escHtml(r.owner || "Not specified")}"></label>
                <label>Probability <input name="probability" value="${escHtml(r.probability || "Not specified")}"></label>
                <label>Impact <input name="impact" value="${escHtml(r.impact || "Not specified")}"></label>
                <label>Status <input name="status" value="${escHtml(r.status || "identified")}"></label>
                <label>Mitigation <input name="mitigation_strategy" value="${escHtml(r.mitigation_strategy || "")}"></label>
                <div style="display:flex;gap:8px">
                  <button type="submit" class="btn btn-primary btn-sm">Save Edits</button>
                  <button type="button" class="btn btn-outline btn-sm" data-doc-action="cancel-edit">Cancel</button>
                </div>
              </form>` : ""}
          </div>`;
      }).join("");
    }
  }

  const actionsPanel = document.getElementById("doc-tab-actions");
  if (actionsPanel) {
    if (!actions.length) {
      actionsPanel.innerHTML = `<div class="empty"><p>No action items extracted yet.</p></div>`;
    } else {
      actionsPanel.innerHTML = actions.map(a => {
        const key = `action_items:${a.id}`;
        const st = (a.review_status || "draft").toLowerCase();
        const isEditing = editingDocKey === key;
        return `
          <div class="review-card ${escHtml(st)}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;margin-bottom:8px">
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <span style="font-family:monospace;font-size:11px;font-weight:700;color:var(--primary-lt)">${escHtml(a.id)}</span>
                <strong style="font-size:13px;color:var(--text)">${escHtml(a.task_description)}</strong>
                ${_reviewBadgeHtml(st)}
              </div>
              <div class="review-actions">
                ${(a.status || "").toLowerCase() !== "completed" ? `<button type="button" class="btn btn-outline btn-sm" data-doc-action="complete" data-item-type="action_items" data-item-id="${escHtml(a.id)}">Mark Complete</button>` : `<span class="badge badge-green">Completed</span>`}
                ${_reviewButtonsHtml("action_items", a.id, st)}
              </div>
            </div>
            <div style="font-size:12px;color:var(--text-muted)">
              <strong>Owner:</strong> ${escHtml(a.assignee || "Not specified")} &bull;
              <strong>Deadline:</strong> ${escHtml(a.due_date || "Not specified")} &bull;
              <strong>Priority:</strong> ${escHtml(a.priority || "Not specified")} &bull;
              <strong>Status:</strong> ${escHtml(a.status || "Pending")} &bull;
              <strong>Origin:</strong> ${escHtml(a.origin || "Not specified")} &bull;
              <strong>Related Issue:</strong> ${escHtml(a.related_risk_or_blocker || "None")}
            </div>
            ${_supportingFooterHtml(a)}
            ${isEditing ? `
              <form class="review-edit-form" data-doc-form="action_items" data-item-id="${escHtml(a.id)}">
                <label>Action <input name="task_description" value="${escHtml(a.task_description)}"></label>
                <label>Owner <input name="assignee" value="${escHtml(a.assignee || "Not specified")}"></label>
                <label>Deadline <input name="due_date" value="${escHtml(a.due_date || "Not specified")}"></label>
                <label>Priority <input name="priority" value="${escHtml(a.priority || "Not specified")}"></label>
                <label>Origin <input name="origin" value="${escHtml(a.origin || "Not specified")}"></label>
                <label>Status <input name="status" value="${escHtml(a.status || "Pending")}"></label>
                <div style="display:flex;gap:8px">
                  <button type="submit" class="btn btn-primary btn-sm">Save Edits</button>
                  <button type="button" class="btn btn-outline btn-sm" data-doc-action="cancel-edit">Cancel</button>
                </div>
              </form>` : ""}
          </div>`;
      }).join("");
    }
  }

}

async function patchDocItem(itemType, itemId, updates) {
  try {
    const r = await fetch(`/api/agents/documentation/${encodeURIComponent(itemType)}/${encodeURIComponent(itemId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Failed to update item");
    }
    const updated = await r.json();
    currentDocumentation = updated;
    editingDocKey = null;
    renderDocumentationReview(updated);
    renderStories(updated.user_stories);
    toast("Saved documentation update to disk", "success");
  } catch (e) {
    toast("Save failed: " + e.message, "error");
  }
}

// ═══════════════════════════════════════════════════
//  RAG SEMANTIC SEARCH
// ═══════════════════════════════════════════════════
async function ragSearch() {
  const q = document.getElementById("rag-query-input")?.value?.trim();
  const topK = document.getElementById("rag-topk")?.value || 5;
  const el = document.getElementById("rag-results");
  if (!q) { toast("Please enter a search query", "info"); return; }

  el.innerHTML = `<div style="text-align:center;padding:24px"><span class="spin"></span><p style="margin-top:8px;color:var(--text-muted)">Executing vector similarity retrieval...</p></div>`;

  try {
    const r = await fetch("/api/rag/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q, top_k: parseInt(topK) }),
    });
    if (!r.ok) throw new Error(await r.text());
    const data = await r.json();
    const results = data.results || [];

    if (!results.length) {
      el.innerHTML = `<div class="empty"><p>No matching chunks found for query "${escHtml(q)}".</p></div>`;
      return;
    }

    el.innerHTML = results.map((item, i) => `
      <div class="card card-sm" style="margin-bottom:10px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <span class="source-tag">${escHtml(item.source_name || "Document")} (Chunk #${item.chunk_index ?? i})</span>
          <span class="badge badge-blue">Similarity Score: ${(item.score || 0).toFixed(3)}</span>
        </div>
        <div style="font-size:12.5px;color:var(--text);line-height:1.6;white-space:pre-wrap">${escHtml(item.excerpt || item.content || "")}</div>
      </div>`).join("");
  } catch (e) {
    el.innerHTML = `<div style="padding:12px;background:rgba(239,68,68,0.1);color:var(--danger);border-radius:4px;font-size:12px">Search failed: ${escHtml(e.message)}</div>`;
    toast("Search error", "error");
  }
}

// ═══════════════════════════════════════════════════
//  GROUNDED CONVERSATIONAL ASSISTANT
// ═══════════════════════════════════════════════════
function appendChatBubble(role, html) {
  const msgs = document.getElementById("chat-messages");
  if (!msgs) return null;
  const row = document.createElement("div");
  row.className = `msg-row ${role}`;
  row.innerHTML = `<div class="msg-bubble">${html}</div>`;
  msgs.appendChild(row);
  msgs.scrollTop = msgs.scrollHeight;
  return row;
}

function renderWorkflowPanel(trace) {
  const listEl = document.getElementById("workflow-steps-list");
  const subEl = document.getElementById("workflow-subtitle");
  if (!listEl) return;

  if (!trace || !trace.steps || !trace.steps.length) {
    if (subEl) subEl.textContent = "Ask a question to trace the 6-step grounded RAG pipeline.";
    listEl.querySelectorAll(".workflow-step").forEach(el => {
      el.classList.remove("active", "warn");
    });
    return;
  }

  if (subEl) {
    const intentLabel = trace.intent ? `Intent: ${trace.intent}` : "General query";
    subEl.textContent = `${intentLabel} • Session ${trace.session_id || ""}`;
  }

  listEl.innerHTML = trace.steps.map((st, idx) => {
    const cls = st.completed ? "active" : "warn";
    return `
      <div class="workflow-step ${cls}" data-step="${escHtml(st.id)}">
        <div class="workflow-num">${idx + 1}</div>
        <div style="min-width:0">
          <div style="font-weight:600;font-size:12px;color:var(--text)">${escHtml(st.label)}</div>
          <div style="font-size:11px;color:var(--text-muted);word-break:break-word">${escHtml(st.detail || "")}</div>
        </div>
      </div>`;
  }).join("");
}

async function sendChat(overrideQuery = null) {
  const input = document.getElementById("chat-input");
  const q = (overrideQuery !== null ? overrideQuery : input?.value)?.trim();
  if (!q) return;
  if (input && overrideQuery === null) input.value = "";

  // Append user message
  appendChatBubble("user", escHtml(q));
  chatHistory.push({ role: "user", content: q });

  const typingEl = document.getElementById("chat-typing");
  if (typingEl) typingEl.style.display = "flex";

  try {
    const r = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: q,
        top_k: 5,
        session_id: chatSessionId,
        conversation_history: chatHistory,
      }),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Chat request failed");
    }
    const data = await r.json();
    if (data.session_id) chatSessionId = data.session_id;
    if (typingEl) typingEl.style.display = "none";

    const isGrounded = data.grounded !== false;
    const groundedBadge = isGrounded
      ? `<span class="badge badge-green">Grounded</span>`
      : `<span class="badge badge-amber">Not found in documents</span>`;

    const confPct = Math.round(((data.confidence ?? data.confidence_score) || 0) * 100);
    let html = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap">
        ${groundedBadge}
        <span style="font-size:10.5px;color:var(--text-dim)">Confidence: ${confPct}% &bull; Intent: ${escHtml(data.intent || "general")}</span>
      </div>
      <div style="white-space:pre-wrap">${escHtml(data.answer || "No response received.")}</div>`;

    // Render expandable source cards
    const srcItems = (data.sources && data.sources.length)
      ? data.sources
      : (data.citations || []).map(c => ({
          file: c.document_name,
          snippet: c.excerpt,
          score: c.score,
          reference: c.reference || `Chunk #${c.chunk_index ?? 0}`,
        }));

    if (srcItems.length) {
      html += `
        <div class="citation-list">
          <div style="font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--text-dim)">Sources (${srcItems.length})</div>
          ${srcItems.map(s => `
            <details class="citation-card">
              <summary>
                <span><span class="source-tag">${escHtml(s.file)}</span> <span style="color:var(--text-dim)">${escHtml(s.reference || "")}</span></span>
                <span class="badge badge-blue">${((s.score || 0) * 100).toFixed(0)}%</span>
              </summary>
              <div class="citation-snippet">${escHtml(s.snippet || "")}</div>
            </details>`).join("")}
        </div>`;
    }

    html += `
      <div style="font-size:10.5px;color:var(--text-dim);margin-top:7px">
        Engine: <strong>${escHtml(data.engine_used || "Local Heuristic Engine")}</strong>
      </div>`;

    if (data.llm_error) {
      html += `
        <div style="margin-top:6px;padding:6px 8px;border-radius:4px;background:rgba(239,68,68,0.12);border:1px solid rgba(239,68,68,0.4);color:#fecaca;font-size:11px">
          <strong>LLM Error (fallback used):</strong> ${escHtml(data.llm_error)}
        </div>`;
      toast(`Chat fallback (${data.engine_used}): ${data.llm_error}`, "error");
    }

    appendChatBubble("bot", html);
    chatHistory.push({ role: "assistant", content: data.answer || "" });
    renderWorkflowPanel(data.trace);

    // Render suggested follow-ups
    const followWrap = document.getElementById("chat-followups");
    if (followWrap) {
      followWrap.innerHTML = "";
      if (data.suggested_followups && data.suggested_followups.length) {
        data.suggested_followups.forEach(fu => {
          const pill = document.createElement("button");
          pill.className = "followup-pill";
          pill.textContent = fu;
          pill.onclick = () => sendChat(fu);
          followWrap.appendChild(pill);
        });
      }
    }
  } catch (e) {
    if (typingEl) typingEl.style.display = "none";
    appendChatBubble("bot", `<span style="color:var(--danger)">Error: ${escHtml(e.message)}</span>`);
    toast("Chat error: " + e.message, "error");
  }
}

// ═══════════════════════════════════════════════════
//  EXPORT REPORTS
// ═══════════════════════════════════════════════════
function isApprovedOnlyChecked() {
  const docPage = document.getElementById("page-documentation");
  if (docPage && docPage.classList.contains("active")) {
    return Boolean(document.getElementById("doc-approved-only")?.checked);
  }
  return Boolean(document.getElementById("export-approved-only")?.checked || document.getElementById("doc-approved-only")?.checked);
}

function exportUrl(format, artifact = null) {
  const params = new URLSearchParams({ approved_only: String(isApprovedOnlyChecked()) });
  if (artifact) params.set("artifact", artifact);
  return `/api/export/${format}?${params.toString()}`;
}

function startExport(url, filename, message) {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  setTimeout(() => link.remove(), 1000);
  toast(message, "success");
}

function exportMarkdown() {
  startExport(exportUrl("markdown"), "Project_Intelligence_Report.md", "Markdown report download started");
}

function exportJSON() {
  startExport(exportUrl("json"), "Project_Intelligence_Data.json", "JSON report download started");
}

function exportCSV() {
  startExport(exportUrl("csv"), "Project_Documentation_Export.csv", "CSV export download started");
}

function exportDocumentationArtifact(artifact, format) {
  const extension = format === "excel" ? "xlsx" : "csv";
  const filename = artifact ? `${artifact}.${extension}` : "project_documentation_workbook.xlsx";
  const message = `${artifact ? artifact.replaceAll("_", " ") : "Full workbook"} download started`;
  startExport(exportUrl(format, artifact), filename, message);
}

// ═══════════════════════════════════════════════════
//  SETTINGS & API KEY CONFIGURATION
// ═══════════════════════════════════════════════════
async function openSettings() {
  const m = document.getElementById("settings-modal");
  if (m) m.classList.add("open");
  const statusEl = document.getElementById("key-status");
  if (statusEl) statusEl.innerHTML = "";
  try {
    const r = await fetch("/api/export/status");
    if (!r.ok) return;
    const d = await r.json();
    const gBadge = document.getElementById("badge-gemini-state");
    const oBadge = document.getElementById("badge-openai-state");
    const modelSel = document.getElementById("select-gemini-model");
    if (gBadge) {
      gBadge.className = `badge ${d.gemini_configured ? "badge-green" : "badge-gray"}`;
      gBadge.textContent = d.gemini_configured ? "Configured" : "Not Set";
    }
    if (oBadge) {
      oBadge.className = `badge ${d.openai_configured ? "badge-green" : "badge-gray"}`;
      oBadge.textContent = d.openai_configured ? "Configured" : "Not Set";
    }
    if (modelSel && d.gemini_model) {
      if (!Array.from(modelSel.options).some(opt => opt.value === d.gemini_model)) {
        const opt = document.createElement("option");
        opt.value = d.gemini_model;
        opt.textContent = d.gemini_model;
        modelSel.appendChild(opt);
      }
      modelSel.value = d.gemini_model;
    }
  } catch (e) {
    console.error("openSettings status load failed:", e);
  }
}
function closeSettings() {
  const m = document.getElementById("settings-modal");
  if (m) m.classList.remove("open");
}

async function clearProviderKey(provider) {
  const statusEl = document.getElementById("key-status");
  try {
    const payload = provider === "gemini"
      ? { clear_gemini: true, persist_env: Boolean(document.getElementById("chk-persist-env")?.checked) }
      : { clear_openai: true, persist_env: Boolean(document.getElementById("chk-persist-env")?.checked) };
    const r = await fetch("/api/export/settings/keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (provider === "gemini") {
      const inp = document.getElementById("input-gemini-key");
      if (inp) inp.value = "";
    } else {
      const inp = document.getElementById("input-openai-key");
      if (inp) inp.value = "";
    }
    await openSettings();
    loadStatus();
    if (statusEl) {
      statusEl.innerHTML = `<div style="padding:8px 10px;border-radius:4px;background:var(--surface2);color:var(--text-muted)">Cleared ${escHtml(provider.toUpperCase())} key. Active: <strong>${escHtml(d.active_provider)}</strong></div>`;
    }
    toast(`${provider.toUpperCase()} key cleared`, "info");
  } catch (e) {
    toast("Failed to clear key: " + e.message, "error");
  }
}

async function saveKeys() {
  const gk = document.getElementById("input-gemini-key")?.value?.trim();
  const ok = document.getElementById("input-openai-key")?.value?.trim();
  const gm = document.getElementById("select-gemini-model")?.value?.trim();
  const persistEnv = Boolean(document.getElementById("chk-persist-env")?.checked);
  const statusEl = document.getElementById("key-status");
  const btn = document.getElementById("btn-save-keys");

  if (ok && !ok.startsWith("sk-")) {
    if (statusEl) {
      statusEl.innerHTML = `<div style="padding:8px 10px;border-radius:4px;background:rgba(239,68,68,0.12);border:1px solid rgba(239,68,68,0.35);color:#fecaca">Invalid OpenAI key format: OpenAI secret keys must start with <code>sk-</code> (detected <code>${escHtml(ok.slice(0, 6))}...</code>). Check platform.openai.com/api-keys or click Clear on OpenAI.</div>`;
    }
    return;
  }

  if (btn) { btn.disabled = true; btn.textContent = "Verifying..."; }
  if (statusEl) {
    statusEl.innerHTML = `<div style="color:var(--text-muted)">Testing provider connectivity...</div>`;
  }

  try {
    const r = await fetch("/api/export/settings/keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        gemini_api_key: gk || null,
        openai_api_key: ok || null,
        gemini_model: gm || null,
        test_connection: true,
        persist_env: persistEnv,
      }),
    });
    const d = await r.json();
    const ver = d.verification || {};
    const rows = [];
    if (ver.gemini && ver.gemini.configured) {
      rows.push(`<div style="color:${ver.gemini.ok ? "var(--success)" : "var(--danger)"};margin-bottom:4px"><strong>Gemini:</strong> ${escHtml(ver.gemini.message)}</div>`);
    }
    if (ver.openai && ver.openai.configured) {
      rows.push(`<div style="color:${ver.openai.ok ? "var(--success)" : "var(--warning)"};margin-bottom:4px"><strong>OpenAI:</strong> ${escHtml(ver.openai.message)}</div>`);
    }
    if (statusEl) {
      statusEl.innerHTML = `
        <div style="padding:10px;border-radius:4px;background:var(--surface2);border:1px solid var(--border)">
          <div style="margin-bottom:6px;color:var(--text)">Active Provider: <strong>${escHtml(d.active_provider)}</strong></div>
          ${rows.join("") || '<div style="color:var(--text-muted)">No API keys configured (using Local Heuristic Engine).</div>'}
        </div>`;
    }
    const gBadge = document.getElementById("badge-gemini-state");
    const oBadge = document.getElementById("badge-openai-state");
    const modelSel = document.getElementById("select-gemini-model");
    if (modelSel && d.gemini_model) modelSel.value = d.gemini_model;
    if (gBadge) {
      gBadge.className = `badge ${d.gemini_configured ? "badge-green" : "badge-gray"}`;
      gBadge.textContent = d.gemini_configured ? "Configured" : "Not Set";
    }
    if (oBadge) {
      oBadge.className = `badge ${d.openai_configured ? "badge-green" : "badge-gray"}`;
      oBadge.textContent = d.openai_configured ? "Configured" : "Not Set";
    }
    loadStatus();

    const anyFailed = (ver.gemini?.configured && !ver.gemini?.ok) || (ver.openai?.configured && !ver.openai?.ok);
    const anyWorked = ver.gemini?.ok || ver.openai?.ok;
    if (anyWorked && !anyFailed) {
      toast(`Verified & active: ${d.active_provider}`, "success");
      setTimeout(closeSettings, 1200);
    } else if (anyWorked) {
      toast(`Active: ${d.active_provider} (check warning in Settings)`, "info");
    } else {
      toast("API verification failed — see Settings details", "error");
    }
  } catch (e) {
    if (statusEl) {
      statusEl.innerHTML = `<div style="color:var(--danger)">Failed to update keys: ${escHtml(e.message)}</div>`;
    }
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Save & Verify Keys"; }
  }
}

// ═══════════════════════════════════════════════════
//  EVENT LISTENERS BINDING
// ═══════════════════════════════════════════════════
function initButtons() {
  // Header buttons
  safeOn("btn-load-samples",      "click", loadSamples);
  safeOn("btn-load-samples-page", "click", loadSamples);
  safeOn("btn-clear-all-docs",    "click", clearAllDocs);
  safeOn("btn-run-pipeline",      "click", () => runPipeline());
  safeOn("btn-open-settings",     "click", openSettings);

  // Dashboard refresh
  safeOn("btn-refresh-dashboard", "click", loadLatestAnalysis);

  // Settings modal
  safeOn("btn-close-settings",   "click", closeSettings);
  safeOn("btn-close-settings2",  "click", closeSettings);
  safeOn("btn-save-keys",        "click", saveKeys);
  safeOn("btn-clear-gemini-key", "click", () => clearProviderKey("gemini"));
  safeOn("btn-clear-openai-key", "click", () => clearProviderKey("openai"));

  // Agents page
  safeOn("btn-agents-run",      "click", () => runPipeline());

  // RAG Search
  safeOn("btn-rag-search",      "click", ragSearch);
  const ragInput = document.getElementById("rag-query-input");
  if (ragInput) ragInput.addEventListener("keydown", e => { if (e.key === "Enter") ragSearch(); });

  // Grounded Chat
  safeOn("btn-send-chat",       "click", () => sendChat());
  document.querySelectorAll(".starter-btn").forEach(btn => {
    btn.addEventListener("click", () => sendChat(btn.dataset.q || btn.textContent));
  });
  safeOn("btn-clear-chat",      "click", () => {
    chatHistory = [];
    chatSessionId = null;
    renderWorkflowPanel(null);
    const msgs = document.getElementById("chat-messages");
    if (msgs) {
      msgs.innerHTML = `
        <div class="msg-row bot">
          <div class="msg-bubble">Conversation history cleared. Upload documents or ask a question regarding the project.</div>
        </div>`;
    }
    const followWrap = document.getElementById("chat-followups");
    if (followWrap) followWrap.innerHTML = "";
    toast("Chat cleared", "info");
  });
  const chatInput = document.getElementById("chat-input");
  if (chatInput) chatInput.addEventListener("keydown", e => { if (e.key === "Enter") sendChat(); });

  // Export buttons
  safeOn("btn-export-md",       "click", exportMarkdown);
  safeOn("btn-export-json",     "click", exportJSON);
  safeOn("btn-export-csv",      "click", exportCSV);
  safeOn("btn-doc-export-md",   "click", exportMarkdown);
  safeOn("btn-doc-export-json", "click", exportJSON);
  safeOn("btn-doc-export-csv",  "click", exportCSV);

  // Sync approved-only toggles
  const docAppCb = document.getElementById("doc-approved-only");
  const expAppCb = document.getElementById("export-approved-only");
  if (docAppCb && expAppCb) {
    docAppCb.addEventListener("change", () => { expAppCb.checked = docAppCb.checked; });
    expAppCb.addEventListener("change", () => { docAppCb.checked = expAppCb.checked; });
  }

  // Documentation Generation & Review screen
  safeOn("btn-generate-docs", "click", generateDocumentation);
  safeOn("btn-generate-docs-top", "click", generateDocumentation);
  safeOn("btn-doc-export-workbook", "click", () => exportDocumentationArtifact(null, "excel"));
  safeOn("btn-select-all-docs", "click", () => {
    const cbs = Array.from(document.querySelectorAll(".doc-src-cb"));
    const allChecked = cbs.length > 0 && cbs.every(c => c.checked);
    cbs.forEach(c => { c.checked = !allChecked; });
  });
  document.querySelectorAll("#doc-review-tabs .doc-tab").forEach(btn => {
    btn.addEventListener("click", () => switchDocTab(btn.dataset.tab));
  });

  const docPage = document.getElementById("page-documentation");
  if (docPage) {
    docPage.addEventListener("click", e => {
      const exportButton = e.target.closest("[data-artifact-export]");
      if (exportButton) {
        exportDocumentationArtifact(exportButton.dataset.artifactExport, exportButton.dataset.exportFormat);
        return;
      }
      const btn = e.target.closest("[data-doc-action]");
      if (!btn) return;
      const action = btn.dataset.docAction;
      const itemType = btn.dataset.itemType;
      const itemId = btn.dataset.itemId;
      if (action === "edit") {
        editingDocKey = `${itemType}:${itemId}`;
        renderDocumentationReview(currentDocumentation);
      } else if (action === "cancel-edit") {
        editingDocKey = null;
        renderDocumentationReview(currentDocumentation);
      } else if (action === "approve") {
        patchDocItem(itemType, itemId, { review_status: "approved" });
      } else if (action === "reject") {
        patchDocItem(itemType, itemId, { review_status: "rejected" });
      } else if (action === "complete") {
        patchDocItem(itemType, itemId, { status: "Completed", review_status: "approved" });
      }
    });
    docPage.addEventListener("submit", e => {
      const form = e.target.closest("form[data-doc-form]");
      if (!form) return;
      e.preventDefault();
      const itemType = form.dataset.docForm;
      const itemId = form.dataset.itemId;
      const updates = {};
      Array.from(form.elements).forEach(el => {
        if (el.name) updates[el.name] = el.value;
      });
      patchDocItem(itemType, itemId, updates);
    });
  }

  // Close modal on outside click
  const modal = document.getElementById("settings-modal");
  if (modal) modal.addEventListener("click", e => { if (e.target === modal) closeSettings(); });
}

// ═══════════════════════════════════════════════════
//  UTILITY HELPERS
// ═══════════════════════════════════════════════════
function safeOn(id, event, fn) {
  const el = document.getElementById(id);
  if (el) el.addEventListener(event, fn);
}

function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}