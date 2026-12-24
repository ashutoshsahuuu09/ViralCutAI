import asyncio
import logging
import mimetypes
from datetime import datetime, timezone

from beanie import PydanticObjectId
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.database.transactions import database_session
from app.models.documents import EditingJob, ExportedVideo, JobState, Project, ProjectState, UploadedVideo
from app.schemas.api import JobResponse, RenderRequest
from app.services.storage import LocalFileStorage, local_file_url, s3_client, verify_local_file_signature

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/editing", tags=["editing"])


@router.post("/export", response_model=dict[str, str], status_code=status.HTTP_202_ACCEPTED)
async def export_video(
    payload: RenderRequest, user: CurrentUser, request: Request, background_tasks: BackgroundTasks,
) -> dict[str, str]:
    video = await UploadedVideo.find_one({"_id": payload.video_id, "user_id": user.id, "deleted_at": None})
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    project = await Project.find_one({"_id": video.project_id, "user_id": user.id, "deleted_at": None})
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    settings = get_settings()
    job = EditingJob(
        project_id=project.id, user_id=user.id, video_id=video.id, job_type="render",
        options={"editing_style": payload.editing_style, "aspect_ratio": payload.aspect_ratio},
    )
    async with database_session(request.app.state.mongo_client, settings.mongodb_transactions_enabled) as session:
        await job.insert(session=session)
        project.status = ProjectState.processing
        project.editing_style = payload.editing_style
        project.updated_at = datetime.now(timezone.utc)
        await project.save(session=session)
    if settings.storage_backend == "local":
        from app.workers.pipeline import render_job
        background_tasks.add_task(render_job, str(job.id), request.app.state.mongo_client)
    else:
        try:
            from app.workers.tasks import render_video
            await asyncio.to_thread(render_video.delay, str(job.id))
        except Exception as exc:
            logger.exception("Could not enqueue render job %s", job.id)
            job.status = JobState.failed
            job.current_stage = "Queue unavailable"
            job.error_message = "Background queue unavailable. Check Redis and retry the render."
            await job.save()
            project.status = ProjectState.failed
            project.updated_at = datetime.now(timezone.utc)
            await project.save()
            raise HTTPException(status_code=503, detail="Background processing is unavailable. Check Redis and retry.") from exc
    return {"job_id": str(job.id)}


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: PydanticObjectId, user: CurrentUser) -> JobResponse:
    job = await EditingJob.find_one({"_id": job_id, "user_id": user.id})
    if job is None:
        raise HTTPException(status_code=404, detail="Editing job not found")
    return JobResponse(
        id=str(job.id), status=job.status, progress=job.progress,
        current_stage=job.current_stage, error_message=job.error_message,
    )


@router.get("/jobs/{job_id}/download")
async def download_export(job_id: PydanticObjectId, user: CurrentUser, request: Request) -> dict[str, str]:
    job = await EditingJob.find_one({"_id": job_id, "user_id": user.id, "job_type": "render", "status": JobState.completed})
    if job is None or not job.result_key:
        raise HTTPException(status_code=404, detail="Completed export not found")
    settings = get_settings()
    if settings.storage_backend == "local":
        return {
            "url": local_file_url(
                str(request.base_url), f"/api/editing/jobs/{job_id}/file", str(job_id), str(user.id), settings,
            ),
        }
    client = s3_client(settings)
    try:
        url = await asyncio.to_thread(
            client.generate_presigned_url, "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": job.result_key, "ResponseContentDisposition": "attachment"},
            ExpiresIn=900,
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Could not sign export URL for job %s", job_id)
        raise HTTPException(status_code=502, detail="Could not create secure export download URL") from exc
    return {"url": url}


@router.get("/jobs/{job_id}/preview")
async def preview_export(job_id: PydanticObjectId, user: CurrentUser, request: Request) -> dict[str, str]:
    job = await EditingJob.find_one({"_id": job_id, "user_id": user.id, "job_type": "render", "status": JobState.completed})
    if job is None or not job.result_key:
        raise HTTPException(status_code=404, detail="Completed export not found")
    settings = get_settings()
    if settings.storage_backend == "local":
        return {
            "url": local_file_url(
                str(request.base_url), f"/api/editing/jobs/{job_id}/preview-file", str(job_id), str(user.id), settings,
            ),
        }
    client = s3_client(settings)
    try:
        url = await asyncio.to_thread(
            client.generate_presigned_url, "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": job.result_key, "ResponseContentDisposition": "inline"},
            ExpiresIn=900,
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Could not sign preview URL for job %s", job_id)
        raise HTTPException(status_code=502, detail="Could not create secure export preview URL") from exc
    return {"url": url}


@router.get("/jobs/{job_id}/file", name="get_local_export_file")
async def get_local_export_file(
    job_id: PydanticObjectId,
    expires: int,
    signature: str,
):
    settings = get_settings()
    if settings.storage_backend != "local":
        raise HTTPException(status_code=404, detail="Local file storage is disabled")
    job = await EditingJob.find_one({"_id": job_id, "job_type": "render", "status": JobState.completed})
    if job is None or not job.result_key or not verify_local_file_signature(
        f"/api/editing/jobs/{job_id}/file", str(job_id), str(job.user_id), expires, signature, settings,
    ):
        raise HTTPException(status_code=403, detail="The export link is invalid or expired")
    path = LocalFileStorage(settings.local_storage_directory).path_for(job.result_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Export file not found")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "video/mp4", filename=path.name)


@router.get("/jobs/{job_id}/preview-file", name="get_local_export_preview")
async def get_local_export_preview(
    job_id: PydanticObjectId,
    expires: int,
    signature: str,
):
    settings = get_settings()
    if settings.storage_backend != "local":
        raise HTTPException(status_code=404, detail="Local file storage is disabled")
    job = await EditingJob.find_one({"_id": job_id, "job_type": "render", "status": JobState.completed})
    if job is None or not job.result_key or not verify_local_file_signature(
        f"/api/editing/jobs/{job_id}/preview-file", str(job_id), str(job.user_id), expires, signature, settings,
    ):
        raise HTTPException(status_code=403, detail="The preview link is invalid or expired")
    path = LocalFileStorage(settings.local_storage_directory).path_for(job.result_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Export file not found")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "video/mp4")
