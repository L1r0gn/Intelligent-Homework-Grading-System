"""批改模块 JSON 接口视图。"""
from django.http import HttpResponseBadRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from userManageModule.decorators import jwt_login_required

from ..services import submission_service


@csrf_exempt
@jwt_login_required
def submissionprocess(request):
    """
    处理提交请求，包括异步处理和返回结果
    Args:
        request (HttpRequest): Django HTTP 请求对象
    Returns:
        JsonResponse: 包含提交信息的 JSON 响应
    """
    if request.method == 'GET':
        # GET 请求逻辑保持不变
        data = submission_service.list_basic_submissions(request.user)
        return JsonResponse(data, safe=False)
    elif request.method == 'POST':
        # 解析参数并校验题目/作业（迁移到 submission_service）
        parsed, error = submission_service.parse_submission_post(request)
        if error is not None:
            kind, content, status = error
            if kind == 'text':
                return HttpResponseBadRequest(content)
            return JsonResponse(content, status=status)

        # 创建提交并触发异步任务
        submission = submission_service.create_submission(request.user, parsed)

        # 立即返回响应给用户
        response_data = {
            'id': submission.id,
            'message': '提交成功，正在判题中...',
            # 'status': submission.status
        }
        return JsonResponse(response_data, status=200)
    else:
        return JsonResponse({'error': '不支持的请求方法'}, status=405)


@jwt_login_required
def showMySubmissions(request):
    """
    获取当前登录用户的所有提交记录。
    支持分页、筛选、排序功能，并可限制返回的记录数量。

    请求方法:
        GET

    参数:
        - page (int, optional): 当前页码，默认为 1。必须大于 0。
        - limit (int, optional): 每页返回的记录数，默认为 20。必须在 1 到 100 之间。
        - offset (int, optional): 偏移量，用于计算分页。如果同时提供 page 和 offset，page 优先。
        - querycounts (int, optional): 限制返回的记录总数。如果提供，将只返回前 querycounts 条记录，
                                      忽略分页参数 (page, limit, offset)。必须是正整数。
        - sort_by (str, optional): 排序字段和顺序，格式为 "字段:顺序"。
                                  支持字段: 'submitted_time', 'score', 'created_at' (同 submitted_time)。
                                  支持顺序: 'desc' (降序, 默认), 'asc' (升序)。
                                  例如: "submitted_time:desc"。
        - filter_by (str, optional): 筛选条件，格式为 "字段:值"。
                                   支持字段: 'status', 'question_type', 'problem_id'。
                                   例如: "status:GRADED"。
        - user_id (int, optional): 用于管理员查询其他用户的提交记录。非管理员用户尝试查询他人记录将返回权限错误。

    返回:
        JsonResponse: 包含提交记录列表、总数、当前页、每页限制和是否有更多记录。
                     示例:
                     {
                         "data": [
                             {
                                 "record_id": 1,
                                 "question_id": 101,
                                 "question_title": "数学题1",
                                 "user_answer": "...",
                                 "is_correct": true,
                                 "score": 100,
                                 "status": "GRADED",
                                 "created_at": "2023-01-01 10:00:00"
                             }
                         ],
                         "total_count": 50,
                         "page": 1,
                         "limit": 20,
                         "has_more": true
                     }

    错误响应:
        - 400 Bad Request: 参数校验失败 (e.g., page < 1, limit out of range, invalid querycounts)。
        - 403 Forbidden: 非管理员用户尝试查询其他用户提交记录。
        - 405 Method Not Allowed: 非 GET 请求。
        - 404 Not Found: (当 user_id 指定的用户不存在时)
        - 500 Internal Server Error: 服务器内部错误。
   """
    if request.method != "GET":
        return HttpResponseBadRequest("Method Not Allowed")

    payload, status = submission_service.list_my_submissions(request)
    return JsonResponse(payload, status=status)


@jwt_login_required
def getASubmission(request, submission_id):
    payload, status = submission_service.get_submission_for_user(request, submission_id)
    return JsonResponse(payload, status=status)


@csrf_exempt
@jwt_login_required
def getSubmissionsByAssignmentId(request, assignment_id):
    payload, status = submission_service.get_assignment_submissions(request, assignment_id)
    return JsonResponse(payload, safe=False, status=status)


@csrf_exempt
def submission_collection(request):
    """
    提交资源的统一入口（/api/v1/submissions/）：
    - POST：提交作业，交给 submissionprocess 处理
    - GET ：查询当前学生的提交列表，交给 showMySubmissions 处理
    """
    if request.method == 'POST':
        return submissionprocess(request)
    return showMySubmissions(request)


# --------------------------------------------------------------------------
# 小程序：重做题目
# --------------------------------------------------------------------------
@csrf_exempt
@jwt_login_required
def wx_redo_problem(request):
    """
    申请重做某道题。

    语义说明（重要）：本接口**只做资格校验，不修改任何历史数据**。
    提交接口本身允许同一学生对同一题多次提交，每次都会生成新的 Submission，
    所以「重做」在服务端等价于「允许再次提交」，历史作答记录保留可追溯。

    请求：POST JSON {"problem_id": <id>}（兼容 questionId）
    响应：{"code": 200, "success": true, "can_redo": true, "previous_submission_id": <id|null>}
          小程序端以 data.code === 200 判定成功。
   """
    payload, status = submission_service.redo_problem(request)
    return JsonResponse(payload, status=status)
