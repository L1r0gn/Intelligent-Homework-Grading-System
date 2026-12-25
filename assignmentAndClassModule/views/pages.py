"""页面视图：作业后台管理页面与学生端页面。"""
from django.shortcuts import render
from rest_framework_simplejwt.tokens import RefreshToken

from userManageModule.decorators import admin_required

from .. import selectors


@admin_required
def assignment_list_web(request):
    """
    后台管理：作业列表视图
    """
    context = selectors.get_assignment_list_context(request.GET)
    return render(request, 'assignment_list.html', context)


@admin_required
def assignment_detail_web(request, assignment_id):
    """
    后台管理：作业详情视图
    """
    context = selectors.get_assignment_detail_context(assignment_id)
    return render(request, 'assignment_detail.html', context)


def student_homework(request):
    context = {}
    if request.user.is_authenticated:
        refresh = RefreshToken.for_user(request.user)
        context['initial_access_token'] = str(refresh.access_token)
        context['initial_refresh_token'] = str(refresh)
        context['initial_user_id'] = request.user.id
        context['initial_username'] = request.user.wx_nickName or request.user.username
    return render(request, 'student_homework.html', context)
