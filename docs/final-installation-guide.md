# Integrated candidate installation

Use an isolated checkout, Python 3.12, uv 0.13.6, Node 24 and Docker with
Linux containers. On macOS/Linux use your shell and on Windows PowerShell.
The data tests require disposable services and authored fixtures.

```sh
uv sync --frozen --all-packages
npm ci
uv run --frozen --no-sync alembic heads
uv run --frozen --no-sync python scripts/export_contracts.py --check
uv run --frozen --no-sync python scripts/run_memory_tests.py
npm run lint
npm run typecheck
npm run test:web
npm run build
```

The expected single migration head is `0010_synthetic_forecast_receipts`.
Use the [local startup guide](local-development.md) for the API health
check and separate web process. The disposable browser harness provides
synthetic scoped auth and test-only flags without enabling them in an
ordinary application startup. See [Windows steps](final-delivery/windows.md),
using a strict descendant of the platform's native temporary directory
for the browser checkout. The current path guard no longer requires a
POSIX-only path. Actual Windows browser qualification is still open.

See the [engineering closure qualification](final-engineering-closure.md) for the
latest evidence scope and open acceptance gates.
