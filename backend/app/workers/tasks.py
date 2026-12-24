import asyncio

from app.workers.celery_app import celery_app
from app.workers.pipeline import analyze_job, render_job


@celery_app.task(name="viralcut.analyze_video", bind=True, max_retries=2)
def analyze_video(self, job_id: str) -> None:
    try:
        if not asyncio.run(analyze_job(job_id)):
            raise RuntimeError("Analysis pipeline failed")
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30)


@celery_app.task(name="viralcut.render_video", bind=True, max_retries=2)
def render_video(self, job_id: str) -> None:
    try:
        if not asyncio.run(render_job(job_id)):
            raise RuntimeError("Render pipeline failed")
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30)
