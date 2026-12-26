from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "docchase",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        # Runs daily at 09:30 IST; task filters to reminder days 1, 5, and 8
        "monthly-gst-chase": {
            "task": "app.workers.tasks.run_monthly_chase_task",
            "schedule": crontab(hour=9, minute=30),
        },
    },
)
