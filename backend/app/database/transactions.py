from contextlib import asynccontextmanager
from typing import AsyncIterator

from pymongo import AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession


@asynccontextmanager
async def database_session(client: AsyncMongoClient, transactional: bool) -> AsyncIterator[AsyncClientSession]:
    async with client.start_session() as session:
        if transactional:
            async with session.start_transaction():
                yield session
        else:
            yield session
