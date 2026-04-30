"""
Generate the LIP (Logistics Intelligence Platform) project report as a .docx file.
Run: python generate_report.py
Output: LIP_Project_Report.docx
"""
from pathlib import Path
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy

# ── Colours ───────────────────────────────────────────────────────────────────
BLUE       = RGBColor(0x1F, 0x4E, 0x79)   # dark navy for headings
LIGHT_BLUE = RGBColor(0xBD, 0xD7, 0xEE)   # table header bg
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
BLACK      = RGBColor(0x00, 0x00, 0x00)
GRAY       = RGBColor(0xF2, 0xF2, 0xF2)   # alternating row

doc = Document()

# ── Page margins ─────────────────────────────────────────────────────────────
for section in doc.sections:
    section.top_margin    = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin   = Cm(3.0)
    section.right_margin  = Cm(2.5)

# ── Helper functions ──────────────────────────────────────────────────────────
def set_cell_bg(cell, hex_color):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement('w:shd')
    shd.set(qn('w:val'),   'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'),  hex_color)
    tcPr.append(shd)

def set_cell_borders(table):
    for row in table.rows:
        for cell in row.cells:
            tc   = cell._tc
            tcPr = tc.get_or_add_tcPr()
            tcBorders = OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                tag = OxmlElement(f'w:{edge}')
                tag.set(qn('w:val'),   'single')
                tag.set(qn('w:sz'),    '4')
                tag.set(qn('w:space'), '0')
                tag.set(qn('w:color'), '1F4E79')
                tcBorders.append(tag)
            tcPr.append(tcBorders)

def heading(text, level=1):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    run.bold   = True
    run.italic = True
    run.font.color.rgb = BLUE
    run.font.size = Pt(14) if level == 1 else Pt(12)
    run.font.name = 'Calibri'
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after  = Pt(6)
    return p

def body(text, justify=True):
    p = doc.add_paragraph(text)
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for run in p.runs:
        run.font.size = Pt(11)
        run.font.name = 'Times New Roman'
    p.paragraph_format.space_after = Pt(6)
    return p

def bullet(text):
    p = doc.add_paragraph(text, style='List Bullet')
    for run in p.runs:
        run.font.size = Pt(11)
        run.font.name = 'Times New Roman'
    return p

def caption(text):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.italic     = True
        run.font.size  = Pt(10)
        run.font.name  = 'Times New Roman'
    p.paragraph_format.space_after = Pt(10)

