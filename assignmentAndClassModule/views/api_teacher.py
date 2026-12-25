"""教师端作业 JSON 接口。"""
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response

from userManageModule.decorators import jwt_login_required

from .. import selectors
from ..services import assignment_service


@api_view(['POST'])
@jwt_login_required
@csrf_exempt
@transaction.atomic  # --- 使用事务确保数据一致性 ---
def push_assignment(request):
    """
    老师发布新作业。

    功能描述:
        该视图允许教师（已认证）通过一个请求同时完成“创建新题目”和“将该题目作为作业发布给指定班级”两个操作。
        它在一个数据库事务中处理所有逻辑，确保数据的一致性。
    """
    if request.method == 'POST':
        payload, status_code = assignment_service.create_assignment_with_problem(request)
        return Response(payload, status=status_code)


@api_view(['POST'])
@jwt_login_required
@csrf_exempt
@transaction.atomic
def batch_push_assignments(request):
    """
    批量发布作业（从题库选题逻辑）。
    """
    payload, status_code = assignment_service.batch_create_assignments(request)
    return Response(payload, status=status_code)


@api_view(['POST'])
@jwt_login_required
@csrf_exempt
@transaction.atomic
def update_assignment(request, assignment_id):
    """
    编辑/更新作业信息
    支持更新：标题、描述、截止时间、自定义提示词、题目内容、答案、解析、知识点、难度、分值、科目、题目类型
    """
    payload, status_code = assignment_service.update_assignment_details(request, assignment_id)
    return Response(payload, status=status_code)


@jwt_login_required
def teacher_get_assignments(request, class_id):
    """
    老师获取指定班级的作业列表。

    功能描述:
        该视图供教师（已认证）调用，返回其在特定班级（由class_id指定）发布的所有作业列表。
    """
    if request.method == 'GET':
        payload = selectors.get_teacher_assignments_payload(request.user, class_id)
        return JsonResponse(payload)


@jwt_login_required
def teacher_get_assignments_detail(request, class_id, assignment_id):
    """
    老师获取单个作业的统计详情。

    功能描述:
        该视图供教师（已认证）调用，返回特定班级下单个作业的详细统计信息，
        包括总人数、已提交人数等，以及完整的题目信息用于编辑。
    """
    if request.method == 'GET':
        payload, status_code = selectors.get_teacher_assignment_detail_payload(
            request.user, class_id, assignment_id
        )
        return JsonResponse(payload, status=status_code)


@jwt_login_required
def teacher_get_students_assignments_list(request, class_id, assignment_id):
    """
    老师获取某作业下所有学生的提交列表。

    功能描述:
        该视图供教师（已认证）调用，返回指定作业下，班级内所有学生的提交状态和分数列表。
        用于教师查看和管理学生的作业完成情况。
    """
    if request.method == 'GET':
        payload, status_code = selectors.get_students_assignments_payload(
            request.user, class_id, assignment_id
        )
        return JsonResponse(payload, status=status_code)


# --------------------------------------------------------------------------
# 小程序：删除作业
# --------------------------------------------------------------------------
@csrf_exempt
@jwt_login_required
def delete_assignment(request, assignment_id):
    """
    删除作业。仅布置该作业的教师本人或管理员可操作。

    DELETE /api/v1/assignments/<id>/delete/（小程序用 DELETE，这里也兼容 POST）
    删除会级联清除 AssignmentStatus（学生作业状态），但学生已提交的 Submission 记录保留。
    """
    if request.method not in ('DELETE', 'POST'):
        return JsonResponse({'code': 405, 'error': '仅支持 DELETE'}, status=405)

    payload, status_code = assignment_service.delete_assignment_record(request, assignment_id)
    return JsonResponse(payload, status=status_code)
