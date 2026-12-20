# NEXUS DB

**Intelligent, Workload-Aware Distributed Database Optimization Platform**

## Overview
As data and traffic grow, a single database becomes a bottleneck while static sharding and caching ignore real workload behavior. **NEXUS DB** implements a logical distributed database layer on top of PostgreSQL and MongoDB that shards data across four logical schemas, routes queries intelligently, caches adaptively, detects hotspots, and explains every routing decision — with benchmarks and a web dashboard to prove the gains.

## Architecture
```text
Next.js 16 Frontend (TypeScript, Tailwind CSS, TanStack Query, Recharts)
        │  REST (NEXT_PUBLIC_API_URL)
        ▼
FastAPI Backend (Uvicorn, singleton NexusService on app.state)
  ├── QueryRouter & Scatter-Gather Engine
  ├── CacheManager (LRU / LFU / TTL / Adaptive)
  ├── WorkloadMonitor, HotspotDetector & OptimizationAdvisor
  ├── PostgreSQL (public reference tables, nexus_meta, shard_1..shard_4)
  └── MongoDB (optional workload_events telemetry with offline fallback)
```

## Features
- **Logical Sharding:** Range and hash sharding across `shard_1`..`shard_4` with placement metadata in `nexus_meta.shard_placement` ([docs/sharding_architecture.md](docs/sharding_architecture.md)).
- **Query Routing & Scatter-Gather:** Single-shard pruning for branch-scoped queries and parallel scatter-gather merging for cross-shard queries ([docs/query_routing.md](docs/query_routing.md)).
- **Adaptive Caching:** In-memory `LRU`, `LFU`, `TTL`, and `Adaptive` policies with table-level invalidation ([docs/caching_architecture.md](docs/caching_architecture.md)).
- **Workload Intelligence:** Query classification, `HotspotDetector` (product, branch, shard skew, slow query types), `OptimizationAdvisor`, and MongoDB telemetry ([docs/workload_optimizer.md](docs/workload_optimizer.md)).
- **Benchmarking:** Baseline vs. sharded vs. cold/warm optimized comparisons ([docs/benchmarking.md](docs/benchmarking.md)).

## Tech Stack
- **Backend:** Python 3.14, FastAPI, Uvicorn, Psycopg 3, PyMongo, Pydantic, Pytest
- **Frontend:** Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS, TanStack Query, Recharts
- **Databases:** PostgreSQL 18 (501,184-row sharded dataset), MongoDB (telemetry)
- **Legacy Fallback UI:** Streamlit (`app.py`)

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
- [docs/caching_architecture.md](docs/caching_architecture.md) — Caching policies & invalidation
- [docs/workload_optimizer.md](docs/workload_optimizer.md) — Telemetry, hotspots & advisor
- [docs/benchmarking.md](docs/benchmarking.md) — Benchmark methodology
- [docs/dashboard.md](docs/dashboard.md) — Web dashboard guide
- [docs/deployment.md](docs/deployment.md) — Production deployment & environment variables

## Known Limitations
- Logical shards share a single PostgreSQL server instance.
- `CacheManager` and `WorkloadMonitor` state are stored in FastAPI process memory; run a single Uvicorn worker process in deployment.
