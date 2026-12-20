// AI Project Intelligence & Risk Advisor — Enterprise Corporate Frontend
// Infosys Professional Theme | Strict Document Grounding | No Emojis

// ═══════════════════════════════════════════════════
//  GLOBAL STATE
// ═══════════════════════════════════════════════════
let currentAnalysis = null;
let chatHistory = [];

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
      const provider = d.active_provider || "Local Reasoning Engine";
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
        <div style="font-weight:600;margin-top:4px;color:var(--text)">${d.active_provider || "Local Fallback"}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">Gemini API Status</div>
        <div style="margin-top:4px">${d.gemini_configured ? '<span class="badge badge-green">Configured</span>' : '<span class="badge badge-gray">Not Set</span>'}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">OpenAI Status</div>
        <div style="margin-top:4px">${d.openai_configured ? '<span class="badge badge-green">Configured</span>' : '<span class="badge badge-gray">Not Set</span>'}</div>
      </div>
      <div class="card card-sm">
        <div class="card-label">Vector Storage</div>
        <div style="margin-top:4px"><span class="badge badge-blue">${d.vector_index_type || "Numpy Dense"}</span></div>
      </div>
    </div>`;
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
                  <td><span class="badge badge-blue">${escHtml(d.file_type.toUpperCase())}</span></td>
                  <td><span style="font-weight:600">${d.chunks_count}</span> chunks</td>
                  <td style="color:var(--text-muted)">${(d.total_chars / 1000).toFixed(1)} KB</td>
                  <td style="text-align:right">
                    <button class="btn btn-danger btn-sm" onclick="deleteDoc('${d.document_id}')">Remove</button>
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

    const successCount = results.filter(res => res.status === "success").length;
    toast(`${successCount} document(s) uploaded and indexed`, "success");
    loadDocuments();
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
    toast(`${results.length} sample artifacts indexed successfully`, "success");
    loadDocuments();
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
  // Reset KPI cards
  setText("kpi-health", "—");
  setText("kpi-grade", "Analysis pending");
  setText("kpi-risks", "—");
  setText("kpi-high-risks", "0 high severity");
  setText("kpi-blockers", "—");
  setText("kpi-crit-blockers", "0 critical");
  setText("kpi-actions", "—");

  // Reset panels
  const dimBars = document.getElementById("dim-bars");
  if (dimBars) dimBars.innerHTML = `<div class="empty"><p>No health metrics computed. Upload documents and run analysis.</p></div>`;

  const forecast = document.getElementById("forecast-panel");
  if (forecast) forecast.innerHTML = `<div class="empty"><p>No delivery forecast available. Run analysis to compute milestone predictions.</p></div>`;

  const rfForecast = document.getElementById("risk-forecast-panel");
  if (rfForecast) rfForecast.innerHTML = `<div class="empty"><p>Upload project documents and run analysis to view delivery forecast.</p></div>`;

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

  const outScope = document.getElementById("scope-out-panel");
  if (outScope) outScope.innerHTML = `<div class="empty"><p>Run analysis to view out-of-scope boundaries.</p></div>`;

  const blk = document.getElementById("blockers-panel");
  if (blk) blk.innerHTML = `<div class="empty"><p>Run analysis to view detected blockers.</p></div>`;

  const act = document.getElementById("actions-panel");
  if (act) act.innerHTML = `<div class="empty"><p>Run analysis to view assigned action items.</p></div>`;

  const st = document.getElementById("stories-panel");
  if (st) st.innerHTML = `<div class="empty"><p>Run analysis to generate user stories.</p></div>`;
}

// ═══════════════════════════════════════════════════
//  MULTI-AGENT EXECUTION PIPELINE
// ═══════════════════════════════════════════════════
async function runPipeline() {
  const btnHeader = document.getElementById("btn-run-pipeline");
  const btnAgents = document.getElementById("btn-agents-run");
  [btnHeader, btnAgents].forEach(b => {
    if (b) {
      b.disabled = true;
      b.innerHTML = `<span class="spin"></span> Analyzing...`;
    }
  });

  toast("Executing 4-agent collaborative intelligence pipeline...", "info");
  try {
    const r = await fetch("/api/agents/run", { method: "POST" });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Pipeline failed");
    }
    const data = await r.json();
    currentAnalysis = data;
    renderAnalysis(data);
    loadAnalysisHistory();
    toast("Full multi-agent analysis complete!", "success");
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
    if (!r.ok) return;
    const data = await r.json();
    if (data && data.health_report && data.status !== "empty") {
      currentAnalysis = data;
      renderAnalysis(data);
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

async function runSingleAgent(agentType) {
  toast(`Running ${agentType} agent...`, "info");
  try {
    const r = await fetch(`/api/agents/${agentType}`, { method: "POST" });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Agent execution failed");
    }
    const res = await r.json();
    toast(`${agentType.toUpperCase()} agent completed`, "success");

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
      renderStories(res.user_stories);
      navigateTo("page-agents");
    }
  } catch (e) {
    toast(`Agent error: ${e.message}`, "error");
  }
}

// ═══════════════════════════════════════════════════
//  RENDER ANALYSIS ACROSS ALL PAGES
// ═══════════════════════════════════════════════════
function renderAnalysis(data) {
  if (!data) return;
  renderHomeProjectDetails(data);
  renderKPIs(data);
  renderHealthDimensions(data.health_report);
  renderForecast(data.delivery_forecast);
  renderExecSummary(data.health_report);
  renderScope(data.scope_report);
  renderRisks(data.risks, data.delivery_forecast);
  renderBlockers(data.blockers);
  renderActions(data.action_items);
  renderStories(data.documentation?.user_stories);
}

// 0. Active Home Project Details
function renderHomeProjectDetails(data) {
  const scope = data.scope_report || {};
  const risks = data.risks || [];
  const pTitle = document.getElementById("home-project-title");
  const pDesc = document.getElementById("home-project-desc");
  const sFile = document.getElementById("home-source-file");
  const dType = document.getElementById("home-doc-type");
  const iStat = document.getElementById("home-intel-status");

  if (pTitle && scope.project_title) {
    pTitle.textContent = scope.project_title;
  }
  if (pDesc && scope.project_objective) {
    pDesc.textContent = scope.project_objective;
  }
  if (sFile) {
    const src = risks[0]?.source_reference || scope.in_scope_items?.[0]?.source_reference || "Uploaded Artifact";
    sFile.textContent = src;
  }
  if (dType) {
    dType.textContent = "Parsed & Vector Indexed";
  }
  if (iStat) {
    iStat.textContent = "Active & Grounded";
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
    kpiHealth.style.color = h.overall_score >= 80 ? "var(--success)"
      : h.overall_score >= 65 ? "#4da6ff"
      : h.overall_score >= 50 ? "var(--warning)"
      : "var(--danger)";
  }
  if (kpiGrade) kpiGrade.textContent = h.health_grade ? `Health Grade: ${h.health_grade}` : "Analysis complete";

  setText("kpi-risks", risks.length);
  const highRisks = risks.filter(r => r.severity_score >= 15).length;
  setText("kpi-high-risks", `${highRisks} critical severity (score >= 15)`);

  setText("kpi-blockers", blockers.length);
  const critBlockers = blockers.filter(b => b.severity === "critical").length;
  setText("kpi-crit-blockers", `${critBlockers} critical severity`);

  setText("kpi-actions", actions.length);
}

// 2. Health Dimensions
function renderHealthDimensions(h) {
  const el = document.getElementById("dim-bars");
  if (!el) return;
  if (!h || !h.categories || !h.categories.length) {
    el.innerHTML = `<div class="empty"><p>No dimension scores available.</p></div>`;
    return;
  }
  el.innerHTML = h.categories.map(cat => {
    const score = cat.score || 0;
    const color = score >= 80 ? "var(--success)" : score >= 60 ? "var(--warning)" : "var(--danger)";
    return `
      <div class="dim-row">
        <div class="dim-label">${escHtml(cat.category_name)}</div>
        <div class="dim-track">
          <div class="dim-fill" style="width:${score}%;background:${color}"></div>
        </div>
        <div class="dim-pct" style="color:${color}">${score}%</div>
      </div>`;
  }).join("");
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
  el.innerHTML = `
    <div style="font-size:13.5px;color:var(--text);line-height:1.7;margin-bottom:14px">
      ${escHtml(h.executive_summary || "Executive summary unavailable.")}
    </div>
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
function renderScope(s) {
  if (!s) return;

  // 1. Primary Objective Block (Prominent)
  const objTextEl = document.getElementById("scope-objective-text");
  if (objTextEl) {
    objTextEl.innerHTML = `
      <div style="font-size:15px;font-weight:700;color:#fff;margin-bottom:4px">
        ${escHtml(s.project_title || "Enterprise Software Initiative")}
      </div>
      <div style="font-size:13px;color:var(--text);line-height:1.6;margin-bottom:8px">
        ${escHtml(s.project_objective || "Establish an intelligent project intelligence and risk advisory platform.")}
      </div>
      <div style="font-size:11.5px;color:var(--text-dim)">
        <strong>Target Stakeholders:</strong> ${escHtml(s.target_audience || "Engineering teams, product owners, and leadership")}
      </div>`;
  }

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
                    <td><span class="badge badge-gray">${escHtml(d.milestone || "Phase 1")}</span></td>
                    <td style="font-weight:500">${escHtml(d.target_date || "Sprint Schedule")}</td>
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
      outEl.innerHTML = `<div class="empty"><p>No out-of-scope boundaries defined.</p></div>`;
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
  }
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
                </td>
                <td><span class="source-tag">${escHtml(r.source_reference || "Uploaded Artifact")}</span></td>
                <td><span class="badge badge-gray">${escHtml(r.category || "General")}</span></td>
                <td style="font-size:11.5px">${escHtml(r.probability || "Med")}</td>
                <td style="font-size:11.5px">${escHtml(r.impact || "Med")}</td>
                <td>
                  <span class="sev-pill ${sevClass}">${score} (${sevLabel})</span>
                </td>
                <td><span class="badge badge-blue">${escHtml((r.status || "identified").toUpperCase())}</span></td>
                <td style="font-size:12px;color:var(--text);line-height:1.4">${escHtml(r.mitigation_strategy || "Standard monitoring")}</td>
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
    el.innerHTML = `<div class="empty"><p>No blockers detected across project documents.</p></div>`;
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
                <td style="color:var(--text)">${escHtml(a.assignee || "Team")}</td>
                <td><span class="badge ${pBadge}">${escHtml((a.priority || "Med").toUpperCase())}</span></td>
                <td style="color:var(--text-muted);font-size:11.5px">${escHtml(a.due_date || "Sprint End")}</td>
                <td><span class="badge badge-gray">${escHtml((a.status || "todo").toUpperCase())}</span></td>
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
              <span class="badge badge-blue">${s.estimated_story_points || 3} Story Points</span>
              <span class="badge badge-amber">${escHtml(s.priority || "Must Have")}</span>
            </div>
          </div>
          <div style="background:var(--surface);padding:10px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);font-size:12.5px;margin-bottom:10px;line-height:1.6">
            <div style="margin-bottom:2px"><strong style="color:var(--text-muted)">As a</strong> <span style="color:var(--text);font-weight:600">${escHtml(s.as_a)}</span>,</div>
            <div style="margin-bottom:2px"><strong style="color:var(--text-muted)">I want to</strong> <span style="color:#60a5fa">${escHtml(s.i_want_to)}</span>,</div>
            <div><strong style="color:var(--text-muted)">So that</strong> <span style="color:var(--success)">${escHtml(s.so_that)}</span>.</div>
          </div>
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

