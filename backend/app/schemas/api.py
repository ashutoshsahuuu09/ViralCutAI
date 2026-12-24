from datetime import datetime
from typing import Any, Literal

from beanie import PydanticObjectId
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from typing_extensions import Annotated

from app.models.documents import ProjectState

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class RegisterRequest(BaseModel):
    name: Annotated[str, StringConstraints(min_length=2, max_length=80)]
    email: EmailStr
    password: Password


class LoginRequest(BaseModel):
    email: EmailStr
    password: Password


class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ProjectCreate(BaseModel):
    title: Annotated[str, StringConstraints(min_length=1, max_length=160)]
    description: str | None = None


class ProjectPatch(BaseModel):
    title: Annotated[str, StringConstraints(min_length=1, max_length=160)] = None
    description: str | None = None
    editing_style: str | None = None


class ProjectResponse(BaseModel):
    id: str
    title: str
    description: str | None
    status: ProjectState
    created_at: datetime
    updated_at: datetime
    original_video_id: str | None
    editing_style: str | None

    @classmethod
    def from_document(cls, project: Any) -> "ProjectResponse":
        return cls(
            id=str(project.id), title=project.title, description=project.description,
            status=project.status, created_at=project.created_at, updated_at=project.updated_at,
            original_video_id=str(project.original_video_id) if project.original_video_id else None,
            editing_style=project.editing_style,
        )


class JobResponse(BaseModel):
    id: str
    status: str
    progress: int
    current_stage: str
    error_message: str | None = None


class RenderRequest(BaseModel):
    video_id: PydanticObjectId
    editing_style: Literal[
        "Talking Head", "Podcast", "Educational", "Storytelling",
        "Cinematic", "High-Energy", "Minimal Professional",
    ] = "Talking Head"
    aspect_ratio: str = Field(default="9:16", pattern=r"^(9:16|16:9|1:1)$")


class BestMoment(BaseModel):
    start: float
    end: float
    reason: str


class AnalysisResponse(BaseModel):
    video_summary: str
    transcription: str
    best_moments: list[BestMoment]
    scene_analysis: list[dict[str, Any]]
    transcript_segments: list[dict[str, Any]]
    suggested_hooks: list[str]
    engagement_score: int
    recommendations: list[str]
