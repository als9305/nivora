from fastapi import APIRouter, Header, HTTPException, Query, status
from typing import Optional
from app.database.repositories import AuthLogRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService

router = APIRouter(prefix="/api/dashboard", tags=["Security Dashboard"])


async def _authenticated_user_id(authorization: Optional[str]) -> str:
    claims = await AuthenticationLifecycleService.require_access_identity(authorization)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Valid authentication is required."},
        )
    return user_id


@router.get("/stats")
async def get_dashboard_stats(
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    user_id = await _authenticated_user_id(authorization)
    stats = await AuthLogRepository.get_dashboard_stats(user_id=user_id)
    return {
        "success": True,
        "data": stats
    }

@router.get("/history")
async def get_auth_history(
    limit: int = Query(50, ge=1, le=500),
    decision: Optional[str] = Query("ALL", description="Filter by ALL, ALLOW, STEP-UP, BLOCK, DEEPFAKE"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    user_id = await _authenticated_user_id(authorization)
    logs = await AuthLogRepository.get_all_logs(
        limit=limit,
        decision_filter=decision,
        user_id=user_id,
    )
    return {
        "success": True,
        "total": len(logs),
        "filter": decision,
        "logs": logs
    }

@router.get("/incidents")
async def get_incidents(
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    user_id = await _authenticated_user_id(authorization)
    # Incidents are blocked attempts or deepfake attacks
    all_logs = await AuthLogRepository.get_all_logs(limit=100, user_id=user_id)
    incidents = [
        l for l in all_logs
        if l.get("decision") == "BLOCK" or l.get("deepfake_probability", 0) > 0.5
    ]
    return {
        "success": True,
        "total": len(incidents),
        "incidents": incidents
    }

@router.get("/log/{log_id}")
@router.get("/incident/{log_id}")
async def get_incident_by_id(
    log_id: str,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    user_id = await _authenticated_user_id(authorization)
    log_entry = await AuthLogRepository.get_log_by_id(log_id, user_id=user_id)
    if not log_entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"success": False, "message": f"Incident with ID {log_id} not found."}
        )
    return {
        "success": True,
        "incident": log_entry
    }
