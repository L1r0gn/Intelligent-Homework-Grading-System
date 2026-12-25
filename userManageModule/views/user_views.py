"""用户管理视图（网页端与小程序端）。"""
import json
import logging

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .. import selectors
from ..decorators import admin_required, jwt_login_required
from ..forms import UserAddForm
from ..models import User, className
from ..serializers import UserProfileUpdateSerializer
from ..services import auth_service, user_service

logger = logging.getLogger(__name__)


@admin_required(log_denial=True)
def user_list(request):
    """
    显示所有用户的列表页面，带搜索和筛选功能。
    """
    # 获取搜索参数
    search_query = request.GET.get('q', '')
    user_attribute = request.GET.get('attribute', '')
    gender = request.GET.get('gender', '')
    status_filter = request.GET.get('status', '')

    # 获取用户（应用搜索与筛选）
    queryset = selectors.get_user_list_queryset(
        search_query=search_query,
        user_attribute=user_attribute,
        gender=gender,
        status_filter=status_filter,
    )

    # 准备筛选选项数据
    attributes = [
        {'id': 0, 'name': '访客'},
        {'id': 1, 'name': '学生'},
        {'id': 2, 'name': '教师'},
        {'id': 3, 'name': '管理员'},
        {'id': 4, 'name': '超级管理员'}
    ]

    genders = [
        {'id': 0, 'name': '未知'},
        {'id': 1, 'name': '男'},
        {'id': 2, 'name': '女'}
    ]

    context = {
        'queryset': queryset,
        'search_query': search_query,
        'current_attribute': int(user_attribute) if user_attribute else None,
        'current_gender': int(gender) if gender else None,
        'current_status': status_filter if status_filter else None,
        'attributes': attributes,
        'genders': genders,
    }

    return render(request, "user_list.html", context)


@jwt_login_required
def wx_user_list(request, user_id):
    """
    为微信小程序端提供指定用户的详细信息。
    """
    data = selectors.serializeUserInfo(user_id)
    logger.info('发送%s(%s)用户数据到微信小程序端', data.get('username'), data.get('wx_nickName'))
    return JsonResponse({'data': data}, status=200)


@admin_required(log_denial=True)
def user_add(request):
    """
    处理管理员在网页端添加新用户的请求。
    """
    if request.method == 'POST':
        form = UserAddForm(request.POST)
        if form.is_valid():
            user_service.create_user_from_form(form)
            messages.success(request, '用户添加成功！')
            return redirect('/user/users/')
    else:
        form = UserAddForm()

    return render(request, "user_add.html", {'form': form})


@admin_required(log_denial=True)
def user_delete(request, user_id):
    """
    处理管理员删除用户的请求。
    """
    user = get_object_or_404(User, id=user_id)
    user_service.delete_user(user)
    messages.success(request, '用户删除成功')
    return redirect('user:user_list')


@admin_required(log_denial=True)
def user_edit(request, user_id):
    """
    处理管理员编辑用户信息的请求（网页端）。
    """
    user = get_object_or_404(User, id=user_id)  # 获取要编辑的用户
    logger.info(f'正在编辑 {user.username} 的数据')

    if request.method == "GET":
        # 显示预填充的表单
        from questionManageModule.models import Subject

        class_list = className.objects.all()  # 获取所有班级
        subjects = Subject.objects.all()
        user_subject_ids = list(user.authorized_subjects.values_list('id', flat=True))
        return render(request, "user_edit.html", {
            'user': user,  # 当前用户数据
            'class_list': class_list,  # 班级列表（用于下拉框）
            'subjects': subjects,
            'user_subject_ids': user_subject_ids,
        })

    # 处理 POST 请求（表单提交）
    if request.method == "POST":
        nickname = request.POST.get('nickName')
        password = request.POST.get('password')
        username = request.POST.get('username')
        phone = request.POST.get('phone')
        gender = request.POST.get('gender')
        user_attribute = request.POST.get('userAttribute')
        class_in_id = request.POST.get('classInfo')

        try:
            # 更新用户字段
            user_service.update_user_by_admin(
                user,
                request.user,
                nickname=nickname,
                password=password,
                username=username,
                phone=phone,
                gender=gender,
                user_attribute=user_attribute,
                class_in_id=class_in_id,
                subject_ids=request.POST.getlist('subjects'),
            )

            logger.info(f'用户 {user.username} 信息更新成功')
            messages.success(request, '用户信息更新成功')
            return redirect('user:user_list')  # 重定向到列表页

        except PermissionError:
            messages.error(request, "只有超级管理员可以设置超级管理员权限。")
            return redirect('user:user_list')
        except ValueError as e:
            logger.error(f"输入数据格式错误：{str(e)}")
            messages.error(request, f"输入数据格式错误：{str(e)}")
        except className.DoesNotExist:
            logger.error("所选班级不存在")
            messages.error(request, "所选班级不存在")
        except Exception as e:
            logger.error(f"更新用户 {user.id} 失败: {e}")
            messages.error(request, f"更新失败：{str(e)}")

        # 如果发生错误，重新渲染页面
        return render(request, "user_edit.html", {
            'user': user,
            'class_list': className.objects.all()
        })


