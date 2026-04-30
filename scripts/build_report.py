"""
Build final CPPE report: merges content from CPPE-REPORT Final.docx
into Project Report CPPE template.docx.

Rules:
- Preserve template fonts/sizes (BodyText style, no inline overrides)
- Body paragraphs: justified (w:jc both)
- Headings/titles: centered
- All figures embedded from cppe_report media folder
"""

import os, shutil
from pathlib import Path
from PIL import Image

BASE       = Path(__file__).parent.parent
TMPL_DIR   = str(BASE / "docs" / "pptx_unpacked" / "cppe_template" / "word")
REPORT_DIR = str(BASE / "docs" / "pptx_unpacked" / "cppe_report"   / "word")
CT_FILE    = str(BASE / "docs" / "pptx_unpacked" / "cppe_template" / "[Content_Types].xml")

TMPL_XML   = os.path.join(TMPL_DIR, "document.xml")
RELS_XML   = os.path.join(TMPL_DIR, "_rels", "document.xml.rels")
MEDIA_DST  = os.path.join(TMPL_DIR, "media")

# ── Image catalogue ──────────────────────────────────────────────────────────
# (report_src_name, dst_name, rId, display_cx_emu)  – cx=0 means auto-fit width
IMAGES = [
    ("image2.jpg",  "fig1_arch.jpeg",  "rId9",  4000000),   # System Architecture  (portrait)
    ("image3.png",  "fig3_flow.png",   "rId10", 4800000),   # Flowchart            (near-square)
    ("image4.png",  "figA1.png",       "rId11", 5943000),   # Agent 1 UI
    ("image5.png",  "figA2.png",       "rId12", 5943000),   # Agent 1 results
    ("image6.png",  "figB1.png",       "rId13", 5943000),   # Agent 2 first view
    ("image7.png",  "figB2.png",       "rId14", 5943000),   # Agent 2 second view
    ("image8.png",  "figC1.png",       "rId15", 5943000),   # Agent 3 running
    ("image9.png",  "figC2.png",       "rId16", 5943000),   # Agent 3 PO summary
    ("image10.png", "figC3.png",       "rId17", 4200000),   # PO detail cards
    ("image11.png", "figD1.png",       "rId18", 5943000),   # EC2 instances list
    ("image12.png", "figD2.png",       "rId19", 5943000),   # EC2 instance details
    ("image13.png", "figD3.png",       "rId20", 5943000),   # EC2 terminal
]

# Build lookup: dst_name → (rId, cx, cy)
IMG = {}

# ── XML helpers ──────────────────────────────────────────────────────────────

def esc(t):
    return (str(t).replace('&', '&amp;')
                  .replace('<', '&lt;')
                  .replace('>', '&gt;')
                  .replace('"', '&quot;'))

def body_para(text, bold=False):
    b = '<w:b/><w:bCs/>' if bold else ''
    return (
        '<w:p>'
        '<w:pPr><w:pStyle w:val="BodyText"/><w:jc w:val="both"/></w:pPr>'
        f'<w:r><w:rPr>{b}</w:rPr>'
        f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'
        '</w:p>'
    )

def blank():
    return '<w:p><w:pPr><w:pStyle w:val="BodyText"/></w:pPr></w:p>'

def heading(text, level=2, center=True):
    jc = '<w:jc w:val="center"/>' if center else ''
    return (
        f'<w:p><w:pPr><w:pStyle w:val="Heading{level}"/>{jc}</w:pPr>'
        f'<w:r><w:t>{esc(text)}</w:t></w:r></w:p>'
    )

def section_heading(text):  return heading(text, 2, True)
def sub_heading(text):      return heading(text, 3, False)

def bullet_para(text):
    return (
        '<w:p>'
        '<w:pPr><w:pStyle w:val="ListBullet"/><w:jc w:val="both"/></w:pPr>'
        f'<w:r><w:t xml:space="preserve">{esc(text)}</w:t></w:r>'
        '</w:p>'
    )

def code_para(text):
    """Monospaced code block paragraph."""
    return (
        '<w:p>'
        '<w:pPr>'
        '<w:pStyle w:val="BodyText"/>'
        '<w:ind w:left="720"/>'
        '</w:pPr>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/>'
        '<w:sz w:val="18"/><w:szCs w:val="18"/>'
        '</w:rPr>'
        f'<w:t xml:space="preserve">{esc(text)}</w:t>'
        '</w:r>'
        '</w:p>'
    )

def caption(text):
    """Figure/table caption — centered, italic."""
    return (
        '<w:p>'
        '<w:pPr><w:pStyle w:val="BodyText"/><w:jc w:val="center"/></w:pPr>'
        f'<w:r><w:rPr><w:i/></w:rPr>'
        f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'
        '</w:p>'
    )

def page_break():
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'

def inline_image(dst_name, alt=""):
    """Centered inline image paragraph."""
    if dst_name not in IMG:
        return blank()
    rid, cx, cy = IMG[dst_name]
    img_id = list(IMG.keys()).index(dst_name) + 10   # unique doc-level id
    NS_A   = "http://schemas.openxmlformats.org/drawingml/2006/main"
    NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
    NS_WP  = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    return (
        '<w:p>'
        '<w:pPr><w:pStyle w:val="BodyText"/><w:jc w:val="center"/></w:pPr>'
        '<w:r><w:rPr/><w:drawing>'
        f'<wp:inline xmlns:wp="{NS_WP}">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:docPr id="{img_id}" name="{esc(alt or dst_name)}"/>'
        '<wp:cNvGraphicFramePr>'
        f'<a:graphicFrameLocks xmlns:a="{NS_A}" noChangeAspect="1"/>'
        '</wp:cNvGraphicFramePr>'
        f'<a:graphic xmlns:a="{NS_A}">'
        f'<a:graphicData uri="{NS_PIC}">'
        f'<pic:pic xmlns:pic="{NS_PIC}">'
        '<pic:nvPicPr>'
        f'<pic:cNvPr id="{img_id}" name="{esc(alt or dst_name)}"/>'
        '<pic:cNvPicPr/>'
        '</pic:nvPicPr>'
        '<pic:blipFill>'
        f'<a:blip r:embed="{rid}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
        '<a:stretch><a:fillRect/></a:stretch>'
        '</pic:blipFill>'
        '<pic:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '</pic:spPr>'
        '</pic:pic>'
        '</a:graphicData>'
        '</a:graphic>'
        '</wp:inline>'
        '</w:drawing></w:r>'
        '</w:p>'
    )

