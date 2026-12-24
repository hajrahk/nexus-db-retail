# NEXUS DB

**Intelligent, Workload-Aware Distributed Database Optimization Platform**

## Project Demo Video
Watch the project demo recording on Google Drive: [NEXUS DB Demo Video](https://drive.google.com/drive/folders/1H4GSlDE4OlKRdjSGeLT6VOiC5HjiT5YL?usp=sharing)

## Overview
As data and traffic grow, a single database becomes a bottleneck while static sharding without routing intelligence or workload observability ignores how queries actually behave. **NEXUS DB** implements a logical distributed database layer on top of PostgreSQL and MongoDB that shards data across four logical schemas, routes queries intelligently, detects hotspots, and explains every routing decision — with benchmarks and a web dashboard to prove the gains.

## Architecture
```text
Next.js 16 Frontend (TypeScript, Tailwind CSS, TanStack Query, Recharts)
        │  REST (NEXT_PUBLIC_API_URL)
        ▼
FastAPI Backend (Uvicorn, singleton NexusService on app.state)
  ├── QueryRouter & Scatter-Gather Engine
  ├── WorkloadMonitor, HotspotDetector & OptimizationAdvisor
  ├── BenchmarkRunner (Baseline vs. Sharded)
  ├── PostgreSQL (public reference tables, nexus_meta, shard_1..shard_4)
  └── MongoDB (optional workload_events telemetry with offline fallback)
```

## Features (3 Core Pillars)
1. **Logical Sharding & Query Routing:** Range and hash sharding across `shard_1`..`shard_4` (`nexus_meta.branch_placement`), single-shard pruning for branch-scoped queries, and parallel scatter-gather merging ([docs/sharding_architecture.md](docs/sharding_architecture.md), [docs/query_routing.md](docs/query_routing.md)).
2. **Workload Intelligence & MongoDB Telemetry:** Query classification, `HotspotDetector` (product, branch, shard skew, slow query types), `OptimizationAdvisor`, and MongoDB telemetry with graceful offline fallback ([docs/workload_optimizer.md](docs/workload_optimizer.md)).
3. **Benchmarking & Performance Analytics:** Baseline vs. sharded latency, throughput, and result equivalence comparisons ([docs/benchmarking.md](docs/benchmarking.md)).

## Tech Stack
- **Backend:** Python 3.14, FastAPI, Uvicorn, Psycopg 3, PyMongo, Pydantic, Pytest
- **Frontend:** Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS, TanStack Query, Recharts
- **Databases:** PostgreSQL 18 (501,184-row sharded dataset), MongoDB (telemetry)

## Installation & Windows Startup

### 1. Environment Setup
1. Ensure **PostgreSQL** is running locally (and **MongoDB** if using live telemetry persistence).
2. Create and activate the Python virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Copy environment templates and configure local values (never commit `.env`):
   ```powershell
   copy .env.example .env
   copy frontend\.env.example frontend\.env.local
   ```
   *(If your database already contains the 501,184-row dataset and shard placement, do **not** re-run `scripts/generate_data.py` or `scripts/shard_data.py`.)*

### 2. Start the Backend (FastAPI)
From `NEXUS_DB/`:
```powershell
.venv\Scripts\python.exe -m uvicorn nexus_db.api.main:app --host 127.0.0.1 --port 8000
```

### 3. Start the Frontend (Next.js)
From `NEXUS_DB/frontend/`:
```powershell
npm install
npm run build
npm run start -- -p 3000 -H 127.0.0.1
```

## Testing
Run the backend suite:
```powershell
.venv\Scripts\pytest.exe -v
```
Run frontend lint and production build:
```powershell
cd frontend
npm run lint
npm run build
```

## Documentation
- [docs/architecture.md](docs/architecture.md) — Platform overview
- [docs/database_schema.md](docs/database_schema.md) — PostgreSQL schema & constraints
- [docs/sharding_architecture.md](docs/sharding_architecture.md) — Range & hash sharding
- [docs/query_routing.md](docs/query_routing.md) — Single-shard & scatter-gather routing
- [docs/workload_optimizer.md](docs/workload_optimizer.md) — Telemetry, hotspots & advisor
- [docs/benchmarking.md](docs/benchmarking.md) — Benchmark methodology
- [docs/dashboard.md](docs/dashboard.md) — Web dashboard guide
- [docs/deployment.md](docs/deployment.md) — Production deployment & environment variables

## Known Limitations
- Logical shards share a single PostgreSQL server instance.
- `CacheManager` and `WorkloadMonitor` state are stored in FastAPI process memory; run a single Uvicorn worker process in deployment.