@csrf_exempt
@jwt_login_required
def wx_user_edit(request, user_id):
    """
    处理微信小程序端用户编辑自己信息的请求。
    """
    user = get_object_or_404(User, id=user_id)
    if request.method == "GET":
        response_data = selectors.build_wx_user_edit_get_data(user)
        return JsonResponse(response_data)
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            logger.info('收到了用户发送的数据：%s', data)
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON format'}, status=400)

        try:
            user_service.update_user_from_wx(user, data)
        except className.DoesNotExist:
            return JsonResponse({'error': '班级不存在'}, status=400)

        response_data = selectors.build_wx_user_edit_post_data(user)
        return JsonResponse(response_data)


@admin_required(log_denial=True)
def pending_teachers(request):
    """
    显示所有待审核的教师账号（is_active=False 且 user_attribute=2）。
    管理员可以在此进行通过/拒绝操作。
    """
    pending = selectors.get_pending_teachers()
    return render(request, 'pending_teachers.html', {'pending_list': pending})


@admin_required(log_denial=True)
def approve_teacher(request, user_id):
    """
    审核通过教师账号，将 is_active 设为 True。
    """
    user = get_object_or_404(User, id=user_id, user_attribute=2)
    if auth_service.approve_teacher(user):
        messages.success(request, f'教师 {user.wx_nickName or user.username} 审核通过！')
    else:
        messages.info(request, f'用户 {user.wx_nickName or user.username} 已被审核通过，无需重复操作。')
    return redirect('user:teacher_pending')


@admin_required(log_denial=True)
def reject_teacher(request, user_id):
    """
    拒绝教师注册申请，删除该用户。
    """
    user = get_object_or_404(User, id=user_id, user_attribute=2)
    name = auth_service.reject_teacher(user)
    messages.success(request, f'已拒绝 {name} 的注册申请。')
    return redirect('user:teacher_pending')


class UserProfileUpdateView(generics.UpdateAPIView):
    """
    用户更新个人信息的API视图
    """
    serializer_class = UserProfileUpdateSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        # 始终返回当前登录用户
        return self.request.user

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        return Response({
            "message": "个人信息更新成功",
            "data": serializer.data
        }, status=status.HTTP_200_OK)


# --------------------------------------------------------------------------
# 小程序：头像上传
# --------------------------------------------------------------------------
@csrf_exempt
@jwt_login_required
def wx_upload_avatar(request):
    """
    小程序：上传并更新当前用户头像。

    POST multipart/form-data，文件字段名 avatar（兼容 file）。
    成功返回 {"success": true, "url": "<绝对地址>"}，同时写入 User.wx_avatar。
    """
    if request.method != 'POST':
        return JsonResponse({'code': 405, 'error': '仅支持 POST'}, status=405)

    upload = request.FILES.get('avatar') or request.FILES.get('file')
    if not upload:
        return JsonResponse({'code': 400, 'error': '缺少文件字段 avatar'}, status=400)

    try:
        url = user_service.update_user_avatar(request.user, upload, request.build_absolute_uri)
    except ValueError as e:
        return JsonResponse({'code': 400, 'error': str(e)}, status=400)

    return JsonResponse({'success': True, 'url': url}, status=200)
