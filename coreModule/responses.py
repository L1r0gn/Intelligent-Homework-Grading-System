"""兼容式 JSON 响应工具。

重构期间对外 response 形状保持不变；新抽出的 service / view 可用这里的
helper 减少重复，但不得借机改变既有字段名或状态码约定。
"""
from django.http import JsonResponse


def json_success(data=None, **extra):
    """返回 `{success: True, ...}` 形式的响应。"""
    payload = {'success': True}
    if data is not None:
        payload['data'] = data
    payload.update(extra)
    return JsonResponse(payload)


def json_error(message, *, status=400, code=None, **extra):
    """返回错误响应；保持调用方传入的字段形状。"""
    payload = {'success': False, 'error': message}
    if code is not None:
        payload['code'] = code
    payload.update(extra)
    return JsonResponse(payload, status=status)
