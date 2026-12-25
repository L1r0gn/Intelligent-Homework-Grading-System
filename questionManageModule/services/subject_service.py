"""科目 / 题型等题目元数据的创建与授权科目查询。"""
import json
import logging

from django.http import JsonResponse
from django.utils.text import slugify

from ..models import ProblemType, Subject

logger = logging.getLogger(__name__)


def get_authorized_subjects(user):
    """返回学生（user_attribute == 1）的授权科目 queryset；非学生返回 None。"""
    if user.user_attribute == 1:
        return user.authorized_subjects.all()
    return None


def create_subject(request):
    """处理创建新科目的AJAX请求。"""
    return _ajax_create_model_instance(request, Subject, '科目')


def create_problem_type(request):
    """处理创建新题型的AJAX请求。"""
    return _ajax_create_model_instance(request, ProblemType, '题型')


def _ajax_create_model_instance(request, model_class, model_name_singular):
    """
    通用辅助函数：通过AJAX创建一个模型实例（例如 Subject 或 ProblemType）。
    - request: Django request对象。
    - model_class: 要创建的模型类 (e.g., Subject).
    - model_name_singular: 模型的单数名称，用于错误消息 (e.g., '科目').
    """
    try:
        data = json.loads(request.body)
        name = data.get('name', '').strip()

        if not name:
            return JsonResponse({'error': f'{model_name_singular}名称不能为空。'}, status=400)

        if model_class.objects.filter(name=name).exists():
            return JsonResponse({'error': f'{model_name_singular} "{name}" 已存在。'}, status=400)

        kwargs = {'name': name}
        code = data.get('code', '').strip()
        if code:
            kwargs['code'] = code
        elif hasattr(model_class, 'code'):
            base_code = slugify(name)[:50]
            if not base_code:
                base_code = name[:50]
            code = base_code
            counter = 1
            while model_class.objects.filter(code=code).exists():
                suffix = f'-{counter}'
                code = f'{base_code[:50-len(suffix)]}{suffix}'
                counter += 1
            kwargs['code'] = code

        new_instance = model_class.objects.create(**kwargs)
        return JsonResponse({'id': new_instance.id, 'name': new_instance.name}, status=201)

    except json.JSONDecodeError:
        return JsonResponse({'error': '无效的JSON数据。'}, status=400)
    except Exception as e:
        logger.error(f'AJAX创建{model_name_singular}失败: {str(e)}', exc_info=True)
        return JsonResponse({'error': '服务器内部错误。'}, status=500)
