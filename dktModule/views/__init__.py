"""DKT 视图包：页面视图（pages）与 JSON 接口（api）。"""
from .api import get_student_mastery_view
from .pages import my_mastery_view, student_list_view, view_student_mastery
from ..services.prediction_service import _load_dkt_model

__all__ = [
    'get_student_mastery_view',
    'my_mastery_view',
    'student_list_view',
    'view_student_mastery',
]
