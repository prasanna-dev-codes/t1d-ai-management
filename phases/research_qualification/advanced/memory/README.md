# Robustness of historical meal retrieval

Removing approved context reduced the contextual ranker's mean nDCG@3 from .585 to .391 on the frozen fixture target. It still returned evidence on 40 of 48 held-out queries. Reporting retrieval coverage alone would hide the relevance loss. The eight empty-history queries abstained under every perturbation. None of the returned lists contained a duplicate.

| Contextual ranking perturbation | Mean nDCG@3 | Identical ordered top three (all 48) | Mean top-three set Jaccard (40 nonempty) |
| --- | ---: | ---: | ---: |
| Original | .585 | 48 | 1.000 |
| Hide the query's delivery and sleep observations | .505 | 24 | .723 |
| Hide all three observed context fields in both query and history | .391 | 10 | .505 |
| Withdraw approval for the shared synthetic extension source | .391 | 10 | .505 |
| Replace the query food identity with a previously unseen label | .689 | 16 | .515 |
| Add an approved stress field outside the ranker's three supported context fields | .585 | 48 | 1.000 |

The structured profile gave .469 on all these perturbations. Its rankings remained identical on this fixture, which has repeated meals, similar nutrients and deterministic tie-breaking. The contextual ranker's gain with an unseen food label reflects the authored target: foods with matching hidden family can have different visible labels. It provides no basis for deleting food identity in an application. The withdrawn-source scenario retains all canonical meals and CGM while current authorization of one separate context source changes. It runs the shared extension eligibility function. Database consent/source locking is tested independently by the service suite. The stress scenario verifies that an extra typed observation cannot silently become a sleep or activity feature.

**Records and projections.** On one Windows process the 512-episode history contained 13,313 fictional events. Episode construction took roughly 401 ms and structured ranking took a median 7.4 ms across 12 queries alternating forward and reverse candidate order. All repetitions returned the same top three. The [machine-readable table](results/robustness.json) includes 32- and 128-episode runs. These are in-memory timings with shared canonical assembly and ranking code. The database, network, authentication and audit are outside this timer. A separate test exercised the application’s canonical-to-projection comparison with a fixture-backed projection read. Ten eligible anchors became nine while an old corrected episode was still projected. Rebuilding restored the corrected revision only. An identical repeated canonical row yielded the same membership, and conflicting measured glucose suppressed its episode.

## Blinded reviewer workflow

The frozen packet uses four fictional query cases and 28 candidate pairs. Each reviewer receives one ZIP containing randomized blank responses, cards, schema and instructions. No rank mapping, method label, target label, other reviewer's sheet or coordinator code is included. The card digest is `16d38ccfd95f5a591e3a0dcd99402c5430465fa7687a3ac820f4aa6980319595`. Independent judgments are pending.

1. A coordinator runs `review_packets.py prepare OUTPUT_DIRECTORY` once. Distribute only each reviewer's own ZIP through separate channels. Keep the comparison code, repository link, mappings and aggregate scores with the coordinator. Since the project code is public, screen reviewers for prior exposure and ask them to attest independent completion without consulting project results.
2. Each reviewer returns `responses.json` independently to the coordinator. Retain the original submission and its digest before sharing disagreements. An alias alone cannot verify identity or independence.
3. Run `review_packets.py compare FIRST.json SECOND.json AGREEMENT.json`. The frozen validator checks two distinct nonempty aliases, matching corpus, complete unique pair membership, valid domain judgments and nonblank rationales. The summary adds nominal Cohen's κ and raw agreement separately for food, nutrition, context and overall usefulness. A constant marginal can make κ undefined; the JSON then stores null.
4. Send unresolved pairs to a third independent adjudicator. Use the same command with `--adjudication DISPUTED.json`. The adjudicator must cover exactly the disputed pairs, using a distinct identity. Insufficient evidence remains explicit. Report the unadjudicated agreement alongside complete-query retrieval scores.

Use the repository's Python dependencies and add the existing `phases/research_qualification/memory`, `apps/api/src` and `phases/phase-05-memory/src` to `PYTHONPATH` for standalone execution. Run `python memory_robustness.py NEW_RESULTS.json` to repeat. Seeded synthetic relevance never replaces the independent review.
