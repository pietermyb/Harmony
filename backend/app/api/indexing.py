"""Indexing trigger and status API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG

from .dependencies import get_job_repo

router = APIRouter(prefix="/indexing")


@router.get("/status")
async def indexing_status(
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
):
    jobs = await job_repo.list_jobs(limit=5)
    return [
        {
            "id": str(j.id),
            "vault_id": str(j.vault_id),
            "status": j.status.value,
            "commit_sha": j.commit_sha,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "completed_at": (j.completed_at.isoformat() if j.completed_at else None),
            "documents_processed": j.documents_processed,
            "files_total": j.files_total,
            "current_file": j.current_file,
            "error_message": j.error_message,
        }
        for j in jobs
    ]


@router.get("/jobs")
async def list_jobs(
    vault_id: UUID | None = None,
    offset: int = 0,
    limit: int = 20,
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
):
    jobs = await job_repo.list_jobs(vault_id=vault_id, offset=offset, limit=limit)
    return [
        {
            "id": str(j.id),
            "vault_id": str(j.vault_id),
            "status": j.status.value,
            "commit_sha": j.commit_sha,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "completed_at": (j.completed_at.isoformat() if j.completed_at else None),
            "documents_processed": j.documents_processed,
            "files_total": j.files_total,
            "current_file": j.current_file,
            "error_message": j.error_message,
        }
        for j in jobs
    ]


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: UUID,
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
):
    """Cancel a running indexing job."""
    job = await job_repo.get_by_id(job_id)
    if not job:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status.value != "running":
        from fastapi import HTTPException
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job with status {job.status.value}"
        )
    
    from app.domain.entities import IndexingStatus
    job.status = IndexingStatus.FAILED
    job.error_message = "Cancelled by user"
    await job_repo.update(job)
    
    return {
        "message": "Job cancelled",
        "job_id": str(job_id)
    }
