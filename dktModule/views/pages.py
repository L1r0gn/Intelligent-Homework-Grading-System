"""DKT 页面视图。"""
import json
import logging

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from userManageModule.models import User

from .api import get_student_mastery_view

logger = logging.getLogger(__name__)


@login_required
def my_mastery_view(request):
    """
    显示当前登录用户的 DKT 知识掌握度预测。
    学生只能查看自己的，老师和管理员可以查看所有学生的
    """
    user = request.user

    # 检查用户权限
    is_teacher_or_admin = user.user_attribute in [2, 3, 4]  # 老师、管理员、超级管理员

    if is_teacher_or_admin:
        # 如果是老师或管理员，重定向到学生列表页面
        return student_list_view(request)
    else:
        # 学生只能查看自己的
        student_id = user.id
        response = get_student_mastery_view(request, student_id)

        if response.status_code == 200:
            data = json.loads(response.content)
            logger.info(f"user {request.user.id} request dkt data, data:{data}")
            return render(request, 'dktModule/my_mastery.html', {'dkt_data': data})
        else:
            error_message = json.loads(response.content).get('error', '未知错误')
            return render(request, 'dktModule/my_mastery.html', {'error': error_message})


@login_required
def student_list_view(request):
    """
    显示学生列表，供老师和管理员选择查看哪个学生的学习情况。
    """
    user = request.user

    # 验证权限
    if user.user_attribute not in [2, 3, 4]:  # 非老师、管理员、超级管理员
        return render(request, 'dktModule/student_list.html', {
            'error': '您没有权限访问此页面，只有老师和管理员可以查看。'
        })

    # 获取所有学生（排除老师和管理员）
    students = User.objects.filter(user_attribute=1).order_by('username')

    # 如果有班级关联，优先显示同班级的学生
    if user.class_in.exists():
        user_classes = user.class_in.all()
        class_students = User.objects.filter(class_in__in=user_classes, user_attribute=1).distinct().order_by('username')
        other_students = students.exclude(id__in=class_students.values('id'))
    else:
        class_students = students
        other_students = User.objects.none()

    context = {
        'class_students': class_students,
        'other_students': other_students,
        'is_teacher_or_admin': True
    }

    return render(request, 'dktModule/student_list.html', context)


@login_required
def view_student_mastery(request, student_id):
    """
    老师和管理员查看特定学生的学习情况。
    """
    user = request.user

    # 验证权限
    if user.user_attribute not in [2, 3, 4]:  # 非老师、管理员、超级管理员
        return render(request, 'dktModule/my_mastery.html', {
            'error': '您没有权限查看其他学生的学习情况。'
        })

    # 调用现有的 API 视图逻辑来获取数据
    response = get_student_mastery_view(request, student_id)


    if response.status_code == 200:
        data = json.loads(response.content)

        # test - wrong
        logger.info(data)

        student = get_object_or_404(User, id=student_id)
        logger.info(f"teacher {user.wx_nickName} fetch student {student.wx_nickName} dkt data")

        return render(request, 'dktModule/my_mastery.html', {
            'dkt_data': data,
            'is_teacher_viewing': True,
            'current_user': user
        })
    else:
        error_message = json.loads(response.content).get('error', '未知错误')
        return render(request, 'dktModule/my_mastery.html', {'error': error_message})