async function sendChat() {
  const input = document.getElementById("chat-input");
  const q = input?.value?.trim();
  if (!q) return;
  input.value = "";

  // Append user message
  appendChatBubble("user", escHtml(q));
  chatHistory.push({ role: "user", content: q });

  const typingEl = document.getElementById("chat-typing");
  if (typingEl) typingEl.style.display = "flex";

  try {
    const r = await fetch("/api/chat/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q, top_k: 5, conversation_history: chatHistory }),
    });
    if (!r.ok) {
      const err = await r.json();
      throw new Error(err.detail || "Chat request failed");
    }
    const data = await r.json();
    if (typingEl) typingEl.style.display = "none";

    let html = `<div>${escHtml(data.answer || "No response received.")}</div>`;

    // Render citations if available
    if (data.citations && data.citations.length) {
      html += `
        <div class="msg-meta">
          <strong>Verified Citations:</strong><br>
          ${data.citations.map(c => `• <span class="source-tag">${escHtml(c.document_name)}</span> (Chunk #${c.chunk_index}, Relevance: ${(c.score * 100).toFixed(0)}%)`).join("<br>")}
        </div>`;
    }

    if (data.confidence_score !== undefined) {
      html += `
        <div style="font-size:10.5px;color:var(--text-dim);margin-top:5px">
          Grounding Confidence: ${(data.confidence_score * 100).toFixed(0)}%
        </div>`;
    }

    appendChatBubble("bot", html);
    chatHistory.push({ role: "assistant", content: data.answer || "" });

    // Render suggested follow-ups
    const followWrap = document.getElementById("chat-followups");
    if (followWrap) {
      followWrap.innerHTML = "";
      if (data.suggested_followups && data.suggested_followups.length) {
        data.suggested_followups.forEach(fu => {
          const pill = document.createElement("button");
          pill.className = "followup-pill";
          pill.textContent = fu;
          pill.onclick = () => {
            document.getElementById("chat-input").value = fu;
            sendChat();
          };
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
async function exportMarkdown() {
  try {
    const r = await fetch("/api/export/markdown");
    if (!r.ok) { toast("Execute analysis before exporting reports.", "error"); return; }
    const blob = await r.blob();
    downloadBlob(blob, "Project_Intelligence_Report.md");
    toast("Markdown report downloaded", "success");
  } catch (e) {
    toast("Export failed: " + e.message, "error");
  }
}

async function exportJSON() {
  try {
    const r = await fetch("/api/export/json");
    if (!r.ok) { toast("Execute analysis before exporting data.", "error"); return; }
    const blob = await r.blob();
    downloadBlob(blob, "Project_Intelligence_Data.json");
    toast("JSON report downloaded", "success");
  } catch (e) {
    toast("Export failed: " + e.message, "error");
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

// ═══════════════════════════════════════════════════
//  SETTINGS & API KEY CONFIGURATION
// ═══════════════════════════════════════════════════
function openSettings() {
  const m = document.getElementById("settings-modal");
  if (m) m.classList.add("open");
}
function closeSettings() {
  const m = document.getElementById("settings-modal");
  if (m) m.classList.remove("open");
}

async function saveKeys() {
  const gk = document.getElementById("input-gemini-key")?.value?.trim();
  const ok = document.getElementById("input-openai-key")?.value?.trim();
  const statusEl = document.getElementById("key-status");

  if (!gk && !ok) {
    if (statusEl) {
      statusEl.textContent = "Please enter at least one API key.";
      statusEl.style.color = "var(--danger)";
    }
    return;
  }

  try {
    const r = await fetch("/api/export/settings/keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gemini_api_key: gk || null, openai_api_key: ok || null }),
    });
    const d = await r.json();
    if (d.status === "success") {
      if (statusEl) {
        statusEl.textContent = `Provider active: ${d.active_provider}`;
        statusEl.style.color = "var(--success)";
      }
      toast(`Keys configured. Active: ${d.active_provider}`, "success");
      loadStatus();
      setTimeout(closeSettings, 1000);
    }
  } catch (e) {
    if (statusEl) {
      statusEl.textContent = "Failed to update keys: " + e.message;
      statusEl.style.color = "var(--danger)";
    }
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
  safeOn("btn-run-pipeline",      "click", runPipeline);
  safeOn("btn-open-settings",     "click", openSettings);

  // Dashboard refresh
  safeOn("btn-refresh-dashboard", "click", loadLatestAnalysis);

  // Settings modal
  safeOn("btn-close-settings",  "click", closeSettings);
  safeOn("btn-close-settings2", "click", closeSettings);
  safeOn("btn-save-keys",       "click", saveKeys);

  // Agents page
  safeOn("btn-agents-run",      "click", runPipeline);

  // RAG Search
  safeOn("btn-rag-search",      "click", ragSearch);
  const ragInput = document.getElementById("rag-query-input");
  if (ragInput) ragInput.addEventListener("keydown", e => { if (e.key === "Enter") ragSearch(); });

  // Grounded Chat
  safeOn("btn-send-chat",       "click", sendChat);
  safeOn("btn-clear-chat",      "click", () => {
    chatHistory = [];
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
  safeOn("btn-export-md",   "click", exportMarkdown);
  safeOn("btn-export-json", "click", exportJSON);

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


/* ══════════════════════════════════════════════════════════════════════
   INSIGHTS DASHBOARD, SNAPSHOT DIFF & INCREMENTAL UPLOAD ENHANCEMENTS
══════════════════════════════════════════════════════════════════════ */
let currentUploadMode = "add";
let stagedUploadFiles = [];
let activeHeatmapFilter = null;
let latestInsightsData = null;

function setUploadMode(mode) {
  currentUploadMode = mode === "new" ? "new" : "add";
  const addBtn = document.getElementById("mode-add-btn");
  const newBtn = document.getElementById("mode-new-btn");
  if (addBtn) addBtn.classList.toggle("active", currentUploadMode === "add");
  if (newBtn) newBtn.classList.toggle("active", currentUploadMode === "new");
}

function renderStagedFiles() {
  const box = document.getElementById("staged-files-box");
  const list = document.getElementById("staged-files-list");
  if (!box || !list) return;
  if (!stagedUploadFiles.length) {
    box.style.display = "none";
    list.innerHTML = "";
    return;
  }
  box.style.display = "block";
  list.innerHTML = stagedUploadFiles.map((f, idx) => `
    <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 10px;background:var(--surface2);border-radius:var(--radius-sm);font-size:12px">
      <span><strong>${escHtml(f.name)}</strong> <span style="color:var(--text-muted)">(${(f.size / 1024).toFixed(1)} KB)</span></span>
      <button type="button" class="btn btn-outline btn-sm" style="padding:2px 8px;font-size:11px" onclick="removeStagedFile(${idx})">Remove</button>
    </div>
  `).join("");
}

function removeStagedFile(idx) {
  stagedUploadFiles.splice(idx, 1);
  renderStagedFiles();
}

async function uploadStagedFiles() {
  if (!stagedUploadFiles.length) return;
  const btn = document.getElementById("btn-add-and-update");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Uploading & Analyzing...";
  }
  try {
    const formData = new FormData();
    stagedUploadFiles.forEach(f => formData.append("files", f));
    const res = await fetch(`/api/ingest/upload?mode=${encodeURIComponent(currentUploadMode)}`, {
      method: "POST",
      body: formData
    });
    const results = await res.json();
    stagedUploadFiles = [];
    renderStagedFiles();

    const resEl = document.getElementById("upload-results");
    if (resEl && Array.isArray(results)) {
      resEl.innerHTML = results.map(r => `
        <div class="card" style="padding:10px 12px;margin-bottom:8px;border-left:3px solid ${r.status === 'success' ? 'var(--success)' : 'var(--danger)'}">
          <div style="font-size:12.5px;font-weight:600">${escHtml(r.file_name)} — ${escHtml(r.status)}</div>
          <div style="font-size:11.5px;color:var(--text-muted)">${escHtml(r.message)}</div>
        </div>
      `).join("");
    }

    if (typeof loadDocuments === "function") await loadDocuments();

    // Auto-run analysis and navigate to Insights Dashboard
    const runRes = await fetch("/api/agents/run", { method: "POST" });
    if (runRes.ok) {
      const data = await runRes.json();
      renderInsightsDashboard(data);
      const navBtn = document.querySelector('[data-page="page-overview"]');
      if (navBtn) navBtn.click();
    }
  } catch (err) {
    console.error("Incremental upload error:", err);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Add & Update";
    }
  }
}

function renderDiffBanner(diff) {
  const banner = document.getElementById("diff-banner");
  const sub = document.getElementById("diff-banner-sub");
  const cols = document.getElementById("diff-banner-cols");
  if (!banner || !sub || !cols) return;

  if (!diff) {
    banner.style.display = "none";
    return;
  }
  banner.style.display = "block";
  const addedStr = diff.added_files?.length ? `added ${diff.added_files.join(", ")}` : "";
  const replacedStr = diff.replaced_files?.length ? `replaced ${diff.replaced_files.join(", ")}` : "";
  const parts = [diff.timestamp, addedStr, replacedStr, `knowledge base now ${diff.total_documents} documents, ${diff.total_chunks} chunks`].filter(Boolean);
  sub.textContent = parts.join(" · ");

  const items = [];
  const sign = diff.health_score_delta >= 0 ? "+" : "";
  items.push({ cls: diff.health_score_delta >= 0 ? "good" : "bad", text: `Health score ${diff.health_score_prev} → ${diff.health_score_curr} (${sign}${diff.health_score_delta}, ${diff.health_status})` });
  items.push({ cls: "neutral", text: `Tasks done ${diff.tasks_done_prev} of ${diff.tasks_total} → ${diff.tasks_done_curr} of ${diff.tasks_total}` });
  items.push({ cls: "neutral", text: `Analysis date ${diff.analysis_date_prev} → ${diff.analysis_date_curr}` });

  (diff.blockers_resolved || []).forEach(b => items.push({ cls: "good", text: `Blocker resolved: ${b.title} → ${b.resolution}` }));
  (diff.blockers_added || []).forEach(b => items.push({ cls: "bad", text: `New blocker: ${b.title}` }));
  (diff.decisions_taken || []).forEach(d => items.push({ cls: "good", text: `Decision taken: ${d.title} → ${d.outcome}` }));
  (diff.actions_done || []).forEach(a => items.push({ cls: "good", text: `Action done: ${a.task_description} (${a.assignee})` }));
  (diff.actions_added || []).forEach(a => items.push({ cls: "neutral", text: `New action: ${a.task_description} (${a.assignee})` }));
  (diff.actions_overdue || []).forEach(a => items.push({ cls: "bad", text: `Action now overdue: ${a.task_description} (${a.assignee}, due ${a.due_date})` }));
  (diff.risks_added || []).forEach(r => items.push({ cls: "bad", text: `New risk [${r.probability}]: ${r.risk_title}` }));
  (diff.risks_cleared || []).forEach(r => items.push({ cls: "good", text: `Risk cleared: ${r.risk_title}` }));

  cols.innerHTML = items.map(it => `<div class="diff-item ${it.cls}">${escHtml(it.text)}</div>`).join("");
}

function renderInsightsDashboard(data) {
  if (!data || data.status === "empty") return;
  latestInsightsData = data;

  // Diff Banner
  renderDiffBanner(data.latest_diff || null);

  const health = data.health_report || {};
  const forecast = data.delivery_forecast || {};
  const risks = data.risks || [];
  const blockers = data.blockers || [];
  const actions = data.action_items || [];
  const scope = data.scope_report || {};
  const decisions = data.decisions || [];

  // Top KPI Strip
  const kpiHealth = document.getElementById("kpi-health");
  const kpiGrade = document.getElementById("kpi-grade");
  const kpiDelta = document.getElementById("kpi-health-delta");
  if (kpiHealth) kpiHealth.innerHTML = `${Math.round(health.overall_score || 0)}<span style="font-size:14px;color:var(--text-muted)">/100</span>`;
  if (kpiGrade) kpiGrade.textContent = health.health_grade || "Needs attention";
  if (kpiDelta) {
    if (data.latest_diff) {
      const d = data.latest_diff.health_score_delta;
      kpiDelta.textContent = `${d >= 0 ? "+" : ""}${d} since last upload`;
      kpiDelta.style.color = d >= 0 ? "var(--success)" : "var(--danger)";
    } else {
      kpiDelta.textContent = "";
    }
  }

  const kpiForecast = document.getElementById("kpi-forecast-status");
  const kpiForecastSub = document.getElementById("kpi-forecast-sub");
  if (kpiForecast) kpiForecast.textContent = forecast.forecast_status || "At Risk";
  if (kpiForecastSub) kpiForecastSub.textContent = `${forecast.predicted_delay_days || 0} days predicted variance`;

  const highRisks = risks.filter(r => String(r.probability).toLowerCase() === "high" || (r.severity_score || 0) >= 15).length;
  const kpiRisks = document.getElementById("kpi-risks");
  const kpiHighRisks = document.getElementById("kpi-high-risks");
  if (kpiRisks) kpiRisks.textContent = risks.length;
  if (kpiHighRisks) kpiHighRisks.textContent = `${highRisks} rated High`;

  const openBlockers = blockers.filter(b => b.status !== "resolved").length;
  const pendingDecisions = decisions.filter(d => String(d.status).toLowerCase() !== "decided").length;
  const takenDecisions = decisions.filter(d => String(d.status).toLowerCase() === "decided").length;
  const kpiBD = document.getElementById("kpi-blockers-decisions");
  const kpiDT = document.getElementById("kpi-decisions-taken");
  if (kpiBD) kpiBD.textContent = `${openBlockers} · ${pendingDecisions}`;
  if (kpiDT) kpiDT.textContent = `${takenDecisions} decision(s) taken`;

  // 1. Health Score Donut + Sub-bars
  const hdEl = document.getElementById("health-donut-container");
  if (hdEl) {
    const score = Math.round(health.overall_score || 0);
    const circ = 2 * Math.PI * 52;
    const offset = circ - (score / 100) * circ;
    const strokeCol = score >= 80 ? "#10b981" : score >= 60 ? "#f59e0b" : "#ef4444";
    hdEl.innerHTML = `
      <svg class="donut-svg" viewBox="0 0 120 120">
        <circle cx="60" cy="60" r="52" fill="none" stroke="var(--surface2)" stroke-width="12"></circle>
        <circle cx="60" cy="60" r="52" fill="none" stroke="${strokeCol}" stroke-width="12" stroke-dasharray="${circ}" stroke-dashoffset="${offset}" stroke-linecap="round" transform="rotate(-90 60 60)"></circle>
        <text x="60" y="58" text-anchor="middle" fill="var(--text)" font-size="22" font-weight="700">${score}</text>
        <text x="60" y="74" text-anchor="middle" fill="var(--text-muted)" font-size="10">${score >= 80 ? "Healthy" : score >= 60 ? "Needs attention" : "At Risk"}</text>
      </svg>`;
  }

  const dimEl = document.getElementById("dim-bars");
  if (dimEl && Array.isArray(health.categories)) {
    dimEl.innerHTML = health.categories.slice(0, 3).map(c => {
      const col = c.score >= 80 ? "#10b981" : c.score >= 60 ? "#f59e0b" : "#ef4444";
      return `
        <div class="sub-bar-row">
          <div class="sub-bar-hdr"><span>${escHtml(c.category_name)}</span><strong>${Math.round(c.score)}</strong></div>
          <div class="sub-bar-track"><div class="sub-bar-fill" style="width:${c.score}%;background:${col}"></div></div>
        </div>`;
    }).join("");
  }

  // 2. Task Status Donut
  const totalTasks = actions.length;
  const doneCount = actions.filter(a => String(a.status).toLowerCase() === "done").length;
  const progCount = actions.filter(a => String(a.status).toLowerCase() === "in_progress").length;
  const todoCount = actions.filter(a => ["todo", "not_started", "pending"].includes(String(a.status).toLowerCase())).length;
  const overdueCount = actions.filter(a => String(a.status).toLowerCase() === "overdue").length;
  const blockedCount = actions.filter(a => String(a.status).toLowerCase() === "blocked").length;

  const taskSub = document.getElementById("task-total-sub");
  if (taskSub) taskSub.textContent = `${totalTasks} tasks in the task list`;
  const tdEl = document.getElementById("task-donut-container");
  if (tdEl) {
    const pct = totalTasks ? Math.round((doneCount / totalTasks) * 100) : 0;
    const circ = 2 * Math.PI * 52;
    const offset = circ - (pct / 100) * circ;
    tdEl.innerHTML = `
      <svg class="donut-svg" viewBox="0 0 120 120">
        <circle cx="60" cy="60" r="52" fill="none" stroke="var(--surface2)" stroke-width="12"></circle>
        <circle cx="60" cy="60" r="52" fill="none" stroke="#10b981" stroke-width="12" stroke-dasharray="${circ}" stroke-dashoffset="${offset}" stroke-linecap="round" transform="rotate(-90 60 60)"></circle>
        <text x="60" y="58" text-anchor="middle" fill="var(--text)" font-size="18" font-weight="700">${doneCount}/${totalTasks}</text>
        <text x="60" y="74" text-anchor="middle" fill="var(--text-muted)" font-size="10">done</text>
      </svg>
      <div style="font-size:11.5px;line-height:1.8">
        <div><span style="color:#10b981">●</span> Done <strong>${doneCount}</strong></div>
        <div><span style="color:#3b82f6">●</span> In Progress <strong>${progCount}</strong></div>
        <div><span style="color:#94a3b8">●</span> Not Started <strong>${todoCount}</strong></div>
        <div><span style="color:#f59e0b">●</span> Overdue <strong>${overdueCount}</strong></div>
        <div><span style="color:#ef4444">●</span> Blocked <strong>${blockedCount}</strong></div>
      </div>`;
  }
  const workDoneEl = document.getElementById("work-done-pct");
  if (workDoneEl) workDoneEl.textContent = `Work done ${totalTasks ? Math.round((doneCount / totalTasks) * 100) : 0}%`;

  // 3. Risk Heat Map (3x3 Likelihood x Impact)
  renderInsightsHeatmap(risks);

  // 4. Scope Summary
  const goals = scope.in_scope_items || [];
  const deliverables = scope.key_deliverables || [];
  const metaEl = document.getElementById("scope-summary-meta");
  if (metaEl) metaEl.textContent = `${goals.length} goals · ${deliverables.length} milestones · analysis date ${new Date().toISOString().slice(0, 10)}`;

  const tlEl = document.getElementById("scope-timeline-container");
  if (tlEl) {
    tlEl.innerHTML = deliverables.length ? `
      <div class="timeline-track">
        ${deliverables.slice(0, 5).map((d, i) => `
          <div class="timeline-node">
            <div class="timeline-dot ${d.status === 'completed' ? 'passed' : ''}"></div>
            <div style="font-size:11.5px;font-weight:700">M${i + 1}</div>
            <div style="font-size:10.5px;color:var(--text-muted)">${escHtml(d.target_date || d.status || "Pending")}</div>
          </div>
        `).join("")}
      </div>` : "";
  }

  const goalsEl = document.getElementById("scope-goals-list");
  if (goalsEl) goalsEl.innerHTML = goals.slice(0, 6).map(g => `<li>${escHtml(g.title)}</li>`).join("") || "<li>No goals extracted.</li>";

  const msEl = document.getElementById("scope-milestones-list");
  if (msEl) {
    msEl.innerHTML = deliverables.slice(0, 5).map((d, i) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 10px;background:var(--surface2);border-radius:var(--radius-sm);font-size:12px">
        <span><strong>M${i + 1}</strong> ${escHtml(d.title)}</span>
        <span class="badge">${escHtml(d.status || "pending")}</span>
      </div>`).join("");
  }

  // Team workload bars
  const wlEl = document.getElementById("team-workload-list");
  if (wlEl) {
    const byPerson = {};
    actions.forEach(a => {
      const p = a.assignee || "Team";
      byPerson[p] = (byPerson[p] || 0) + 1;
    });
    const maxTasks = Math.max(1, ...Object.values(byPerson));
    wlEl.innerHTML = Object.entries(byPerson).map(([person, count]) => `
      <div class="workload-row">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(person)}</span>
        <div class="workload-bar"><div style="width:${(count / maxTasks) * 100}%;background:var(--primary)"></div></div>
        <strong style="text-align:right">${count}</strong>
      </div>`).join("") || `<div style="font-size:12px;color:var(--text-muted)">No team workload data.</div>`;
  }

  // Lower triage panels
  const tbEl = document.getElementById("triage-blockers-list");
  if (tbEl) {
    tbEl.innerHTML = blockers.length ? blockers.map(b => `
      <div style="padding:8px 10px;background:var(--surface2);border-left:3px solid var(--danger);border-radius:var(--radius-sm);margin-bottom:6px;font-size:12px">
        <strong>${escHtml(b.title)}</strong> <span style="color:var(--text-muted)">(${escHtml(b.assigned_owner || "Unassigned")})</span>
      </div>`).join("") : `<div style="font-size:12px;color:var(--text-muted)">No open blockers.</div>`;
  }

  renderTriageRiskCards(risks);

  const taEl = document.getElementById("triage-actions-table");
  if (taEl) {
    taEl.innerHTML = actions.length ? `
      <table class="tbl">
        <thead><tr><th>ID</th><th>Task</th><th>Assignee</th><th>Priority</th><th>Status</th></tr></thead>
        <tbody>
          ${actions.map(a => `<tr><td>${escHtml(a.id)}</td><td>${escHtml(a.task_description)}</td><td>${escHtml(a.assignee)}</td><td>${escHtml(a.priority)}</td><td>${escHtml(a.status)}</td></tr>`).join("")}
        </tbody>
      </table>` : `<div style="font-size:12px;color:var(--text-muted)">No action items extracted.</div>`;
  }
}

