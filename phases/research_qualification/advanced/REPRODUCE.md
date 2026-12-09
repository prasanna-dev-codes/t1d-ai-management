# Reproduce the research qualification

The recovery ZIP contains a self-contained Git bundle, exact commit and tree in manifest.json, SHA256SUMS, aggregate reports, anonymized synthetic reviewer forms, supplementary reader **source code** and the verification records. Only give reviewers their own envelope. Use a new local folder for each reproduction. Model training and individual-level caches stay in an authorized private workspace. All release tests on fictional inputs can be run without those files.

## Clean checkout

From the extracted ZIP, run these commands with Git installed. SHA256SUMS uses standard sha256sum format. On Windows, Get-FileHash with SHA256 can independently verify a chosen file or the outer archive.

```sh
git clone --branch workstream/archit-v2-advanced-qualification research.bundle restored
cd restored
git bundle verify ../research.bundle
git fsck --full
git rev-parse HEAD 'HEAD^{tree}'
```

Use Python 3.12, uv 0.13.6 and Node 24. Restore the committed uv.lock and package-lock.json. The expressions below use a POSIX shell. On Windows use the platform path separator when setting PYTHONPATH. Executing from the repository root ensures scripts and application contracts resolve against the same commit. Set OUT to a new writable directory outside this checkout.

```sh
uv sync --locked --all-packages
npm ci
export PYTHONPATH="$PWD/apps/api/src:$PWD/services/vision/src:$PWD/phases/phase-05-memory/src:$PWD/phases/phase-06-forecasting/src:$PWD/phases/phase-07-personalization:$PWD/phases/phase-08-safety:$PWD/phases/research_qualification/memory"
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync mypy
uv run --locked --no-sync python scripts/export_contracts.py --check
uv run --locked --with scikit-learn==1.9.1 --with scipy==1.18.1 --with xgboost==3.4.1 python -m pytest -q --ignore=tests/integration tests phases/phase-05-memory/tests phases/phase-06-forecasting/tests phases/phase-07-personalization/tests phases/phase-08-safety/tests phases/research_qualification
npm run lint && npm run typecheck && npm run test:web && npm run build
```

## Distributable demonstrations

Use the synced interpreter via uv. Benchmark timings depend on processor, filesystem and runner load. A fresh output path avoids mixing runs. The expected acceptance data and method identities are linked in the [report](README.md).

```sh
Q=phases/research_qualification/advanced
uv run --locked python "$Q/personalization/monitor_scenarios.py" "$OUT/scenarios.json"
uv run --locked python "$Q/memory/memory_robustness.py" "$OUT/robustness.json"
uv run --locked python "$Q/memory/review_packets.py" prepare "$OUT/reviewer-envelopes"
uv run --locked --with psutil==7.2.2 python "$Q/system/history_scaling.py" "$OUT/history-scaling.json"
for cadence in 5 15; do
  pin=$(uv run --locked python "$Q/study/shadow_trial.py" generate "$OUT/shadow-$cadence" --cadence "$cadence" --disrupted --withdraw-last)
  uv run --locked python "$Q/study/shadow_trial.py" review "$OUT/shadow-$cadence" --pin "$pin" --output "$OUT/report-$cadence.json"
done
uv run --locked --with matplotlib==3.11.2 python "$Q/paper/figure.py"
uv run --locked --with matplotlib==3.11.2 python "$Q/paper/runtime_figure.py" "$Q/system/results/scaling-windows.json" "$OUT/history-scaling.png"
```

Expected observations include 40 nonempty results out of 48 held-out retrieval queries and 16 issued opportunities after four withdrawals on each disrupted cadence. The dry run uses fabricated people and independent synthetic receipt files. For the full persistent-service suite, install Docker with disposable Linux containers on an authorized machine. The service runner creates its own scoped database, graph and runtime roles.

```sh
PYTHONPATH="$PWD/$Q/system:$PYTHONPATH" T1D_SERVICE_BENCHMARK="$OUT/service-performance.json" uv run --locked python scripts/run_memory_tests.py -p service_metrics --tb=short phases/research_qualification/advanced/system/service_recovery.py
```

## Reproduction with governed inputs

Ask each originating custodian for the applicable research release and rights. [OhioT1DM](https://pmc.ncbi.nlm.nih.gov/articles/PMC7881904/) has an institutional request procedure. [Bristol](https://data.bris.ac.uk/data/en_GB/dataset/33z5jc8fa6tob21ptrugzqog08), [D1NAMO](https://zenodo.org/records/1421616), [Shanghai](https://www.nature.com/articles/s41597-023-01940-7) and [Manchester](https://zenodo.org/records/15806142) provide originating records. For AZT1D, PhysioCGM, Dutch and T1GDUJA use the exact release and approved path from the project custodian. Compare file identities with the model inventory and aggregate output. A dataset name, file digest or third-party copy does not establish permission. The five-minute pipeline requires the original input layouts, including the AZT inner original archive. Do not substitute a time zone based on cadence.

The commands below show the historical training dependency order for the five-minute research pipeline. Use its pinned research environment with scikit-learn 1.9.1, XGBoost 3.4.1 and SciPy 1.18.1. Set OHIO, AZT and PHYSIO to approved source paths, and choose unused output directories. Training produces a new local artifact series. The reported advanced experiments evaluated the previously frozen artifacts with the hashes in the [model card](../forecast/MODEL_CARD.md).

```sh
python scripts/train_multidataset_forecasting.py --ohio "$OHIO" --azt "$AZT" --physiocgm "$PHYSIO" --context-availability event-time-replay --output "$OUT/baseline"
python scripts/evaluate_forecast_history.py --ohio "$OHIO" --azt "$AZT" --physiocgm "$PHYSIO" --baseline "$OUT/baseline" --context-availability event-time-replay --output "$OUT/history"
python scripts/evaluate_forecast_analogues.py --ohio "$OHIO" --azt "$AZT" --physiocgm "$PHYSIO" --history "$OUT/history" --context-availability event-time-replay --output "$OUT/analogues"
```

For exact evidence reproduction, follow the four commands in [forecast reproduction](forecast/README.md) from that subdirectory. Set READERS to the ZIP's replay-readers directory. These reconstruct native and development-partition inputs, compute reliability and selectively publish aggregates. Then use [personalization reproduction](personalization/README.md) for the Manchester and Bristol matched cohorts. Per-participant caches and trained weights must remain with the custodian. The [PR #4 reproduction guide](../README.md) describes the original four-cohort comparison and complete artifact inventory. [Manuscript](paper/MANUSCRIPT.md) and [study registration](study/ANALYSIS_PLAN.md) explain the interpretation limits.
