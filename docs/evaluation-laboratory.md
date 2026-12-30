# Isolated evaluation laboratory

Phase 4 adds a multi-profile evaluation laboratory. It measures product quality. It does not change scoring weights, semantic matching 2.0, the embedding model, or pooling.

## Databases

| Database | Purpose |
|---|---|
| `jobpilot` | Development / owner-style product data |
| `jobpilot_test` | Existing automated suite |
| `jobpilot_eval` | Evaluation laboratory only |

Resetting `jobpilot_eval` never truncates `jobpilot` or `jobpilot_test`.

## Start and stop

```bash
# Create, migrate, and seed the evaluation database
./scripts/eval-lab.sh start

# Run every synthetic profile against the shared job set
./scripts/eval-lab.sh run

# Export the latest run
./scripts/eval-lab.sh export

# Prove that resetting evaluation leaves the development database unchanged
./scripts/eval-lab.sh prove-isolation

# Drop and recreate only jobpilot_eval
./scripts/eval-lab.sh reset

# Dispose the evaluation engine. Databases stay in place.
./scripts/eval-lab.sh stop
```

The dashboard is the Evaluation view in the web UI. Evaluation API routes live under `/api/v1/evaluation`.

## P0 owner profile

P0 is not part of the synthetic dataset. A later controlled run must read the owner's database without writing to it. This laboratory never invents owner facts.
