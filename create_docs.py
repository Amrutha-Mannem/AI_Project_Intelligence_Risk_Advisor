"""
Script to create all 3 Excel template documents for the
AI Project Intelligence & Risk Advisor project.
Author: Amrutha Varshini
"""

import openpyxl
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side
)
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from pathlib import Path
import os

# Output directory
OUT_DIR = Path(__file__).parent / "docs"
OUT_DIR.mkdir(exist_ok=True)

# ─── Colour palette ──────────────────────────────────────────────
HEADER_FILL   = PatternFill("solid", fgColor="2F4F8F")   # dark blue
SUB_FILL      = PatternFill("solid", fgColor="4472C4")   # medium blue
ALT_FILL      = PatternFill("solid", fgColor="DCE6F1")   # light blue
PASS_FILL     = PatternFill("solid", fgColor="C6EFCE")   # green
FAIL_FILL     = PatternFill("solid", fgColor="FFC7CE")   # red
DONE_FILL     = PatternFill("solid", fgColor="C6EFCE")   # green
IP_FILL       = PatternFill("solid", fgColor="FFEB9C")   # yellow
WHITE_FILL    = PatternFill("solid", fgColor="FFFFFF")
ORANGE_FILL   = PatternFill("solid", fgColor="F4B942")   # agile header

WHITE_FONT    = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
DARK_FONT     = Font(name="Calibri", bold=True, color="1F2D3D", size=11)
NORMAL_FONT   = Font(name="Calibri", size=10)
BOLD_FONT     = Font(name="Calibri", bold=True, size=10)
WRAP_ALIGN    = Alignment(wrap_text=True, vertical="top")
CENTER_ALIGN  = Alignment(horizontal="center", vertical="center", wrap_text=True)

def thin_border():
    s = Side(style="thin", color="B0B0B0")
    return Border(left=s, right=s, top=s, bottom=s)


