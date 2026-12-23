from fastapi import APIRouter, Query
from uuid import UUID
from app.api.dependencies import CurrentUser, DbSession
from app.schemas.usage import UsagePageResponse, UsageSummaryResponse
from app.services.usage import list_usage, summarize_usage

router = APIRouter(prefix="/usage", tags=["usage"])

@router.get("", response_model=UsagePageResponse, summary="List usage logs")
def usage(user: CurrentUser, db: DbSession, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), project_id: UUID | None = None) -> UsagePageResponse:
    return list_usage(db, user, page, page_size, project_id)

@router.get("/summary", response_model=UsageSummaryResponse, summary="Summarize usage and billing")
def usage_summary(user: CurrentUser, db: DbSession, project_id: UUID | None = None) -> UsageSummaryResponse:
    return summarize_usage(db, user, project_id)
