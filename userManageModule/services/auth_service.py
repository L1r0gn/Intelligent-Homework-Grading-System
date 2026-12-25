"""认证、注册与教师审核相关业务逻辑。"""
import logging

import requests
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken

from ..models import User

logger = logging.getLogger(__name__)


def wx_login_with_code(code):
    """
    使用微信小程序 code 换取 openid 并完成登录/注册。

    返回 (payload, status_code)，与旧 wx_login 视图的响应保持一致。
    """
    try:
        appid = settings.WECHAT_APPID
        secret = settings.WECHAT_SECRET
        url = f"https://api.weixin.qq.com/sns/jscode2session?appid={appid}&secret={secret}&js_code={code}&grant_type=authorization_code"

        resp = requests.get(url)
        data = resp.json()
        openid = data.get('openid')

        if not openid:
            logger.error(f"WeChat login failed: {data}")
            return {'error': f"WeChat login failed: {data.get('errmsg', '')}"}, 401

        # 根据 openid 查找或创建用户
        user, created = User.objects.get_or_create(
            openid=openid,
            defaults={'username': openid}  # 首次创建时，可以用 openid 作为默认用户名
        )

        # 修复可能存在的用户名为空的情况
        if not user.username:
            user.username = openid
            user.save()

        # 为用户生成 JWT Token
        refresh = RefreshToken.for_user(user)
        # 返回 access 和 refresh token，与前端期望一致
        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user_id': user.id,
        }, 200
    except Exception as e:
        logger.error(f"wx_login internal error: {e}", exc_info=True)
        return {'error': 'Internal server error'}, 500


def register_user(form, user_attribute):
    user = form.save()
    if user_attribute == 2:
        user.is_active = False
        user.save()
    return user


def approve_teacher(user):
    """审核通过教师账号；已是激活状态时返回 False。"""
    if user.is_active:
        return False
    user.is_active = True
    user.save()
    return True


def reject_teacher(user):
    """拒绝教师注册申请并删除用户，返回用于提示的显示名。"""
    name = user.wx_nickName or user.username
    user.delete()
    return name