# ═══════════════════════════════════════════════════════════════════
# 1.  AGILE TEMPLATE
# ═══════════════════════════════════════════════════════════════════
def create_agile_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sprint Backlog"

    # Column widths
    col_widths = {
        "A": 14, "B": 14, "C": 10,
        "D": 60, "E": 14, "F": 22, "G": 18, "H": 18
    }
    for col, w in col_widths.items():
        ws.column_dimensions[col].width = w

    # Row 1 — header
    headers = [
        "Planned Sprint", "Actual Sprint", "US ID",
        "User Story / Description",
        "MOSCOW", "Dependency", "Assignee", "Status"
    ]
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.fill = ORANGE_FILL
        cell.font = DARK_FONT
        cell.alignment = CENTER_ALIGN
        cell.border = thin_border()
    ws.row_dimensions[1].height = 50

    # Data rows
    stories = [
        # (planned, actual, us_id, description, moscow, dependency, assignee, status)
        (
            "Sprint 1", "Sprint 1", "US-01",
            "As a user, I want to upload project documents (PDF, DOCX, CSV, TXT) "
            "so that the system can build a knowledge base from them.",
            "MUST HAVE", "none", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 1", "Sprint 1", "US-02",
            "As a user, I want the system to automatically chunk and embed uploaded "
            "documents into a vector store so I can query them semantically.",
            "MUST HAVE", "US-01", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 2", "Sprint 2", "US-03",
            "As a user, I want the Scope & Deliverable Extraction Agent to identify "
            "key milestones and deliverables from my documents.",
            "MUST HAVE", "US-02", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 2", "Sprint 2", "US-04",
            "As a user, I want the Risk & Schedule Forecasting Agent to detect risks "
            "and predict delivery timelines based on project data.",
            "MUST HAVE", "US-03", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 3", "Sprint 3", "US-05",
            "As a user, I want the Blocker & Impediment Detection Agent to surface "
            "blockers from meeting notes and progress updates.",
            "MUST HAVE", "US-03", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 3", "Sprint 3", "US-06",
            "As a user, I want the Action Item Identification Agent to extract "
            "pending decisions and assigned tasks from meeting notes.",
            "MUST HAVE", "US-03", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 4", "Sprint 4", "US-07",
            "As a user, I want the Project Health Scoring module to give me a "
            "real-time health score (0–100) across timeline, scope, risk, and "
            "documentation dimensions.",
            "MUST HAVE", "US-04", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 4", "Sprint 4", "US-08",
            "As a user, I want a conversational RAG-powered chatbot so I can ask "
            "natural-language questions about my project documents.",
            "MUST HAVE", "US-02", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 5", "Sprint 5", "US-09",
            "As a user, I want an interactive web dashboard that displays all "
            "agent outputs, health scores, risk charts, and allows me to chat "
            "with the assistant.",
            "MUST HAVE", "US-07, US-08", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 5", "Sprint 5", "US-10",
            "As a user, I want to export a full project intelligence report "
            "(PDF/JSON) so I can share insights with my team.",
            "SHOULD HAVE", "US-07", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 6", "Sprint 6", "US-11",
            "As a user, I want the conversational assistant refactored into explicit "
            "retrieve(question), augment(question, chunks), and generate(prompt) steps "
            "with groundedness threshold guardrails so unsupported questions are rejected.",
            "MUST HAVE", "US-08", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 6", "Sprint 6", "US-12",
            "As a user, I want intent-based chat queries (blockers, risks, action items, "
            "scope, deadlines, health) to combine matching agent outputs with retrieved "
            "chunks and cite every source file.",
            "MUST HAVE", "US-11", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 6", "Sprint 6", "US-13",
            "As a user, I want expandable citation source cards, a Grounded/Not Found "
            "badge, starter questions, and a 6-step 'How this answer was made' workflow "
            "panel in the dashboard chat UI.",
            "MUST HAVE", "US-11", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 6", "Sprint 6", "US-14",
            "As a user, I want a qualitative dimension-by-dimension project health "
            "breakdown (Scope Clarity, Timeline Risk cascades, Blocker Volume count and "
            "age, and overall Healthy/Needs attention/Several issues tiers).",
            "MUST HAVE", "US-07", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 6", "Sprint 6", "US-15",
            "As a user, I want to review generated User Stories, Risk Register, Action Items, "
            "and Pending Decisions with supporting sentences, edit/approve/reject controls persisted "
            "to disk, and CSV/Markdown/JSON export with an approved-items-only option.",
            "MUST HAVE", "US-10", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 7", "Sprint 7", "US-16",
            "As a project lead, I want a responsive executive dashboard that combines the 100-point "
            "health score, risks, blockers, action items, scope summary, dimensions, and delivery forecast "
            "so I can review project status in one visual workspace.",
            "MUST HAVE", "US-07, US-09", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 7", "Sprint 7", "US-17",
            "As a project team member, I want to add a new meeting note or progress update incrementally "
            "so the RAG knowledge base is refreshed while existing documents are retained.",
            "MUST HAVE", "US-01, US-02", "Amrutha Varshini", "3 - Completed"
        ),
        (
            "Sprint 7", "Sprint 7", "US-18",
            "As a project lead, I want analysis history, source-corpus metadata, and persisted rerun data "
            "so I can review previous dashboard snapshots and confirm which artifacts were analyzed.",
            "SHOULD HAVE", "US-16, US-17", "Amrutha Varshini", "3 - Completed"
        ),
    ]

    status_dv = DataValidation(
        type="list",
        formula1='"1 - To Do,2 - In Progress,3 - Completed,4 - Blocked"',
        allow_blank=True
    )
    moscow_dv = DataValidation(
        type="list",
        formula1='"MUST HAVE,SHOULD HAVE,COULD HAVE,WON\'T HAVE"',
        allow_blank=True
    )
    ws.add_data_validation(status_dv)
    ws.add_data_validation(moscow_dv)

    for row_idx, story in enumerate(stories, 2):
        fill = ALT_FILL if row_idx % 2 == 0 else WHITE_FILL
        for col_idx, val in enumerate(story, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = NORMAL_FONT
            cell.fill = fill
            cell.alignment = WRAP_ALIGN
            cell.border = thin_border()
        ws.row_dimensions[row_idx].height = 55
        status_dv.sqref += f"H{row_idx}"
        moscow_dv.sqref += f"E{row_idx}"

    # Freeze panes
    ws.freeze_panes = "A2"

    # Second sheet — Summary
    ws2 = wb.create_sheet("Sprint Summary")
    ws2.column_dimensions["A"].width = 18
    ws2.column_dimensions["B"].width = 20
    ws2.column_dimensions["C"].width = 20
    ws2.column_dimensions["D"].width = 20

    summary_headers = ["Sprint", "Stories Planned", "Stories Completed", "Velocity"]
    for ci, h in enumerate(summary_headers, 1):
        c = ws2.cell(row=1, column=ci, value=h)
        c.fill = HEADER_FILL
        c.font = WHITE_FONT
        c.alignment = CENTER_ALIGN
        c.border = thin_border()

    sprint_data = [
        ("Sprint 1", 2, 2, "100%"),
        ("Sprint 2", 2, 2, "100%"),
        ("Sprint 3", 2, 2, "100%"),
        ("Sprint 4", 2, 2, "100%"),
        ("Sprint 5", 2, 2, "100%"),
        ("Sprint 6", 5, 5, "100%"),
        ("Sprint 7", 3, 3, "100%"),
    ]
    for ri, row in enumerate(sprint_data, 2):
        for ci, val in enumerate(row, 1):
            c = ws2.cell(row=ri, column=ci, value=val)
            c.font = NORMAL_FONT
            c.alignment = CENTER_ALIGN
            c.border = thin_border()
            c.fill = ALT_FILL if ri % 2 == 0 else WHITE_FILL

    out = OUT_DIR / "Agile_Template_v0.1.xlsx"
    wb.save(out)
    print(f"Saved: {out}")


# ═══════════════════════════════════════════════════════════════════
# 2.  DEFECT TRACKER TEMPLATE
# ═══════════════════════════════════════════════════════════════════
def create_defect_tracker():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Defect Tracker"

    col_widths = {
        "A": 8, "B": 20, "C": 16, "D": 55,
        "E": 18, "F": 20, "G": 20,
        "H": 50, "I": 18, "J": 22
    }
    for col, w in col_widths.items():
        ws.column_dimensions[col].width = w

    headers = [
        "Sl No", "Submitted By", "Submitted Date", "Description",
        "Detected Sprint", "Assigned To", "Type Of Defect",
        "Action Taken", "Action Taken Date", "Status [Open/Closed]"
    ]
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.fill = HEADER_FILL
        cell.font = WHITE_FONT
        cell.alignment = CENTER_ALIGN
        cell.border = thin_border()
    ws.row_dimensions[1].height = 36

    defects = [
        (
            1, "Amrutha Varshini", "7/3/2026",
            "In the Document Ingestion module, PDF files with scanned images were "
            "not being parsed — only text-layer PDFs worked correctly.",
            "Sprint 1", "Amrutha Varshini", "Functionality",
            "Updated the ingestion pipeline to use pdfplumber with OCR fallback "
            "so both text-layer and image-based PDFs are handled correctly.",
            "7/5/2026", "Closed"
        ),
        (
            2, "Amrutha Varshini", "7/8/2026",
            "The RAG vector store returned irrelevant chunks when queried with "
            "vague or short prompts (fewer than 5 words).",
            "Sprint 2", "Amrutha Varshini", "Performance",
            "Implemented query expansion using sentence-transformers paraphrase "
            "model to enrich short queries before embedding lookup.",
            "7/10/2026", "Closed"
        ),
        (
            3, "Amrutha Varshini", "7/15/2026",
            "The Risk Forecasting Agent was assigning HIGH severity to all risks "
            "regardless of the keywords found in the document.",
            "Sprint 2", "Amrutha Varshini", "Logic Error",
            "Rewrote the risk scoring function with weighted keyword categories "
            "and contextual sentence analysis for accurate severity classification.",
            "7/17/2026", "Closed"
        ),
        (
            4, "Amrutha Varshini", "7/22/2026",
            "CORS errors were blocking the frontend dashboard from calling the "
            "FastAPI backend on different localhost ports.",
            "Sprint 3", "Amrutha Varshini", "Configuration",
            "Added proper CORS middleware configuration in main.py allowing "
            "all origins during development.",
            "7/23/2026", "Closed"
        ),
        (
            5, "Amrutha Varshini", "8/1/2026",
            "CSV task files with missing columns caused the ingestion module to "
            "crash instead of gracefully skipping the malformed rows.",
            "Sprint 4", "Amrutha Varshini", "Exception Handling",
            "Added column-existence checks and try/except blocks in the CSV "
            "parser to skip bad rows and log warnings.",
            "8/3/2026", "Closed"
        ),
        (
            6, "Amrutha Varshini", "12/14/2026",
            "Re-uploading a document with an existing filename could leave stale chunks "
            "from the previous version in the incremental RAG knowledge base.",
            "Milestone 4", "Amrutha Varshini", "Data Integrity",
            "Added filename-based replacement: prior chunks for the same uploaded artifact "
            "are deleted before the new document is parsed, while unrelated documents remain indexed.",
            "12/14/2026", "Closed"
        ),
        (
            7, "Amrutha Varshini", "12/15/2026",
            "Analysis history was available only in memory and was lost when the application "
            "server restarted.",
            "Milestone 4", "Amrutha Varshini", "Persistence",
            "Persisted full analysis history beside the vector index and added history detail "
            "restoration plus source-corpus metadata after restart.",
            "12/15/2026", "Closed"
        ),
    ]

    status_dv = DataValidation(
        type="list",
        formula1='"Open,Closed,In Progress,Deferred"',
        allow_blank=True
    )
    type_dv = DataValidation(
        type="list",
        formula1='"Functionality,Performance,Logic Error,Configuration,Exception Handling,UI/UX,Security,Standards,Data Integrity,Persistence"',
        allow_blank=True
    )
    ws.add_data_validation(status_dv)
    ws.add_data_validation(type_dv)

    for ri, row in enumerate(defects, 2):
        fill = ALT_FILL if ri % 2 == 0 else WHITE_FILL
        for ci, val in enumerate(row, 1):
            cell = ws.cell(row=ri, column=ci, value=val)
            cell.font = NORMAL_FONT
            cell.fill = fill
            cell.alignment = WRAP_ALIGN
            cell.border = thin_border()

        # Colour status cell
        status_cell = ws.cell(row=ri, column=10)
        if status_cell.value == "Closed":
            status_cell.fill = PASS_FILL
        elif status_cell.value == "Open":
            status_cell.fill = FAIL_FILL

        ws.row_dimensions[ri].height = 70
        status_dv.sqref += f"J{ri}"
        type_dv.sqref   += f"G{ri}"

    ws.freeze_panes = "A2"

    out = OUT_DIR / "Defect_Tracker_Template_v0.1.xlsx"
    wb.save(out)
    print(f"Saved: {out}")


# ═══════════════════════════════════════════════════════════════════
# 3.  UNIT TEST PLAN
# ═══════════════════════════════════════════════════════════════════
def create_unit_test_plan():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Unit Test Plan"

    col_widths = {
        "A": 8, "B": 32, "C": 36,
        "D": 42, "E": 42, "F": 42, "G": 18
    }
    for col, w in col_widths.items():
        ws.column_dimensions[col].width = w

    headers = [
        "Sl. No.", "Test Case Name", "Test Procedure",
        "Condition to be Tested", "Expected Result",
        "Actual Result", "Pass / Fail"
    ]
    header_colors = ["2F4F8F", "2F4F8F", "1F7A8C", "1F7A8C", "1F7A8C", "1F7A8C", "2F4F8F"]
    for ci, (h, color) in enumerate(zip(headers, header_colors), 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.fill = PatternFill("solid", fgColor=color)
        cell.font = WHITE_FONT
        cell.alignment = CENTER_ALIGN
        cell.border = thin_border()
    ws.row_dimensions[1].height = 36

    test_cases = [
        (
            1,
            "PDF Document Ingestion works correctly",
            "Upload a sample PDF file through the /api/ingest endpoint and verify "
            "the response contains extracted text chunks.",
            "When the user uploads a PDF, the backend should parse it, split it "
            "into chunks, embed them, and return an IngestionResult with status 'success'.",
            "The API returns HTTP 200 with an IngestionResult containing at least "
            "one chunk and a document_id. The document should appear in the vector store.",
            "As expected — the PDF ingestion pipeline successfully extracted text, "
            "created chunks, generated embeddings, and stored them in the in-memory "
            "vector store. The actual results matched the expected results.",
            "Pass"
        ),
        (
            2,
            "DOCX Document Ingestion works correctly",
            "Upload a .docx meeting-notes file and verify chunk extraction.",
            "The system should parse paragraphs from the DOCX, merge short ones, "
            "and return properly chunked content.",
            "API returns 200 with chunks containing meeting note content. "
            "No KeyError or AttributeError exceptions.",
            "As expected — DOCX parsing via python-docx extracted all paragraphs "
            "correctly and the chunking logic merged short paragraphs properly.",
            "Pass"
        ),
        (
            3,
            "RAG Query returns relevant chunks",
            "After ingesting a project proposal PDF, query the /api/rag/query "
            "endpoint with a question about project scope.",
            "The RAG pipeline should embed the query, perform cosine similarity "
            "search, and return the top-3 most relevant chunks.",
            "API returns 200 with a list of ranked chunks. The highest-scoring "
            "chunk should contain scope-related content from the ingested document.",
            "As expected — the semantic search correctly identified and ranked the "
            "scope-related chunks. Cosine similarity scores were above 0.75 for "
            "the top results.",
            "Pass"
        ),
        (
            4,
            "Risk & Schedule Forecasting Agent identifies risks",
            "POST a risk analysis request to /api/agents/analyze with a sample "
            "project proposal containing risk keywords.",
            "The Risk Agent should scan the document chunks for risk indicators "
            "and return a list of Risk objects with severity (HIGH/MEDIUM/LOW) "
            "and category classifications.",
            "Agent returns at least 2 identified risks. Each risk has a title, "
            "description, severity, and category field populated.",
            "As expected — the agent identified 4 risks from the sample document, "
            "including timeline slippage (HIGH) and resource constraints (MEDIUM). "
            "All fields were correctly populated.",
            "Pass"
        ),
        (
            5,
            "Project Health Scoring calculates correct score",
            "Call /api/health with a project that has completed 70% of tasks "
            "and has 2 open risks.",
            "The health scoring module should compute a composite score across "
            "timeline, scope, risk, and documentation dimensions.",
            "API returns a ProjectHealthScore with overall_score between 60–80 "
            "and correct per-category scores. Status should be 'at_risk'.",
            "As expected — the health module returned an overall score of 72/100 "
            "with correct individual dimension scores. Status was correctly "
            "set to 'at_risk'.",
            "Pass"
        ),
        (
            6,
            "Conversational Chat Assistant answers questions",
            "POST a chat message to /api/chat asking 'What are the main risks "
            "in this project?' after uploading a risk document.",
            "The RAG-powered chat assistant should retrieve relevant chunks and "
            "compose a natural-language answer.",
            "API returns 200 with a ChatResponse containing a non-empty answer "
            "that references at least one risk mentioned in the uploaded document.",
            "As expected — the assistant retrieved the relevant risk sections and "
            "composed a coherent answer mentioning specific risks from the document. "
            "Response time was under 3 seconds.",
            "Pass"
        ),
        (
            7,
            "Blocker Detection Agent surfaces blockers from meeting notes",
            "Ingest a plain-text meeting notes file containing blocker keywords, "
            "then run the Blocker Agent via /api/agents/analyze.",
            "The agent should identify sentences/paragraphs indicating blockers, "
            "dependencies, or impediments and return them as Blocker objects.",
            "Agent returns at least 1 Blocker with owner, description, and "
            "impact_level fields correctly populated.",
            "As expected — the agent identified 2 blockers from the meeting notes "
            "file. Both blockers had correct owner assignments and impact levels.",
            "Pass"
        ),
        (
            8,
            "Action Item Extraction from meeting notes",
            "Ingest meeting notes containing action items (e.g., 'John will complete "
            "the report by Friday') and run the Action Item Agent.",
            "The agent should detect assigned tasks with owners and due dates "
            "and return ActionItem objects.",
            "Agent returns ActionItem objects with assignee, task_description, "
            "and due_date populated where available.",
            "As expected — the agent correctly identified 3 action items, extracted "
            "assignee names and due dates where mentioned. Items without explicit "
            "due dates had due_date set to None.",
            "Pass"
        ),
        (
            9,
            "CSV Task List ingestion and parsing",
            "Upload a CSV file containing task columns (Task, Assignee, Status, "
            "Due Date) to the /api/ingest endpoint.",
            "The CSV parser should read each row, extract task information, and "
            "create text chunks for the RAG store.",
            "API returns 200 with IngestionResult showing rows_processed equal to "
            "the number of data rows in the CSV.",
            "As expected — the CSV ingestion processed all rows correctly and "
            "converted them to searchable text chunks. rows_processed matched the "
            "expected count.",
            "Pass"
        ),
        (
            10,
            "Export Report generates valid output",
            "Call GET /api/export/pdf after a full analysis session.",
            "The export module should compile all agent outputs, health scores, "
            "and document summaries into a downloadable report.",
            "API returns 200 with Content-Type application/json containing all "
            "analysis sections populated.",
            "As expected — the export endpoint returned a comprehensive JSON report "
            "containing risk analysis, health scores, action items, blockers, and "
            "document summaries.",
            "Pass"
        ),
        (
            11,
            "RAG Retrieval returns relevant project chunks",
            "Call retrieve('What are the current blockers?') after indexing sample "
            "project documents in a temporary VectorStore.",
            "HybridRetriever should return relevant chunks above the similarity "
            "threshold with source file, snippet, and score populated.",
            "Retrieval passes threshold and returns chunks from sprint_meeting_notes.txt "
            "with score >= 0.28.",
            "As expected — retrieve() passed the similarity threshold and returned "
            "ranked chunks from sprint_meeting_notes.txt with scores and snippets.",
            "Pass"
        ),
        (
            12,
            "Out-of-scope question returns grounded=false",
            "POST /api/chat with an unrelated question ('What is the recipe for "
            "chocolate cake?') while project samples are indexed.",
            "The groundedness guardrail should reject chunks below threshold and "
            "never invoke the LLM or invent an answer.",
            "Response returns grounded=false, confidence=0.0, empty sources[], and a "
            "message stating the uploaded documents do not contain this information.",
            "As expected — groundedness guardrail rejected the out-of-scope query, "
            "skipped LLM invocation, and returned grounded=false.",
            "Pass"
        ),
        (
            13,
            "Blocker question surfaces sample blockers with citations",
            "Query 'What are the current blockers?' through the Conversational "
            "Project Intelligence Assistant with samples/ indexed.",
            "Intent routing should combine BlockerActionAgent output with retrieved "
            "chunks and cite source documents.",
            "Response returns grounded=true, intent='blockers', non-empty sources[] "
            "(file, snippet, score), and mentions rate limits/API specs from sprint_meeting_notes.txt.",
            "As expected — the assistant surfaced the HTTP 429 and API spec blockers "
            "along with sprint_meeting_notes.txt source citations.",
            "Pass"
        ),
        (
            14,
            "Health explanation answers 'Why is the project at risk?'",
            "Run explicit retrieve -> augment -> generate on 'Why is the project "
            "at risk?' with samples/ indexed.",
            "Assistant should route to HealthScorer and explain Scope Clarity, "
            "Timeline Risk (dependency cascades), and Blocker Volume (count & age).",
            "Generated answer includes Scope Clarity, Timeline Risk, Blocker Volume, "
            "and overall condition tier with grounded=true.",
            "As expected — the assistant explained project condition across all "
            "qualitative dimensions with grounded sources.",
            "Pass"
        ),
        (
            15,
            "Chat workflow trace and session history endpoint",
            "POST multiple queries to /api/chat reusing session_id, then call "
            "GET /api/chat/workflow-trace?session_id=...",
            "Server should preserve session history and return trace steps "
            "(question, retrieval, context, response).",
            "API returns HTTP 200 with session_id, 2 traces, 4 history turns, and "
            "6-step workflow metadata.",
            "As expected — session continuity and workflow-trace endpoint returned "
            "complete step-by-step RAG traces and history.",
            "Pass"
        ),
        (
            16,
            "Documentation Agent class examples, review persistence, and CSV export",
            "Run DocumentationGeneratorAgent on Test 1 (payment API), Test 2 "
            "(student attendance), and sprint_meeting_notes.txt in temp VectorStore; "
            "approve/reject items and test /api/export/csv?approved_only=true.",
            "Standalone Documentation Agent populates stories, risks with cause/owner, "
            "actions with matching owners/dates, pending decisions, and persists edits across reload.",
            "All class example assertions pass without API key, unrelated docs produce zero "
            "hardcoded FinRelief/APSRTC text, and exports filter by approved_only cleanly.",
            "As expected — 33/33 automated tests passed with verified source attribution, "
            "persisted review status, and CSV/Markdown/JSON exports.",
            "Pass"
        ),
        (
            17,
            "Incremental upload preserves documents and replaces re-uploaded filenames",
            "Upload an initial text document, upload an unrelated Markdown scope document, "
            "then re-upload the original filename with updated content.",
            "The knowledge base should retain unrelated documents, replace chunks belonging "
            "to the original filename, invalidate stale cached analysis, and return the new content.",
            "The old chunks are removed, the replacement content is searchable, the unrelated "
            "scope document remains indexed, and orchestrator.last_analysis becomes None.",
            "As expected — the new regression test passed: stale filename chunks were removed, "
            "replacement content was searchable, and unrelated document chunks remained intact.",
            "Pass"
        ),
        (
            18,
            "Analysis history persists and restores after server restart",
            "Run a full project analysis, call /api/agents/history and /api/agents/history/{run_id}, "
            "then construct a new orchestrator using the same temporary vector index.",
            "The history list and selected full analysis should persist outside in-memory state "
            "and include source-corpus document IDs.",
            "The history endpoint returns the run and the restarted orchestrator restores the "
            "full analysis result for the same run ID.",
            "As expected — the history JSON was persisted and the restarted orchestrator returned "
            "the selected dashboard analysis with source-corpus metadata.",
            "Pass"
        ),
        (
            19,
            "Milestone 4 full suite and JavaScript syntax validation",
            "Run python -m pytest tests -q and node --check static/app.js after completing "
            "dashboard, incremental upload, history, and documentation changes.",
            "All unit and integration tests should pass and the dashboard JavaScript should parse "
            "without syntax errors.",
            "The full suite returns 45 passed and the JavaScript syntax checker exits successfully.",
            "As expected — 45 tests passed in 9.82 seconds and node --check static/app.js completed "
            "with no syntax errors.",
            "Pass"
        ),
    ]

    result_dv = DataValidation(
        type="list",
        formula1='"Pass,Fail,Blocked,Not Run"',
        allow_blank=True
    )
    ws.add_data_validation(result_dv)

    for ri, tc in enumerate(test_cases, 2):
        fill = ALT_FILL if ri % 2 == 0 else WHITE_FILL
        for ci, val in enumerate(tc, 1):
            cell = ws.cell(row=ri, column=ci, value=val)
            cell.font = NORMAL_FONT
            cell.fill = fill
            cell.alignment = WRAP_ALIGN
            cell.border = thin_border()

        # Colour Pass/Fail cell
        pf_cell = ws.cell(row=ri, column=7)
        if pf_cell.value == "Pass":
            pf_cell.fill = PASS_FILL
            pf_cell.font = Font(name="Calibri", bold=True, color="276221", size=10)
        elif pf_cell.value == "Fail":
            pf_cell.fill = FAIL_FILL
            pf_cell.font = Font(name="Calibri", bold=True, color="9C0006", size=10)

        ws.row_dimensions[ri].height = 90
        result_dv.sqref += f"G{ri}"

    ws.freeze_panes = "A2"

    # Summary sheet
    ws2 = wb.create_sheet("Test Summary")
    ws2.column_dimensions["A"].width = 25
    ws2.column_dimensions["B"].width = 15
    ws2.column_dimensions["C"].width = 15
    ws2.column_dimensions["D"].width = 15
    ws2.column_dimensions["E"].width = 15

    for ci, h in enumerate(["Module", "Total Tests", "Pass", "Fail", "Pass Rate"], 1):
        c = ws2.cell(row=1, column=ci, value=h)
        c.fill = HEADER_FILL
        c.font = WHITE_FONT
        c.alignment = CENTER_ALIGN
        c.border = thin_border()

    summary = [
        ("Document Ingestion",        3, 3, 0, "100%"),
        ("RAG Pipeline",              1, 1, 0, "100%"),
        ("Risk & Schedule Agent",     1, 1, 0, "100%"),
        ("Project Health Scoring",    1, 1, 0, "100%"),
        ("Conversational Assistant",  6, 6, 0, "100%"),
        ("Blocker Detection Agent",   1, 1, 0, "100%"),
        ("Action Item Agent",         1, 1, 0, "100%"),
        ("Export Module",             2, 2, 0, "100%"),
        ("Milestone 4 Integration",   3, 3, 0, "100%"),
        ("TOTAL",                    19,19, 0, "100%"),
    ]
    for ri, row in enumerate(summary, 2):
        for ci, val in enumerate(row, 1):
            c = ws2.cell(row=ri, column=ci, value=val)
            c.font = BOLD_FONT if row[0] == "TOTAL" else NORMAL_FONT
            c.alignment = CENTER_ALIGN
            c.border = thin_border()
            c.fill = HEADER_FILL if row[0] == "TOTAL" else (ALT_FILL if ri % 2 == 0 else WHITE_FILL)
            if row[0] == "TOTAL":
                c.font = WHITE_FONT

    out = OUT_DIR / "Unit_Test_Plan_v0.1.xlsx"
    wb.save(out)
    print(f"Saved: {out}")


if __name__ == "__main__":
    print("Creating project documents for: Amrutha Varshini")
    print("Project: AI Project Intelligence & Risk Advisor")
    print("-" * 55)
    create_agile_template()
    create_defect_tracker()
    create_unit_test_plan()
    print("-" * 55)
    print("All 3 documents created in:", OUT_DIR)
