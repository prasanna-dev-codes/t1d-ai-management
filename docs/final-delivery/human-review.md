# Independent meal-relevance review

Select two reviewers with appropriate nutrition or diabetes research expertise and no prior exposure to the candidate rankings. Ask them to attest independent completion and disclose conflicts. Assign distinct aliases. A separate coordinator stores the alias mapping, frozen cards and hashes.

Send each reviewer only their own existing Phase05-Blinded-Reviewer ZIP from the checked recovery handoff. Use separate private channels. Keep method names, rank maps, authors’ results, repository links and the other packet with the coordinator. Each reviewer returns the completed responses.json privately. Require a rating and rationale for each pair and preserve the original file and digest before exposing disagreements.

Run the existing comparison from the repository root using the environment in the qualification guide:

```sh
python phases/research_qualification/advanced/memory/review_packets.py compare first.json second.json agreement.json
python phases/research_qualification/advanced/memory/review_packets.py compare first.json second.json final.json --adjudication disputed.json
```

A third independent reviewer adjudicates exactly the disputed pairs using the source cards and rubric while blinded to methods. Keep insufficient-evidence labels visible. Report raw agreement and nominal Cohen’s κ separately for food, nutrition, context and overall usefulness. A constant rating distribution can yield undefined κ. Preserve pre-adjudication agreement alongside final complete-query retrieval scores. Report denominators and missing labels in the paper, and distinguish independent ratings on fictional cases from synthetic target metrics. Judgments are pending.

[Existing reviewer procedure and validator](../../phases/research_qualification/advanced/memory/README.md) · [Environment](../../phases/research_qualification/advanced/REPRODUCE.md)
