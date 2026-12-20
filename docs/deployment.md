# NEXUS DB + NEXUS Retail Production Deployment Guide

## 1. Production Architecture
- **Frontend (`frontend/`)**: Next.js 16 (App Router, Turbopack) serving both the NEXUS DB Optimization Dashboard (`/`, `/sharding`, `/query`, `/cache`, `/workload`, `/benchmarks`) and NEXUS Retail (`/retail/*`, `/retail/admin/*`).
- **Backend (`nexus_db/api/`)**: FastAPI served by Uvicorn (`nexus_db.api.main:app`), holding a singleton `NexusService` (`app.state.nexus_service`) with shared `QueryRouter`, `CacheManager`, `WorkloadMonitor`, `HotspotDetector`, `OptimizationAdvisor`, `MongoTelemetryStore`, and `RetailAuthService`.
- **PostgreSQL**: Primary relational store hosting `public` reference tables (`branches`, `products`), `nexus_meta` metadata/auth tables (`shard_placement`, `retail_users`), and four logical shard schemas (`shard_1`..`shard_4`).
- **MongoDB**: Optional telemetry sink (`workload_events` collection). If MongoDB is unreachable, FastAPI and Retail continue operating cleanly while incrementing `telemetry_failures`.

## 2. Required Environment Variables
Set these in your deployment environment (never commit `.env` or real secrets):

### Backend (FastAPI)
- `POSTGRES_HOST`: PostgreSQL hostname
- `POSTGRES_PORT`: PostgreSQL port (default `5432`)
- `POSTGRES_DB`: PostgreSQL database name
- `POSTGRES_USER`: PostgreSQL username
- `POSTGRES_PASSWORD`: PostgreSQL password
- `MONGO_URI`: MongoDB connection URI
- `MONGO_DB`: MongoDB database name
- `NUM_SHARDS`: Number of logical shards (`4`)
- `CACHE_CAPACITY`: Max cached query entries
- `CACHE_TTL_SECONDS`: Default cache TTL in seconds
- `AUTH_SECRET_KEY`: Strong random HMAC-SHA256 signing secret for bearer tokens (must be set consistently across restarts)
- `AUTH_TOKEN_TTL_MINUTES`: Bearer token lifetime in minutes
- `RETAIL_ADMIN_CODE`: Invite code required to register an administrator account
- `CORS_ORIGINS`: Comma-separated list of allowed frontend origins (e.g. `https://app.example.com`)

### Frontend (Next.js)
- `NEXT_PUBLIC_API_URL`: Public base URL of the FastAPI backend (e.g. `https://api.example.com`)

## 3. Database Preparation & Migration Steps
1. Ensure PostgreSQL is running and the existing sharded dataset (`shard_1`..`shard_4` and `nexus_meta.shard_placement`) is intact. **Do not** re-run `scripts/generate_data.py` or `scripts/shard_data.py` on an already populated production database.
2. For a brand-new empty database only, initialize base schema with `python scripts/init_db.py`.
3. `nexus_meta.retail_users` is created idempotently on first auth access via `RetailAuthService.ensure_table()`.

## 4. Build & Startup Commands
### Backend (FastAPI)
```bash
python -m uvicorn nexus_db.api.main:app --host 0.0.0.0 --port 8000
```
*(Run a single worker process so the in-memory `CacheManager`, `WorkloadMonitor`, and token revocation registry remain consistent across requests.)*

### Frontend (Next.js)
*(Ensure `NEXT_PUBLIC_API_URL` is exported before `npm run build` so Next.js bakes the production API origin into client bundles.)*
```bash
cd frontend
npm ci
npm run build
npm run start -- -p 3000 -H 0.0.0.0
```

## 5. Health Check Verification
- **Backend health:** `GET /api/health` -> verify `status: "ok"`, `postgres_ok: true`, `active_strategy` is set, and `mongo_ok` reflects telemetry connectivity.
- **Retail status:** `GET /api/retail/status` -> verify `200 OK`.
- **Frontend:** Open `/` (NEXUS DB Overview) and `/retail/login` (NEXUS Retail).