def make_table(headers, rows, col_widths=None):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = 'Table Grid'

    # Header row
    hdr = t.rows[0]
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        cell.text = ''
        run = cell.paragraphs[0].add_run(h)
        run.bold = True
        run.font.color.rgb = WHITE
        run.font.size = Pt(11)
        run.font.name = 'Calibri'
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_cell_bg(cell, '1F4E79')

    # Data rows
    for ri, row_data in enumerate(rows):
        row = t.rows[ri + 1]
        bg  = 'EBF3FB' if ri % 2 == 0 else 'FFFFFF'
        for ci, val in enumerate(row_data):
            cell = row.cells[ci]
            cell.text = ''
            run = cell.paragraphs[0].add_run(val)
            run.font.size = Pt(10)
            run.font.name = 'Times New Roman'
            set_cell_bg(cell, bg)

    set_cell_borders(t)

    if col_widths:
        for i, w in enumerate(col_widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    return t

def page_break():
    doc.add_page_break()

def subheading(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(11)
    run.font.name = 'Calibri'
    run.font.color.rgb = BLUE
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after  = Pt(4)

# ═════════════════════════════════════════════════════════════════════════════
# TITLE PAGE
# ═════════════════════════════════════════════════════════════════════════════
doc.add_paragraph()
doc.add_paragraph()

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = title.add_run('LOGISTICS INTELLIGENCE PLATFORM')
r.bold = True
r.font.size = Pt(22)
r.font.color.rgb = BLUE
r.font.name = 'Calibri'

doc.add_paragraph()

sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
r2 = sub.add_run('AI-Powered Inventory Management, Demand Forecasting\nand Automated Procurement System')
r2.font.size = Pt(14)
r2.font.name = 'Calibri'

doc.add_paragraph()
doc.add_paragraph()

for label, value in [
    ('Course', 'Cloud Computing & AI Integration'),
    ('Submitted by', 'Harish Dharmavarapu'),
    ('Deployment', 'AWS EC2 (eu-north-1) — http://51.20.254.184:8000'),
    ('Date', 'April 2026'),
]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_lbl = p.add_run(f'{label}: ')
    r_lbl.bold = True
    r_lbl.font.size = Pt(12)
    r_lbl.font.name = 'Calibri'
    r_val = p.add_run(value)
    r_val.font.size = Pt(12)
    r_val.font.name = 'Calibri'

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# TABLE OF CONTENTS
# ═════════════════════════════════════════════════════════════════════════════
heading('Table of Contents')

toc_entries = [
    ('1', 'Introduction',              '3'),
    ('2', 'Problem Statement',         '3'),
    ('3', 'Objectives',                '4'),
    ('4', 'Technology Stack',          '4'),
    ('5', 'System Architecture',       '5'),
    ('6', 'Project Methodology',       '6'),
    ('7', 'LangGraph Pipeline',        '7'),
    ('8', 'Implementation',            '8'),
    ('9', 'Testing and Results',       '10'),
    ('10','Challenges Faced',          '11'),
    ('11','Conclusion',                '12'),
    ('12','Future Scope',              '12'),
    ('13','References',                '13'),
    ('',  'Appendix A – Agent 1 Output','14'),
    ('',  'Appendix B – Agent 2 Output','15'),
    ('',  'Appendix C – Agent 3 Output','16'),
    ('',  'Appendix D – Deployment Evidence','17'),
    ('',  'Appendix E – Sample Data',  '18'),
]
make_table(['S.No', 'Title', 'Page No.'], toc_entries, col_widths=[1.5, 11, 2])
page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 1. INTRODUCTION
# ═════════════════════════════════════════════════════════════════════════════
heading('1. Introduction')
body(
    'The Logistics Intelligence Platform (LIP) is a cloud-deployed, multi-agent AI system designed '
    'to automate the three most critical pain points in warehouse operations: stock-level monitoring, '
    'demand forecasting, and supplier procurement. Built on AWS EC2 and powered by the Groq-hosted '
    'Llama 3.3-70B large language model, LIP demonstrates how modern AI orchestration frameworks '
    'can replace manual, error-prone logistics workflows with a fully automated, real-time pipeline '
    'accessible through a web browser.'
)
body(
    'Traditional inventory management relies on spreadsheets, periodic manual audits, and reactive '
    'purchasing decisions. By the time a stock-out is noticed, operational disruption has already '
    'occurred. LIP addresses this by continuously analysing uploaded inventory data and triggering '
    'downstream agents automatically — forecasting future demand and generating Purchase Orders '
    'without any human intervention beyond the initial CSV upload.'
)
body(
    'The platform is structured around three specialised AI agents orchestrated using LangGraph, '
    'a directed-graph framework for multi-step LLM workflows. Each agent is independently capable '
    'but communicates through a shared state object, allowing data produced by one agent '
    'to be consumed and enriched by the next. The entire system is deployed on a single AWS EC2 '
    't3.micro instance, demonstrating that production-grade AI pipelines can be operated '
    'at zero marginal cost within free-tier cloud infrastructure.'
)

# ═════════════════════════════════════════════════════════════════════════════
# 2. PROBLEM STATEMENT
# ═════════════════════════════════════════════════════════════════════════════
heading('2. Problem Statement')
body(
    'Warehouse and supply chain operations face a persistent challenge: the gap between when a '
    'stock problem emerges and when it is acted upon. Manual stock audits are infrequent, '
    'demand predictions are based on intuition rather than data, and supplier selection is '
    'often governed by established relationships rather than objective metrics such as price, '
    'lead time, and reliability score.'
)
body(
    'Specifically, the problems this platform addresses are:'
)
for prob in [
    'Stock-out risk goes undetected until shelves are empty, causing operational disruption.',
    'Reorder decisions are made reactively rather than proactively, based on incomplete information.',
    'Demand forecasting is absent or performed manually using simple moving averages with no trend analysis.',
    'Supplier selection is inconsistent — no systematic scoring of price, lead time, or reliability.',
    'Purchase Order generation is a manual, time-consuming administrative task prone to errors.',
]:
    bullet(prob)
body(
    'These gaps result in lost revenue, excess safety stock costs, strained supplier relationships, '
    'and wasted operational capacity. LIP replaces this fragmented process with a single, unified '
    'AI pipeline that handles detection, forecasting, and procurement in one automated flow.'
)

# ═════════════════════════════════════════════════════════════════════════════
# 3. OBJECTIVES
# ═════════════════════════════════════════════════════════════════════════════
heading('3. Objectives')
for obj in [
    'Develop a multi-agent AI pipeline using LangGraph that orchestrates three specialised agents sequentially.',
    'Build Agent 1 to parse inventory CSV data, classify at-risk items by urgency, and recommend reorder quantities.',
    'Build Agent 2 to generate a 30-day demand forecast per item from 90-day sales history using an LLM.',
    'Build Agent 3 to automatically select the best supplier per item and generate Purchase Orders.',
    'Deploy the full system on AWS EC2 t3.micro within the free tier, accessible via a public HTTP endpoint.',
    'Expose the pipeline via a FastAPI REST backend with structured JSON responses.',
    'Build a responsive, dark-themed HTML/CSS frontend with dedicated pages for each agent.',
    'Support custom CSV uploads to demonstrate the system works on arbitrary inventory data, not just hardcoded examples.',
    'Implement a conditional routing mechanism in LangGraph so Agent 3 only fires when critical items are detected.',
    'Ensure the system operates at $0/month using Groq free tier (500 requests/day) and AWS EC2 free tier.',
]:
    bullet(obj)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 4. TECHNOLOGY STACK
# ═════════════════════════════════════════════════════════════════════════════
heading('4. Technology Stack')
body('The following technologies were selected for their free-tier availability, maturity, and suitability for LLM-powered agent workflows:')
doc.add_paragraph()
make_table(
    ['Category', 'Technology', 'Description'],
    [
        ('Cloud Infrastructure',  'AWS EC2 t3.micro',          'Hosts the FastAPI backend; 750 free-tier hours/month in eu-north-1.'),
        ('Web Framework',         'FastAPI (Python)',           'Async REST API framework; serves both the HTML frontend and JSON API endpoints.'),
        ('Agent Orchestration',   'LangGraph 0.2',             'Directed state-graph framework for multi-agent LLM pipelines with conditional routing.'),
        ('LLM Provider',          'Groq API (Llama 3.3-70B)',  'Free-tier LLM inference; 500 requests/day, low latency, JSON-mode capable.'),
        ('Data Processing',       'Pandas',                    'Parses uploaded CSV inventory data and computes stock percentage metrics.'),
        ('Frontend',              'HTML5 / CSS3 / Vanilla JS', 'Static pages served by FastAPI; dark-themed, responsive, no build step required.'),
        ('Deployment',            'GitHub + git pull',         'Source control and deployment pipeline; EC2 pulls from GitHub on each update.'),
        ('Environment Config',    'python-dotenv',             'Loads GROQ_API_KEY from .env file at runtime; key never exposed to the client.'),
        ('Server',                'Uvicorn (ASGI)',             'Production ASGI server running the FastAPI application on port 8000.'),
    ],
    col_widths=[4, 4, 8]
)
caption('Table 1: Technology stack used in the Logistics Intelligence Platform.')

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 5. SYSTEM ARCHITECTURE
# ═════════════════════════════════════════════════════════════════════════════
heading('5. System Architecture')
body(
    'The Logistics Intelligence Platform follows a linear-with-branching multi-agent architecture '
    'orchestrated by LangGraph. All three agents share a single typed state dictionary (AgentState) '
    'that flows through the graph. Each agent reads from the state, performs its computation, '
    'and returns an updated state to be consumed by the next node.'
)
body(
    'The architecture can be summarised in three layers:'
)
for layer in [
    'Presentation Layer — Static HTML pages (agent1.html, agent2.html, agent3.html, index.html) served directly by FastAPI via StaticFiles. The frontend communicates with the backend exclusively through REST API calls using the Fetch API.',
    'API Layer — FastAPI endpoints (/api/agent1/analyze, /api/agent2/forecast, /api/agent3/purchase-orders) receive requests, assemble the initial LangGraph state, invoke the graph, and return structured JSON responses.',
    'Agent Layer — Three LangGraph nodes (inventory_agent → forecast_agent → supplier_agent) connected by conditional edges. Agent 3 is only triggered if Agent 1 classifies at least one item as critical urgency.',
]:
    bullet(layer)

doc.add_paragraph()
body('Architecture Diagram (insert diagram here — see description below):')
doc.add_paragraph()

# Architecture description box
arch_box = doc.add_paragraph()
arch_box.alignment = WD_ALIGN_PARAGRAPH.LEFT
arch_box.add_run(
    '[Architecture Diagram]\n\n'
    'User Browser\n'
    '    │  HTTP\n'
    '    ▼\n'
    'FastAPI on EC2 (port 8000)\n'
    '    │  invoke(initial_state)\n'
    '    ▼\n'
    'LangGraph StateGraph\n'
    '    ├─► Agent 1: Inventory + Alert\n'
    '    │       │  (always runs)\n'
    '    │       ▼\n'
    '    ├─► Agent 2: Forecast Agent\n'
    '    │       │  (always runs after Agent 1)\n'
    '    │       ▼\n'
    '    └─► Agent 3: Supplier Agent  ← conditional: only if critical items found\n'
    '    │\n'
    '    ▼\n'
    'Groq API (Llama 3.3-70B) ← each agent sends a structured prompt, receives JSON\n'
    '    │\n'
    '    ▼\n'
    'JSON Response → FastAPI → Frontend'
).font.name = 'Courier New'
arch_box.runs[0].font.size = Pt(9)
caption('Figure 1: High-level system architecture of the Logistics Intelligence Platform.')

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 6. PROJECT METHODOLOGY
# ═════════════════════════════════════════════════════════════════════════════
heading('6. Project Methodology')
body(
    'The project was developed iteratively across four phases, each building on the previous. '
    'An agile approach was adopted, with working software prioritised at each milestone over '
    'comprehensive upfront design.'
)
for phase, desc in [
    ('Phase 1 — Infrastructure Setup',
     'An AWS EC2 t3.micro instance was provisioned in the eu-north-1 (Stockholm) region. Security groups were configured to allow inbound traffic on port 8000 (application) and port 22 (SSH/Instance Connect). Python 3, pip, git, and a virtual environment were installed. The GitHub repository was cloned to the instance and a deployment workflow established: local development → git push → git pull on EC2 → server restart.'),
    ('Phase 2 — Backend and Agent Development',
     'FastAPI was selected as the web framework for its async capabilities and automatic OpenAPI documentation. LangGraph was used to define the multi-agent pipeline as a typed StateGraph. Each agent was implemented as a pure Python function that reads from the shared AgentState TypedDict, constructs a prompt, calls the Groq API, parses the JSON response, and returns an updated state. The Groq SDK was used directly (replacing an earlier dependency on langchain-google-genai) to ensure compatibility with the API key format.'),
    ('Phase 3 — Frontend Development',
     'Four HTML pages were built with a consistent dark-themed design using CSS variables for light/dark mode switching. The landing page (index.html) serves as a product overview with seven sections: problem, solution, agents, cost, timeline, security, and demo flow. The three agent pages provide dedicated UIs for each pipeline component, including drag-and-drop CSV upload, loading state animations, and rendered result cards.'),
    ('Phase 4 — Integration, Testing, and Deployment',
     'The full pipeline was tested end-to-end using two CSV files: the provided sample inventory (12 items) and a custom test file (15 different warehouse items). API key management, model availability issues, and EC2 file permission conflicts were resolved during this phase. The final system was validated by uploading both CSV files and confirming all three agents produced valid, structured outputs.'),
]:
    subheading(phase)
    body(desc)

# ═════════════════════════════════════════════════════════════════════════════
# 7. LANGGRAPH PIPELINE
# ═════════════════════════════════════════════════════════════════════════════
heading('7. LangGraph Pipeline')
body(
    'LangGraph structures the agent pipeline as a directed acyclic graph (DAG) of nodes and edges. '
    'Each node is a Python function; edges define the execution order. Conditional edges allow '
    'the graph to branch based on runtime state — in this system, Agent 3 is only invoked '
    'when Agent 1 classifies at least one item as critical urgency.'
)

doc.add_paragraph()
subheading('7.1 Graph Definition (Pseudo-code)')
code_para = doc.add_paragraph()
code_para.add_run(
    'graph = StateGraph(AgentState)\n\n'
    '# Add nodes\n'
    'graph.add_node("inventory",  inventory_agent)\n'
    'graph.add_node("forecast",   forecast_agent)\n'
    'graph.add_node("supplier",   supplier_agent)\n\n'
    '# Set entry point\n'
    'graph.set_entry_point("inventory")\n\n'
    '# Always run forecast after inventory\n'
    'graph.add_edge("inventory", "forecast")\n\n'
    '# Conditionally run supplier only if critical items found\n'
    'def route(state):\n'
    '    return "supplier" if state.get("trigger_supplier_agent") else END\n\n'
    'graph.add_conditional_edges("forecast", route)\n\n'
    'logistics_graph = graph.compile()'
).font.name = 'Courier New'
code_para.runs[0].font.size = Pt(9)
caption('Figure 2: LangGraph pipeline definition (backend/graph.py).')

doc.add_paragraph()
subheading('7.2 Shared State')
body(
    'All agents communicate through a single AgentState TypedDict. Key fields include: '
    'groq_api_key (passed securely at runtime), inventory_csv (raw upload), '
    'at_risk_items and critical_items (Agent 1 output), sales_history and forecasts '
    '(Agent 2 input/output), suppliers and purchase_orders (Agent 3 input/output), '
    'and trigger_supplier_agent (boolean flag for conditional routing).'
)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 8. IMPLEMENTATION
# ═════════════════════════════════════════════════════════════════════════════
heading('8. Implementation')

subheading('8.1 Agent 1 — Inventory + Alert')
body(
    'Agent 1 is the entry point of the pipeline. It accepts a raw CSV string from the FastAPI '
    'endpoint, parses it using Pandas, and computes a stock percentage for each item '
    '(current_stock / max_stock × 100). Items are flagged for review if their stock percentage '
    'falls below the configured threshold (default 20%) or their current stock is below the '
    'reorder point.'
)
body(
    'The parsed inventory data is serialised to JSON and sent to the Groq API with a structured '
    'prompt requesting a risk assessment. The LLM classifies each at-risk item by urgency '
    '(critical / high / medium), provides a reason, and recommends an order quantity. '
    'Items classified as critical set trigger_supplier_agent = True, which activates Agent 3 '
    'via LangGraph\'s conditional edge.'
)

subheading('8.2 Agent 2 — Demand Forecast')
body(
    'Agent 2 reads the 90-day sales history for at-risk items (loaded from a server-side JSON file) '
    'and sends it to the Groq API requesting a 30-day daily demand forecast per item. '
    'The LLM returns structured data including a day-by-day prediction, total units predicted '
    'over 30 days, trend direction (increasing / stable / decreasing), confidence level, '
    'and key factors driving the forecast. This forecast is stored in the shared state and '
    'passed to Agent 3 to inform purchase order quantities.'
)

subheading('8.3 Agent 3 — Supplier & Purchase Orders')
body(
    'Agent 3 receives the list of critical items, available supplier catalog, and demand forecasts '
    'from the shared state. It sends all three to the Groq API requesting supplier scoring and '
    'Purchase Order generation. The LLM evaluates each supplier on price, reliability score, '
    'and lead time, selects the optimal supplier per item, and generates a fully structured '
    'Purchase Order. Each PO includes: PO number (timestamped), item details, selected supplier, '
    'selection reasoning, order quantity, unit price, total cost, estimated delivery days, '
    'urgency level, and a PENDING status for human approval.'
)

subheading('8.4 API Endpoints')
make_table(
    ['Endpoint', 'Method', 'Description'],
    [
        ('/',                          'GET',  'Serves the landing page (index.html).'),
        ('/agent1',                    'GET',  'Serves the Agent 1 inventory analysis page.'),
        ('/agent2',                    'GET',  'Serves the Agent 2 demand forecast page.'),
        ('/agent3',                    'GET',  'Serves the Agent 3 purchase orders page.'),
        ('/api/agent1/analyze',        'POST', 'Accepts CSV file upload; runs full LangGraph pipeline.'),
        ('/api/agent2/forecast',       'POST', 'Runs Agent 2 only against stored sales history.'),
        ('/api/agent3/purchase-orders','POST', 'Alias for /api/agent1/analyze (triggers full pipeline).'),
        ('/download/sample-inventory.csv','GET','Downloads the sample inventory CSV for testing.'),
        ('/health',                    'GET',  'Returns server status and API key configuration flag.'),
    ],
    col_widths=[5.5, 2, 8.5]
)
caption('Table 2: FastAPI REST endpoints exposed by the LIP backend.')

subheading('8.5 Deployment')
body(
    'The application runs on an AWS EC2 t3.micro instance (eu-north-1a, Amazon Linux 2). '
    'The FastAPI application is launched via Uvicorn as a background process using nohup, '
    'persisting across terminal sessions. The Groq API key is stored in a server-side .env file '
    'and loaded at runtime by python-dotenv — it is never transmitted to the client browser. '
    'Deployment updates follow a push-pull workflow: changes are committed and pushed to GitHub '
    'locally, then pulled on the EC2 instance and the server is restarted.'
)
make_table(
    ['Configuration Item', 'Value'],
    [
        ('Instance Type',    'AWS EC2 t3.micro'),
        ('Region',           'eu-north-1 (Stockholm)'),
        ('OS',               'Amazon Linux 2'),
        ('Port',             '8000 (HTTP)'),
        ('Public IP',        '51.20.254.184'),
        ('Live URL',         'http://51.20.254.184:8000'),
        ('LLM Model',        'Groq – llama-3.3-70b-versatile'),
        ('Python Version',   '3.11'),
        ('Process Manager',  'nohup + uvicorn'),
    ],
    col_widths=[6, 10]
)
caption('Table 3: Deployment configuration details.')

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 9. TESTING AND RESULTS
# ═════════════════════════════════════════════════════════════════════════════
heading('9. Testing and Results')
body(
    'End-to-end testing was performed by uploading two distinct inventory CSV files through '
    'the Agent 1 web interface. Both files produced valid, structured results across all '
    'three agents. Screenshots of the live application output are included in Appendices A–C.'
)

subheading('9.1 Test Dataset 1 — Sample Inventory (12 Items)')
body(
    'The primary test CSV contains 12 warehouse items with varying stock levels. Agent 1 '
    'identified 8 at-risk items, of which 5 were classified as critical urgency (stock below '
    '10% of maximum). Agent 2 generated 30-day daily forecasts for each at-risk item. '
    'Agent 3 produced Purchase Orders for all critical items, selecting suppliers from the '
    'three-supplier catalog based on price, reliability, and lead time.'
)

make_table(
    ['Agent', 'Result', 'Status'],
    [
        ('Agent 1 — Inventory',  '8 at-risk items identified; 5 critical, 3 high urgency',    'PASS'),
        ('Agent 2 — Forecast',   '30-day forecasts generated for 8 items with trend analysis', 'PASS'),
        ('Agent 3 — Supplier',   'Purchase Orders generated for 5 critical items',             'PASS'),
        ('Full Pipeline',        'Complete JSON response returned in < 30 seconds',            'PASS'),
    ],
    col_widths=[5, 9, 2]
)
caption('Table 4: Test results for Sample Inventory Dataset 1.')

subheading('9.2 Test Dataset 2 — Custom Inventory (15 Items)')
body(
    'A second custom CSV was created with 15 different warehouse items (corrugated boxes, '
    'stretch film, hazmat labels, pallets, etc.) to verify the system does not rely on '
    'hardcoded item names or IDs. The pipeline successfully processed the new dataset, '
    'identifying 6 critical items including Packing Peanuts (1 unit remaining), '
    'Steel Strapping (3 units), and Stretch Film (8 units).'
)
make_table(
    ['Agent', 'Result', 'Status'],
    [
        ('Agent 1 — Inventory',  '9 at-risk items identified; 6 critical, 3 medium urgency',  'PASS'),
        ('Agent 2 — Forecast',   '30-day forecasts generated for 9 items',                    'PASS'),
        ('Agent 3 — Supplier',   'Purchase Orders generated for 6 critical items',             'PASS'),
        ('Full Pipeline',        'Complete JSON response returned with different item set',    'PASS'),
    ],
    col_widths=[5, 9, 2]
)
caption('Table 5: Test results for Custom Inventory Dataset 2.')

subheading('9.3 Agent 2 — Standalone Forecast Test')
body(
    'Agent 2 was also tested in isolation via the /agent2 page, which calls the /api/agent2/forecast '
    'endpoint without requiring a CSV upload. The endpoint reads stored 90-day sales history '
    'and generates forecasts for all five items in the history file. Each item\'s forecast '
    'card displays a canvas chart of daily predicted units, trend direction, confidence level, '
    'and key demand drivers identified by the LLM.'
)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 10. CHALLENGES FACED
# ═════════════════════════════════════════════════════════════════════════════
heading('10. Challenges Faced')

for title_c, desc_c in [
    ('Gemini API Key Format Incompatibility',
     'The initial implementation used Google Gemini (via langchain-google-genai) as the LLM backend. '
     'After multiple model name errors (gemini-1.5-flash, gemini-2.0-flash, gemini-1.5-flash-8b all returning 404 or 401 errors), '
     'it was discovered that the Google AI Studio API key format (AQ. prefix) is an OAuth token, '
     'not compatible with the traditional AIza-prefix API key expected by the langchain library. '
     'The organisation policy on the associated Google Cloud project prevented generating unrestricted API keys. '
     'Resolution: migrated entirely to Groq, which provides a straightforward gsk_ API key format and free access to Llama 3.3-70B.'),
    ('EC2 Port 22 Blocked on Corporate Network',
     'Standard SSH access to the EC2 instance via port 22 was blocked by the corporate WiFi firewall. '
     'Resolution: used AWS EC2 Instance Connect (browser-based terminal in the AWS Console) '
     'which connects over HTTPS (port 443), bypassing the corporate restriction entirely.'),
    ('Git Merge Conflict from Manual Server-Side Edits',
     'During model name debugging, sed -i commands were run directly on the EC2 instance to change model names '
     'in the Python files without committing the changes. When the correct fix was pushed from the local machine, '
     'git pull aborted due to the uncommitted local changes on EC2. '
     'Resolution: git checkout -- was used to discard the local EC2 edits before pulling.'),
    ('LangGraph State Key Mismatch After Refactor',
     'When switching from Gemini to Groq, the state dictionary key was renamed from gemini_api_key to groq_api_key. '
     'This required updating the AgentState TypedDict, all three agent files, both API endpoints in main.py, '
     'and the health check endpoint simultaneously. Missing any one file caused a KeyError at runtime. '
     'Resolution: systematic grep across all Python files confirmed every reference was updated before deploying.'),
    ('Sensitive Credentials Accidentally Exposed',
     'During the development session, a Groq API key was inadvertently shared in plain text. '
     'Resolution: the key was immediately revoked via the Groq console and a new key was generated. '
     'The .env file containing secrets is listed in .gitignore and is never committed to the repository. '
     'The EC2 .env file is created manually on the server using echo redirection.'),
]:
    subheading(title_c)
    body(desc_c)

# ═════════════════════════════════════════════════════════════════════════════
# 11. CONCLUSION
# ═════════════════════════════════════════════════════════════════════════════
heading('11. Conclusion')
body(
    'The Logistics Intelligence Platform successfully demonstrates that a production-grade, '
    'multi-agent AI pipeline can be built and deployed at zero marginal cost using modern '
    'open-source tooling and cloud free tiers. The three-agent system — covering inventory '
    'risk detection, demand forecasting, and automated procurement — addresses a real and '
    'costly problem in warehouse operations, replacing manual workflows with a single CSV upload.'
)
body(
    'LangGraph proved to be an effective orchestration framework for this use case. '
    'The conditional routing mechanism — where Agent 3 only fires when Agent 1 identifies '
    'critical items — demonstrates the kind of intelligent branching that distinguishes '
    'multi-agent systems from simple sequential pipelines. The shared state pattern allows '
    'each agent to build on the previous one\'s output without tight coupling.'
)
body(
    'The choice of Groq as the LLM provider (over Google Gemini, which was the original plan) '
    'ultimately proved advantageous: Groq\'s Llama 3.3-70B model is fast, reliable, and '
    'generous in its free-tier limits, and the straightforward API key format eliminated '
    'the authentication complexity encountered with Google Cloud\'s organisation policies.'
)

# ═════════════════════════════════════════════════════════════════════════════
# 12. FUTURE SCOPE
# ═════════════════════════════════════════════════════════════════════════════
heading('12. Future Scope')
for future in [
    'HTTPS / TLS Termination: Add an Nginx reverse proxy with a Let\'s Encrypt SSL certificate to serve the application over HTTPS, removing the need for port 8000 in the URL.',
    'Email / Webhook Alerts: Integrate AWS SNS or a webhook to send real-time email notifications when Agent 1 detects critical stock-outs, enabling proactive response without requiring a browser session.',
    'Persistent Storage: Replace the in-memory processing model with a lightweight database (SQLite or DynamoDB) to store historical analysis runs, PO approval decisions, and forecast accuracy metrics over time.',
    'PO Approval Workflow: Persist Approve/Reject decisions from the Agent 3 UI and expose a management dashboard showing PO history, total spend, and supplier performance metrics.',
    'Scheduled Pipeline Runs: Use AWS EventBridge or a cron job to automatically trigger the pipeline on a daily schedule against a continuously updated inventory feed, rather than requiring manual CSV uploads.',
    'Expanded Supplier Catalog: Build an admin interface to manage the supplier catalog dynamically, allowing new suppliers, pricing updates, and reliability scores to be maintained without code changes.',
    'LLM Provider Flexibility: Abstract the LLM client behind an interface to allow easy switching between Groq, OpenAI, Anthropic, or local models (Ollama) depending on cost, speed, and accuracy requirements.',
]:
    bullet(future)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# 13. REFERENCES
# ═════════════════════════════════════════════════════════════════════════════
heading('13. References')
make_table(
    ['S.No', 'Tool / Technology', 'Purpose', 'Reference'],
    [
        ('1',  'LangGraph',             'Multi-agent orchestration framework',       'https://langchain-ai.github.io/langgraph/'),
        ('2',  'Groq API',              'LLM inference (Llama 3.3-70B)',             'https://console.groq.com/docs'),
        ('3',  'FastAPI',               'Python web framework for REST APIs',        'https://fastapi.tiangolo.com'),
        ('4',  'Uvicorn',               'ASGI server for FastAPI',                   'https://www.uvicorn.org'),
        ('5',  'AWS EC2',               'Cloud compute for deployment',              'https://aws.amazon.com/ec2/'),
        ('6',  'Pandas',                'CSV parsing and data manipulation',         'https://pandas.pydata.org'),
        ('7',  'python-dotenv',         'Environment variable management',           'https://pypi.org/project/python-dotenv/'),
        ('8',  'Groq Python SDK',       'Python client for the Groq REST API',       'https://pypi.org/project/groq/'),
        ('9',  'Meta Llama 3.3-70B',   'Open-weight LLM for structured generation', 'https://ai.meta.com/blog/llama-3/'),
        ('10', 'GitHub',               'Version control and deployment pipeline',   'https://github.com/HarishDvs/cppe-project'),
    ],
    col_widths=[1, 3.5, 5, 6.5]
)
caption('Table 6: Tools, technologies, and references used in this project.')

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# APPENDIX A — Agent 1 Output
# ═════════════════════════════════════════════════════════════════════════════
p = doc.add_paragraph()
r = p.add_run('Appendix A: Agent 1 — Inventory Analysis Output')
r.bold = True
r.font.size = Pt(13)
r.font.name = 'Calibri'
r.font.color.rgb = BLUE

body(
    'Agent 1 was tested by uploading the sample inventory CSV (12 items) via the drag-and-drop '
    'interface at http://51.20.254.184:8000/agent1. The screenshots below show the results panel '
    'returned by the LangGraph pipeline.'
)
body(
    '[INSERT SCREENSHOT: Agent 1 results page showing summary cards (12 Items Checked, '
    '8 At Risk, 5 Critical, 4 Healthy) and the at-risk items list with stock bars, '
    'urgency badges, and reorder quantities.]'
)
caption('Figure A1: Agent 1 output showing at-risk inventory items classified by urgency.')
body(
    'The Groq Assessment banner at the top displays the LLM\'s one-sentence overall status summary. '
    'Each item card shows current stock, reorder point, stock percentage bar, urgency badge '
    '(CRITICAL / HIGH / MEDIUM), and recommended order quantity.'
)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# APPENDIX B — Agent 2 Output
# ═════════════════════════════════════════════════════════════════════════════
p = doc.add_paragraph()
r = p.add_run('Appendix B: Agent 2 — Demand Forecast Output')
r.bold = True
r.font.size = Pt(13)
r.font.name = 'Calibri'
r.font.color.rgb = BLUE

body(
    'Agent 2 was tested via the /agent2 page, which calls the standalone forecast endpoint. '
    'The system reads 90-day sales history for five items from the server-side sales_history.json file '
    'and generates a 30-day daily forecast per item.'
)
body(
    '[INSERT SCREENSHOT: Agent 2 results page showing forecast cards per item, each with '
    'a canvas line chart of daily predicted units, trend badge (INCREASING/STABLE/DECREASING), '
    'confidence level, total 30-day units, and key factors list.]'
)
caption('Figure B1: Agent 2 output showing 30-day demand forecasts with trend analysis.')
body(
    'Each forecast card includes: total predicted units over 30 days, average daily forecast, '
    'trend direction, confidence level (high/medium/low), key factors identified by the LLM, '
    'and a restock recommendation. The canvas chart plots all 30 days of predicted demand.'
)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# APPENDIX C — Agent 3 Output
# ═════════════════════════════════════════════════════════════════════════════
p = doc.add_paragraph()
r = p.add_run('Appendix C: Agent 3 — Purchase Orders Output')
r.bold = True
r.font.size = Pt(13)
r.font.name = 'Calibri'
r.font.color.rgb = BLUE

body(
    'Agent 3 is triggered automatically when Agent 1 identifies critical items. '
    'The /agent3 page provides a CSV upload interface that runs the full pipeline and '
    'displays the resulting Purchase Orders for review.'
)
body(
    '[INSERT SCREENSHOT: Agent 3 results page showing PO cards for each critical item, '
    'including supplier name, selection reasoning, order quantity, unit price, total cost, '
    'estimated delivery days, and Approve/Reject action buttons.]'
)
caption('Figure C1: Agent 3 output showing auto-generated Purchase Orders pending approval.')
body(
    'Each Purchase Order card includes: auto-generated PO number (timestamped), item name and ID, '
    'selected supplier with selection reasoning, order quantity (derived from forecast data), '
    'unit price, total cost, estimated delivery timeframe, urgency badge, and action buttons '
    'for approval or rejection. A summary panel at the top shows total order value across all POs.'
)

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# APPENDIX D — Deployment Evidence
# ═════════════════════════════════════════════════════════════════════════════
p = doc.add_paragraph()
r = p.add_run('Appendix D: Deployment Evidence')
r.bold = True
r.font.size = Pt(13)
r.font.name = 'Calibri'
r.font.color.rgb = BLUE

body(
    'The following screenshots demonstrate the live AWS EC2 deployment and server configuration.'
)
body('[INSERT SCREENSHOT: AWS EC2 console showing the running logistics-api instance '
     '(t3.micro, eu-north-1a, running state, public IP 51.20.254.184).]')
caption('Figure D1: AWS EC2 instance in running state (eu-north-1a).')

body('[INSERT SCREENSHOT: EC2 Instance Connect terminal showing uvicorn process running '
     'and server.log output confirming "Application startup complete" and '
     '"Uvicorn running on http://0.0.0.0:8000".]')
caption('Figure D2: Uvicorn server running on EC2 Instance Connect terminal.')

body('[INSERT SCREENSHOT: Browser showing the LIP landing page at http://51.20.254.184:8000 '
     'with the dark-themed design, navigation bar, and hero section visible.]')
caption('Figure D3: Live landing page accessible via the EC2 public IP.')

page_break()

# ═════════════════════════════════════════════════════════════════════════════
# APPENDIX E — Sample Data
# ═════════════════════════════════════════════════════════════════════════════
p = doc.add_paragraph()
r = p.add_run('Appendix E: Sample Data Files')
r.bold = True
r.font.size = Pt(13)
r.font.name = 'Calibri'
r.font.color.rgb = BLUE

body('The following sample inventory CSV was used for primary testing:')
doc.add_paragraph()

csv_para = doc.add_paragraph()
csv_para.add_run(
    'item_id,item_name,current_stock,reorder_point,max_stock,unit_cost,supplier_id\n'
    'ITM001,Bubble Wrap 50m,45,100,500,12.50,SUP001\n'
    'ITM002,Bubble Wrap Roll 50m,10,100,280,8.75,SUP002\n'
    'ITM003,Packing Tape 48mm,12,50,330,3.20,SUP001\n'
    'ITM004,Cardboard Box 40x30x20,320,200,800,1.80,SUP003\n'
    'ITM005,Pallet Wrap 500m,8,40,210,18.90,SUP002\n'
    'ITM006,Stretch Film 18in,95,60,400,22.00,SUP001\n'
    'ITM007,Zip Ties 200mm,22,80,600,0.15,SUP003\n'
    'ITM008,Foam Corner Protectors,180,100,500,0.45,SUP002\n'
    'ITM009,Kraft Paper Roll,55,40,300,14.00,SUP001\n'
    'ITM010,Air Cushion Film,140,80,400,9.50,SUP003\n'
    'ITM011,Thermal Transfer Labels,28,50,250,0.08,SUP002\n'
    'ITM012,Wooden Pallets 120x80,15,20,80,11.00,SUP001'
).font.name = 'Courier New'
csv_para.runs[0].font.size = Pt(8)
caption('Figure E1: Sample inventory CSV used for Agent 1 testing (backend/data/sample/inventory.csv).')

body('Required CSV columns: item_id, item_name, current_stock, reorder_point, max_stock. '
     'Additional columns (unit_cost, supplier_id) are accepted but not required by the pipeline.')

# ═════════════════════════════════════════════════════════════════════════════
# SAVE
# ═════════════════════════════════════════════════════════════════════════════
output_path = str(Path(__file__).parent.parent / "docs" / "LIP_Project_Report.docx")
doc.save(output_path)
print(f'Report saved to: {output_path}')
