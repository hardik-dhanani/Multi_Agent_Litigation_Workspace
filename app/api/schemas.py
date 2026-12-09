import uuid
from typing import Any

from pydantic import BaseModel, Field


class CreateCaseRequest(BaseModel):
    title: str | None = None


class CreateCaseResponse(BaseModel):
    case_id: uuid.UUID


class DocumentUploadResponse(BaseModel):
    doc_id: uuid.UUID
    file_name: str
    status: str
    error_message: str | None = None


class DocumentUploadResults(BaseModel):
    documents: list[DocumentUploadResponse]


class RunResponse(BaseModel):
    case_id: uuid.UUID
    status: str
    index_built: bool
    message: str | None = None


class StatusResponse(BaseModel):
    case_id: uuid.UUID
    status: str
    progress_percent: int = Field(ge=0, le=100)
    index_built: bool
    conflict_detected: bool
    user_message: str | None = None


class StubResponse(BaseModel):
    case_id: uuid.UUID
    data: Any


class ReviewDecision(BaseModel):
    review_item_id: uuid.UUID
    review_status: str
    reviewer: str | None = None
    reviewer_notes: str | None = None


class InconsistencyResolution(BaseModel):
    inconsistency_id: uuid.UUID
    resolved: bool
    resolution_note: str | None = None


class ReviewRequest(BaseModel):
    decisions: list[ReviewDecision] = []
    inconsistency_resolutions: list[InconsistencyResolution] = []
    case_notes: str | None = None
    finalize: bool = False


class ReviewResponse(BaseModel):
    case_id: uuid.UUID
    finalized: bool


class AgentStatus(BaseModel):
    agent_name: str
    status: str
    started_at: str | None = None
    ended_at: str | None = None
    failure_reason: str | None = None


class DetailedStatusResponse(BaseModel):
    case_id: uuid.UUID
    status: str
    overall_status: str
    progress_percent: int
    conflict_detected: bool
    user_message: str | None = None
    agents: list[AgentStatus]


class AgentLogItem(BaseModel):
    log_id: int
    run_id: uuid.UUID
    agent_name: str
    level: str
    message: str
    context: dict
    logged_at: str
    stack_trace: str | None = None


class PaginatedLogsResponse(BaseModel):
    case_id: uuid.UUID
    page: int
    page_size: int
    total: int
    items: list[AgentLogItem]
