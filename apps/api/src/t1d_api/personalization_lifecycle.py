"""Internal, synthetic-only personalization lifecycle. This module does not serve models."""

from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

State = Literal[
    "registered", "evaluated", "approved", "rejected", "active", "rolled_back", "retired"
]


@dataclass(frozen=True)
class ModelRegistration:
    version: UUID
    artifact_sha256: str

    def __post_init__(self) -> None:
        value = self.artifact_sha256
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("Invalid artifact identity")


@dataclass(frozen=True)
class Evaluation:
    identity: UUID
    evaluator: UUID
    baseline: ModelRegistration
    candidate: ModelRegistration
    evidence_digest: str


@dataclass(frozen=True)
class SyntheticCandidate:
    baseline: ModelRegistration
    candidate: ModelRegistration
    submitter: UUID
    observation_revisions: tuple[UUID, ...]
    state: State = "registered"
    evaluation: Evaluation | None = None
    reviewer: UUID | None = None
    monitoring_refs: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        if self.baseline.version == self.candidate.version:
            raise ValueError("Candidate must have a distinct version")
        if not self.observation_revisions or len(set(self.observation_revisions)) != len(
            self.observation_revisions
        ):
            raise ValueError("Distinct observation revisions are required")

    def record_evaluation(self, evaluation: Evaluation) -> "SyntheticCandidate":
        if self.state != "registered" or evaluation.evaluator == self.submitter:
            raise ValueError("Independent evaluation required")
        if (evaluation.baseline, evaluation.candidate) != (self.baseline, self.candidate):
            raise ValueError("Evaluation model identity mismatch")
        value = evaluation.evidence_digest
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("Evaluation evidence digest required")
        return replace(self, state="evaluated", evaluation=evaluation)

    def review(self, reviewer: UUID, *, approved: bool) -> "SyntheticCandidate":
        if (
            self.state != "evaluated"
            or self.evaluation is None
            or reviewer in {self.submitter, self.evaluation.evaluator}
        ):
            raise ValueError("Independent review required")
        return replace(self, state="approved" if approved else "rejected", reviewer=reviewer)

    def activate_fixture(self, *, enable_synthetic: bool = False) -> "SyntheticCandidate":
        if not enable_synthetic or self.state != "approved":
            raise ValueError("Synthetic research activation unavailable")
        return replace(self, state="active")

    def monitor(self, evidence: UUID) -> "SyntheticCandidate":
        if self.state != "active" or evidence in self.monitoring_refs:
            raise ValueError("Monitoring requires active synthetic candidate and new evidence")
        return replace(self, monitoring_refs=(*self.monitoring_refs, evidence))

    def rollback(self) -> "SyntheticCandidate":
        if self.state != "active":
            raise ValueError("Rollback requires an active candidate")
        return replace(self, state="rolled_back")

    def retire(self) -> "SyntheticCandidate":
        if self.state not in {"rejected", "approved", "rolled_back"}:
            raise ValueError("Candidate must be inactive before retirement")
        return replace(self, state="retired")