# ── Table helpers ────────────────────────────────────────────────────────────

def _tbl(headers, rows, col_widths):
    b = ('<w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
         '<w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
         '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
         '<w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>')

    def cell(text, w, bold=False):
        bb = '<w:b/><w:bCs/>' if bold else ''
        return (
            f'<w:tc>'
            f'<w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>'
            f'<w:tcBorders>{b}</w:tcBorders>'
            f'<w:tcMar><w:top w:w="60" w:type="dxa"/><w:left w:w="108" w:type="dxa"/>'
            f'<w:bottom w:w="60" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tcMar>'
            f'</w:tcPr>'
            f'<w:p><w:pPr><w:pStyle w:val="TableParagraph"/></w:pPr>'
            f'<w:r><w:rPr>{bb}</w:rPr>'
            f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>'
            f'</w:tc>'
        )

    def row(cells, bold=False):
        return '<w:tr>' + ''.join(cell(c, col_widths[i], bold) for i,c in enumerate(cells)) + '</w:tr>'

    total = sum(col_widths)
    grid  = ''.join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    rows_xml = row(headers, True) + ''.join(row(r) for r in rows)
    return (
        f'<w:tbl>'
        f'<w:tblPr><w:tblW w:w="{total}" w:type="dxa"/>'
        f'<w:tblBorders>{b}</w:tblBorders></w:tblPr>'
        f'<w:tblGrid>{grid}</w:tblGrid>'
        f'{rows_xml}</w:tbl>'
    )

# ── Section content ──────────────────────────────────────────────────────────

ABSTRACT = (
    "The Logistics Intelligence Platform (LIP), branded as CHAINLY, is a cloud-deployed, "
    "multi-agent artificial intelligence system designed to automate warehouse inventory "
    "management, demand forecasting, and supplier procurement. The platform is built on "
    "Amazon Web Services EC2 and powered by the Groq-hosted Llama 3.3-70B large language "
    "model, orchestrated using LangGraph — a directed-graph framework for stateful multi-step "
    "LLM workflows. Three specialised AI agents collaborate through a shared state object: "
    "the Monitoring Agent identifies at-risk inventory items, the Forecasting Agent generates "
    "30-day demand predictions from 90-day sales history, and the Procurement Agent "
    "automatically drafts optimised Purchase Orders for critical items. The system is exposed "
    "via a FastAPI REST backend and a responsive dark-themed HTML/CSS frontend hosted on EC2, "
    "requiring only a single CSV upload to trigger the full pipeline. End-to-end testing with "
    "two distinct inventory datasets confirmed all three agents produce valid, structured "
    "outputs at zero ongoing cost using Groq and AWS free-tier resources. The project "
    "demonstrates that production-grade, multi-agent AI systems can be built and deployed "
    "efficiently using modern open-source tooling on lightweight cloud infrastructure."
)

LOF_ENTRIES = [
    ('1',  'System Architecture of the Logistics Intelligence Platform'),
    ('2',  'LangGraph Pipeline Definition (backend/graph.py)'),
    ('3',  'Flowchart of Agentic Workflow of the Logistics Intelligence Platform'),
    ('A1', 'Agent 1 — Inventory Analysis upload interface'),
    ('A2', 'Agent 1 — Critical item cards with urgency badges'),
    ('B1', 'Agent 2 — Demand Forecast results (ITM004 / ITM005)'),
    ('B2', 'Agent 2 — Demand Forecast results (ITM001 / ITM002)'),
    ('C1', 'Agent 3 — Supplier Agent pipeline running state'),
    ('C2', 'Agent 3 — Purchase Order summary (6 POs, $5,838.75 total)'),
    ('C3', 'Agent 3 — Individual Purchase Order detail cards'),
    ('D1', 'AWS EC2 instances list showing logistics-api in running state'),
    ('D2', 'AWS EC2 instance summary — Instance ID, public IP, and configuration'),
    ('D3', 'EC2 Instance Connect terminal showing git pull deployment'),
]

LOT_ENTRIES = [
    ('1', 'Technology stack used in the Logistics Intelligence Platform'),
    ('2', 'FastAPI REST endpoints exposed by the LIP backend'),
    ('3', 'Deployment configuration details'),
    ('4', 'Test results for Sample Inventory Dataset 1 (12 items)'),
    ('5', 'Test results for Custom Inventory Dataset 2 (15 items)'),
    ('6', 'Tools, technologies, and references used in this project'),
]

ABBR_ENTRIES = [
    ('AI',   'Artificial Intelligence'),
    ('API',  'Application Programming Interface'),
    ('ASGI', 'Asynchronous Server Gateway Interface'),
    ('AWS',  'Amazon Web Services'),
    ('CSV',  'Comma-Separated Values'),
    ('DAG',  'Directed Acyclic Graph'),
    ('EC2',  'Elastic Compute Cloud'),
    ('HTTP', 'Hypertext Transfer Protocol'),
    ('JSON', 'JavaScript Object Notation'),
    ('LIP',  'Logistics Intelligence Platform'),
    ('LLM',  'Large Language Model'),
    ('PO',   'Purchase Order'),
    ('REST', 'Representational State Transfer'),
    ('SSH',  'Secure Shell'),
    ('UI',   'User Interface'),
    ('URL',  'Uniform Resource Locator'),
    ('VPN',  'Virtual Private Network'),
]

# ── Chapter builder ──────────────────────────────────────────────────────────