function renderInsightsHeatmap(risks) {
  const container = document.getElementById("risk-heatmap-container");
  if (!container) return;
  const levels = ["High", "Medium", "Low"];
  let html = `<div class="heatmap-grid">
    <div></div><div class="heatmap-hdr">High</div><div class="heatmap-hdr">Medium</div><div class="heatmap-hdr">Low</div>`;

  levels.forEach(lik => {
    html += `<div class="heatmap-row-lbl">${lik}</div>`;
    levels.forEach(imp => {
      const matched = risks.filter(r =>
        String(r.probability || "Medium").toLowerCase() === lik.toLowerCase() &&
        String(r.impact || "Medium").toLowerCase() === imp.toLowerCase()
      );
      const sevCls = (lik === "High" && imp === "High") || (lik === "High" && imp === "Medium") || (lik === "Medium" && imp === "High")
        ? "sev-high"
        : (lik === "Low" && imp === "Low") ? "sev-low" : "sev-med";
      const isActive = activeHeatmapFilter && activeHeatmapFilter.lik === lik && activeHeatmapFilter.imp === imp;
      html += `
        <div class="heatmap-cell ${sevCls} ${isActive ? 'active-filter' : ''}" onclick="toggleHeatmapFilter('${lik}', '${imp}')">
          <div class="heatmap-count">${matched.length}</div>
          <div class="heatmap-ids">${matched.map(m => escHtml(m.id)).join(" ")}</div>
        </div>`;
    });
  });
  html += `</div>`;
  container.innerHTML = html;
}

