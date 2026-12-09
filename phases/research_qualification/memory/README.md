# Memory relevance qualification

**Offline research candidate:** `observed-context-v1` warrants independent review for context-matched retrieval. The frozen application profiles remain unchanged. The candidate’s advantage depended on the relevance question.

## Synthetic experiment

The predeclared [protocol](protocol.md) was committed at `806475b` before evaluation. The generator creates 396 fictional meal anchors across 12 people. Portion sizes, food aliases, macronutrients, pen records and activities vary. Each person has regular and overlapping meals, corrections submitted later, glucose gaps, conflicting readings and otherwise similar meals with different subsequent glucose responses. The production episode builder excludes immature, conflicting and incomplete histories. The shared typed evidence selector resolves only the synthetic approved source and product version for that meal context. Planned or unquantified injections contribute no observed quantity. Partial intervals and late reports contribute no complete, known observation.

Four development participants contributed 24 queries. Eight separate held-out participants contributed 48 queries and 688 candidate-query pairs. The target is agreement on synthetic meal composition, portion class and generator day-context class. Four held-out queries with history had no primary match, and eight had no history. All 48 are included in the metrics. Only premeal observations enter the offline candidates; subsequent glucose measurements qualify the historical episode and are withheld from similarity scores. Timing ties cannot encode glucose response in this corpus because each participant’s anchors have distinct timestamps.

| Profile | Precision@3 | Recall@3 | nDCG@3 | MRR@3 | Nutrition-only target nDCG@3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen structured | .340 | .501 | .469 | .497 | .812 |
| Frozen vector | .271 | .393 | .373 | .427 | .681 |
| Frozen hybrid | .271 | .393 | .373 | .427 | .681 |
| Food and nutrition | .285 | .421 | .391 | .444 | .713 |
| Observed context | .410 | .571 | .585 | .625 | .590 |
| Missingness aware | .319 | .480 | .460 | .545 | .509 |
| Recency | .292 | .447 | .434 | .521 | .477 |

For the observed-context candidate, the primary nDCG@3 gain over structured was .116 (paired participant bootstrap 95% interval .035–.201). Six of eight held-out participants improved. With all three query context fields known (22 queries), nDCG was .673 versus .533. With missing context (26 queries) it was .511 versus .415. The same candidate was strongest on the development primary target (.539 versus .446 structured). Structured ranked highest on the secondary composition/portion target. The context dimensions correlate intentionally in this generator. These results do not establish independent physiological relevance or a forecasting benefit.

All profiles returned a result for 40/48 queries (83.3%) and abstained on the eight empty histories (16.7%). No returned list contained duplicate episodes. The linked [aggregate results](synthetic-results.json) include per-participant differences, both targets, median and nearest-rank p95 latency. This timer measures Python ranking after episode assembly. The frozen profiles construct Evidence responses; the new candidates return ranked identifiers. Timing excludes projection updates, network, API authorization and audit. The vector uses deterministic 64-bin food hashing, and the graph scorer mirrors exact food-set overlap locally. This benchmark measures neither approximate index recall nor Neo4j latency, authorization, freshness or recovery. See the [existing full-service tests](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48143626344) for evidence on those components.

## Reproduce

From the repository root, use the project's pinned Python 3.12 development environment. In PowerShell:

```powershell
$env:PYTHONPATH = 'apps/api/src;phases/phase-05-memory/src;phases/research_qualification/memory'
python phases/research_qualification/memory/evaluate_memory.py results.json
python phases/research_qualification/memory/review.py prepare review-packet
python -m pytest -q phases/research_qualification/memory phases/phase-05-memory/tests tests/test_memory_extension_evidence.py
```

On Linux use colons between the PYTHONPATH directories. The experiment uses only repo dependencies and fictional histories. The held-out manifest digest is `c378c523a0362c99c41f3dfaba8720361e97b0e5973f6f5588c2325de6b48c82`. Machine-specific latency can vary.

The reviewer packet freezes four synthetic held-out queries and all 28 of their eligible pairs. Give reviewers only their individual shuffled template, cards, response schema and instructions from the reviewers folder. The coordinator retains the rank mapping. Do not provide the code, target labels or result tables during the blinded exercise. The candidate cards digest is `16d38ccfd95f5a591e3a0dcd99402c5430465fa7687a3ac820f4aa6980319595`. After two distinct independent reviewers complete their sheets, compare them:

```
python phases/research_qualification/memory/review.py compare first.json second.json agreement.json
python phases/research_qualification/memory/review.py compare first.json second.json final.json --adjudication disputed-pairs.json
```

Adjudication covers exactly the identified disagreements. The evaluator reports raw agreement in four domains and scores profiles only on complete independently judged pools. The supplied sheets are blank. No human judgments have been obtained for this exercise.

## Research model card

| Item | Description |
| --- | --- |
| Intended use | Offline comparison of same-participant historical meals on approved synthetic records |
| Version and dependencies | observed-context-v1 in evaluate_memory.py, Phase 05 episode builder, canonical typed-evidence selector, deterministic Python arithmetic |
| Inputs | Study/patient-scoped completed episodes, confirmed foods, macronutrients, available actual pen quantity, activity category and complete sleep duration |
| Outputs | Ordered identifiers of up to three earlier episodes and aggregate evaluation metrics |
| Missingness | Compare mutually observed context fields; when none overlap use only food/nutrition. Never impute actual insulin from intent |
| Training | Fixed equal feature blocks, no training weights, no external artifacts or patient datasets |
| Limitations and decision | Restricted synthetic class definitions, small participant count, designed context correlations, weak food semantics, no independent judgments. Keep as a versioned offline candidate. Human relevance, generalization and clinical value remain unestablished |
