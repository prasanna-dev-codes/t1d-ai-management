# Integrated terminal provenance qualification

## Gate H withdrawal evidence

The adopted [synthetic governance](data-governance.md) requires
persisted consent-control audit evidence and scope-free rejection audits.
The owner's proposed interpretation permits a persisted revocation, a
restorable terminal database and correlated denials as evidence of the
synthetic workflow. It still requires the existing audits.

The consent trigger emits `control_change` in the revocation transaction.
The terminal verifier binds that row to the exact scope, actor, consent
UUID, revision and database time. Forecast export and independent outcome
evaluation use the existing rejection-audit transaction for authenticated
404s. The verifier binds one `rejected` row to each HTTP correlation and
actor, requires scope and resource fields to be empty, checks the database
clock order and rejects any correlated success. There is no new consent
endpoint or audit action. The disposable fixture uses the existing
privileged consent control path.

## Fast preflight and evidence boundary

The fast real-service Chrome fixture freezes one scenario and verifies
governed browser capture, paired forecasts, four actor grants, independent
custody, the early evaluation and activation denials, research reporting,
revocation and subsequent access denials. A dedicated synthetic database
is dumped and restored into a second database. Row counts and full-row
hashes cover 24 tables. A scoped terminal inventory is independently read
from the restore and reconciled against the live database. It includes
canonical, consent, source, report, forecast, receipt, journal and audit
lineage and is retained owner-only. Negative cases cover missing,
duplicated, altered, mismatched and foreign-scope evidence.

The online evaluator uses the committed database clock and requires a
post-commit custody receipt before later observations. Pre-seeding a
claimed future outcome for a freshly issued pair cannot satisfy those
gates. The fast fixture is explicitly pending outcomes and fails a
completed-lifecycle verification. The elapsed code requires all 24
distinct observations, exact outcome revision membership, the evaluated
report digest, six linked journal revisions and rollback. The affirmative
completed lifecycle on this candidate remains an elapsed qualification
item. The previous historical evidence remains sealed.

## Proposed elapsed invocation

**NO-GO at preflight until stable host power is verified and the owner
explicitly authorizes the run.** The Mac reported AC as the power source
while the battery was discharging at 40 percent. The short disposable
Docker preflight and restoration passed. They do not establish uninterrupted
power or service availability for the proposed observation window.

After approval, use the same isolated temporary checkout and locked local
environment as the fast preflight. Supply the final commit and tree from the
reviewed publication, the qualified Node 24 path, Chrome binary and
Playwright driver. Keep any authorized vision artifact paths local.
Supply a writable, owner-only evidence parent outside the checkout.

```sh
set -eu
umask 077
: "${FINAL_SHA:?Supply the verified candidate commit}"
: "${FINAL_TREE:?Supply the verified candidate tree}"
: "${T1D_BROWSER_CHROME:?Use the preflight Chrome binary}"
: "${T1D_BROWSER_DRIVER:?Use the preflight Playwright driver}"
: "${T1D_GATE_H_EVIDENCE_PARENT:?Supply the protected evidence parent}"
test "$(git rev-parse HEAD)" = "$FINAL_SHA"
test "$(git rev-parse 'HEAD^{tree}')" = "$FINAL_TREE"
git diff --quiet HEAD -- . ':(exclude)apps/web/next-env.d.ts'
test "$(node -p 'process.versions.node.split(".")[0]')" = 24
export T1D_BROWSER_WEB="$PWD"
export T1D_BROWSER_MILESTONE_D_PORT=3370
export T1D_ELAPSED_RUN
T1D_ELAPSED_RUN=$(mktemp -d "$T1D_GATE_H_EVIDENCE_PARENT/gate-h-elapsed.XXXXXX")
caffeinate -i .venv/bin/python scripts/run_memory_tests.py \
  -o addopts='' --tb=short -k test_milestone_d_browser \
  > "$T1D_ELAPSED_RUN/run.log" 2>&1
```

The runner verifies both backend and browser source identities, freezes
the same scoped lineage and records 12 seed readings with 24 actual
five-minute observations. The final target is at +120 minutes and the
150-second matching tolerance opens evaluation at +122m30s. Allow about
2h10m including setup, review and restore. At evaluation the latest
reading has about 150 seconds of remaining five-minute freshness, so
monitoring must proceed promptly. The 24-hour expiry remains unchanged.
The current monitor reproduces a later input window within the same run.
It does not require a second independently scored observation window.
