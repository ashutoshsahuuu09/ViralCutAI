from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("viralcut", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 60 * 6,
    task_soft_time_limit=60 * 60 * 5 + 50 * 60,
    broker_connection_retry_on_startup=True,
)
