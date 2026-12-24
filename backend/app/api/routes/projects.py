from datetime import datetime, timezone

from beanie import PydanticObjectId
from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import CurrentUser
from app.models.documents import Project
from app.repositories.projects import ProjectRepository
from app.schemas.api import ProjectCreate, ProjectPatch, ProjectResponse

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, user: CurrentUser) -> ProjectResponse:
    project = Project(user_id=user.id, title=payload.title.strip(), description=payload.description)
    await project.insert()
    return ProjectResponse.from_document(project)


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    user: CurrentUser,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectResponse]:
    projects = await ProjectRepository.list_for_user(user.id, limit, offset)
    return [ProjectResponse.from_document(project) for project in projects]


async def owned_project(project_id: PydanticObjectId, user_id: PydanticObjectId) -> Project:
    project = await ProjectRepository.get_owned(project_id, user_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: PydanticObjectId, user: CurrentUser) -> ProjectResponse:
    return ProjectResponse.from_document(await owned_project(project_id, user.id))


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(project_id: PydanticObjectId, payload: ProjectPatch, user: CurrentUser) -> ProjectResponse:
    project = await owned_project(project_id, user.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value.strip() if isinstance(value, str) else value)
    project.updated_at = datetime.now(timezone.utc)
    await project.save()
    return ProjectResponse.from_document(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: PydanticObjectId, user: CurrentUser) -> Response:
    project = await owned_project(project_id, user.id)
    project.deleted_at = datetime.now(timezone.utc)
    project.updated_at = project.deleted_at
    await project.save()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
