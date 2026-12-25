"""学生端作业 JSON 接口。"""
from django.http import JsonResponse
from rest_framework.decorators import api_view

from userManageModule.decorators import jwt_login_required

from .. import selectors
from ..services import assignment_service


@jwt_login_required
def student_assignments(request):
    """
    学生获取自己的作业列表。

    功能描述:
        该视图供学生（已认证）调用，返回其所有已加入班级的作业列表。
        可以根据请求头中的 'ClassId' 筛选特定班级的作业。
        同时，会附带每份作业的当前状态（如待完成、已提交、已批改等）。
    """
    payload = selectors.get_student_assignments_payload(request.user, request.headers.get('ClassId'))
    return JsonResponse(payload)


@api_view(['GET'])
@jwt_login_required
def get_student_homework_detail(request, assignment_id):
    """
    学生获取单份作业的详细信息。

    功能描述:
        该视图供学生（已认证）调用，用于在做题页面加载特定作业的详细内容。
        它会返回作业信息、题目详情，以及学生过往的提交记录（如果存在）。
    """
    student = request.user
    assignment, error = selectors.get_student_homework_assignment(student, assignment_id)
    if error:
        payload, status_code = error
        return JsonResponse(payload, status=status_code)
    status_obj, created = assignment_service.ensure_assignment_status(assignment, student)
    payload = selectors.build_student_homework_detail_payload(assignment, status_obj)
    return JsonResponse(payload)
