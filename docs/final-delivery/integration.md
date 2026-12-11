# PR #4 and #5 integration guide

Cycle 2 base: 4a9a73a46b2a2828d4dc791494f5144754026094. PR #4: 146b677fdbc2203ddff17b5574e93eaf06e50693 (tree 72364df204f61e46a97e212c219916dac3bb4c89). Stacked PR #5: 4287e2a2604cdb4f8c810d6b1077f50aec315ff3 (tree 523eb5f316020cc4480753f3ab87132db79a51ff). The previous replay applied all 13 PR #4 commits and matched its tree. Cycle 2 still points at that base.

| Order | Exact range (left excluded) | Disposition |
|---|---|---|
| 1 | 4a9a73a..146b677 | Review and replay in original order. The linked inventory classifies all 118 paths. Preserve protocol freezes before results. |
| 2 | 146b677..4287e2a | Apply only after reviewing #4. Preserve order across dependency updates, frozen protocols, experiment results, instrumentation and workflow wiring. |

Get the exact ordered groups with `git log --reverse --oneline 4a9a73a..146b677` and `git log --reverse --oneline 146b677..4287e2a`. On an isolated integration branch from the base, use `git merge --ff-only 146b677` followed by `git merge --ff-only 4287e2a` only after team approval. On a newer Cycle 2 base, replay the two ranges on an isolated branch and resolve source, tests and locks against that base. Review revisions and role/consent changes before accepting replay. Stop on conflicts rather than overwriting Prasanna's changes.

**Engineering and runtime.** Keep the transitive lock refresh df7c4dc with both locks and validate with locked uv sync and npm ci. Preserve the Phase 08 frontend response handling and its synthetic release regression in 1e75bfa, plus portability fixes d594672, ec6d600 and 3796e44 where relevant. Neither qualified range allocates a migration or changes generated public contracts. Run `uv run --locked python scripts/export_contracts.py --check`. Any generated difference on a newer base needs explicit reconciliation. No source conflict was observed on the pinned baseline. The observed-outcome journal linkage and canonical query limits are open application contracts.

**Offline and optional.** Keep archived forecasting, personalization, memory scoring, study tools, new candidates, and reports offline. 68dc744 protects the exact offline model bytes. Retain it with offline inference. Keep 97fb8f0, 4f6e84a, efdfa11, f9ee364, 41f7d61, 4cda582 and dc904a4 as a service-qualification group when selecting instrumentation. The referenced historical models require separately authorized artifacts and exact hashes from the model cards. Application tests use pinned synthetic artifacts. No explored trend, selective issuance or adaptation candidate belongs in serving configuration. No commit needs exclusion from the offline research branch. Exclude offline-only content and qualification instrumentation from a runtime-only backport.

**Targeted checks.** Run contract generation check, `npm run test:web`, `uv run --locked python -m pytest -q tests/test_phase08_release_qualification.py tests/test_forecast_artifact_verifier.py tests/test_forecast_offline_inference.py`, then run the disposable database and graph workflow if application contracts, persistence, or service tooling changed. On a new base, run the affected suite before requesting review.

**Rollback.** Save the pre-integration SHA. If replay fails, use git cherry-pick --abort or git rebase --abort as appropriate and discard the isolated candidate after inspection. On a published integration branch, revert the integration merge with git revert -m 1 or revert selected commits in reverse order through review. Restore both lockfiles with the reverted code. This handoff introduces no migration rollback.

[PR #4 exact inventory and compatibility analysis](../../phases/research_qualification/advanced/integration/REVIEW.md) · [PR #5 qualification and external gates](../../phases/research_qualification/advanced/README.md)