def build_chapters():
    p = []

    # 1. INTRODUCTION
    p += [
        page_break(), section_heading('1. INTRODUCTION'), blank(),
        body_para("In today's highly dynamic and competitive logistics environment, warehouse "
                  "operations are under constant pressure to maintain optimal stock levels, respond "
                  "swiftly to fluctuating demand, and manage procurement efficiently while minimising "
                  "costs and operational disruptions. Traditional inventory management approaches "
                  "continue to rely heavily on manual spreadsheets, periodic physical audits, and "
                  "reactive purchasing decisions. These outdated methods often lead to delayed "
                  "visibility into stock shortages, inaccurate demand predictions, overstocking or "
                  "stockouts, and increased holding costs, ultimately affecting overall supply chain "
                  "performance and profitability."),
        body_para("To overcome these persistent challenges, the Logistics Intelligence Platform (LIP) "
                  "has been developed as a cloud-deployed, multi-agent AI system specifically designed "
                  "to automate the three most critical pain points in modern warehouse operations: "
                  "real-time stock-level monitoring, intelligent demand forecasting, and automated "
                  "supplier procurement. Built on AWS EC2 and powered by the Groq-hosted "
                  "Llama 3.3-70B large language model, LIP transforms manual, error-prone logistics "
                  "workflows into a fully automated, intelligent, and real-time pipeline accessible "
                  "through a simple web browser interface."),
        body_para("Rather than depending on slow, human-driven processes that only react after "
                  "problems arise, LIP enables proactive intelligence. Warehouse teams simply upload "
                  "their current inventory data in CSV format, and the platform automatically triggers "
                  "a sophisticated chain of AI agents that analyse the data, forecast future demand "
                  "with high accuracy, and generate optimised Purchase Orders — all without requiring "
                  "any further manual intervention."),
        body_para("At the core of LIP lies a robust multi-agent architecture orchestrated using "
                  "LangGraph, a powerful directed-graph framework for building complex, stateful, "
                  "multi-step LLM workflows. The system comprises three specialised AI agents that "
                  "collaborate intelligently through a shared state object:"),
        bullet_para("The Monitoring Agent ingests and validates incoming inventory data, identifies "
                    "anomalies, tracks stock thresholds, and surfaces critical insights in real time."),
        bullet_para("The Forecasting Agent leverages Llama 3.3-70B to analyse historical patterns, "
                    "seasonal trends, and demand signals, delivering accurate future demand predictions."),
        bullet_para("The Procurement Agent utilises the enriched outputs to intelligently draft "
                    "supplier-specific Purchase Orders, optimise order quantities and timing, and align "
                    "decisions with budget and lead-time constraints."),
        blank(),
    ]

    # 2. PROBLEM STATEMENT
    p += [
        page_break(), section_heading('2. PROBLEM STATEMENT'), blank(),
        body_para("In today's fast-evolving logistics and supply chain landscape, warehouse operations "
                  "continue to struggle with fragmented, manual, and reactive processes that "
                  "significantly hinder efficiency and responsiveness. Traditional inventory management "
                  "still heavily relies on periodic manual stock audits, spreadsheet-based tracking, "
                  "and intuition-driven decision making. As a result, there exists a critical time gap "
                  "between the emergence of stock-related issues and the actual corrective actions "
                  "taken. This delay often leads to operational disruptions, increased costs, and "
                  "missed opportunities for optimisation."),
        body_para("Specifically, warehouses and distribution centres face several persistent challenges:"),
        bullet_para("Stock-out risks frequently go undetected until inventory levels critically drop "
                    "or shelves are empty, causing production halts, delayed order fulfilment, and "
                    "customer dissatisfaction."),
        bullet_para("Reorder decisions are made reactively rather than proactively, often based on "
                    "incomplete or outdated information, leading to either excess inventory or "
                    "emergency rush orders."),
        bullet_para("Demand forecasting, when performed at all, is typically done manually using "
                    "basic methods such as simple moving averages, with little consideration for "
                    "seasonal trends or demand variability."),
        bullet_para("Supplier selection remains inconsistent and subjective, governed more by "
                    "long-standing relationships than by objective, data-driven evaluation of price "
                    "competitiveness, lead time reliability, and supplier performance scores."),
        bullet_para("Purchase Order generation continues to be a labour-intensive, manual "
                    "administrative task that is highly prone to human errors and processing delays."),
        body_para("The absence of real-time visibility, intelligent automation, and seamless "
                  "integration between monitoring, forecasting, and procurement functions creates a "
                  "fragmented workflow that is neither scalable nor resilient. Without a unified and "
                  "automated approach, organisations find it increasingly difficult to maintain optimal "
                  "inventory levels, respond quickly to demand fluctuations, and make cost-effective "
                  "procurement decisions."),
        blank(),
    ]

    # 3. OBJECTIVES
    p += [
        page_break(), section_heading('3. OBJECTIVES'), blank(),
        bullet_para("Develop a multi-agent AI pipeline using LangGraph that orchestrates three "
                    "specialised agents sequentially."),
        bullet_para("Build Agent 1 to parse inventory CSV data, classify at-risk items by urgency, "
                    "and recommend reorder quantities."),
        bullet_para("Build Agent 2 to generate a 30-day demand forecast per item from 90-day sales "
                    "history using an LLM."),
        bullet_para("Build Agent 3 to automatically select the best supplier per item and generate "
                    "Purchase Orders."),
        bullet_para("Deploy the full system on AWS EC2 t3.micro within the free tier, accessible via "
                    "a public HTTP endpoint."),
        bullet_para("Expose the pipeline via a FastAPI REST backend with structured JSON responses."),
        bullet_para("Build a responsive, dark-themed HTML/CSS frontend with dedicated pages for each "
                    "agent."),
        bullet_para("Support custom CSV uploads to demonstrate the system works on arbitrary inventory "
                    "data, not just hardcoded examples."),
        bullet_para("Implement a conditional routing mechanism in LangGraph so Agent 3 only fires "
                    "when critical items are detected."),
        bullet_para("Ensure the system operates at zero monthly cost using Groq free tier "
                    "(500 requests/day) and AWS EC2 free tier."),
        blank(),
    ]

    # 4. TECHNOLOGY STACK
    p += [
        page_break(), section_heading('4. TECHNOLOGY STACK'), blank(),
        body_para("The following table summarises all technologies and tools used in the Logistics "
                  "Intelligence Platform:"),
        blank(),
        _tbl(
            ['Category', 'Technology', 'Description'],
            [
                ['Cloud Infrastructure', 'AWS EC2 t3.micro',      'Hosts the FastAPI backend; 750 free-tier hours/month in eu-north-1.'],
                ['Web Framework',        'FastAPI (Python)',        'Async REST API framework; serves HTML frontend and JSON API endpoints.'],
                ['Agent Orchestration',  'LangGraph 0.2',          'Directed state-graph framework for multi-agent LLM pipelines.'],
                ['LLM Provider',         'Groq API (Llama 3.3-70B)','Free-tier LLM inference; 500 requests/day, low latency, JSON-mode.'],
                ['Data Processing',      'Pandas',                  'Parses uploaded CSV inventory data and computes stock metrics.'],
                ['Frontend',             'HTML5 / CSS3 / JS',       'Static pages served by FastAPI; dark-themed, responsive.'],
                ['Deployment',           'GitHub + git pull',        'Source control and deployment pipeline for EC2 updates.'],
                ['Environment Config',   'python-dotenv',            'Loads GROQ_API_KEY from .env at runtime; never exposed to client.'],
                ['Server',               'Uvicorn (ASGI)',           'Production server running FastAPI application on port 8000.'],
            ],
            [2200, 2300, 4860]
        ),
        blank(),
        caption('Table 1: Technology stack used in the Logistics Intelligence Platform.'),
        blank(),
    ]

    # 5. SYSTEM ARCHITECTURE
    p += [
        page_break(), section_heading('5. SYSTEM ARCHITECTURE'), blank(),
        body_para("The Logistics Intelligence Platform follows a clean linear-with-branching "
                  "multi-agent architecture orchestrated using LangGraph. All three agents share a "
                  "single typed state dictionary called AgentState. Each agent reads the current "
                  "state, performs its own task, updates the state with new information, and passes "
                  "it forward to the next step."),
        body_para("The architecture is organised into three clear layers. The Presentation Layer "
                  "consists of static HTML pages (index.html, agent1.html, agent2.html, agent3.html) "
                  "served by FastAPI's StaticFiles feature. The API Layer provides clean REST "
                  "endpoints that prepare the initial LangGraph state, run the agents, and return "
                  "structured JSON responses. The Agent Layer forms the intelligent core, containing "
                  "three LangGraph nodes connected with conditional edges."),
        body_para("The workflow always runs the inventory agent first, then the forecast agent. The "
                  "supplier agent is triggered only when the inventory agent detects at least one "
                  "critical item. This smart branching avoids unnecessary computation. The shared "
                  "AgentState acts as a central memory, allowing each agent to build upon the results "
                  "of the previous one."),
        blank(),
        inline_image("fig1_arch.jpeg", "Figure 1: System Architecture"),
        caption("Figure 1: System Architecture of the Logistics Intelligence Platform."),
        blank(),
    ]

    # 6. PROJECT METHODOLOGY
    p += [
        page_break(), section_heading('6. PROJECT METHODOLOGY'), blank(),
        body_para("The project was developed iteratively across four phases, each building on the "
                  "previous. An agile approach was adopted, with working software prioritised at each "
                  "milestone over comprehensive upfront design."),
        body_para("Phase 1 — Infrastructure Setup", bold=True),
        body_para("An AWS EC2 t3.micro instance was provisioned in the eu-north-1 (Stockholm) region. "
                  "Security groups were configured to allow inbound traffic on port 8000 (application) "
                  "and port 22 (SSH/Instance Connect). Python 3, pip, git, and a virtual environment "
                  "were installed. The GitHub repository was cloned to the instance and a deployment "
                  "workflow established: local development → git push → git pull on EC2 → "
                  "server restart."),
        body_para("Phase 2 — Backend and Agent Development", bold=True),
        body_para("FastAPI was selected as the web framework for its async capabilities and automatic "
                  "OpenAPI documentation. LangGraph was used to define the multi-agent pipeline as a "
                  "typed StateGraph. Each agent was implemented as a pure Python function that reads "
                  "from the shared AgentState TypedDict, constructs a prompt, calls the Groq API, "
                  "parses the JSON response, and returns an updated state. The Groq SDK was used "
                  "directly, replacing an earlier dependency on langchain-google-genai, to ensure "
                  "compatibility with the API key format."),
        body_para("Phase 3 — Frontend Development", bold=True),
        body_para("Four HTML pages were built with a consistent dark-themed design using CSS variables "
                  "for light/dark mode switching. The landing page serves as a product overview with "
                  "seven sections: problem, solution, agents, cost, timeline, security, and demo flow. "
                  "The three agent pages provide dedicated UIs for each pipeline component, including "
                  "drag-and-drop CSV upload, loading state animations, and rendered result cards."),
        body_para("Phase 4 — Integration, Testing, and Deployment", bold=True),
        body_para("The full pipeline was tested end-to-end using two CSV files: the provided sample "
                  "inventory (12 items) and a custom test file (15 different warehouse items). API key "
                  "management, model availability issues, and EC2 file permission conflicts were "
                  "resolved during this phase. The final system was validated by confirming all three "
                  "agents produced valid, structured outputs for both datasets."),
        blank(),
    ]

    # 7. LANGGRAPH PIPELINE
    p += [
        page_break(), section_heading('7. LANGGRAPH PIPELINE'), blank(),
        body_para("LangGraph structures the agent pipeline as a directed acyclic graph (DAG) of "
                  "nodes and edges. Each node is a Python function; edges define the execution order. "
                  "Conditional edges allow the graph to branch based on runtime state — in this "
                  "system, Agent 3 is only invoked when Agent 1 classifies at least one item as "
                  "critical urgency."),
        blank(),
        sub_heading("7.1 Graph Definition"),
        body_para("The StateGraph is constructed using LangGraph's typed state pattern. Three nodes "
                  "are added: inventory, forecast, and supplier. The entry point is set to the "
                  "inventory node. An unconditional edge connects inventory to forecast. A conditional "
                  "edge from forecast routes to supplier only when the state flag "
                  "trigger_supplier_agent is True; otherwise the graph terminates. The compiled graph "
                  "is stored as logistics_graph and invoked on each API request."),
        blank(),
        code_para("graph = StateGraph(AgentState)"),
        code_para(""),
        code_para("# Add nodes"),
        code_para('graph.add_node("inventory",  inventory_agent)'),
        code_para('graph.add_node("forecast",   forecast_agent)'),
        code_para('graph.add_node("supplier",   supplier_agent)'),
        code_para(""),
        code_para("# Set entry point"),
        code_para('graph.set_entry_point("inventory")'),
        code_para(""),
        code_para("# Always run forecast after inventory"),
        code_para('graph.add_edge("inventory", "forecast")'),
        code_para(""),
        code_para("# Conditionally run supplier only if critical items found"),
        code_para("def route(state):"),
        code_para('    return "supplier" if state.get("trigger_supplier_agent") else END'),
        code_para(""),
        code_para('graph.add_conditional_edges("forecast", route)'),
        code_para("logistics_graph = graph.compile()"),
        blank(),
        caption("Figure 2: LangGraph Pipeline Definition (backend/graph.py)."),
        blank(),
        inline_image("fig3_flow.png", "Figure 3: Flowchart of Agentic Workflow"),
        caption("Figure 3: Flowchart of Agentic Workflow of the Logistics Intelligence Platform."),
        blank(),
        sub_heading("7.2 Shared State"),
        body_para("All agents communicate through a single AgentState TypedDict. Key fields include: "
                  "groq_api_key (passed securely at runtime), inventory_csv (raw upload), "
                  "at_risk_items and critical_items (Agent 1 output), sales_history and forecasts "
                  "(Agent 2 input/output), suppliers and purchase_orders (Agent 3 input/output), and "
                  "trigger_supplier_agent (boolean flag for conditional routing)."),
        blank(),
    ]

    # 8. IMPLEMENTATION
    p += [
        page_break(), section_heading('8. IMPLEMENTATION'), blank(),
        sub_heading("8.1 Agent 1 — Inventory + Alert"),
        body_para("Agent 1 is the entry point of the pipeline. It accepts a raw CSV string from the "
                  "FastAPI endpoint, parses it using Pandas, and computes a stock percentage for each "
                  "item (current_stock / max_stock × 100). Items are flagged for review if their "
                  "stock percentage falls below the configured threshold (default 20%) or their "
                  "current stock is below the reorder point."),
        body_para("The parsed inventory data is serialised to JSON and sent to the Groq API with a "
                  "structured prompt requesting a risk assessment. The LLM classifies each at-risk "
                  "item by urgency (critical / high / medium), provides a reason, and recommends an "
                  "order quantity. Items classified as critical set trigger_supplier_agent = True, "
                  "which activates Agent 3 via LangGraph's conditional edge."),
        blank(),
        sub_heading("8.2 Agent 2 — Demand Forecast"),
        body_para("Agent 2 reads the 90-day sales history for at-risk items (loaded from a "
                  "server-side JSON file) and sends it to the Groq API requesting a 30-day daily "
                  "demand forecast per item. The LLM returns structured data including a day-by-day "
                  "prediction, total units predicted over 30 days, trend direction, confidence level, "
                  "and key factors driving the forecast. This forecast is stored in the shared state "
                  "and passed to Agent 3 to inform purchase order quantities."),
        blank(),
        sub_heading("8.3 Agent 3 — Supplier & Purchase Orders"),
        body_para("Agent 3 receives the enriched data from the shared state — the list of critical "
                  "items, the available supplier catalogue, and the demand forecasts generated by "
                  "Agent 2. It constructs a detailed prompt and sends all three pieces of information "
                  "to the Groq API powered by Llama 3.3-70B."),
        body_para("The LLM evaluates each supplier for every critical item based on price "
                  "competitiveness, reliability score, and lead time. It selects the most optimal "
                  "supplier and generates complete, structured Purchase Orders. Each PO includes a "
                  "timestamp-based PO number, item information, selected supplier with selection "
                  "reasoning, order quantity, unit price, total cost, estimated delivery days, urgency "
                  "level, and a PENDING status for human review and approval."),
        blank(),
        sub_heading("8.4 API Endpoints"),
        body_para("The following table lists all REST endpoints exposed by the FastAPI backend:"),
        blank(),
        _tbl(
            ['Endpoint', 'Method', 'Description'],
            [
                ['/', 'GET', 'Serves the landing page (index.html).'],
                ['/agent1', 'GET', 'Serves the Agent 1 inventory analysis page.'],
                ['/agent2', 'GET', 'Serves the Agent 2 demand forecast page.'],
                ['/agent3', 'GET', 'Serves the Agent 3 purchase orders page.'],
                ['/api/agent1/analyze', 'POST', 'Accepts CSV file upload; runs full LangGraph pipeline.'],
                ['/api/agent2/forecast', 'POST', 'Runs Agent 2 only against stored sales history.'],
                ['/api/agent3/purchase-orders', 'POST', 'Alias for /api/agent1/analyze (triggers full pipeline).'],
                ['/download/sample-inventory.csv', 'GET', 'Downloads the sample inventory CSV for testing.'],
                ['/health', 'GET', 'Returns server status and API key configuration flag.'],
            ],
            [3000, 1200, 5160]
        ),
        blank(),
        caption("Table 2: FastAPI REST endpoints exposed by the LIP backend."),
        blank(),
        sub_heading("8.5 Deployment"),
        body_para("The application runs on an AWS EC2 t3.micro instance (eu-north-1a, Amazon Linux 2). "
                  "FastAPI is launched via Uvicorn as a background process using nohup, persisting "
                  "across terminal sessions. The Groq API key is stored in a server-side .env file "
                  "and loaded at runtime by python-dotenv — it is never transmitted to the client "
                  "browser. Deployment updates follow a push-pull workflow: changes are committed and "
                  "pushed to GitHub locally, then pulled on the EC2 instance and the server is "
                  "restarted."),
        blank(),
        _tbl(
            ['Configuration Item', 'Value'],
            [
                ['Instance Type', 'AWS EC2 t3.micro'],
                ['Region', 'eu-north-1 (Stockholm)'],
                ['OS', 'Amazon Linux 2'],
                ['Port', '8000 (HTTP)'],
                ['Public IP', '51.20.254.184'],
                ['Live URL', 'http://51.20.254.184:8000'],
                ['LLM Model', 'Groq – llama-3.3-70b-versatile'],
                ['Python Version', '3.11'],
                ['Process Manager', 'nohup + uvicorn'],
            ],
            [4320, 5040]
        ),
        blank(),
        caption("Table 3: Deployment configuration details."),
        blank(),
    ]

    # 9. TESTING AND RESULTS
    p += [
        page_break(), section_heading('9. TESTING AND RESULTS'), blank(),
        body_para("End-to-end testing was performed by uploading two distinct inventory CSV files "
                  "through the Agent 1 web interface. Both files produced valid, structured results "
                  "across all three agents. Screenshots of the live application output are included "
                  "in Appendices A–D."),
        blank(),
        sub_heading("9.1 Test Dataset 1 — Sample Inventory (12 Items)"),
        body_para("The primary test CSV contains 12 warehouse items with varying stock levels. "
                  "Agent 1 identified 8 at-risk items, of which 5 were classified as critical urgency "
                  "(stock below 10% of maximum). Agent 2 generated 30-day daily forecasts for each "
                  "at-risk item. Agent 3 produced Purchase Orders for all critical items, selecting "
                  "suppliers from the three-supplier catalogue based on price, reliability, and "
                  "lead time."),
        blank(),
        _tbl(
            ['Agent', 'Result', 'Status'],
            [
                ['Agent 1 — Inventory', '8 at-risk items; 5 critical, 3 high urgency', 'PASS'],
                ['Agent 2 — Forecast',  '30-day forecasts generated for 8 items',      'PASS'],
                ['Agent 3 — Supplier',  'Purchase Orders generated for 5 critical items','PASS'],
                ['Full Pipeline',       'Complete JSON response in < 30 seconds',       'PASS'],
            ],
            [2500, 5500, 1360]
        ),
        blank(),
        caption("Table 4: Test results for Sample Inventory Dataset 1."),
        blank(),
        sub_heading("9.2 Test Dataset 2 — Custom Inventory (15 Items)"),
        body_para("A second custom CSV was created with 15 different warehouse items (corrugated "
                  "boxes, stretch film, hazmat labels, pallets, etc.) to verify the system does not "
                  "rely on hardcoded item names or IDs. The pipeline successfully processed the new "
                  "dataset, identifying 6 critical items including Packing Peanuts (1 unit), Steel "
                  "Strapping (3 units), and Stretch Film (8 units)."),
        blank(),
        _tbl(
            ['Agent', 'Result', 'Status'],
            [
                ['Agent 1 — Inventory', '9 at-risk items; 6 critical, 3 medium urgency', 'PASS'],
                ['Agent 2 — Forecast',  '30-day forecasts generated for 9 items',        'PASS'],
                ['Agent 3 — Supplier',  'Purchase Orders generated for 6 critical items', 'PASS'],
                ['Full Pipeline',       'Complete JSON response with different item set',  'PASS'],
            ],
            [2500, 5500, 1360]
        ),
        blank(),
        caption("Table 5: Test results for Custom Inventory Dataset 2."),
        blank(),
        sub_heading("9.3 Agent 2 — Standalone Forecast Test"),
        body_para("Agent 2 was also tested in isolation via the /agent2 page, which calls the "
                  "/api/agent2/forecast endpoint without requiring a CSV upload. The endpoint reads "
                  "stored 90-day sales history and generates forecasts for all five items in the "
                  "history file. Each forecast card displays a canvas chart of daily predicted units, "
                  "trend direction, confidence level, and key demand drivers identified by the LLM."),
        blank(),
    ]

    # 10. CHALLENGES FACED
    p += [
        page_break(), section_heading('10. CHALLENGES FACED'), blank(),
        body_para("During the implementation of the Logistics Intelligence Platform, several practical "
                  "challenges were encountered while working with cloud infrastructure limitations, "
                  "multi-agent orchestration, and rapid iteration between local development and "
                  "production deployment."),
        body_para("One of the initial challenges was the restricted network environment. Standard SSH "
                  "access to the AWS EC2 instance on port 22 was blocked by the corporate WiFi "
                  "firewall. This was resolved by switching to AWS EC2 Instance Connect, which "
                  "provides a browser-based terminal over HTTPS (port 443) through the AWS Management "
                  "Console."),
        body_para("Another notable challenge occurred with Git version control during debugging. "
                  "Several sed commands were executed directly on the EC2 instance to quickly modify "
                  "model names in Python files. These uncommitted server-side edits led to merge "
                  "conflicts when pulling the latest changes. The issue was resolved by using "
                  "git checkout -- . to discard the temporary edits before successfully pulling "
                  "and merging the updated code."),
        body_para("A technical challenge arose during the transition from Google Gemini to Groq. After "
                  "renaming the API key field in the shared state from gemini_api_key to "
                  "groq_api_key, a state key mismatch appeared. The AgentState TypedDict, all three "
                  "agent files, the API endpoints in main.py, and the health check endpoint all "
                  "needed to be updated consistently. The problem was fixed through a systematic grep "
                  "search across the entire codebase to ensure every occurrence was updated before "
                  "redeploying."),
        body_para("Additionally, working with LangGraph's state management required careful handling. "
                  "Any mismatch in keys or data types between agents could break the entire workflow. "
                  "Frequent refactoring of the state structure during early development made it "
                  "essential to maintain strict consistency across all nodes and API layers."),
        blank(),
    ]

    # 11. CONCLUSION
    p += [
        page_break(), section_heading('11. CONCLUSION'), blank(),
        body_para("The Logistics Intelligence Platform successfully demonstrates that a "
                  "production-grade, multi-agent AI system can be built and deployed efficiently "
                  "using modern open-source tools and cloud free-tier resources. By addressing three "
                  "critical pain points in warehouse operations — real-time inventory monitoring, "
                  "accurate demand forecasting, and intelligent supplier procurement — LIP replaces "
                  "slow, error-prone manual processes with a simple, fully automated pipeline that "
                  "requires nothing more than a single CSV upload."),
        body_para("LangGraph proved to be an excellent orchestration framework for this project. Its "
                  "ability to define conditional edges allowed the system to implement smart branching "
                  "logic, where Agent 3 is triggered only when Agent 1 identifies items with critical "
                  "urgency. This prevents unnecessary computation and makes the workflow both efficient "
                  "and intelligent. The shared AgentState pattern enabled seamless data flow between "
                  "agents without creating tight coupling between components."),
        body_para("Switching from Google Gemini to Groq as the LLM provider turned out to be one of "
                  "the best decisions during development. Groq's Llama 3.3-70B model delivered "
                  "significantly faster inference speeds and proved highly reliable under free-tier "
                  "limits. Overall, LIP stands as a practical example of how lightweight cloud "
                  "infrastructure combined with intelligent multi-agent design can deliver real "
                  "business value in supply chain and logistics operations."),
        blank(),
    ]

    # 12. FUTURE SCOPE
    p += [
        page_break(), section_heading('12. FUTURE SCOPE'), blank(),
        body_para("Several enhancements are planned to further improve the capabilities, usability, "
                  "and robustness of the Logistics Intelligence Platform."),
        bullet_para("HTTPS/TLS termination via Nginx reverse proxy with Let's Encrypt SSL certificate, "
                    "allowing the application to be served securely over port 443."),
        bullet_para("Real-time alerting via AWS SNS or webhook notifications whenever Agent 1 detects "
                    "critical stock levels, enabling proactive warehouse response."),
        bullet_para("Persistent storage using SQLite or Amazon DynamoDB to store previous analysis "
                    "runs, PO approval decisions, and forecast accuracy metrics over time."),
        bullet_para("A formal PO approval workflow where Approve or Reject decisions are persisted in "
                    "a database, with a management dashboard displaying PO history and supplier "
                    "performance metrics."),
        bullet_para("Scheduled pipeline execution using AWS EventBridge or cron, automatically "
                    "triggering the full workflow daily from a continuously updated inventory feed."),
        bullet_para("An admin interface to manage the supplier catalogue dynamically — adding new "
                    "suppliers, updating pricing, and modifying reliability scores without code changes."),
        bullet_para("LLM provider abstraction behind a clean interface, enabling switching between "
                    "Groq, OpenAI, Anthropic, or local models using Ollama depending on cost, "
                    "speed, and accuracy requirements."),
        blank(),
    ]

    # 13. REFERENCES
    p += [
        page_break(), section_heading('13. REFERENCES'), blank(),
        _tbl(
            ['S.No', 'Tool / Technology', 'Purpose', 'Reference'],
            [
                ['1',  'LangGraph',        'Multi-agent orchestration framework', 'https://langchain-ai.github.io/langgraph/'],
                ['2',  'Groq API',         'LLM inference (Llama 3.3-70B)',       'https://console.groq.com/docs'],
                ['3',  'FastAPI',          'Python web framework for REST APIs',  'https://fastapi.tiangolo.com'],
                ['4',  'Uvicorn',          'ASGI server for FastAPI',             'https://www.uvicorn.org'],
                ['5',  'AWS EC2',          'Cloud compute for deployment',        'https://aws.amazon.com/ec2/'],
                ['6',  'Pandas',           'CSV parsing and data manipulation',   'https://pandas.pydata.org'],
                ['7',  'python-dotenv',    'Environment variable management',     'https://pypi.org/project/python-dotenv/'],
                ['8',  'Groq Python SDK',  'Python client for the Groq REST API', 'https://pypi.org/project/groq/'],
                ['9',  'Meta Llama 3.3-70B','Open-weight LLM for structured generation','https://ai.meta.com/blog/llama-3/'],
                ['10', 'GitHub',           'Version control and deployment',      'Private Repository'],
            ],
            [600, 2200, 2800, 3760]
        ),
        blank(),
        caption("Table 6: Tools, technologies, and references used in this project."),
        blank(),
    ]

    # 14. APPENDICES
    p += [
        page_break(), section_heading('14. APPENDICES'), blank(),

        sub_heading("Appendix A: Agent 1 — Inventory Analysis Output"),
        body_para("Agent 1 was tested by uploading the sample inventory CSV (12 items) via the "
                  "drag-and-drop interface at http://51.20.254.184:8000/agent1. The screenshots "
                  "below show the upload interface and the results panel returned by the LangGraph "
                  "pipeline."),
        blank(),
        inline_image("figA1.png", "Figure A1"),
        caption("Figure A1: Agent 1 — Inventory Analysis upload interface."),
        blank(),
        inline_image("figA2.png", "Figure A2"),
        caption("Figure A2: Agent 1 — Critical item cards with urgency badges."),
        blank(),

        sub_heading("Appendix B: Agent 2 — Demand Forecast Output"),
        body_para("Agent 2 was tested via the /agent2 page. The system reads 90-day sales history "
                  "for five items from the server-side sales_history.json file and generates a "
                  "30-day daily forecast per item. Each card shows total predicted units, average "
                  "daily forecast, trend direction, confidence level, and key demand factors."),
        blank(),
        inline_image("figB1.png", "Figure B1"),
        caption("Figure B1: Agent 2 — Demand Forecast results (ITM004 / ITM005)."),
        blank(),
        inline_image("figB2.png", "Figure B2"),
        caption("Figure B2: Agent 2 — Demand Forecast results (ITM001 / ITM002)."),
        blank(),

        sub_heading("Appendix C: Agent 3 — Purchase Orders Output"),
        body_para("Agent 3 is triggered automatically when Agent 1 identifies critical items. The "
                  "/agent3 page provides a CSV upload interface that runs the full pipeline and "
                  "displays the resulting Purchase Orders. 6 POs were generated with a total order "
                  "value of $5,838.75 across 3 suppliers."),
        blank(),
        inline_image("figC1.png", "Figure C1"),
        caption("Figure C1: Agent 3 — Supplier Agent pipeline running state."),
        blank(),
        inline_image("figC2.png", "Figure C2"),
        caption("Figure C2: Agent 3 — Purchase Order summary (6 POs, $5,838.75 total)."),
        blank(),
        inline_image("figC3.png", "Figure C3"),
        caption("Figure C3: Agent 3 — Individual Purchase Order detail cards."),
        blank(),

        sub_heading("Appendix D: Deployment Evidence"),
        body_para("The following screenshots demonstrate the live AWS EC2 deployment and server "
                  "configuration for the logistics-api instance."),
        blank(),
        inline_image("figD1.png", "Figure D1"),
        caption("Figure D1: AWS EC2 instances list showing logistics-api in running state."),
        blank(),
        inline_image("figD2.png", "Figure D2"),
        caption("Figure D2: AWS EC2 instance summary — Instance ID, public IP, and configuration."),
        blank(),
        inline_image("figD3.png", "Figure D3"),
        caption("Figure D3: EC2 Instance Connect terminal showing git pull deployment."),
        blank(),
    ]

    return ''.join(p)


