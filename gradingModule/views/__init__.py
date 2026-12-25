"""gradingModule 视图包：按页面 / JSON 接口 / 媒体拆分为 pages、api、media。

保留对既有 `from gradingModule import views` 用法与属性的兼容。
"""
import logging

from ..tasks import process_and_grade_submission
from .api import (
    getASubmission,
    getSubmissionsByAssignmentId,
    showMySubmissions,
    submission_collection,
    submissionprocess,
    wx_redo_problem,
)
from .media import serve_submission_image
from .pages import (
    regrade_submission_view,
    submission_batch_action,
    submission_detail,
    submission_list,
)

# 兼容旧外部引用 `from gradingModule.views import logger`（模块内部各自使用
# logging.getLogger(__name__)）。
logger = logging.getLogger(__name__)

__all__ = [
    'getASubmission',
    'getSubmissionsByAssignmentId',
    'logger',
    'process_and_grade_submission',
    'regrade_submission_view',
    'serve_submission_image',
    'showMySubmissions',
    'submission_batch_action',
    'submission_collection',
    'submission_detail',
    'submission_list',
    'submissionprocess',
    'wx_redo_problem',
]
