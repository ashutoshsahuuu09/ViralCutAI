from beanie import PydanticObjectId

from app.models.documents import Project


class ProjectRepository:
    @staticmethod
    async def get_owned(project_id: PydanticObjectId, user_id: PydanticObjectId) -> Project | None:
        return await Project.find_one({"_id": project_id, "user_id": user_id, "deleted_at": None})

    @staticmethod
    async def list_for_user(user_id: PydanticObjectId, limit: int, offset: int) -> list[Project]:
        return await Project.find(
            {"user_id": user_id, "deleted_at": None},
            sort=[("updated_at", -1)],
            skip=offset,
            limit=limit,
        ).to_list()