# ── Pre-matter builders ──────────────────────────────────────────────────────

def build_lof():
    tbl = _tbl(
        ['Figure No.', 'Description', 'Page No.'],
        [(f'Figure {n}', c, '') for n, c in LOF_ENTRIES],
        [1440, 6480, 1440]
    )
    return blank() + tbl + blank()

def build_lot():
    tbl = _tbl(
        ['Table No.', 'Description', 'Page No.'],
        [(f'Table {n}', c, '') for n, c in LOT_ENTRIES],
        [1440, 6480, 1440]
    )
    return blank() + tbl + blank()

def build_abbr():
    rows, seen = [], set()
    for a, m in ABBR_ENTRIES:
        if a not in seen:
            rows.append(f'{a} – {m}')
            seen.add(a)
    return blank() + ''.join(body_para(r) for r in rows) + blank()


# ── Image setup ──────────────────────────────────────────────────────────────

def setup_images():
    """Copy images from report media → template media; populate IMG lookup."""
    src_dir = os.path.join(REPORT_DIR, "media")
    os.makedirs(MEDIA_DST, exist_ok=True)

    for src_name, dst_name, rid, cx in IMAGES:
        src = os.path.join(src_dir, src_name)
        dst = os.path.join(MEDIA_DST, dst_name)
        if not os.path.exists(src):
            print(f"  WARN: {src_name} not found, skipping")
            continue
        shutil.copy2(src, dst)
        img = Image.open(dst)
        w_px, h_px = img.size
        cy = int(cx * h_px / w_px)
        IMG[dst_name] = (rid, cx, cy)
        print(f"  {src_name} -> {dst_name}  rid={rid}  {cx}x{cy} EMU")


