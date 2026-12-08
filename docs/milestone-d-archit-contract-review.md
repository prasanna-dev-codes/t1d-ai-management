# Milestone D contract review from Archit’s workstream

The 2026-12-07 owner adoption and D01–D05 govern implementation. The
roadmap amendment and Milestone D proposal remain subject to joint review.
The following records the backend position and synthetic examples for that
review. Values in the examples describe fictional data and contracts.

| Contract | Backend review | Synthetic acceptance example |
| --- | --- | --- |
| Food identity | Agree on stable identifiers and immutable approved revisions. Keep ambiguous candidates available for human resolution. | A local alias matches two recipe identities. Confirmation requires selecting one approved revision. |
| Confirmed meals | Agree on existing Phase 02 writes and complete reviewed V1 nutrient totals. Define a new version before permitting partial confirmation. | A manually entered mixed meal becomes confirmed after its components, portions, and totals pass review. |
| Measured portions | Agree on explicit Decimal mass, method, and uncertainty. | A weighed 125 g portion is accepted. A volume without an approved conversion is marked unavailable. |
| Nutrition references and uncertainty | Agree on publisher, release, item, preparation basis, review and per-nutrient availability. | A confirmed result pins a reference per 100 g. A later withdrawn reference blocks new confirmation while the old revision retains its provenance. |
| Meal revisions | Agree on occurrence, capture, and confirmation times and expected predecessor. | Revision 2 corrects a portion. A conflicting concurrent revision returns 409, and an authorized replay preserves revision 1. |
| CGM file import | Agree on manual Abbott export preview and explicit scoped atomic commit. Device, market, export mapping and file rights need verification. | Overlapping files yield one canonical copy of exact repeats. Conflicting rows require explicit correction. |
| CGM clock and units | Agree on carrying observed clock evidence and original value/unit with versioned normalization. Display 24 hours of readings with the latest measured time. | An ambiguous local time or unsupported unit goes to preview quarantine. A file uploaded now with earlier readings displays its measured time and gaps. |
| Insulin product catalogue | Agree on immutable product revisions with brand, active ingredient, formulation, concentration, presentation, source label and market. | A pen change creates a new product reference for later events. Earlier reported injections keep their original product revision. |
| Planned and actual delivery | Agree on explicitly typed reported, observed, planned, cancelled and basal interval records. | A cancelled plan has no delivered exposure. An actual report stays separately traceable. Unknown amounts remain unavailable. |
| Versioned clinical settings | Agree on effective intervals, knowledge time, review and append-only approval or revocation. | An overlap, a pending revision or a revoked setting is withheld with its status. |
| Activity and sleep | Agree on explicit completion, source and time evidence, with missingness at the event and field level. | A sleep record with unknown end remains partial and is ineligible as a completed interval. |
| Missing context | Agree on typed missingness and validation before feature use. | Missing stress is unknown. A separately recorded zero is a measured or reported value on a named scale. |
| Forecast and simulation envelopes | Agree on separate versioned outputs with reasons, lineage and uncertainty. Phase E serves only a qualified profile. Phase F considers meal-only, correction-only and combined research simulations under a separately reviewed protocol. | An unsupported cadence produces a withheld forecast. An unapproved simulation protocol yields unavailable. |
| Errors and abstention | Agree on shared reason codes and auditable response boundaries. | A stale predecessor returns a conflict, insufficient eligible context returns abstention, and a graph outage returns unavailable. |

Archit can own the expanded Phase 02 backend for manual CGM import, pen events,
and temporal/context processing. Prasanna owns the nutrition and application
interfaces, and both review shared schemas and migration order. Estimate
5–8 working days for an initial synthetic backend slice after agreement on
field meanings and access to representative permitted export formats. Clinical
settings approval, live CGM synchronization, and simulation qualification have
their own dependencies. The estimate covers records and compatibility tests.
