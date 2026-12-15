# AI Project Intelligence & Risk Advisor

An intelligent, multi-agent platform where software engineering teams and student project groups upload varied project artifacts — proposal PDFs, SRS specifications (.docx), task lists (.csv), sprint meeting notes (.txt), or progress updates (.md) — and receive automated intelligence, risk forecasts, blocker resolution, agile documentation, and a grounded conversational assistant.

![Dashboard Preview](static/index.html)

---

## 🌟 Key Features

1. **Multi-Format Document Ingestion Engine:**
   - Ingests **PDF**, **DOCX**, **CSV**, **TXT**, and **Markdown** documents.
   - Extracts tabular data from PDFs and DOCX files.
   - Converts CSV task backlogs into semantically enriched key-value records.

2. **RAG Knowledge Base & Hybrid Retrieval:**
   - Recursive character chunking preserving hierarchical section boundaries with configurable character overlap.
   - 384-dimensional dense semantic embeddings with sub-word n-gram support and SentenceTransformers fallback.
   - Persistent vector index with normalized cosine similarity search and lexical BM25-style keyword boosting.

3. **Multi-Agent Analysis Pipeline:**
   - **Scope & Deliverable Agent:** Maps in-scope capabilities, explicit out-of-scope boundaries, and deliverable milestones.
   - **Risk Detection & Forecasting Agent:** Calculates quantitative 1–25 severity scores (Probability $\times$ Impact), early warning signs, mitigation strategies, and forecasts delivery delays.
   - **Blocker & Action Item Agent:** Extracts active sprint impediments, unassigned tasks, and prioritized next steps.
   - **Agile Documentation Generator:** Synthesizes structured Agile User Stories in canonical format (`As a... I want to... So that...`) with Gherkin acceptance criteria and highlights critical documentation gaps.

4. **100-Point Holistic Project Health Scorer:**
   - Objective quantitative algorithm scoring across 5 weighted dimensions: Planning (20%), Timeline (25%), Risk Exposure (25%), Documentation (15%), and Blocker Resolution (15%).
   - Generates Grade ratings (A, B, C, D), qualitative overall tiers (`Healthy`, `Needs attention`, `Several issues`), and dimension-by-dimension breakdowns (`Scope Clarity`, `Timeline Risk` with dependency cascades, and `Blocker Volume` count + age).

5. **Milestone 3 Documentation Generation, Review & Export:**
   - `DocumentationGeneratorAgent` executes `Documents -> Understand -> Identify -> Classify -> Generate -> Review & Validate` strictly from uploaded documents (with `Not specified` / `Suggested` labeling, multi-role user stories, `cause`/`owner` on risks, linked `action_items`, and `pending_decisions`).
   - Generated user stories are presented in a review table with feature/module, role, canonical story, acceptance criteria, priority, status, source evidence, and review actions.
   - Interactive **Documentation** review page with source selection and 3 review tabs (`User Stories`, `Risk Register`, `Action Items`), inline review actions persisted to `data/documentation_store.json`, plus **Markdown**, **JSON**, **CSV**, and **Excel** exports with an **Approved items only** filter. Blockers remain on the separate **Blockers** page; pending decisions remain in generated/exported data but are not shown as a Documentation review tab.

6. **Grounded Conversational Project Assistant (Milestone 3):**
   - Explicit **Retrieve → Augment → Generate** RAG pipeline (`app/assistant/chat.py`) with minimum similarity & content-overlap guardrails (`grounded: true/false`).
   - Intent routing into Scope, Risk, Blocker, Action Item, and Health agents so answers cite real owners, severities, and source files (including `"Are we on track?"` and `"What are our biggest risks?"`).
   - Returns expandable source citations (`file`, `snippet`, `score`), session history (`session_id`), and a 6-step **"How this answer was made"** workflow trace (`GET /api/chat/workflow-trace`).

