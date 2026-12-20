# NEXUS DB — Web Dashboard (Next.js + FastAPI)

## Architecture

```
Next.js App Router (localhost:3000)
   │  TanStack Query + TypeScript + Recharts + Tailwind CSS
   ▼
FastAPI REST API (127.0.0.1:8000)
   │  Pydantic validation + NexusService
   ▼
Existing NEXUS DB Python Engine
   ├── QueryRouter & ShardConfig (PostgreSQL shard_1..shard_4)
   ├── CacheManager (LRU, LFU, TTL, Adaptive)
   ├── WorkloadMonitor, HotspotDetector, OptimizationAdvisor (+ MongoDB telemetry)
   └── BenchmarkRunner (data/benchmarks/*.json)
```

The legacy Streamlit shell ([app.py](../app.py)) is preserved as a fallback.

## FastAPI Endpoints

- **System:** `GET /api/health`, `GET /api/overview`
- **Sharding & Query:** `GET /api/sharding/stats`, `GET /api/sharding/placement`, `POST /api/query/execute`
- **Caching:** `GET /api/cache/stats`, `GET /api/cache/config`, `POST /api/cache/policy`, `POST /api/cache/clear`, `POST /api/cache/invalidate`
- **Workload:** `GET /api/workload/summary`, `GET /api/workload/hotspots`, `GET /api/workload/recommendations`
- **Benchmarks:** `GET /api/benchmarks`, `GET /api/benchmarks/{report_id}`, `POST /api/benchmarks/run`

## Pages
1. **Overview (`/`):** Live PostgreSQL/MongoDB status, row counts, 4-shard summary, cache hit ratio, workload count, hotspots, and latest benchmark snapshot.
2. **Sharding Explorer (`/sharding`):** 4-shard cards, row distribution & shard traffic charts, and filterable branch-to-shard placement table.
3. **Query Console (`/query`):** Structured query builder (no raw SQL), latency, cache hit/miss, shards contacted, expandable routing explanation, and result table.
4. **Cache Management (`/cache`):** Policy/capacity/TTL/enable controls with confirmation dialogs, table invalidation, and cache vs DB latency chart.
5. **Workload Intelligence (`/workload`):** Category & shard traffic charts, per-query-type latency table, top branches/products, hotspot findings, and expandable evidence-backed recommendations.
6. **Benchmark Analytics (`/benchmarks`):** Saved JSON report viewer, explicit benchmark runner (conservative defaults), latency comparison charts, and correctness checks.

## Startup Commands

**1. Start FastAPI backend (Terminal 1):**
```powershell
cd c:\Desktop\NEXUS_DB
.\.venv\Scripts\uvicorn.exe nexus_db.api.main:app --host 127.0.0.1 --port 8000
```

**2. Start Next.js frontend (Terminal 2):**
```powershell
cd c:\Desktop\NEXUS_DB\frontend
npm run dev
```
Open `http://localhost:3000`.

## Required Services
- **PostgreSQL 18+** (`localhost:5432`, database `nexus_db`, credentials in `.env`) — required for sharding, routing, and benchmarks.
- **MongoDB** (`localhost:27017`, database `nexus_db`) — optional for telemetry persistence; the API degrades gracefully if offline.

## Verification
```powershell
# Backend & E2E tests
.\.venv\Scripts\pytest.exe -v

# Frontend lint & production build
cd frontend
npm run lint
npm run build
```

## Known Limitations
- Local academic prototype bound to `127.0.0.1` without user authentication.
- `CacheManager` and `WorkloadMonitor` state live in the FastAPI process memory (MongoDB persists raw workload events when online).
- Benchmarks are triggered explicitly by the user and run against one local PostgreSQL server.
