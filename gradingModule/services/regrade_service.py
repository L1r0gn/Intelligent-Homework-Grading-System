"""重新批改业务逻辑：单条重批与批量重批/删除。"""
import logging

from django.shortcuts import get_object_or_404

from ..models import Submission
from ..tasks import process_and_grade_submission

logger = logging.getLogger(__name__)


def _reset_submission_for_regrade(submission):
    """把提交重置为待批改并清空旧结果，等待批改任务重新接手。"""
    submission.status = Submission.STATUS_PENDING  # 重新排队，等批改任务接手
    submission.score = None  # 清空之前的分数
    # 该模型没有 grading_result 字段，过去这行赋值只落在内存里、从不入库；
    # 想给老师看到"正在重新批改"的提示，必须写进真实存在的 justification。
    submission.justification = "正在重新加入批改队列..."
    submission.save(update_fields=['status', 'score', 'justification'])


def regrade_submission(submission_id):
    """单条重新批改：重置状态并投递异步任务。"""
    # 安全地获取指定的提交对象，如果不存在则会返回404错误
    submission = get_object_or_404(Submission, pk=submission_id)
    # (推荐) 在重新提交任务前，可以先重置一下状态
    _reset_submission_for_regrade(submission)
    logger.info("%s is regrading", submission)
    logger.info("Regrading submission ID: %s", submission.id)
    # --- 这里是核心：调用您已有的Celery异步任务 ---
    process_and_grade_submission.delay(submission_id=submission.id)
    return submission


def perform_batch_action(action, selected_ids):
    """批量操作（regrade/delete），返回 (level, message) 供视图写 messages。"""
    try:
        # 获取选中的提交记录
        queryset = Submission.objects.filter(pk__in=selected_ids)
        selected_count = queryset.count()

        if action == 'regrade':
            # 批量重新批改
            for submission in queryset:
                # 重置状态为待批改，清空旧分数与旧评语
                _reset_submission_for_regrade(submission)
                # 调用异步任务重新批改
                process_and_grade_submission.delay(submission_id=submission.id)

            logger.info(f"批量重新批改 {selected_count} 个提交记录: {selected_ids}")
            return 'success', f'已成功将 {selected_count} 个提交记录加入重新批改队列'

        elif action == 'delete':
            # 批量删除
            deleted_count = queryset.count()
            queryset.delete()
            logger.info(f"批量删除 {deleted_count} 个提交记录: {selected_ids}")
            return 'success', f'已成功删除 {deleted_count} 个提交记录'

        else:
            return 'error', "不支持的操作类型"

    except Exception as e:
        logger.error(f"批量操作失败: {str(e)}")
        return 'error', f"批量操作失败: {str(e)}"
