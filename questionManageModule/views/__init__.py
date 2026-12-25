"""questionManageModule 视图包：兼容旧 views.py 的导入路径。"""
import logging

# 保留旧 views.admin_required 的导入路径（实现统一来自 userManageModule.decorators）
from userManageModule.decorators import admin_required
from ..services.problem_service import handle_problem_creation
from .import_views import (
    download_import_template,
    question_batch_import_json,
    question_import_review,
)
from .knowledge_point_views import (
    knowledge_point_create,
    knowledge_point_delete,
    knowledge_point_list,
    knowledge_point_update,
)
from .meta_views import (
    _ajax_create_model_instance,
    ajax_create_problem_type,
    ajax_create_subject,
    problem_meta_data,
    wx_upload_image,
)
from .problem_views import (
    question_batch_action,
    question_create,
    question_delete,
    question_detail,
    question_list,
    question_update,
)
from .wx_views import (
    wx_get_question_by_id,
    wx_get_student_stats,
    wx_question_detail_random,
    wx_search_questions,
)

logger = logging.getLogger(__name__)

__all__ = [
    'admin_required',
    'handle_problem_creation',
    'knowledge_point_list',
    'knowledge_point_create',
    'knowledge_point_update',
    'knowledge_point_delete',
    'question_list',
    'question_detail',
    'question_create',
    'question_update',
    'question_delete',
    'question_batch_action',
    'wx_question_detail_random',
    'download_import_template',
    'question_batch_import_json',
    'question_import_review',
    'ajax_create_subject',
    'ajax_create_problem_type',
    '_ajax_create_model_instance',
    'wx_search_questions',
    'wx_get_question_by_id',
    'wx_get_student_stats',
    'wx_upload_image',
    'problem_meta_data',
]