def update_rels():
    """Append new image relationships to document.xml.rels."""
    with open(RELS_XML, 'r', encoding='utf-8') as f:
        rels = f.read()

    REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
    new_rels = []
    for _, dst_name, rid, _ in IMAGES:
        if dst_name not in IMG:
            continue
        ext = dst_name.rsplit('.', 1)[-1]
        entry = (f'  <Relationship Id="{rid}" Type="{REL_TYPE}" '
                 f'Target="media/{dst_name}"/>')
        if rid not in rels:
            new_rels.append(entry)

    if new_rels:
        rels = rels.replace('</Relationships>',
                            '\n'.join(new_rels) + '\n</Relationships>')
        with open(RELS_XML, 'w', encoding='utf-8') as f:
            f.write(rels)
        print(f"  Added {len(new_rels)} relationships to _rels/document.xml.rels")


def update_content_types():
    """Ensure png content type is registered."""
    with open(CT_FILE, 'r', encoding='utf-8') as f:
        ct = f.read()
    if 'Extension="png"' not in ct:
        ct = ct.replace(
            '<Default Extension="jpeg"',
            '<Default Extension="png" ContentType="image/png"/>\n  <Default Extension="jpeg"'
        )
        with open(CT_FILE, 'w', encoding='utf-8') as f:
            f.write(ct)
        print("  Added png content type")


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("Setting up images...")
    setup_images()
    update_rels()
    update_content_types()

    print("Building document XML...")
    with open(TMPL_XML, 'r', encoding='utf-8') as f:
        xml = f.read()

    # 1. Cover page title
    xml = xml.replace('<w:t>PROJECT TITLE</w:t>',
                      '<w:t>CHAINLY: LOGISTICS INTELLIGENCE PLATFORM</w:t>', 1)

    # 2. Specialization placeholder
    xml = xml.replace('<w:t>with specialization in (SPECIALIZATION NAME)</w:t>',
                      '<w:t>with specialization in [YOUR SPECIALIZATION]</w:t>', 1)

    # 3. Abstract
    xml = xml.replace(
        '<w:t>Provide a summary of the project including objectives, tools used, implementation, and outcomes.</w:t>',
        f'<w:t xml:space="preserve">{esc(ABSTRACT)}</w:t>', 1
    )

    # 4-6. Insert LOF, LOT, Abbreviations after their headers (use rfind for body occurrences)
    for marker, content in [
        ('<w:t>LIST OF FIGURES</w:t>', build_lof()),
        ('<w:t>LIST OF TABLES</w:t>',  build_lot()),
        ('<w:t>ABBREVIATIONS</w:t>',   build_abbr()),
    ]:
        idx = xml.rfind(marker)
        if idx != -1:
            after = xml.index('</w:p>', idx) + len('</w:p>')
            xml = xml[:after] + content + xml[after:]

    # 7. Replace CHAPTER 1 … end with actual content
    c1_idx = xml.rfind('<w:t>CHAPTER 1</w:t>')
    if c1_idx != -1:
        p_start    = xml.rfind('<w:p ', 0, c1_idx)
        body_end   = xml.rfind('</w:body>')
        sectpr_s   = xml.rfind('<w:sectPr ', 0, body_end)
        sectpr_blk = xml[sectpr_s:body_end]
        xml = (xml[:p_start] + build_chapters() +
               sectpr_blk + '</w:body>\n</w:document>')

    with open(TMPL_XML, 'w', encoding='utf-8') as f:
        f.write(xml)
    print("Done.")


if __name__ == '__main__':
    main()
