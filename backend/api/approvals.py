"""Human Approval Center and verified Response Execution endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.ws import ws_manager
from backend.database.session import get_db_session
from backend.models.entities import Approval, ResponseAction, User
from backend.schemas.orchestration import (
    ApprovalDecisionRequest,
    ApprovalResponse,
    ResponseActionResponse,
)
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.response_executor import (
    approve_action,
    execute_verified_response,
    expire_stale_approvals,
    reject_action,
    rollback_response_action,
)

router = APIRouter(tags=["approvals-and-response"])


@router.get("/approvals", response_model=list[ApprovalResponse], dependencies=[Depends(verify_ipc_token)])
async def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ApprovalResponse]:
    """List approval requests, automatically expiring overdue pending approvals."""
    expired_count = await expire_stale_approvals(db)
    if expired_count:
        await db.commit()

    stmt = select(Approval).order_by(Approval.requested_at.desc())
    if status_filter:
        stmt = stmt.where(Approval.status == status_filter)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [ApprovalResponse.model_validate(r) for r in rows]


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalResponse, dependencies=[Depends(verify_ipc_token)])
async def approve_pending_action(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> ApprovalResponse:
    """Approve a pending containment proposal (admin identity & TTL verified)."""
    approval = await approve_action(
        db,
        approval_id=approval_id,
        admin_user=current_user,
        decision_note=payload.decision_note,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(approval)
    await ws_manager.broadcast("approval.approved", {"approval_id": approval.id})
    return ApprovalResponse.model_validate(approval)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalResponse, dependencies=[Depends(verify_ipc_token)])
async def reject_pending_action(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> ApprovalResponse:
    """Reject a pending containment proposal."""
    approval = await reject_action(
        db,
        approval_id=approval_id,
        admin_user=current_user,
        decision_note=payload.decision_note,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(approval)
    await ws_manager.broadcast("approval.rejected", {"approval_id": approval.id})
    return ApprovalResponse.model_validate(approval)


@router.get("/response/actions", response_model=list[ResponseActionResponse], dependencies=[Depends(verify_ipc_token)])
async def list_response_actions(
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ResponseActionResponse]:
    """List proposed and executed response actions."""
    rows = (await db.execute(select(ResponseAction).order_by(ResponseAction.created_at.desc()).limit(limit))).scalars().all()
    return [ResponseActionResponse.model_validate(r) for r in rows]


@router.post("/response/{response_action_id}/execute", response_model=ResponseActionResponse, dependencies=[Depends(verify_ipc_token)])
async def execute_response(
    response_action_id: str,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> ResponseActionResponse:
    """Execute an approved response action after verifying approval, expiry, RBAC, hash, and policy."""
    action = await execute_verified_response(
        db,
        response_action_id=response_action_id,
        executor_user=current_user,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(action)
    await ws_manager.broadcast(
        "response.executed",
        {"response_action_id": action.id, "action_type": action.action_type, "status": action.execution_status},
    )
    return ResponseActionResponse.model_validate(action)


@router.post("/response/{response_action_id}/rollback", response_model=ResponseActionResponse, dependencies=[Depends(verify_ipc_token)])
async def rollback_response(
    response_action_id: str,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> ResponseActionResponse:
    """Roll back a previously executed reversible response action."""
    action = await rollback_response_action(
        db,
        response_action_id=response_action_id,
        admin_user=current_user,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(action)
    return ResponseActionResponse.model_validate(action)
