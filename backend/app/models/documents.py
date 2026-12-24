from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ProjectState(StrEnum):
    created = "created"
    uploaded = "uploaded"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class JobState(StrEnum):
    queued = "queued"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class User(Document):
    name: str
    email: str
    password_hash: str
    avatar: str | None = None
    subscription_plan: str = "free"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    deleted_at: datetime | None = None

    class Settings:
        name = "users"
        indexes = [IndexModel([("email", ASCENDING)], unique=True), IndexModel([("created_at", DESCENDING)])]


class Project(Document):
    user_id: PydanticObjectId
    title: str
    description: str | None = None
    status: ProjectState = ProjectState.created
    original_video_id: PydanticObjectId | None = None
    editing_style: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    deleted_at: datetime | None = None

    class Settings:
        name = "projects"
        indexes = [IndexModel([("user_id", ASCENDING), ("updated_at", DESCENDING)]), IndexModel([("status", ASCENDING)])]


class UploadedVideo(Document):
    user_id: PydanticObjectId
    project_id: PydanticObjectId
    original_filename: str
    s3_key: str
    file_size: int
    duration: float | None = None
    resolution: str | None = None
    frame_rate: float | None = None
    has_audio: bool = False
    format: str
    upload_status: str = "uploaded"
    created_at: datetime = Field(default_factory=utc_now)
    deleted_at: datetime | None = None

    class Settings:
        name = "uploaded_videos"
        indexes = [IndexModel([("user_id", ASCENDING)]), IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)])]


class VideoAnalysis(Document):
    project_id: PydanticObjectId
    user_id: PydanticObjectId
    video_id: PydanticObjectId
    transcription: str
    transcript_segments: list[dict[str, Any]] = Field(default_factory=list)
    scene_analysis: list[dict[str, Any]] = Field(default_factory=list)
    video_summary: str
    best_moments: list[dict[str, Any]] = Field(default_factory=list)
    weak_sections: list[dict[str, Any]] = Field(default_factory=list)
    suggested_hooks: list[str] = Field(default_factory=list)
    engagement_score: int = Field(ge=0, le=100)
    recommendations: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "video_analyses"
        indexes = [IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)]), IndexModel([("user_id", ASCENDING)])]


class EditingJob(Document):
    project_id: PydanticObjectId
    user_id: PydanticObjectId
    video_id: PydanticObjectId
    job_type: str
    status: JobState = JobState.queued
    progress: int = Field(default=0, ge=0, le=100)
    current_stage: str = "Queued"
    error_message: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    result_key: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "editing_jobs"
        indexes = [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)]), IndexModel([("project_id", ASCENDING)]), IndexModel([("status", ASCENDING)])]


class EditingTimeline(Document):
    project_id: PydanticObjectId
    user_id: PydanticObjectId
    clips: list[dict[str, Any]] = Field(default_factory=list)
    cuts: list[dict[str, Any]] = Field(default_factory=list)
    captions: list[dict[str, Any]] = Field(default_factory=list)
    transitions: list[dict[str, Any]] = Field(default_factory=list)
    audio_tracks: list[dict[str, Any]] = Field(default_factory=list)
    effects: list[dict[str, Any]] = Field(default_factory=list)
    aspect_ratio: str = "9:16"
    updated_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "editing_timelines"
        indexes = [IndexModel([("project_id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING)])]


class GeneratedAssets(Document):
    project_id: PydanticObjectId
    user_id: PydanticObjectId
    titles: list[str] = Field(default_factory=list)
    hooks: list[str] = Field(default_factory=list)
    descriptions: dict[str, str] = Field(default_factory=dict)
    hashtags: list[str] = Field(default_factory=list)
    thumbnail_urls: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "generated_assets"
        indexes = [IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)]), IndexModel([("user_id", ASCENDING)])]


class ExportedVideo(Document):
    project_id: PydanticObjectId
    user_id: PydanticObjectId
    job_id: PydanticObjectId
    video_id: PydanticObjectId
    s3_key: str
    format: str
    resolution: str | None = None
    aspect_ratio: str
    duration: float | None = None
    file_size: int
    export_status: str = "completed"
    created_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "exported_videos"
        indexes = [IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)]), IndexModel([("user_id", ASCENDING)])]


class Subscription(Document):
    user_id: PydanticObjectId
    plan: str = "free"
    status: str = "active"
    billing_provider: str | None = None
    subscription_start: datetime = Field(default_factory=utc_now)
    subscription_end: datetime | None = None

    class Settings:
        name = "subscriptions"
        indexes = [IndexModel([("user_id", ASCENDING), ("status", ASCENDING)])]


class UsageRecord(Document):
    user_id: PydanticObjectId
    project_id: PydanticObjectId
    video_minutes_processed: float = 0
    storage_used: int = 0
    ai_tokens_used: int = 0
    created_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "usage_records"
        indexes = [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)]), IndexModel([("project_id", ASCENDING)])]


DOCUMENT_MODELS = [
    User, Project, UploadedVideo, VideoAnalysis, EditingJob, EditingTimeline,
    GeneratedAssets, ExportedVideo, Subscription, UsageRecord,
]
