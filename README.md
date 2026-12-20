# Logistics Intelligence Platform

An AI-powered multi-agent system for warehouse inventory management. Upload an inventory CSV and three specialized agents automatically analyze stock levels, forecast 30-day demand, and generate purchase orders — all orchestrated with LangGraph and powered by a language model on Groq (`openai/gpt-oss-120b` by default). Approved orders are then carried out by a simulated fleet of ROS 2 robots.

**Live demo:** Deployed on AWS Elastic Beanstalk

---

## Architecture

An approved purchase order becomes a task, a robot carries it out, and stock updates when it finishes. The web app and the robots are separate programs, joined only by `order_bridge`.

```mermaid
flowchart TB
    U["Operator<br/>browser"]
    subgraph WEB["Web app: FastAPI"]
        AG["3 AI agents<br/>LangGraph"]
        API["Warehouse API"]
        DB[("SQLite<br/>stock, orders, tasks")]
        AG -->|"draft orders"| API
        API --> DB
    end
    subgraph ROS["Robots: ROS 2 Jazzy"]
        BR["order_bridge<br/>Python"]
        FM["fleet_manager<br/>Python"]
        NAV["3 TurtleBot3 in Gazebo<br/>each with its own Nav2"]
        MON["fleet_monitor<br/>C++"]
        BR -->|"submit task"| FM
        FM -->|"drive here"| NAV
        NAV -->|"odometry"| MON
        MON -->|"DOWN or STUCK"| FM
    end
    U -->|"approve order"| API
    API <-->|"tasks out, status back<br/>bridge polls every 2 s"| BR
```

The `/fleet` page also shows live robot state, which it reads straight from ROS 2 through rosbridge.

### Life of a task

```mermaid
stateDiagram-v2
    direction LR
    [*] --> pending
    pending --> queued
    queued --> assigned
    assigned --> active
    active --> completed
    assigned --> requeued
    active --> requeued
    requeued --> assigned
    completed --> [*]
```

Any open task can also be cancelled, and any task after `pending` can fail. When a task completes, its status and the stock change are saved in one database transaction.

### When a robot dies mid-task

```mermaid
sequenceDiagram
    participant R as Robot 2
    participant M as fleet_monitor
    participant F as fleet_manager
    participant O as Another robot
    R-xM: odometry stops
    Note over M: 2 s with no message
    M->>F: robot 2 is DOWN
    Note over F: task goes back to the queue
    Note over F: aisle stays reserved
    F->>O: assign the task
    R->>M: robot 2 is back
    F->>R: drive out, then release the aisle
```

Aisles fit one robot, so each is reserved before a robot enters. A dead robot still takes up space, so its aisle stays blocked until it has driven out.

### Why it is built this way

| Decision | Reason | Trade-off |
|---|---|---|
| The bridge polls the web app | Works even if the web app is in the cloud and can't reach the robots | Up to 2 s delay |
| Reserve a whole aisle | Two robots meeting head-on can't pass each other | Less throughput |
| Nearest idle robot gets the task | Simple and predictable | Not always the best match for the whole fleet |
| SQLite | Nothing to run or set up | One writer at a time |

**Known limits:** everything runs in simulation. Battery level and loading are simulated, and the e-stop is software only. The fleet manager keeps its queue in memory, so restarting it loses queued tasks.

---

## How the agents work

The system runs three agents in sequence via a LangGraph state graph:

```mermaid
flowchart TB
    S(["Inventory CSV or live stock"]) --> A1["Agent 1: Inventory and alerts<br/>finds at-risk items"]
    A1 --> A2["Agent 2: Demand forecast<br/>30 days, from 90 days of sales"]
    A2 --> Q{"Any critical items?"}
    Q -->|"no"| E(["End"])
    Q -->|"yes"| A3["Agent 3: Supplier and PO<br/>picks suppliers, drafts orders"]
    A3 --> H["A person approves or rejects"]
```

Each agent receives and updates a shared `AgentState` TypedDict — no agent re-fetches data the previous one already computed.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI + Uvicorn |
| Agent Orchestration | LangGraph |
| LLM | Groq — `openai/gpt-oss-120b` (change with `GROQ_MODEL`) |
| Robots | ROS 2 Jazzy, Nav2, Gazebo, Python and C++ |
| Data Processing | Pandas |
| Frontend | Vanilla HTML/CSS/JS (served by FastAPI) |
| ML Notebook | Jupyter (scikit-learn, pandas) |
| Deployment | AWS Elastic Beanstalk |

---

## Features

