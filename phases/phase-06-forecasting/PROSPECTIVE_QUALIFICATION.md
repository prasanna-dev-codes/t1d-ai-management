# Phase 06 prospective CGM qualification

The evaluator checks a frozen CGM-only forecast against later observations
from a scheduled shadow study. The study can exercise real timing when
approved. The clinical application remains a separate release decision.
The evaluator has no API route, returns aggregate evidence, and always
reports `clinical_use_authorized: false`.

## Evidence workflow

1. Approve the intended device/export pathway, enrolled groups, study window,
   candidate model and statistical plan with the study lead and relevant
   qualified reviewers. Prespecify minimum study size, matches per person,
   issuance and matching requirements, and comparison widths. The checker
   enforces the existing Phase 06 engineering criteria of 90% coverage,
   width at most 125% of the frozen reference and point MAE below carrying
   forward the last value at all four horizons. Its built-in minimum of five
   participants is an engineering floor. Study power, population
   representativeness and clinical criteria require separate review.
2. Seal the protocol digest before the first opportunity. Record one
   forecast or an explicit abstention for each scheduled opportunity in the
   authorized workspace. Write an independent receipt at the time of
   commit, and retain the receipt log under study custody. The data
   producer must obtain authoritative input availability from the
   committed capture. A sensor or export timestamp alone cannot establish
   when the service knew that reading.
3. Export the forecast log, separately controlled receipt log, and approved
   pseudonymous sensor revisions. Give the reviewer the independently
   held protocol and receipt-log SHA-256 values. Recheck study approval and
   current consent and source authorization before exporting evidence.
4. After the review cutoff, score the export locally and send only the
   aggregate report through the approved review channel. Keep the forecast,
   sensor and receipt input files within governed study storage.

## Export contract

The Pydantic types in `t1d_forecasting.prospective` define the export.
Use timezone-aware ISO 8601 clocks and stable pseudonymous participant UUIDs.
Each study group pins one sensor source and source version. Record both
measurement time and verified committed availability for every CGM revision,
along with explicit unit, sensor status and quality. Keep all revisions visible
to the governed reviewer. Inputs must point to the exact latest accepted
revisions at the attempt's input cutoff and preserve the required recent
consecutive readings. The evaluation refuses missing, invalid, stale or
foreign inputs and binds the exact normalized input values inside the
forecast receipt. Labels come from the latest eligible observation at each
exact horizon, as known by the prespecified review cutoff.

A forecast receipt uses `Attempt.digest()` over the normalized attempt,
including the `sensor_snapshot_digest()` of its input rows. The attempt
keeps explicit target timestamps and all four horizons. Issuance must occur
before the first target and within the pinned timing budget. The evaluator
checks both report hashes and the per-attempt audit digest. The reviewer
must establish receipt custody, availability timestamps, source provenance,
and isolation from training independently of these consistency checks.

The checker reports patient-balanced metrics by group, including coverage,
relative width, point MAE, persistence MAE, RMSE, and issuance and matched
fractions. Missing attempts and invalid receipts fail audit integrity.
Abstentions and missing labels count toward evidence availability. Groups
and horizons report separate gate results so that a passing average cannot
hide a failing device group or horizon.

This pathway scores CGM-only forecasts. Reliable pen inputs for a separate
context-enabled qualification require records of actual delivery with the
exact injection timestamp, when the service received the record, and an
explicit basal or bolus role. A future use of active insulin requires an
independent reference and a separately reviewed study protocol. Keep
patients' records out of source control and this chat.

## Run the evaluator

From the repository root with the locked project environment active, set
`PYTHONPATH` to `phases/phase-06-forecasting/src` before invoking the CLI
(`export PYTHONPATH=phases/phase-06-forecasting/src` in POSIX shells or
`$env:PYTHONPATH = "phases/phase-06-forecasting/src"` in PowerShell).

```text
python -m t1d_forecasting.prospective_cli --protocol protocol.json --protocol-sha256 PROTOCOL_DIGEST --forecasts forecasts.json --receipts receipts.json --receipts-sha256 INDEPENDENT_RECEIPT_LOG_DIGEST --observations observations.json --output report.json
```

Exit code 0 indicates the aggregate engineering gates passed. Code 1 indicates
a scored report with a failing gate. Code 2 indicates a rejected export or
a file error. Synthetic passes verify engineering behavior. They cannot
establish that a model is suitable for clinical use. A study can use a passing
research report as one item of evidence in its independent review.

[IMDRF Good Machine Learning Practice guiding principles](https://www.imdrf.org/documents/good-machine-learning-practice-medical-device-development-guiding-principles)

## Application integration boundary

Evaluator source and synthetic fixtures originate from Archit Malpure's
`e2b74c808c06dd36abe9b3c12de9a5866a32707c`. The application workstream
imports only the offline evaluator, its required Pydantic contracts, and tests.
It does not install another model or change migrations, serving, or journal state.

Scoring checks consistency and externally pinned hashes. The model digest
identifies the submitted model claim, while output reproduction requires
independent artifact execution. Committed availability is an export assertion
until an authorized canonical exporter and independent custody establish it.
Both limitations appear explicitly in the aggregate report. Nominal targets
remain anchored to the scheduled opportunity. Minimum lead time from receipt
shows how actual receipt latency shortens those horizons. Accuracy metrics only
describe matched rows; missingness gates remain separate and cannot establish
that the matched rows are representative.
