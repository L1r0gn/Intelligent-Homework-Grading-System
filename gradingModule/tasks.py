"""Celery 任务入口（薄封装）：批改主流程在 services/grading_pipeline.py。"""
import logging

from celery import shared_task

from .models import Submission
from .services import grading_pipeline
# 兼容旧内部命名：原 tasks.py 直接定义 _run_grading，保留为可导入属性。
from .services.grading_pipeline import _run_grading  # noqa: F401
from .services.ai.image_payload import (
    build_image_payload,
    encode_image_to_base64,
    is_publicly_reachable,
)
from .services.ai.vlm_client import grade_submission_with_ai

logger = logging.getLogger(__name__)


@shared_task
def process_and_grade_submission(submission_id=None):
    """Celery 任务入口：调用时只传 submission_id。

    用一层包装而不是把 try/except 塞进主流程，是为了兜住"未预料的异常"：
    一旦异常把状态卡在 GRADING，前端轮询永远等不到结果。
    """
    try:
        grading_pipeline.run_grading(submission_id=submission_id)
    except Exception as exc:
        logger.exception("❌ 批改任务异常终止（submission=%s）: %s", submission_id, exc)
        if submission_id:
            # 只有还没进终态的才标记失败，避免覆盖已经写好的批改结果
            Submission.objects.filter(id=submission_id).exclude(
                status__in=Submission.STATUS_TERMINAL
            ).update(status=Submission.STATUS_RUNTIME_ERROR)
        raise
