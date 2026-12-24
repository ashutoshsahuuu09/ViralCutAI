from typing import Literal

from beanie import PydanticObjectId
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.database.transactions import database_session
from app.models.documents import EditingJob, JobState, Project, ProjectState, UploadedVideo, VideoAnalysis
from app.repositories.videos import VideoRepository
from app.schemas.api import AnalysisResponse

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.post("/{video_id}", status_code=202)
async def start_analysis(
    video_id: PydanticObjectId, user: CurrentUser, request: Request, background_tasks: BackgroundTasks,
    language: Literal["auto", "hi"] = "auto",
) -> dict[str, str]:
    video = await VideoRepository.get_owned(video_id, user.id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    active = await EditingJob.find_one({
        "video_id": video.id, "job_type": "analysis",
        "status": {"$in": [JobState.queued, JobState.processing]},
    })
    if active and active.options.get("transcription_language", "auto") == language:
        return {"job_id": str(active.id)}
    project = await Project.find_one({"_id": video.project_id, "user_id": user.id, "deleted_at": None})
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    job = EditingJob(
        project_id=project.id, user_id=user.id, video_id=video.id, job_type="analysis",
        options={"transcription_language": language},
    )
    settings = get_settings()
    async with database_session(request.app.state.mongo_client, settings.mongodb_transactions_enabled) as session:
        await job.insert(session=session)
        project.status = ProjectState.processing
        await project.save(session=session)
    if settings.storage_backend == "local":
        from app.workers.pipeline import analyze_job
        background_tasks.add_task(analyze_job, str(job.id), request.app.state.mongo_client)
    else:
        try:
            from app.workers.tasks import analyze_video
            analyze_video.delay(str(job.id))
        except Exception as exc:
            job.status = JobState.failed
            job.current_stage = "Queue unavailable"
            job.error_message = "Background queue unavailable. Check Redis and retry the analysis."
            await job.save()
            project.status = ProjectState.failed
            await project.save()
            raise HTTPException(status_code=503, detail="Background processing is unavailable. Check Redis and retry.") from exc
    return {"job_id": str(job.id)}


@router.get("/{video_id}", response_model=AnalysisResponse)
async def get_analysis(video_id: PydanticObjectId, user: CurrentUser) -> AnalysisResponse:
    video = await VideoRepository.get_owned(video_id, user.id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    analysis = await VideoAnalysis.find_one({"video_id": video.id, "user_id": user.id})
    if analysis is None:
        raise HTTPException(status_code=404, detail="Video analysis is not ready yet")
    return AnalysisResponse(
        video_summary=analysis.video_summary,
        transcription=analysis.transcription,
        best_moments=analysis.best_moments,
        scene_analysis=analysis.scene_analysis,
        transcript_segments=analysis.transcript_segments,
        suggested_hooks=analysis.suggested_hooks,
        engagement_score=analysis.engagement_score,
        recommendations=analysis.recommendations,
    )