7. **Project Insights Dashboard (Milestone 4):**
   - Responsive Single-Page Application (SPA) with project health score, risk and blocker counts, action items, scope summary, delivery forecast, and qualitative health dimensions.
   - New uploads are indexed alongside existing user documents; cached dashboard results are cleared so teams rerun analysis against the updated knowledge base.
   - Includes clickable assistant starter questions, documentation review tabs, and sample project artifacts for the final demonstration.
   - One-click sample artifact loader for immediate demonstration.
   - Export reports as Markdown, JSON, and CSV (full or approved-only).

## Milestone 4 – Project Insights, Incremental Intelligence & Final Delivery

Milestone 4 is the integration and delivery milestone. It differs from Milestones 1–3 because those milestones build individual capabilities; Milestone 4 connects them into a continuously updated, demonstrable project-management experience.

### What was added and completed

| Milestone 4 requirement | Implementation in this repository |
|---|---|
| Project insights and risk summary dashboard | The SPA presents the 100-point health score, health grade/tier, health dimensions, identified risks, active blockers, action items, scope summary, executive narrative, and delivery forecast. |
| Clean visual layout | The dashboard uses responsive KPI cards, dimension bars, source/document selection, dedicated navigation pages, and a grounded chat panel. |
| Incremental document upload | `/api/ingest/upload` appends new meeting notes, progress updates, proposals, and status documents to the existing knowledge base. |
| Re-upload behavior | Uploading the same filename replaces only that artifact's previous chunks, preventing stale text from remaining while retaining every unrelated document. |
| Knowledge-base refresh | Successful uploads invalidate `orchestrator.last_analysis`; the dashboard clears stale cards and directs the user to rerun analysis. |
| Analysis history | `/api/agents/history` and `/api/agents/history/{run_id}` show and restore previous full-pipeline results. Analysis history is persisted beside the vector index and restored after a server restart. |
| Source-aware reruns | A run can target all documents or one selected document. The dashboard result includes the analyzed corpus, source names, and analysis timestamp. |
| End-to-end validation | Automated tests cover ingestion across formats, RAG retrieval, all four agents, health scoring, documentation review/export, chat groundedness, incremental re-upload, analysis history, and dashboard API data. |
| Technical/report/demonstration readiness | Architecture, README, milestone audit, verification commands, sample workflow, and a final presentation script are maintained in [`docs/milestone4_completion.md`](docs/milestone4_completion.md). |

### Milestone difference summary

- **Milestone 1** established ingestion, chunking, embeddings, and vector indexing.
- **Milestone 2** established scope, risk, delivery, blocker, and action extraction.
- **Milestone 3** established generated documentation, health scoring, and grounded conversational answers.
- **Milestone 4** operationalizes the complete system: it presents one consolidated dashboard, refreshes the RAG knowledge base incrementally, preserves analysis history, and verifies the workflow from upload through agents to dashboard and chat.

---

## 💬 Milestone 3 – Conversational Project Intelligence Assistant

### Problem & Solution
Requirements, risks, blockers, and progress updates are scattered across proposals, SRS specifications, CSV backlogs, and sprint notes. The Conversational Project Intelligence Assistant gives teams a single natural-language entry point grounded strictly in uploaded project artifacts.

### Complete 6-Step Workflow

```mermaid
flowchart LR
    A["1. Uploaded Documents\n(PDF, DOCX, CSV, TXT, MD)"] --> B["2. Document Ingestion\n& Chunking"]
    B --> C["3. RAG Knowledge Base\n(Dense + Lexical Index)"]
    D["4. User Question\n(e.g. Current Blockers?)"] --> E["5. Relevant Information\nRetrieval + Agent Routing"]
    C --> E
    E --> F{"Similarity >= 0.28\n& Overlap?"}
    F -- Yes --> G["6. Augment & Generate\nGrounded AI Response + Citations"]
    F -- No --> H["6. Groundedness Guardrail:\nNot Found in Uploaded Documents"]
```

