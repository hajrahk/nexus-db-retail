# NEXUS DB — Logical Sharding Architecture

## Overview

NEXUS DB simulates a 4-shard distributed database inside a single PostgreSQL instance using four separate schemas (`shard_1`, `shard_2`, `shard_3`, `shard_4`), while keeping the original `public` schema untouched as the source of truth.

```
public (read-only source: 501,184 total rows)
  ├──► shard_1  (branches + products replicated; assigned branch_ids only)
  ├──► shard_2  (branches + products replicated; assigned branch_ids only)
  ├──► shard_3  (branches + products replicated; assigned branch_ids only)
  └──► shard_4  (branches + products replicated; assigned branch_ids only)

nexus_meta (shard_runs, branch_placement)
```

- **Reference tables (`branches`, `products`)**: Replicated completely into every shard so intra-shard foreign keys and local joins work without cross-shard lookups.
- **Sharded tables (`inventory`, `orders`, `order_items`)**: Partitioned by `branch_id`. Every row for a given branch lives on the same shard, and all foreign keys (`inventory -> branches/products`, `orders -> branches`, `order_items -> orders/products`) point strictly to tables within the same shard schema.

## Sharding Algorithms

### 1. Range-Based Sharding (`RangeShardingStrategy`)
Splits `branch_id` `1..50` into balanced, contiguous, non-overlapping intervals using `divmod(total, num_shards)`:
- `shard_1`: `1..13` (13 branches)
- `shard_2`: `14..26` (13 branches)
- `shard_3`: `27..38` (12 branches)
- `shard_4`: `39..50` (12 branches)

**Pros:** Predictable placement, efficient range scans on `branch_id`.  
**Cons:** Skewed or new high-ID branches can create range hotspots.

### 2. Hash-Based Sharding (`HashShardingStrategy`)
Uses deterministic SHA-256 hashing (avoiding Python's randomized `hash()`):
```python
digest = hashlib.sha256(str(branch_id).encode("utf-8")).digest()
bucket = int.from_bytes(digest[:8], "big") % len(shard_names)
```
**Pros:** Deterministic across processes/OSes; spreads branch IDs across shards regardless of ID ordering.  
**Cons:** With only 50 keys, hash modulo can have moderate count variance (e.g. 7 to 15 branches per shard); range queries on `branch_id` cannot prune shards.

## Observed Distribution Results (501,184 source rows)

### Range Sharding
| Table | `public` | `shard_1` | `shard_2` | `shard_3` | `shard_4` |
|---|---:|---:|---:|---:|---:|
| `branches` (replicated) | 50 | 50 | 50 | 50 | 50 |
| `products` (replicated) | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| `inventory` | 50,000 | 13,000 | 13,000 | 12,000 | 12,000 |
| `orders` | 100,000 | 23,298 | 24,600 | 27,609 | 24,493 |
| `order_items` | 350,134 | 81,752 | 86,210 | 96,646 | 85,526 |

### Hash Sharding
| Table | `public` | `shard_1` (15 br) | `shard_2` (7 br) | `shard_3` (14 br) | `shard_4` (14 br) |
|---|---:|---:|---:|---:|---:|
| `branches` (replicated) | 50 | 50 | 50 | 50 | 50 |
| `products` (replicated) | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| `inventory` | 50,000 | 15,000 | 7,000 | 14,000 | 14,000 |
| `orders` | 100,000 | 24,933 | 17,541 | 26,913 | 30,613 |
| `order_items` | 350,134 | 87,111 | 61,494 | 94,213 | 107,316 |

## Execution Commands

```powershell
# Distribute using range sharding (when shards do not exist yet)
.\.venv\Scripts\python.exe -m scripts.shard_data --strategy range

# Rebuild shards using hash sharding (--replace required to overwrite existing shards)
.\.venv\Scripts\python.exe -m scripts.shard_data --strategy hash --replace

# Validate existing shards without modifying data
.\.venv\Scripts\python.exe -m scripts.shard_data --strategy hash --validate-only
```

## Limitations of Logical Sharding on One Server
- All four schemas share the same PostgreSQL CPU, RAM, disk I/O, and buffer pool, so physical resource contention is not isolated as it would be across separate nodes.
- Network latency between coordinator and shards is absent (simulated later in routing/benchmarking).
- Cross-shard queries still execute inside one PostgreSQL instance rather than over independent network connections.
