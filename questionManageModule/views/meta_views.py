"""题目元数据、AJAX 创建科目/题型与通用图片上传视图。"""
from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from coreModule.uploads import save_image
from userManageModule.decorators import admin_required, jwt_login_required

from ..models import KnowledgePoint, ProblemTag, ProblemType, Subject
# 保留旧私有 helper 的可导入路径（实现位于 services.subject_service）
from ..services.subject_service import (
    _ajax_create_model_instance,
    create_problem_type,
    create_subject,
)


@admin_required(preserve_next=True, on_denied='dashboard')
@require_http_methods(["POST"])
def ajax_create_subject(request):
    """处理创建新科目的AJAX请求"""
    return create_subject(request)


@admin_required(preserve_next=True, on_denied='dashboard')
@require_http_methods(["POST"])
def ajax_create_problem_type(request):
    """处理创建新题型的AJAX请求"""
    return create_problem_type(request)


@jwt_login_required
def problem_meta_data(request):
    """
    获取创建题目所需的元数据。

    功能描述:
        该视图为前端提供创建新题目时所需的各种下拉选项数据，
        包括题目类型、科目、标签以及所有知识点。

    Args:
        request (Request): DRF的Request对象。

    Returns:
        JsonResponse:
            - 成功 (HTTP 200 OK): 返回一个包含problemTypes, subjects, tags, knowledgePoints列表的JSON对象。
            - 失败 (HTTP 500): 如果查询过程中发生错误。
    """
    try:
        problem_types = ProblemType.objects.filter(is_active=True).values('id', 'name', 'code')
        subjects = Subject.objects.all().values('id', 'name', 'code')
        tags = ProblemTag.objects.all().values('id', 'name', 'color')

        # === 修改点 4：返回所有知识点 ===
        # 前端可以根据 subjects[i].id 来过滤显示的知识点，或者在这里直接按科目分组返回
        # 这里为了通用，返回所有，并带上 subject_id
        knowledge_points = KnowledgePoint.objects.all().values('id', 'name', 'subject_id')

        return JsonResponse({
            'success': True,
            'data': {
                'problemTypes': list(problem_types),
                'subjects': list(subjects),
                'tags': list(tags),
                'knowledgePoints': list(knowledge_points)  # 新增
            }
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


# --------------------------------------------------------------------------
# 小程序：通用图片上传（作业内容配图等）
# --------------------------------------------------------------------------
@csrf_exempt
@jwt_login_required
def wx_upload_image(request):
    """
    通用图片上传。教师/管理员可用于作业内容配图、题目附件预览等。

    POST multipart/form-data，文件字段名 file（兼容 image）。
    成功返回 {"success": true, "url": "<绝对地址>"}。
    """
    if request.method != 'POST':
        return JsonResponse({'code': 405, 'error': '仅支持 POST'}, status=405)

    if request.user.user_attribute < 2:
        return JsonResponse({'code': 403, 'error': '仅教师及以上可上传'}, status=403)

    upload = request.FILES.get('file') or request.FILES.get('image')
    if not upload:
        return JsonResponse({'code': 400, 'error': '缺少文件字段 file'}, status=400)

    try:
        rel_path = save_image(upload, f'uploads/{timezone.now():%Y/%m}')
    except ValueError as e:
        return JsonResponse({'code': 400, 'error': str(e)}, status=400)

    url = request.build_absolute_uri(settings.MEDIA_URL + rel_path)
    return JsonResponse({'success': True, 'url': url}, status=200)
