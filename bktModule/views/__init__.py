# BKT 模块视图包：统一导出页面视图与微信小程序接口视图。
from .api import (
    wx_class_knowledge_analytics,
    wx_predict_student_performance,
    wx_process_learning_event,
    wx_student_knowledge_profile,
    wx_student_kp_state,
    wx_student_kp_traces,
)
from .pages import (
    bkt_class_dashboard,
    bkt_student_dashboard,
    class_knowledge_analytics,
    knowledge_point_parameters,
    migrate_bkt_data,
    predict_student_performance,
    process_learning_event,
    student_knowledge_profile,
)

__all__ = [
    'bkt_student_dashboard',
    'bkt_class_dashboard',
    'student_knowledge_profile',
    'predict_student_performance',
    'class_knowledge_analytics',
    'knowledge_point_parameters',
    'process_learning_event',
    'migrate_bkt_data',
    'wx_student_knowledge_profile',
    'wx_predict_student_performance',
    'wx_class_knowledge_analytics',
    'wx_student_kp_state',
    'wx_student_kp_traces',
    'wx_process_learning_event',
]