### Explicit RAG Chain (`app/assistant/chat.py`)
1. **`retrieve(question)`**: Embeds the question, runs hybrid dense + stopword-filtered lexical search (`HybridRetriever`), enforces `MIN_SIMILARITY_THRESHOLD = 0.28` + content overlap, and routes intent queries (`blockers`, `risks`, `action_items`, `scope`, `deadlines`, `health`) to the matching agent.
2. **`augment(question, chunks)`**: Combines top-K retrieved chunks (`[Source: <file> | <ref>]`) and structured agent findings with strict anti-hallucination system instructions.
3. **`generate(prompt)`**: Never invokes the LLM or local engine without retrieved context above threshold; synthesizes grounded answers with citations, `grounded` flag, `confidence`, `session_id`, and `trace`.

### Example Grounded Q&A

**In-scope query:** `"What are the current blockers?"`
- **Badge:** `Grounded`
- **Answer:** Surfaces the active sprint blockers from `sprint_meeting_notes.txt` — external API HTTP 429 rate limits affecting vector batch embedding (`Owner: Alex`, `Severity: critical/high`) and waiting on OpenAPI/Swagger specs (`Owner: Priya`, `Severity: high`) — with expandable source cards pointing to `sprint_meeting_notes.txt`.

**Out-of-scope query:** `"What is the recipe for chocolate cake?"`
- **Badge:** `Not found in documents` (`grounded: false`, `confidence: 0.0`)
- **Answer:** *"I could not find relevant information in the uploaded project documents to answer this question. The uploaded documents do not contain details on this topic."* (LLM/generator is skipped; zero guessing.)

**Health explanation query:** `"Why is the project at risk?"`
- **Badge:** `Grounded`
- **Answer:** Explains the project's current condition tier (`Healthy` / `Needs attention` / `Several issues`) across **Scope Clarity** (`Clear` / `Needs attention`), **Timeline Risk** (`On Track` / `Watch` / `Delayed` with dependency cascades), **Blocker Volume** (count and artifact age), **Risk Exposure**, and **Documentation**.

---

## 🚀 Quickstart Guide

### 1. Installation

Ensure Python 3.10+ is installed:

```bash
git clone <repo-url>
cd ai_project_intelligence_risk_advisor
pip install -r requirements.txt
```

### 2. Run the Application Server

Start the FastAPI application:

```bash
python main.py
```

The server will launch at:
👉 **`http://127.0.0.1:8000`**

Open this URL in your web browser to access the interactive dashboard!

### 3. Immediate 1-Click Demo Testing

1. In the top navigation bar, click **"Load Samples"**.
2. The system indexes 5 realistic project artifacts pre-packaged in `samples/`:
   - `proposal_project.pdf` (Project Proposal)
   - `srs_specifications.docx` (Requirements Specification)
   - `sprint_meeting_notes.txt` (Sprint standup & blockers)
   - `tasks_backlog.csv` (10-task sprint backlog)
   - `progress_update.md` (Bi-weekly progress report)
3. Click **"Run Analysis"** to execute the multi-agent pipeline and view the health score, scope, risks, blockers, actions, and delivery forecast.
4. Open **Documentation** to review generated stories, blockers, action items, and pending decisions. Export a report or workbook.
5. Open **Chat Assistant** and ask **"What are the current blockers?"**; verify the citations. Try an unrelated question to see the groundedness guardrail.

Use the sample workflow on a clean/demo knowledge base. If unrelated projects are indexed, the **All Documents** option may combine them; use the focused source selection instead. Do not clear an existing knowledge base unless its contents are disposable.

For the full Milestone 4 walk-through and verification results, see [`docs/milestone4_completion.md`](docs/milestone4_completion.md).

---

## 🧪 Running Automated Tests

Run the full test suite with Pytest:

```bash
python -m pytest tests/ -v
```

