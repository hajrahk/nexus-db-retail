# NEXUS DB Architecture

## Problem
Single-node databases saturate under growth; static partitioning and caching cannot adapt to skewed, changing workloads.

## Solution Overview
A middleware layer between the application and the databases:

```
Dashboard (Streamlit/Plotly)
        │
   Query Router ──► Cache (LRU/LFU/TTL/Adaptive)
        │
 Shard Manager (range / hash)  ◄── Optimizer (workload classifier, hotspots, explainer)
        │
 ┌──────┴───────┐
PostgreSQL     MongoDB     (logical shards)
        ▲
   Benchmark Engine
```

## Modules (planned)
| Module | Responsibility |
|---|---|
| `database` | Connection handling for PostgreSQL (psycopg 3) and MongoDB (PyMongo) |
| `sharding` | Range/hash strategies, routing, scatter-gather |
| `caching` | LRU, LFU, TTL and adaptive policies behind one interface |
| `optimizer` | Workload classification, hotspot detection, query explanations |
| `benchmarking` | Repeatable workloads, metrics, strategy comparison |
| `ui` | Dashboard pages and charts |
| `data` | Generated sample datasets (Faker) |

## Design Principles
- Small modules with one responsibility; beginner-readable code.
- Configuration only through environment variables (`nexus_db/config.py`).
- Each module testable without a running database where possible.
- Secrets never committed or displayed.

## Roadmap
1. Foundation (done) 2. Data generator 3. Sharding 4. Routing 5. Caching 6. Optimizer 7. Benchmarks 8. Dashboard integration 9. Testing 10. Documentation/demo
