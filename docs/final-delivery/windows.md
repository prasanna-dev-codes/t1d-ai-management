# Remaining Windows qualification

Use Python 3.12, uv 0.13.6, Node 24, Chrome and an approved Playwright installation. Use an isolated checkout and Docker with a running Linux-container engine. The runners use the TimescaleDB image pinned below (including pgvector checks) and Neo4j 5.26.0-community. They create ephemeral containers and scoped databases.

```powershell
uv sync --locked --all-packages
npm ci
docker info
docker pull timescale/timescaledb:2.29.0-pg17-oss@sha256:1a34ea7d1472a57a8d6384a492ffece6d20e4079e81b765833675077cf98b207
docker pull neo4j:5.26.0-community
uv run --locked python scripts/run_memory_tests.py phases/research_qualification/advanced/system/service_recovery.py
uv run --locked python -m pytest -q tests/test_vision_core.py -k artifact_symlink
```

Expect migrations, scoped authorization, capture, replay, and recovery cases to pass. Hosted reference was 103 passes and three optional skips. Symlink check should pass under an account with existing symbolic-link privilege. An OS owner must approve any permissions change.

The previous automatic approval review blocked the local web-server launch. Once the owner approves the test server, run `npm run build` then `npm run start --workspace @t1d/web -- --hostname 127.0.0.1 --port 3000` in the approved terminal. From a second terminal:

```powershell
$env:T1D_PHASE08_ORIGIN='http://127.0.0.1:3000'
$env:T1D_PHASE08_DRIVER='C:/approved/playwright/module'
$env:T1D_PHASE08_CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
uv run --locked python -m pytest -q tests/test_phase08_release_qualification.py -k browser
```

Use the actual installed paths. Expect one passing browser case with other cases deselected.

For genuine food-model qualification obtain the authorized candidate directory with candidate.json and its verified model assets, expected manifest pin and an approved research JPEG. The current browser fixture requires its isolated web copy under /private/tmp, so use a compatible approved host or have Prasanna port that fixture before claiming Windows coverage. There, set T1D_BROWSER_DRIVER, T1D_BROWSER_CHROME, T1D_BROWSER_WEB, T1D_CANDIDATE_TEST_BUNDLE and T1D_CANDIDATE_RESEARCH_JPEG, then run `uv run --locked python scripts/run_database_tests.py -k browser_candidate`. Confirm the candidate browser test runs without skipping. The synthetic ONNX and worker cases already passed and do not substitute for the genuine model result.

The 404-pass combined Windows suite, 40 web tests, lint, typecheck and build are already recorded. Repeat targeted checks after relevant code or environment changes. [Exact qualification and environmental blockers](../../phases/research_qualification/advanced/system/README.md)