function toggleHeatmapFilter(lik, imp) {
  if (activeHeatmapFilter && activeHeatmapFilter.lik === lik && activeHeatmapFilter.imp === imp) {
    activeHeatmapFilter = null;
  } else {
    activeHeatmapFilter = { lik, imp };
  }
  if (latestInsightsData) {
    renderInsightsHeatmap(latestInsightsData.risks || []);
    renderTriageRiskCards(latestInsightsData.risks || []);
  }
}

function renderTriageRiskCards(risks) {
  const el = document.getElementById("triage-risk-cards");
  const badge = document.getElementById("heatmap-filter-badge");
  const clearBtn = document.getElementById("btn-clear-heatmap-filter");
  if (!el) return;

  let filtered = risks;
  if (activeHeatmapFilter) {
    filtered = risks.filter(r =>
      String(r.probability || "Medium").toLowerCase() === activeHeatmapFilter.lik.toLowerCase() &&
      String(r.impact || "Medium").toLowerCase() === activeHeatmapFilter.imp.toLowerCase()
    );
    if (badge) badge.textContent = `(${activeHeatmapFilter.lik} × ${activeHeatmapFilter.imp})`;
    if (clearBtn) {
      clearBtn.style.display = "inline-block";
      clearBtn.onclick = () => { activeHeatmapFilter = null; renderInsightsHeatmap(risks); renderTriageRiskCards(risks); };
    }
  } else {
    if (badge) badge.textContent = "";
    if (clearBtn) clearBtn.style.display = "none";
  }

  el.innerHTML = filtered.length ? filtered.map(r => `
    <div style="padding:10px;background:var(--surface2);border-radius:var(--radius-sm);border-left:3px solid ${(r.severity_score || 0) >= 15 ? 'var(--danger)' : 'var(--warning)'}">
      <div style="font-size:12.5px;font-weight:700">${escHtml(r.id)}: ${escHtml(r.risk_title)}</div>
      <div style="font-size:11.5px;color:var(--text-muted);margin-top:3px">${escHtml(r.mitigation_strategy || r.description || "")}</div>
      <div style="font-size:10.5px;color:var(--primary-lt);margin-top:4px">Source: ${escHtml(r.source_reference || "Project Knowledge Base")}</div>
    </div>`).join("") : `<div style="font-size:12px;color:var(--text-muted)">No risks match this filter.</div>`;
}

