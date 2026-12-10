# Integrated synthetic demonstration

Use the [long and short demonstration scripts](final-delivery/demonstration.md)
and the [existing real-service setup](cycle2-engineering-closure.md).
To exercise the live synthetic application in disposable services, configure
`T1D_BROWSER_WEB`, `T1D_BROWSER_DRIVER` (the full Playwright Core
`index.mjs` path), `T1D_BROWSER_CHROME`, and the authorized optional
candidate artifact paths, then run:

```sh
uv run --frozen --no-sync python scripts/run_memory_tests.py -k milestone_d_browser
```

The runner provisions the synthetic scope and starts a test-only API and
Next application. Expect CGM preview and committed data, manual correction
to food identity, measured portion and nutrient confirmation, memory replay,
forecast replay, distinct receipt custody and protected access denial
after withdrawal. Candidate vision requires approved local artifacts.
The measured meal path remains available without vision. Review unresolved
model and protocol limitations before making a presentation claim.

Use the archived elapsed run if demonstrating completed outcome evaluation,
approval, reproduction monitoring and rollback. Label it as historical
evidence from its exact tested commit. The fast browser demonstration
denies review before the committed outcome window closes.

See the [engineering closure qualification](final-engineering-closure.md) for the
latest evidence scope and open acceptance gates.