- **Inventory analysis** — upload any CSV with `item_id`, `item_name`, `current_stock`, `reorder_point`, `max_stock` columns; Agent 1 classifies every item as critical / high / medium risk
- **Demand forecasting** — Agent 2 generates a 30-day daily forecast with trend direction and confidence rating per item
- **Auto purchase orders** — Agent 3 scores available suppliers on price, reliability, and lead time, then generates timestamped POs sized to the forecast
- **Conditional routing** — Agent 3 only fires when Agent 1 finds critical items (cost-efficient LLM usage)
- **Sample data** — downloadable sample inventory CSV at `/download/sample-inventory.csv`

---

## Project Structure

```
├── backend/
│   ├── main.py           # FastAPI app, REST endpoints, static file serving
│   ├── graph.py          # LangGraph workflow definition and routing logic
│   ├── state.py          # Shared AgentState TypedDict
│   └── agents/
│       ├── inventory.py  # Agent 1 — stock analysis & alert detection
│       ├── forecast.py   # Agent 2 — 30-day demand forecasting
│       └── supplier.py   # Agent 3 — supplier scoring & PO generation
├── frontend/
│   ├── index.html        # Landing page
│   ├── agent1.html       # Inventory agent UI
│   ├── agent2.html       # Forecast agent UI
│   └── agent3.html       # Purchase orders UI
├── scripts/
│   ├── generate_graphs.py        # Chart generation utilities
│   ├── prepare_walmart_data.py   # Kaggle M5 dataset → sample inventory CSV
│   └── generate_report.py        # Report generation
├── data/sample/          # Sample inventory CSV and sales history JSON
├── deploy/               # Elastic Beanstalk config and Procfile
├── CPPE_ML_Model.ipynb   # ML model notebook (exploratory analysis)
├── .env.example          # Environment variable template
└── requirements.txt
```

---

## Running Locally

**1. Clone and install dependencies**
```bash
git clone https://github.com/HarishDvs/chainly.git
cd chainly
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**2. Set environment variables**
```bash
cp .env.example .env
# Add your GROQ_API_KEY — get one free at console.groq.com
```

**3. Start the server**
```bash
uvicorn backend.main:app --reload
```

Open `http://localhost:8000`

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/agent1/analyze` | Upload inventory CSV — runs full pipeline |
| `POST` | `/api/agent2/forecast` | Run forecast only (JSON body with item IDs) |
| `POST` | `/api/agent3/purchase-orders` | Alias for full pipeline, returns POs |
| `GET` | `/api/sample-inventory` | Returns sample inventory CSV as JSON |
| `GET` | `/download/sample-inventory.csv` | Download sample CSV file |
| `GET` | `/health` | Health check + Groq config status |
| `POST` | `/api/agent1/analyze-stock` | Run the pipeline on the live warehouse stock (SQLite) |
| `POST/GET` | `/api/agent3/decisions` | Approve/reject a PO; approving creates robot putaway tasks (local mode) |
| `GET` | `/api/warehouse/stock` | Stock with reserved/available |
| `GET/POST` | `/api/warehouse/tasks` | List robot tasks / dispatch an order (pick task) |
| `POST` | `/api/warehouse/tasks/{id}/events` | Task status from the ROS order bridge (needs `X-Bridge-Token`) |
| `POST` | `/api/warehouse/demo-pos` | Load 3 fixed demo POs (no LLM) |

---

## Warehouse fleet (in progress)

chainly is being extended with a ROS 2 Jazzy robot fleet (Gazebo + Nav2 + 3 TurtleBot3).
Design: `docs/superpowers/specs/2026-12-14-warehouse-fleet-design.md`. Measured runs: `docs/fleet/metrics/`.

Built so far: SQLite store (`backend/store/`), the task state machine and stock moves, and the warehouse API above.

| Env var | Meaning |
|---|---|
| `CHAINLY_DB_PATH` | SQLite file (default `backend/data/chainly.db`, created and seeded on first start) |
| `WAREHOUSE_MODE` | `local` enables task/stock writes; anything else (e.g. on AWS) returns 403 for them |
| `WAREHOUSE_BRIDGE_TOKEN` | Shared secret for the ROS order bridge |

Tests: `pip install -r requirements-dev.txt` then `python -m pytest -q`.

---

## Deployment

The app is configured for AWS Elastic Beanstalk with a single-instance Python environment. The `Procfile` and `.ebextensions/python.config` wire up the WSGI path.

```bash
eb deploy
```

Set `GROQ_API_KEY` and `LOW_STOCK_THRESHOLD` (default: 20%) as EB environment variables in the console.

---

## Sample CSV Format

```csv
item_id,item_name,current_stock,reorder_point,max_stock
ITEM001,Widget A,45,100,500
ITEM002,Gadget B,12,50,300
```

Any item where `current_stock < reorder_point` or stock percentage is below the threshold triggers an alert.