// Wire staged file input, quick-ask header, and scope details toggle on DOMContentLoaded
document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.getElementById("file-input");
  if (fileInput) {
    fileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files.length) {
        stagedUploadFiles.push(...Array.from(e.target.files));
        renderStagedFiles();
      }
    });
  }

  const toggleScopeBtn = document.getElementById("btn-toggle-scope-details");
  const scopeBody = document.getElementById("scope-details-body");
  if (toggleScopeBtn && scopeBody) {
    toggleScopeBtn.addEventListener("click", () => {
      const hidden = scopeBody.style.display === "none";
      scopeBody.style.display = hidden ? "grid" : "none";
      toggleScopeBtn.textContent = hidden ? "Hide details" : "Details →";
    });
  }

  const quickAsk = document.getElementById("hdr-quick-ask");
  if (quickAsk) {
    quickAsk.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && quickAsk.value.trim()) {
        const chatInput = document.getElementById("chat-input");
        const chatNav = document.querySelector('[data-page="page-chat"]');
        if (chatNav) chatNav.click();
        if (chatInput) {
          chatInput.value = quickAsk.value.trim();
          const sendBtn = document.getElementById("btn-chat-send");
          if (sendBtn) sendBtn.click();
        }
        quickAsk.value = "";
      }
    });
  }
});