The unit and integration suite verifies:
- Parsing of PDF, DOCX, CSV, TXT, and MD files.
- Chunking, vector indexing, similarity search, and hybrid retriever.
- Scope, Risk, Blocker, Documentation agents (including zero hardcoded FinRelief/APSRTC leaks, multi-document source attribution, class examples, duplicate merging, and review persistence), and Health scoring (quantitative + qualitative dimensions).
- Milestone 3 Conversational Assistant (`retrieve` / `augment` / `generate`, `grounded=false` out-of-scope rejection, source citations, `"Are we on track?"` / `"What are our biggest risks?"` / blocker / health intent routing, and `/api/chat/workflow-trace`).
- FastAPI REST endpoints, multi-file project uploads, and CSV/MD/JSON `approved_only` exports.
- Incremental uploads retain earlier documents, refresh the RAG index, and invalidate cached analysis; the full analysis-to-dashboard-to-chat flow is exercised.

---

## 📂 Repository Structure

```
ai_project_intelligence_risk_advisor/
├── app/
│   ├── api/                   # FastAPI route controllers
│   ├── agents/                # Scope, Risk, Blocker, DocGen agents & Orchestrator
│   ├── analytics/             # 100-point Health Scoring algorithm
│   ├── assistant/             # RAG-grounded Conversational Assistant
│   ├── ingestion/             # PDF, DOCX, CSV, TXT, MD document parsers
│   ├── models/                # Pydantic schemas (Document, Project, Health, Chat)
│   ├── rag/                   # Chunker, Embedder, Vector Store, Hybrid Retriever
│   ├── config.py              # Application settings and environment variables
│   └── deps.py                # Singleton service dependencies
├── docs/                      # Audit, Agile backlog, Defect tracker & Test plan
│   ├── milestone3_audit.md
│   ├── milestone4_completion.md
│   ├── Agile_Template_v0.1.xlsx
│   ├── Defect_Tracker_Template_v0.1.xlsx
│   └── Unit_Test_Plan_v0.1.xlsx
├── samples/                   # Pre-generated realistic project artifacts
│   ├── proposal_project.pdf
│   ├── srs_specifications.docx
│   ├── tasks_backlog.csv
│   ├── sprint_meeting_notes.txt
│   ├── progress_update.md
│   └── generate_samples.py
├── static/                    # Responsive SPA Web Dashboard
│   ├── index.html
│   ├── app.js
│   └── styles.css
├── tests/                     # Automated unit and integration tests
│   ├── test_ingestion.py
│   ├── test_rag.py
│   ├── test_agents.py
│   ├── test_api.py
│   ├── test_milestone3_chat.py
│   └── test_milestone3_complete.py
├── architecture_design.md     # Milestone 1 Architectural Study & Design Document
├── main.py                    # Server entrypoint
├── requirements.txt           # Dependencies
└── README.md                  # Project documentation
```

---

## Milestones 1–4 Status

The implementation and test evidence for each milestone, the project statement evaluation, known limitations, and a final demonstration script are documented in [`docs/milestone4_completion.md`](docs/milestone4_completion.md). Milestone 4 includes the project insights dashboard, incremental knowledge-base updates, end-to-end checks, and final technical report.

---

## ⚙️ Configuration & LLM Providers

The application runs **100% locally out of the box** using the built-in deterministic Project Intelligence Engine.

To enable advanced generative LLM reasoning, configure an API key either:
1. In the web dashboard by clicking the **Settings (gear icon)** button in the top right.
2. In a `.env` file:
   ```env
   GEMINI_API_KEY="your-gemini-key"
   # or
   OPENAI_API_KEY="your-openai-key"
   ```

---

## 📜 Milestone 1 Deliverables Summary

- **Study & Architecture Document:** [`architecture_design.md`](architecture_design.md)
- **Multi-Format Ingestion Module:** [`app/ingestion/`](app/ingestion/)
- **Unified RAG Pipeline:** [`app/rag/`](app/rag/)
- **Multi-Agent Pipeline & Scoring:** [`app/agents/`](app/agents/) and [`app/analytics/`](app/analytics/)
- **Test Suite:** 45 passing unit and integration tests in [`tests/`](tests/)
- **Dashboard:** [`static/index.html`](static/index.html)
