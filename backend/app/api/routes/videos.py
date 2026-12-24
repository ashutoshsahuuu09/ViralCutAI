import asyncio
import logging
import mimetypes
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from beanie import PydanticObjectId
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from app.api.deps import CurrentUser
from app.api.routes.projects import owned_project
from app.core.config import get_settings
from app.database.transactions import database_session
from app.models.documents import EditingJob, JobState, ProjectState, UploadedVideo
from app.repositories.videos import VideoRepository
from app.services.storage import LocalFileStorage, local_file_url, storage_client, verify_local_file_signature
from app.services.video import probe_video, validate_extension

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/videos", tags=["videos"])


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_video(
    user: CurrentUser,
    request: Request,
    background_tasks: BackgroundTasks,
    project_id: PydanticObjectId = Form(...),
    file: UploadFile = File(...),
) -> dict[str, str]:
    settings = get_settings()
    project = await owned_project(project_id, user.id)
    extension = validate_extension(file.filename or "video.mp4")
    client = storage_client(settings)
    temp_path: Path | None = None
    key = f"users/{user.id}/projects/{project.id}/original/{uuid4().hex}{extension}"
    try:
        os.makedirs(settings.temporary_directory, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=settings.temporary_directory, suffix=extension, delete=False) as temp:
            temp_path = Path(temp.name)
            total = 0
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > settings.max_upload_bytes:
                    limit_gb = settings.max_upload_bytes / (1024 ** 3)
                    raise HTTPException(status_code=413, detail=f"Video exceeds the {limit_gb:g} GB upload limit")
                temp.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="The uploaded file is empty")
        metadata = await probe_video(temp_path, settings)
        await asyncio.to_thread(client.upload_file, str(temp_path), settings.s3_bucket, key, ExtraArgs={"ContentType": file.content_type or "application/octet-stream"})
        video = UploadedVideo(
            id=PydanticObjectId(),
            user_id=user.id, project_id=project.id, original_filename=Path(file.filename or "video").name,
            s3_key=key, file_size=total, format=metadata["format"], duration=metadata["duration"],
            resolution=metadata["resolution"], frame_rate=metadata["frame_rate"],
            has_audio=metadata["has_audio"],
        )
        job = EditingJob(project_id=project.id, user_id=user.id, video_id=video.id, job_type="analysis")
        try:
            async with database_session(request.app.state.mongo_client, settings.mongodb_transactions_enabled) as session:
                await video.insert(session=session)
                await job.insert(session=session)
                project.original_video_id = video.id
                project.status = ProjectState.processing
                project.updated_at = datetime.now(timezone.utc)
                await project.save(session=session)
        except Exception:
            try:
                await asyncio.to_thread(client.delete_object, Bucket=settings.s3_bucket, Key=key)
            except (BotoCoreError, ClientError):
                logger.exception("Could not remove unreferenced S3 upload %s", key)
            raise
        if settings.storage_backend == "local":
            from app.workers.pipeline import analyze_job
            background_tasks.add_task(analyze_job, str(job.id), request.app.state.mongo_client)
        else:
            try:
                from app.workers.tasks import analyze_video
                await asyncio.to_thread(analyze_video.delay, str(job.id))
            except Exception as exc:
                logger.exception("Could not enqueue video analysis job %s", job.id)
                job.status = JobState.failed
                job.error_message = "Background queue unavailable. Check Redis and retry the upload."
                job.current_stage = "Queue unavailable"
                await job.save()
                project.status = ProjectState.failed
                project.updated_at = datetime.now(timezone.utc)
                await project.save()
                raise HTTPException(status_code=503, detail="Background processing is unavailable. Check Redis and retry.") from exc
        return {"video_id": str(video.id), "job_id": str(job.id)}
    except (BotoCoreError, ClientError) as exc:
        logger.exception("S3 upload failed for project %s", project.id)
        raise HTTPException(status_code=502, detail="Video storage failed. Check S3 configuration and retry.") from exc
    finally:
        await file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


@router.get("/{video_id}")
async def get_video(video_id: PydanticObjectId, user: CurrentUser, request: Request):
    video = await VideoRepository.get_owned(video_id, user.id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    latest_job = await EditingJob.find_one({"video_id": video.id, "user_id": user.id}, sort=[("created_at", -1)])
    settings = get_settings()
    client = storage_client(settings)
    try:
        if settings.storage_backend == "local":
            url = local_file_url(
                str(request.base_url), f"/api/videos/{video.id}/file", str(video.id), str(video.user_id), settings,
            )
        else:
            url = await asyncio.to_thread(client.generate_presigned_url, "get_object", Params={"Bucket": settings.s3_bucket, "Key": video.s3_key}, ExpiresIn=900)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Could not sign video URL %s", video.id)
        raise HTTPException(status_code=502, detail="Could not create secure video preview URL") from exc
    return {
        "id": str(video.id), "filename": video.original_filename, "duration": video.duration,
        "resolution": video.resolution, "latest_job_id": str(latest_job.id) if latest_job else None,
        "url": url,
    }


@router.get("/{video_id}/file", name="get_local_video_file")
async def get_local_video_file(
    video_id: PydanticObjectId,
    expires: int,
    signature: str,
):
    settings = get_settings()
    if settings.storage_backend != "local":
        raise HTTPException(status_code=404, detail="Local file storage is disabled")
    video = await UploadedVideo.find_one({"_id": video_id, "deleted_at": None})
    if video is None or not verify_local_file_signature(
        f"/api/videos/{video_id}/file", str(video_id), str(video.user_id), expires, signature, settings,
    ):
        raise HTTPException(status_code=403, detail="The video link is invalid or expired")
    path = LocalFileStorage(settings.local_storage_directory).path_for(video.s3_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Video file not found")
    media_type = mimetypes.guess_type(video.original_filename)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type)


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_video(video_id: PydanticObjectId, user: CurrentUser):
    video = await VideoRepository.get_owned(video_id, user.id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    video.deleted_at = datetime.now(timezone.utc)
    await video.save()
    return None
