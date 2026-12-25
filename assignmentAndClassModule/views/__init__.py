"""作业与班级模块视图包：re-export 全部对外视图名与必要模块属性。"""
from ..selectors import SUBMISSION_STATUS_TEXT
from .api_student import get_student_homework_detail, student_assignments
from .api_teacher import (
    batch_push_assignments,
    delete_assignment,
    push_assignment,
    teacher_get_assignments,
    teacher_get_assignments_detail,
    teacher_get_students_assignments_list,
    update_assignment,
)
from .pages import assignment_detail_web, assignment_list_web, student_homework

__all__ = [
    'SUBMISSION_STATUS_TEXT',
    'assignment_detail_web',
    'assignment_list_web',
    'batch_push_assignments',
    'delete_assignment',
    'get_student_homework_detail',
    'push_assignment',
    'student_assignments',
    'student_homework',
    'teacher_get_assignments',
    'teacher_get_assignments_detail',
    'teacher_get_students_assignments_list',
    'update_assignment',
]
