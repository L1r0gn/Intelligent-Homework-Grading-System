"""用户与班级模块视图包。

拆分自原 views.py 与 class_views.py，所有对外引用名在此统一 re-export。
"""
import logging

from ..decorators import admin_required, jwt_login_required, student_required, teacher_required
from ..selectors import serializeClassInfo, serializeUserInfo
from .auth_views import login_view, logout_view, user_profile, user_register, wx_login
from .user_views import (
    UserProfileUpdateView,
    approve_teacher,
    pending_teachers,
    reject_teacher,
    user_add,
    user_delete,
    user_edit,
    user_list,
    wx_upload_avatar,
    wx_user_edit,
    wx_user_list,
)
from .class_views import (
    class_add_student_view,
    class_add_teacher_view,
    class_create_view,
    class_delete_view,
    class_detail_view,
    class_edit_view,
    class_join_by_code_view,
    class_list_view,
    class_remove_student_view,
    class_remove_teacher_view,
    get_class_members,
    my_class_list_view,
    quit_class,
    search_students_api,
    userAddClass,
    wx_remove_class_member,
)

logger = logging.getLogger(__name__)

__all__ = [
    'admin_required',
    'jwt_login_required',
    'student_required',
    'teacher_required',
    'serializeClassInfo',
    'serializeUserInfo',
    'login_view',
    'logout_view',
    'user_profile',
    'user_register',
    'wx_login',
    'UserProfileUpdateView',
    'approve_teacher',
    'pending_teachers',
    'reject_teacher',
    'user_add',
    'user_delete',
    'user_edit',
    'user_list',
    'wx_upload_avatar',
    'wx_user_edit',
    'wx_user_list',
    'class_add_student_view',
    'class_add_teacher_view',
    'class_create_view',
    'class_delete_view',
    'class_detail_view',
    'class_edit_view',
    'class_join_by_code_view',
    'class_list_view',
    'class_remove_student_view',
    'class_remove_teacher_view',
    'get_class_members',
    'my_class_list_view',
    'quit_class',
    'search_students_api',
    'userAddClass',
    'wx_remove_class_member',
]
