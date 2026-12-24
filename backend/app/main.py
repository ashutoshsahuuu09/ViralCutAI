import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import analysis, auth, editing, projects, videos
from app.core.config import get_settings
from app.database.connection import connect_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = await connect_database(settings)
    app.state.mongo_client = client
    yield
    await client.close()


api = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

for route in (auth.router, projects.router, videos.router, analysis.router, editing.router):
    api.include_router(route, prefix=settings.api_prefix)


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@api.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    logging.getLogger("viralcut.api").error(
        "Unhandled error for %s %s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(status_code=500, content={"detail": "Unexpected server error"})


app = CORSMiddleware(
    app=api,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$" if settings.environment == "development" else None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
