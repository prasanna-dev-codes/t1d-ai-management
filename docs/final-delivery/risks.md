# Integration risk register

Academic means the synthetic project demonstration and paper. Research activation means a governed study with real observations. Clinical use includes alerts or treatment recommendations. Conditional means the risk blocks the affected claim or workflow.

| Risk / severity | Evidence and mitigation | Owner | Academic | Research activation | Clinical |
|---|---|---|---|---|---|
| PR #4/#5 integration / High | Exact baseline replay passed. Review newer contracts, apply dependency order and verify targeted suites. [Integration](integration.md) | Prasanna, Archit reviews | Conditional | Yes | Yes |
| History scaling / High | Full capture fails over short multiweek histories. Adopt bounded queries and incremental projections. [Capacity](history-capacity.md) | Prasanna | Conditional | Yes for long histories | Yes |
| Forecast reliability / Critical | Two-hour low-run failure and weak interval coverage. Retain offline profiles and validate independently. [Results](research-results.md) | Archit and study lead | No | Conditional on protocol | Yes |
| Personalization / High | Some participants deteriorated. Keep locked profiles offline, require paired evaluation and approval before changes. [Results](research-results.md) | Archit | No | Conditional | Yes |
| Artifact availability / High | Genuine food model/photo and governed model assets require authorized access. Use synthetic/manual workflows where appropriate. [Windows](windows.md) | Prasanna and artifact custodian | Conditional for image claims | Conditional | Yes for affected features |
| Meal relevance / Medium | Prepared blinded packets lack judgments. Recruit independent reviewers and publish agreement. [Review](human-review.md) | Archit and coordinator | Conditional for human relevance claims | Conditional | Conditional |
| Windows / Medium | Docker, symlinks and fresh Chrome remain open. Use hosted evidence for documented scope and run remaining local checks. [Windows](windows.md) | Prasanna and machine owner | Conditional | Conditional on deployment | Conditional |
| Prospective validation / High | Synthetic rehearsal only. Obtain independent custody, approvals and prospective matched outcomes. [Study plan](../../phases/research_qualification/advanced/study/ANALYSIS_PLAN.md) | Study lead and Archit | No | Yes | Yes |
| Clinical restrictions / Critical | Current candidate remains research scoped. Keep numerical treatment and real alerts gated pending independent clinical qualification. [Acceptance](../cycle2-evidence-acceptance.md) | Clinical and governance leads | No | Conditional on approvals | Yes |
| Demonstration dependencies / Medium | Local services, model and browser may be unavailable. Rehearse synthetic workflow, prepare archived visuals and use manual food confirmation if needed. [Runbook](demonstration.md) | Both | Conditional | No | Outside demo scope |
