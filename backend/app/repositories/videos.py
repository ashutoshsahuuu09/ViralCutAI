from beanie import PydanticObjectId

from app.models.documents import UploadedVideo


class VideoRepository:
    @staticmethod
    async def get_owned(video_id: PydanticObjectId, user_id: PydanticObjectId) -> UploadedVideo | None:
        return await UploadedVideo.find_one({"_id": video_id, "user_id": user_id, "deleted_at": None})
