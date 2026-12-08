# Roadmap V2

Adopted planning baseline. The [historical roadmap](roadmap.md) records the original phase names and gates. P0 is reconciliation and prerequisites, P1 is the next dependent engineering slice, and P2 is later qualification. Candidate workstream evidence can be reviewed while earlier phases remain gated. Implementation and progression require explicit approval.

1. **00 Requirements and Architecture · P0 · Prasanna with Archit.** Review Milestone A and resolve source-of-truth, contracts and ownership decisions. Acceptance is agreed V2 scope, recorded ADR decisions and resolving documentation links.
2. **01 Repository and Backend Foundation · P0 · Prasanna.** Retain approved foundation. Acceptance for reintegration is frozen setup, default-deny health/auth route regression and supported macOS/Linux CI evidence.
3. **02 Data Engineering and Database · P0 · Archit and Prasanna.** After 00/01, review additive import, catalogue, pen/context and profile revisions. Land synthetic first. Acceptance is disposable upgrade/recovery, atomic/idempotent imports, isolation/consent/revocation and knowledge-time regressions, with V1 clients retained.
4. **03 Food Vision Intelligence · P0 · Prasanna.** Against the delivered Phase 02 synthetic baseline, inventory preserved pilot and request Khana run evidence plus rights. Acceptance is locked grouped evaluation, uncertainty/challenges, reviewed model/export integrity and scoped inference. Record separately scoped deferrals for unsupported tasks.
5. **04 Portion and Nutrition Estimation · P1 · Prasanna.** With separate Phase 04 authorization and approved references/measurement protocol, build manual confirmation against explicit portions and versioned sources. Image-assisted claims depend on Phase 03. Acceptance is held-out nutrient errors and revision, missingness and authorization checks.
6. **05 Personalized Memory and RAG · P1 · Archit.** After 02/04 for integrated workflows, qualify branch retrieval and invalidation. Acceptance is zero foreign/late leakage regressions, real-store recovery, independent relevance and latency against structured baseline.
7. **06 Glucose Forecasting · P1 · Archit.** After 02, qualify CGM-only and context profiles; 05 gates retrieval-enabled profiles. Acceptance is four-horizon baseline comparisons, native cadence and gap rules, calibrated intervals, artifact qualification and scoped abstention checks.
8. **07 Personalization and Hybrid Modeling · P2 · Archit.** After 05/06, evaluate locked adaptation, meal-response and cold/warm behavior. Acceptance is held-out person/time results, subgroup and availability analysis and fallback for sparse/ineligible history. Physiology extensions require separate review.
9. **08 Safety and Clinical Simulation · P2 · Archit with Prasanna and independent clinician.** After 06/07, close cross-tier hazard evidence. Acceptance is real-store and UI failure/revocation/audit regression plus recorded qualified protocol decision. A simulation deferral requires explicit review.
10. **09 Frontend and Human Oversight · P2 · Prasanna.** Qualify basic onboarding, capture and confirmation against stable scoped Phase 02/04 contracts as applicable. Gate advanced views on the capability they expose. Acceptance is accessible synthetic end-to-end flows and clear scope, units, provenance and abstention without bypass.
11. **10 Integration and Deployment · P2 · Prasanna, Archit reviewing.** After 09, validate integrated synthetic workload, recovery, least privilege and privacy. Acceptance is reviewed operating evidence and separately approved settings for any deployment.
12. **11 Evaluation and Research · P2 · Archit and Prasanna.** After frozen artifacts and integrated evidence, publish a reproducible research dossier subject to study permissions. Acceptance is independent review of cohort/splits, metrics, uncertainty, negative results, subgroup limitations and scope of claims.

## Independent release gates

- **Food recognition (03).** Approved rights, grouped held-out results, uncertainty and reviewed artifact parity. Dataset-independent work uses the existing synthetic baseline.
- **Portion estimation (04).** Authorized measured reference protocol and held-out portion error. Image-assisted use also requires Phase 03 evidence.
- **Nutrition confirmation (04/09).** Typed measured/manual workflow, versioned references, aggregate and authorization checks; independent of forecasting and simulation.
- **Historical retrieval (05).** Synthetic integration first; broader use requires independent relevance, leakage and service qualification.
- **Glucose forecasting (06).** Authorized cohort, supported cadence, four-horizon benchmarks, intervals, abstention and artifact qualification.
- **Personalization (07).** Locked cold/warm comparison and subgroup/missingness evidence.
- **Investigational insulin action (07/08).** Separate protocol, reviewed inputs, uncertainty and qualified review.
- **Clinical simulation (08).** Deferred pending independent qualified protocol approval and restricted execution gates.

The critical integration path is owner approval → protected recovery verification → synthetic Phase 05 acceptance. Authorized Phase 03 work, separately authorized manual Phase 04 and basic Phase 09 design can advance on their own prerequisites. These dependencies do not grant phase progression.

[Owner adoption, 2026-12-07](decisions/v2-owner-adoption-2026-12-07.md)
