"""Security Intelligence and PDF/CSV Report Generation endpoints (/api/v1/reports, /api/v1/intelligence)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.intelligence.agent import SecurityIntelligenceAgent
from backend.api.ws import ws_manager
from backend.core.config import get_settings
from backend.core.exceptions import NotFoundError
from backend.database.base import utc_now
from backend.database.session import get_db_session
from backend.models.entities import Report, User
from backend.schemas.reports import IntelligenceSummaryResponse, ReportGenerateRequest, ReportResponse
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log
from backend.services.intelligence_service import build_security_intelligence_summary
from backend.services.report_generator import generate_report_file

router = APIRouter(tags=["intelligence-and-reports"])


@router.get("/intelligence/summary", response_model=IntelligenceSummaryResponse, dependencies=[Depends(verify_ipc_token)])
async def get_intelligence_summary(
    period_days: int = Query(default=30, ge=1, le=365),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> IntelligenceSummaryResponse:
    """Return correlated threat patterns, risk trends, investigation summaries, and recommendations."""
    summary = await build_security_intelligence_summary(db, period_days=period_days)
    return IntelligenceSummaryResponse(**summary)


@router.post("/reports/generate", response_model=ReportResponse, dependencies=[Depends(verify_ipc_token)])
async def generate_report(
    payload: ReportGenerateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ReportResponse:
    """Run Agent 05 and export a downloadable PDF or CSV security report."""
    settings = get_settings()
    period_end = utc_now()
    period_start = period_end - timedelta(days=payload.period_days)

    run, _ = await run_agent_tracked(
        db,
        SecurityIntelligenceAgent(),
        AgentExecutionInput(parameters={"period_days": payload.period_days}),
    )

    generated = await generate_report_file(
        db,
        report_type=payload.report_type,
        report_format=payload.format,
        period_days=payload.period_days,
        title=payload.title,
        settings=settings,
    )

    report = Report(
        id=generated["report_id"],
        title=generated["title"],
        report_type=payload.report_type,
        period_start=period_start,
        period_end=period_end,
        format=payload.format,
        status="completed",
        file_path=generated["file_path"],
        summary_json={**generated["summary_json"], "agent_run_id": run.id},
        generated_by=current_user.id,
    )
    db.add(report)
    await db.flush()

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="report.generate",
        resource_type="report",
        resource_id=report.id,
        ip_address=request.client.host if request.client else None,
        details={"report_type": report.report_type, "format": report.format},
    )
    await db.commit()
    await db.refresh(report)

    await ws_manager.broadcast(
        "report.generated",
        {"report_id": report.id, "title": report.title, "format": report.format},
    )
    return ReportResponse.model_validate(report)


@router.get("/reports", response_model=list[ReportResponse], dependencies=[Depends(verify_ipc_token)])
async def list_reports(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ReportResponse]:
    """List generated security reports newest-first."""
    rows = (await db.execute(select(Report).order_by(Report.created_at.desc()).limit(limit))).scalars().all()
    return [ReportResponse.model_validate(r) for r in rows]


@router.get("/reports/{report_id}/download", dependencies=[Depends(verify_ipc_token)])
async def download_report(
    report_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> FileResponse:
    """Download a generated PDF or CSV report file with path traversal validation."""
    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
    if report is None or not report.file_path:
        raise NotFoundError(f"Report '{report_id}' not found.")

    settings = get_settings()
    file_path = Path(report.file_path).resolve()
    reports_root = settings.reports_dir.resolve()
    if file_path.parent != reports_root or not file_path.exists():
        raise NotFoundError("Report file is missing or inaccessible.")

    media_type = "application/pdf" if report.format == "pdf" else "text/csv"
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=file_path.name,
    )
