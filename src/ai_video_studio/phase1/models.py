"""Typed Phase 1 artifact models and validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
import re
from typing import Any, ClassVar
from uuid import UUID, uuid4


class ArtifactValidationError(ValueError):
    """A Phase 1 artifact does not meet its contract."""


def _required(data: dict[str, Any], field_name: str) -> Any:
    if field_name not in data:
        raise ArtifactValidationError(f"Missing required field: {field_name}")
    return data[field_name]


def _string(data: dict[str, Any], field_name: str, *, non_empty: bool = True) -> str:
    value = _required(data, field_name)
    if not isinstance(value, str) or (non_empty and not value.strip()):
        raise ArtifactValidationError(f"{field_name} must be a non-empty string")
    return value


def _list_of_strings(data: dict[str, Any], field_name: str) -> list[str]:
    value = _required(data, field_name)
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ArtifactValidationError(f"{field_name} must be an array of strings")
    return value


def _uuid(data: dict[str, Any], field_name: str) -> str:
    value = _string(data, field_name)
    try:
        UUID(value)
    except ValueError as exc:
        raise ArtifactValidationError(f"{field_name} must be a UUID") from exc
    return value


def _timestamp(data: dict[str, Any], field_name: str) -> str:
    value = _string(data, field_name)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ArtifactValidationError(f"{field_name} must be an ISO date or date-time") from exc
    return value


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SourceReference:
    source_id: str
    title: str
    publisher: str
    url: str
    publication_date: str | None
    access_date: str
    source_type: str
    relevant_findings: list[str] = field(default_factory=list)
    supported_claim_ids: list[str] = field(default_factory=list)
    reliability_notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceReference":
        source_id = _string(data, "source_id")
        for field_name in ("title", "publisher", "url", "access_date", "source_type"):
            _string(data, field_name)
        _timestamp(data, "access_date")
        for field_name in ("relevant_findings", "supported_claim_ids"):
            _list_of_strings(data, field_name)
        publication_date = data.get("publication_date")
        if publication_date is not None:
            if not isinstance(publication_date, str):
                raise ArtifactValidationError("publication_date must be a string or null")
        reliability_notes = data.get("reliability_notes", "")
        if not isinstance(reliability_notes, str):
            raise ArtifactValidationError("reliability_notes must be a string")
        return cls(source_id, data["title"], data["publisher"], data["url"], publication_date,
                   data["access_date"], data["source_type"], data["relevant_findings"],
                   data["supported_claim_ids"], reliability_notes)


@dataclass
class ResearchClaim:
    claim_id: str
    statement: str
    classification: str = "established_fact"
    uncertainty: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchClaim":
        claim_id = _string(data, "claim_id")
        statement = _string(data, "statement")
        classification = data.get("classification", "established_fact")
        if classification not in {"established_fact", "interpretation", "speculation"}:
            raise ArtifactValidationError("classification is invalid")
        uncertainty = data.get("uncertainty")
        if uncertainty is not None and not isinstance(uncertainty, str):
            raise ArtifactValidationError("uncertainty must be a string or null")
        return cls(claim_id, statement, classification, uncertainty)


@dataclass
class ResearchPackage:
    research_id: str
    project_id: str
    topic: str
    research_date: str
    language: str
    research_questions: list[str]
    findings: list[str]
    factual_claims: list[ResearchClaim]
    source_ids: list[str]
    conflicting_information: list[str]
    uncertainties: list[str]
    research_status: str

    VALID_STATUSES: ClassVar[set[str]] = {"research_pending", "research_complete"}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchPackage":
        research_id = _uuid(data, "research_id")
        project_id = _uuid(data, "project_id")
        topic = _string(data, "topic")
        research_date = _timestamp(data, "research_date")
        language = _string(data, "language")
        questions = _list_of_strings(data, "research_questions")
        findings = _list_of_strings(data, "findings")
        raw_claims = _required(data, "factual_claims")
        if not isinstance(raw_claims, list) or not all(isinstance(item, dict) for item in raw_claims):
            raise ArtifactValidationError("factual_claims must be an array of objects")
        claims = [ResearchClaim.from_dict(item) for item in raw_claims]
        source_ids = _list_of_strings(data, "source_ids")
        for field_name in ("conflicting_information", "uncertainties"):
            _list_of_strings(data, field_name)
        status = _string(data, "research_status")
        if status not in cls.VALID_STATUSES:
            raise ArtifactValidationError(f"research_status must be one of {sorted(cls.VALID_STATUSES)}")
        return cls(research_id, project_id, topic, research_date, language, questions, findings,
                   claims, source_ids, data["conflicting_information"], data["uncertainties"], status)

    @classmethod
    def new(cls, project_id: str, topic: str, language: str = "en") -> "ResearchPackage":
        return cls(str(uuid4()), project_id, topic, _now(), language, [], [], [], [], [], [], "research_pending")


@dataclass
class ScriptVersion:
    script_id: str
    project_id: str
    version: str
    title: str
    topic: str
    language: str
    audience: str
    tone: str
    hook: str
    narration_text: str
    word_count: int
    estimated_duration: dict[str, Any] | None
    duration_assumptions: list[str]
    research_references: list[str]
    uncertain_claims: list[str]
    fact_check_status: str
    workflow_status: str
    approval_status: str
    created_at: str
    revision_history: list[str] = field(default_factory=list)

    FACT_CHECK_STATUSES: ClassVar[set[str]] = {"not_started", "fact_check_pending", "fact_check_complete"}
    WORKFLOW_STATUSES: ClassVar[set[str]] = {"draft_created", "revision_required", "awaiting_approval", "approved", "rejected"}
    APPROVAL_STATUSES: ClassVar[set[str]] = {"pending", "approved", "rejected"}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScriptVersion":
        script_id = _uuid(data, "script_id")
        project_id = _uuid(data, "project_id")
        version = _string(data, "version")
        text = _string(data, "narration_text")
        word_count = _required(data, "word_count")
        if not isinstance(word_count, int) or isinstance(word_count, bool) or word_count < 0:
            raise ArtifactValidationError("word_count must be a non-negative integer")
        for field_name in ("title", "topic", "language", "audience", "tone"):
            _string(data, field_name)
        _string(data, "hook", non_empty=False)
        for field_name in ("duration_assumptions", "research_references", "uncertain_claims", "revision_history"):
            _list_of_strings(data, field_name)
        for field_name, allowed in (("fact_check_status", cls.FACT_CHECK_STATUSES),
                                    ("workflow_status", cls.WORKFLOW_STATUSES),
                                    ("approval_status", cls.APPROVAL_STATUSES)):
            value = _string(data, field_name)
            if value not in allowed:
                raise ArtifactValidationError(f"{field_name} must be one of {sorted(allowed)}")
        _timestamp(data, "created_at")
        estimated_duration = data.get("estimated_duration")
        if estimated_duration is not None and not isinstance(estimated_duration, dict):
            raise ArtifactValidationError("estimated_duration must be an object or null")
        return cls(script_id, project_id, version, data["title"], data["topic"], data["language"],
                   data["audience"], data["tone"], data["hook"], text, word_count,
                   estimated_duration, data["duration_assumptions"], data["research_references"],
                   data["uncertain_claims"], data["fact_check_status"], data["workflow_status"],
                   data["approval_status"], data["created_at"], data["revision_history"])

    @classmethod
    def new(cls, project_id: str, version: str, title: str, topic: str, narration_text: str,
            language: str = "en", audience: str = "general audience", tone: str = "clear",
            hook: str = "", research_references: list[str] | None = None) -> "ScriptVersion":
        return cls(str(uuid4()), project_id, version, title, topic, language, audience, tone, hook,
                   narration_text, len(narration_text.split()), None, [], research_references or [],
                   [], "not_started", "draft_created", "pending", _now(), [])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FactCheckClaim:
    claim_id: str
    statement: str
    status: str
    evidence_source_ids: list[str] = field(default_factory=list)
    notes: str = ""
    recommended_correction: str | None = None

    VALID_STATUSES: ClassVar[set[str]] = {
        "verified", "partially_verified", "unsupported", "contradicted", "outdated",
        "opinion", "requires_human_review",
    }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FactCheckClaim":
        claim_id = _string(data, "claim_id")
        statement = _string(data, "statement")
        status = _string(data, "status")
        if status not in cls.VALID_STATUSES:
            raise ArtifactValidationError(f"claim status must be one of {sorted(cls.VALID_STATUSES)}")
        evidence = _list_of_strings(data, "evidence_source_ids")
        if status in {"verified", "partially_verified", "contradicted", "outdated"} and not evidence:
            raise ArtifactValidationError(f"{status} claims must include evidence_source_ids")
        notes = data.get("notes", "")
        correction = data.get("recommended_correction")
        if not isinstance(notes, str) or (correction is not None and not isinstance(correction, str)):
            raise ArtifactValidationError("fact-check notes and correction must be strings")
        return cls(claim_id, statement, status, evidence, notes, correction)


@dataclass
class FactCheckReport:
    report_id: str
    project_id: str
    script_id: str
    version: str
    script_sha256: str
    checked_at: str
    claims: list[FactCheckClaim]
    overall_status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FactCheckReport":
        report_id = _uuid(data, "report_id")
        project_id = _uuid(data, "project_id")
        script_id = _uuid(data, "script_id")
        version = _string(data, "version")
        script_sha256 = _string(data, "script_sha256")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", script_sha256):
            raise ArtifactValidationError("script_sha256 must be a 64-character SHA-256 hex digest")
        checked_at = _timestamp(data, "checked_at")
        raw_claims = _required(data, "claims")
        if not isinstance(raw_claims, list) or not all(isinstance(item, dict) for item in raw_claims):
            raise ArtifactValidationError("claims must be an array of objects")
        claims = [FactCheckClaim.from_dict(item) for item in raw_claims]
        overall_status = _string(data, "overall_status")
        if overall_status not in {"fact_check_complete", "requires_human_review"}:
            raise ArtifactValidationError("overall_status is invalid")
        return cls(report_id, project_id, script_id, version, script_sha256, checked_at, claims, overall_status)
