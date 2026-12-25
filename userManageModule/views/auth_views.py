"""认证、注册与个人中心视图。"""
import json
import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt

from ..forms import UserRegistrationForm
from ..models import User
from ..services import auth_service, user_service

logger = logging.getLogger(__name__)


@login_required(login_url='user:login')
def user_profile(request):
    """
    用户个人中心视图
    允许用户查看和编辑自己的基本信息
    """
    user = request.user
    if request.method == 'POST':
        nick_name = request.POST.get('nickName')
        phone = request.POST.get('phone')

        # 简单验证和更新
        try:
            user_service.update_profile_from_post(user, nick_name, phone)
        except ValueError:
            messages.error(request, '电话号码格式不正确')
            return render(request, 'user_profile.html', {'user': user})

        messages.success(request, '个人信息更新成功')
        return redirect('user:profile')

    return render(request, 'user_profile.html', {'user': user})


@csrf_exempt
def wx_login(request):
    """
    处理微信小程序登录请求
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    try:
        # 从 request.body 中获取原始 JSON 数据并解析
        json_data = json.loads(request.body)
        code = json_data.get('code')
    except (json.JSONDecodeError, AttributeError):
        return JsonResponse({'error': 'Invalid JSON or missing request body'}, status=400)

    if not code:
        return JsonResponse({'error': 'Missing code'}, status=400)

    payload, status_code = auth_service.wx_login_with_code(code)
    return JsonResponse(payload, status=status_code)


def login_view(request):
    """
    处理网页端用户的登录请求。
    """
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            if not username:
                logger.info('username error')
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                next_url = request.GET.get('next')
                # 默认跳到用户列表；next 为空时不能直接 redirect(None)
                return redirect(next_url or 'user:user_list')
            else:
                # 检查用户是否存在但被禁用（is_active=False）
                try:
                    inactive_user = User.objects.get(username=username)
                    if not inactive_user.is_active:
                        messages.error(request, "该账号尚未通过审核，请等待管理员审核通过后登录。")
                    else:
                        messages.error(request, "用户名或密码错误，请重试。")
                except User.DoesNotExist:
                    messages.error(request, "用户名或密码错误，请重试。")
        else:
            # 显示表单验证错误（包括账号未激活等）
            for field, errors in form.errors.items():
                for error in errors:
                    if "inactive" in error.lower() or "未激活" in error:
                        messages.error(request, "该账号尚未通过审核，请等待管理员审核通过后登录。")
                    else:
                        messages.error(request, f"{error}")
            logger.info(form.errors)
    else:
        form = AuthenticationForm()

    return render(request, 'login.html', {'form': form})


def logout_view(request):
    """
    处理用户的注销请求。
    """
    logout(request)
    return redirect('user:login')


def user_register(request):
    """
    处理用户的公开注册请求（网页端）。
    教师注册后需管理员审核（is_active=False），学生注册后直接激活。
    """
    if request.method == 'GET':
        form = UserRegistrationForm()
        return render(request, 'user_register.html', {'form': form})
    elif request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user_attribute = int(form.cleaned_data['user_attribute'])

            try:
                # 使用 form.save() 创建用户，教师注册设置为待审核状态
                auth_service.register_user(form, user_attribute)

                if user_attribute == 2:
                    messages.success(request, '注册成功！教师账号需要管理员审核，审核通过后方可登录。')
                else:
                    messages.success(request, '注册成功！')

                return redirect('user:login')

            except Exception as e:
                logger.error(f"用户注册失败: {e}")
                messages.error(request, f'注册失败：{str(e)}')
                return render(request, 'user_register.html', {'form': form})
        else:
            return render(request, 'user_register.html', {'form': form})
