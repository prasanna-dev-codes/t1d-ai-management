# Owner decision — V2 adoption

**Date:** 2026-12-07  
**Authority:** Explicit project-owner approval in the Formal V2 Adoption and Development Readiness request.  
**Status:** Adopted as the planning baseline.

The owner approves the [five-tier modular architecture](../architecture-v2.md), [requirements](../requirements-v2.md), [twelve-phase roadmap](../roadmap-v2.md) and [D01–D05](v2-decision-register.md). Approval includes temporal/replay semantics, versioned insulin history and clinical profiles, the V1 API compatibility strategy, canonical PostgreSQL with rebuildable pgvector/Neo4j projections, and independent capability-specific release gates. The [controlled synthetic Phase 05 memory slice](../integration-plan.md) is the proposed first integration slice. Its implementation, migration and branch integration require separate authorization.

## Governance and ownership

The narrow AGENTS.md update replaces stale Phase 01-only authorization and names the V2 planning baseline. Historical V1 documents and ADRs remain preserved, and existing V1 contracts, safety restrictions and phase gates continue to apply. Current work is documentation adoption, protected recovery and read-only preparation. The owner also records the [developer ownership](../developer-ownership.md), retaining third-member assignments and leaving expanded CGM/insulin backend ownership subject to team confirmation.

## Open implementation decisions

Snapshot retention/persistence and query isolation, per-operation request/result schemas and reason codes, product and import mapping, migration/recovery qualification, projection invalidation/outage details, and exact-SHA qualification remain open. Dataset and artifact permissions, actual device compatibility, clinical protocols, training, deployment and further phase implementation require their own authorization. Adoption establishes no clinical validation and does not authorize clinical simulation.
