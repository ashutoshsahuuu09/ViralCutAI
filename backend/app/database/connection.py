from beanie import init_beanie
from pymongo import AsyncMongoClient

from app.core.config import Settings
from app.models.documents import DOCUMENT_MODELS


async def connect_database(settings: Settings) -> AsyncMongoClient:
    client = AsyncMongoClient(settings.mongodb_url.get_secret_value(), serverSelectionTimeoutMS=10000, tz_aware=True)
    await client.admin.command("ping")
    await init_beanie(database=client[settings.database_name], document_models=DOCUMENT_MODELS)
    return client
