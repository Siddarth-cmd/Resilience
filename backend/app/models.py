from datetime import UTC, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field


def now():
    return datetime.now(UTC)

T = TypeVar("T")

class Observation(BaseModel, Generic[T]):
    integration: str
    configured: bool
    availability: Literal["available", "unavailable", "not_configured"]
    updated_at: datetime = Field(default_factory=now)
    last_success_at: datetime | None = None
    reason: str
    data: T | None = None

class Health(BaseModel):
    status: Literal["healthy", "ready", "unready"]
    updated_at: datetime = Field(default_factory=now)

class Version(BaseModel):
    version: str
    commit: str | None
    updated_at: datetime = Field(default_factory=now)

class Pod(BaseModel):
    name: str
    phase: str | None
    ready_containers: int | None
    restart_count: int | None
    images: list[str]
    created_at: datetime

class Deployment(BaseModel):
    name: str
    uid: str
    revision: str
    desired: int
    available: int
    images: list[str]

class Event(BaseModel):
    uid: str
    resource: str
    reason: str
    type: str
    timestamp: datetime

class Pipeline(BaseModel):
    number: int
    status: str
    duration_ms: int | None
    commit: str | None = None

class Metric(BaseModel):
    value: float | None
    unit: str
    sampled_at: datetime | None

class Finding(BaseModel):
    vulnerability_id: str
    package: str
    severity: str

class Scan(BaseModel):
    scanned_at: datetime | None
    counts: dict[str,int]
    findings: list[Finding]
    gate_status: Literal["not_evaluated"] = "not_evaluated"

class History(BaseModel):
    id: str
    event_type: Literal["deployment","incident"]
    timestamp: datetime
    source: str
    resource: str
    status: str
    metadata: dict[str, str | int | list[str]]

class Service(BaseModel):
    id: str
    status: str
    updated_at: datetime
    reason: str
