# Integrated artifact inventory

- The tracked synthetic forecast bundle is
  `apps/api/src/t1d_api/synthetic_forecast/artifacts/synthetic-bb37755674b5bf201c7013cc71328bbc92e0b26d28bccc79385d36d8ea67c800.json`.
  Its SHA-256 is encoded in the filename and pinned in the loader.
  It supports governed synthetic five-minute workflow tests only.
- The repository contains authored synthetic memory and evaluation data
  and aggregate offline research reports. Experimental retrospective
  artifact versions and reproduction inputs are described in the
  [independent inventory](pre-release-audit/artifacts.md).
- The authorized local 80-class food ONNX candidate directory includes
  the pinned candidate manifest, model, mapping and authored or authorized
  qualification evidence. It must be supplied by the artifact custodian.
  See the [Phase 03 record](phase-03-review.md). Candidate assets and local
  evidence have separate redistribution restrictions.
- Tracked application dependencies are fixed by `uv.lock` and
  `package-lock.json`. Python optional offline tools follow the pinned
  CI command in `.github/workflows/independent-research.yml`.

See the [engineering closure qualification](final-engineering-closure.md) for the
latest evidence scope and open acceptance gates.
