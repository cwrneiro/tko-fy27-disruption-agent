# Disruption Response Agent

A factory-floor predictive maintenance demo built on the Databricks platform. It combines Unity Catalog, Lakeflow pipelines, Lakebase, Vector Search, Foundation Model API, and Databricks Apps into an integrated "Maintenance Control Tower" that monitors 50 machines across 5 production zones.

![Architecture](https://img.shields.io/badge/Databricks-Platform-FF3621?style=flat&logo=databricks) ![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi)

## What It Does

- **Real-time factory floor map** — SVG visualization of 5 production zones color-coded by machine health (green/yellow/orange/red)
- **Machine health dashboard** — Cards showing health scores, sensor readings (vibration, temperature, pressure, RPM), and criticality levels
- **Alert monitoring** — Live alerts with severity badges and acknowledge workflow (5-second polling)
- **AI chat assistant** — Natural language interface that uses function calling to query machine status, search parts via Vector Search, and generate recovery plans
- **Recovery plan generation** — AI-generated repair plans with step-by-step instructions, alternative parts, cost analysis, and downtime estimates

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Databricks Apps (FastAPI + React)            │
│  ┌──────────┐  ┌──────────┐ ┌──────────┐  ┌──────────┐          │
│  │ Floor Map│  │Dashboard │ │  Alerts  │  │ AI Chat  │          │
│  └────┬─────┘  └────┬─────┘ └────┬─────┘  └────┬─────┘          │
│       │             │            │             │                │
│  ┌────▼─────────────▼────────────▼─────────────▼──────────────┐ │
│  │                    FastAPI Backend                         │ │
│  │  ┌─────────┐  ┌───────────┐  ┌──────────┐   ┌───────────┐  │ │
│  │  │Lakebase │  │Foundation │  │  Vector  │   │    UC     │  │ │
│  │  │  (PG)   │  │ Model API │  │  Search  │   │  SQL API  │  │ │
│  │  └────┬────┘  └─────┬─────┘  └────┬─────┘   └─────┬─────┘  │ │
│  └───────┼─────────────┼─────────────┼───────────────┼────────┘ │
└──────────┼─────────────┼─────────────┼───────────────┼──────────┘
           │             │             │               │
    ┌──────▼──────┐ ┌────▼────┐ ┌──────▼──────┐  ┌─────▼──────────┐
    │  Lakebase   │ │ Claude  │ │  Knowledge  │  │ Unity Catalog  │
    │ (Postgres)  │ │Sonnet 4 │ │  Base Index │  │  Gold Tables   │
    │ 5 tables    │ │         │ │ 200 docs    │  │  (via DLT)     │
    └─────────────┘ └─────────┘ └─────────────┘  └────────────────┘
```

## Project Structure

```
├── app/                          # Databricks App
│   ├── app.py                    # FastAPI entry point
│   ├── app.yaml                  # Databricks Apps config
│   ├── requirements.txt          # Python dependencies
│   ├── server/
│   │   ├── config.py             # Dual-mode auth (local / Databricks Apps)
│   │   ├── db.py                 # Lakebase async pool with OAuth refresh
│   │   ├── llm.py                # Foundation Model API client
│   │   ├── uc.py                 # Unity Catalog SQL + Vector Search
│   │   └── routes/
│   │       ├── assets.py         # GET /api/assets
│   │       ├── health.py         # GET /api/health-scores, /api/production-lines
│   │       ├── alerts.py         # GET /api/alerts, POST /api/alerts/{id}/acknowledge
│   │       ├── chat.py           # POST /api/chat (function-calling agent)
│   │       ├── plans.py          # GET/POST /api/recovery-plans
│   │       └── floor_map.py      # GET /api/floor-map
│   └── frontend/                 # React + Vite + TailwindCSS
│       └── src/
│           ├── App.tsx
│           └── components/
│               ├── FloorMap.tsx
│               ├── HealthDashboard.tsx
│               ├── AlertPanel.tsx
│               ├── ChatInterface.tsx
│               ├── RecoveryPlan.tsx
│               └── ...
├── agents/
│   ├── risk_agent.py             # External signal → risk assessment → alerts
│   └── reasoning_agent.py        # Symptoms → Vector Search → recovery plan
├── notebooks/
│   └── disruption_pipeline.py    # Lakeflow DLT (Bronze/Silver/Gold)
└── scripts/
    ├── generate_data.py          # Mock data: 6 tables, 250K+ rows
    ├── prepare_vector_docs.py    # 200 knowledge base docs + VS index
    ├── seed_lakebase.py          # Seed autoscaling Lakebase from UC
    └── seed_lakebase_provisioned.py  # Seed provisioned Lakebase from UC
```

## Data Pipeline

The DLT pipeline (`notebooks/disruption_pipeline.py`) implements a medallion architecture:

| Layer | Tables | Description |
|-------|--------|-------------|
| **Bronze** | `bronze_telemetry`, `bronze_machines`, `bronze_maintenance_logs`, `bronze_external_signals` | Raw ingestion from UC Volume JSON |
| **Silver** | `silver_telemetry`, `silver_machines`, `silver_maintenance` | 30-min/1-hr moving averages, stddev anomaly detection, machine enrichment |
| **Gold** | `gold_machine_health_summary`, `gold_mtbf_by_machine_type`, `gold_production_line_risk` | Daily health scores (0–100), MTBF, line-level risk (HIGH/MEDIUM/LOW) |

## Lakebase Tables

| Table | Purpose |
|-------|---------|
| `asset_state` | Live machine state — last sensor readings, status, health score |
| `health_scores` | Computed scores with risk factors array |
| `failure_predictions` | TTF predictions, confidence, recommended action, cost |
| `alerts` | Active alerts with severity, source, acknowledgement tracking |
| `recovery_plans` | AI-generated plans with steps (JSONB), parts, cost estimates |

## Setup

### Prerequisites

- Databricks workspace with serverless compute
- Databricks CLI v0.285+ authenticated (`databricks auth login`)
- Python 3.11+, Node.js 18+, [uv](https://github.com/astral-sh/uv)
- `psql` client (`brew install postgresql@16`)

### 1. Generate Mock Data

```bash
uv run --with polars --with numpy --with "databricks-connect>=16.4,<17.0" \
  scripts/generate_data.py
```

Creates 6 tables in `carneiro_tko_catalog.disruption_bronze` and writes JSON copies to a UC Volume for DLT ingestion.

### 2. Run DLT Pipeline

Upload `notebooks/disruption_pipeline.py` to the workspace and create a serverless DLT pipeline targeting `carneiro_tko_catalog.disruption_pipeline`.

### 3. Provision Lakebase & Seed

```bash
# Create provisioned instance
databricks database create-database-instance disruption-lakebase \
  --capacity CU_1 --stopped false -p tko

# Create database and tables, then seed
uv run --with polars --with numpy --with "databricks-connect>=16.4,<17.0" \
  --with psycopg2-binary --with pandas \
  scripts/seed_lakebase_provisioned.py
```

### 4. Create Vector Search Index

```bash
uv run --with polars --with numpy --with "databricks-connect>=16.4,<17.0" \
  --with requests \
  scripts/prepare_vector_docs.py
```

### 5. Deploy the App

```bash
# Build frontend
cd app/frontend && npm install && npm run build && cd ../..

# Create app
databricks apps create maintenance-control-tower -p tko

# Upload and deploy
databricks workspace import-dir app/ /Workspace/Users/<you>/maintenance-control-tower \
  --overwrite -p tko
databricks apps deploy maintenance-control-tower \
  --source-code-path /Workspace/Users/<you>/maintenance-control-tower -p tko
```

Add resources via Databricks UI (Compute > Apps): Lakebase instance, model serving endpoint, SQL warehouse.

### Local Development

```bash
# Backend
cd app
export DATABRICKS_PROFILE=tko
uv run uvicorn app:app --reload --port 8000

# Frontend (separate terminal)
cd app/frontend
npm run dev
```

## Databricks Services Used

| Service | Purpose |
|---------|---------|
| **Unity Catalog** | Schema governance, tagging, data lineage |
| **Lakeflow (DLT)** | Medallion pipeline with data quality expectations |
| **Lakebase** | Sub-second operational queries for the app |
| **Vector Search** | Semantic search over 200 maintenance knowledge base docs |
| **Foundation Model API** | Claude Sonnet for chat (function calling) and recovery plan generation |
| **Databricks Apps** | Hosted React + FastAPI with OAuth and resource bindings |
| **Genie** | Self-service BI for plant managers |
