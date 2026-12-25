"""提交记录相关业务逻辑：参数解析、创建、列表/详情查询与归属校验。"""
import json
import logging

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from userManageModule.models import User

from ..forms import SubmissionFilterForm
from ..models import Problem, Submission
from ..tasks import process_and_grade_submission

logger = logging.getLogger(__name__)


def parse_submission_post(request):
    """解析提交接口入参并校验题目/作业存在性。

    返回 (parsed, error)：成功时 error 为 None；失败时 error 为
    (kind, content, status)，kind 取 'text' 或 'json'，由视图转换为对应响应。
    """
    # 1. 解析json数据
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return None, ('text', 'JSON 解析错误', 400)
    else:
        # 当使用 wx.uploadFile 时，参数会在这里
        data = request.POST

    # 2. 从解析后的 data 字典中获取数据
    submitted_text = data.get('submitted_text')
    problem_id = data.get('questionId')
    choose_answer = data.get('selectedAnswer')  # 用于选择题
    userId = data.get('userId')
    submitted_image = request.FILES.get('submitted_image')  # 用于主观题

    ### important - decide use assignment/question ###
    source = data.get('from')
    if not source:
        return None, ('text', "请求必须包含 'from'", 400)

    if not problem_id:
        return None, ('text', "请求必须包含 'problem_id'", 400)
    try:
        problem = Problem.objects.get(id=problem_id)
    except Problem.DoesNotExist:
        return None, ('json', {'error': '指定的题目不存在'}, 404)

    # 身份一律以 JWT 为准，不能信任客户端传来的 userId，
    # 否则任意登录用户都能以他人身份提交（越权）。
    user = request.user
    if userId and str(userId) != str(user.id):
        logger.warning("用户 %s 提交时携带了不一致的 userId=%s，已忽略", user.id, userId)
    logger.info(f"用户 {user.wx_nickName}创建了新提交")

    # 参数与作业存在性先校验、后写库：避免"提交已落库才发现作业不存在"
    assignment = None
    if source == 'assignment':
        assignment_id = data.get('assignment_id')
        if not assignment_id:
            return None, ('text', "请求必须包含 'assignment_id'", 400)
        from assignmentAndClassModule.models import Assignment
        try:
            assignment = Assignment.objects.get(id=assignment_id)
        except Assignment.DoesNotExist:
            return None, ('json', {'error': '指定的作业不存在'}, 404)

    parsed = {
        'problem': problem,
        'assignment': assignment,
        'submitted_text': submitted_text,
        'choose_answer': choose_answer,
        'submitted_image': submitted_image,
    }
    return parsed, None


def create_submission(user, parsed):
    """在事务内创建 Submission 与 AssignmentStatus，并投递批改任务。"""
    problem = parsed['problem']
    assignment = parsed['assignment']

    # 提交记录与作业状态的写入放进同一事务：
    # 要么都落库，要么都不落，避免出现"有提交但没有作业状态"的孤儿数据
    with transaction.atomic():
        # 创建新的 submission 实例，保存图片
        submission = Submission.objects.create(
            problem=problem,
            student=user,
            submitted_text=parsed['submitted_text'],
            submitted_time=timezone.now(),
            submitted_image=parsed['submitted_image'],
            choose_answer=parsed['choose_answer'],
            # 刚提交 = 待批改（不是"批改中"）；批改任务接手后才会推进到 GRADING
            status=Submission.STATUS_PENDING,
            # 未批改不应有分数，否则会被统计进平均分、也会让"0 分"误导学生
            score=None,
            feedback='',
            justification='',
        )
        if assignment is not None:
            from assignmentAndClassModule.models import AssignmentStatus
            # 同一作业允许反复提交：状态记录指向【最新一次】提交。
            # 查找键必须是 (assignment, student)——与唯一约束一致；
            # 旧代码把 submission 放进查找键，学生第二次提交时会绕过
            # get() 直接 create，撞上唯一约束直接 500（且此时提交已落库）。
            assignment_status, created = AssignmentStatus.objects.get_or_create(
                assignment=assignment,
                student=user,
                defaults={
                    'submission': submission,
                    'submitted_at': timezone.now(),
                },
            )
            if not created:
                assignment_status.submission = submission
                assignment_status.submitted_at = timezone.now()
                assignment_status.save()
        # source == 'question'：单独刷题，只有 Submission，没有作业状态

    ### test
    submissions = Submission.objects.filter(student=user).order_by('-submitted_time')
    logger.info("用户 %s 当前共有 %d 条提交记录", user.wx_nickName, submissions.count())
    ### end test

    # 触发异步任务！使用 .delay() 方法，任务会被发送到 Celery 队列中等待执行
    process_and_grade_submission.delay(submission_id=submission.id)
    return submission


def list_basic_submissions(user):
    """submissionprocess 的 GET 分支：当前用户提交列表（兼容旧响应结构）。"""
    submissions = Submission.objects.filter(student=user).order_by('-submitted_time')
    data = []
    for sub in submissions:
        data.append({
            'id': sub.id,
            'problem_id': sub.problem.id,
            'problem_type': sub.problem.problem_type,
            'student_username': sub.student.username,
            # 一律返回状态码，另附中文名——同项目其他接口都返回状态码，
            # 这里过去只返回中文名，前端拿去做 code 比较必然失败。
            'status': sub.status,
            'status_text': sub.get_status_display(),
            'is_correct': sub.is_correct,
            'score': sub.score,
            'justification': sub.justification, # 返回评分理由
            'submitted_time': sub.submitted_time.strftime('%Y-%m-%d %H:%M:%S'),
        })
    return data


def get_submission_list_context(params):
    """后台提交记录列表页的筛选与分页上下文。"""
    # 列表要展示题目名与学生名，一次 join 掉，避免逐行查库
    submissions = (
        Submission.objects
        .select_related('problem', 'student')
        .order_by('-submitted_time')
    )
    # 初始化筛选表单
    form = SubmissionFilterForm(params or None)
    # 应用筛选
    if form.is_valid():
        status = form.cleaned_data.get('status')
        problem_keyword = form.cleaned_data.get('problem')
        student = form.cleaned_data.get('student')

        if status:
            # 兼容迁移前遗留的旧取值（ACCEPTED/WRONG_ANSWER/SUBMITTED）
            submissions = submissions.filter(
                status__in=Submission.status_filter_values(status)
            )
        if problem_keyword:
            submissions = submissions.filter(problem__title__icontains=problem_keyword)
        if student:
            submissions = submissions.filter(
                Q(student__username__icontains=student)
                | Q(student__wx_nickName__icontains=student)
            )

    # 分页
    paginator = Paginator(submissions, 25)  # 每页25条记录
    page_number = params.get('page') if params is not None else None
    page_obj = paginator.get_page(page_number)

    return {
        'page_obj': page_obj,
        'form': form,
        'total_count': submissions.count(),
    }


def get_submission_detail_context(submission_id):
    """后台提交详情页上下文。"""
    submission = get_object_or_404(Submission, id=submission_id)
    return {
        'submission': submission,
    }


def list_my_submissions(request):
    """showMySubmissions 的参数解析、归属校验、查询与序列化。

    返回 (payload, status)，由视图转换为 JsonResponse。
    """
    try:
        # 1. 获取并校验分页参数
        page = int(request.GET.get('page', 1))
        limit = int(request.GET.get('limit', 20))
        offset = int(request.GET.get('offset', 0)) # 支持offset，但优先使用page逻辑

        # 兼容处理：如果提供了offset但没有page，我们依然基于limit计算切片
        # 但通常建议使用 page/limit 模式或 offset/limit 模式之一

        if page < 1:
            return {'error': 'Page must be greater than 0'}, 400
        if limit < 1 or limit > 100:
            return {'error': 'Limit must be between 1 and 100'}, 400
        if offset < 0:
            return {'error': 'Offset must be non-negative'}, 400

        # === 新增：处理 querycounts 参数 ===
        query_counts_str = request.GET.get('querycounts')
        query_counts = None
        if query_counts_str:
            try:
                query_counts = int(query_counts_str)
                if query_counts < 1:
                    return {'error': 'querycounts must be a positive integer'}, 400
            except ValueError:
                return {'error': 'Invalid querycounts parameter. Must be an integer.'}, 400
        # ==================================

        # 2. 获取筛选和排序参数
        sort_by = request.GET.get('sort_by', 'submitted_time:desc')
        filter_by = request.GET.get('filter_by') # 格式例如 "status:GRADED"
        user_id = request.GET.get('user_id')

        # 3. 构建基础查询集
        # 默认查询当前登录用户的记录
        target_user = request.user

        # 如果指定了 user_id 且不是当前用户，检查权限 (这里简单处理：仅允许管理员查询他人)
        if user_id and str(user_id) != str(request.user.id):
            if request.user.user_attribute >= 3: # 假设 >=3 是管理员
                target_user = get_object_or_404(User, id=user_id)
            else:
                return {'error': 'Permission denied'}, 403

        queryset = Submission.objects.filter(student=target_user).select_related(
            'problem', 'problem__problem_type'
        )

        # 4. 应用过滤 (支持多个 filter_by 参数)
        filter_by_list = request.GET.getlist('filter_by')
        if filter_by and filter_by not in filter_by_list:
            filter_by_list.append(filter_by)
        for fb in filter_by_list:
            try:
                filter_key, filter_value = fb.split(':', 1)
                allowed_filters = {
                    'status': 'status',
                    'question_type': 'problem__problem_type__name',
                    'problem_id': 'problem__id'
                }
                if filter_key in allowed_filters:
                    db_field = allowed_filters[filter_key]
                    if filter_key == 'status':
                        # 前端可能仍传 ACCEPTED / WRONG_ANSWER / SUBMITTED，
                        # 统一归一到现行枚举，再带上旧别名一起查
                        queryset = queryset.filter(
                            status__in=Submission.status_filter_values(filter_value)
                        )
                    else:
                        queryset = queryset.filter(**{db_field: filter_value})
            except ValueError:
                pass

        # 5. 应用排序
        if sort_by:
            try:
                sort_field, sort_order = sort_by.split(':')
                allowed_sorts = {
                    'created_at': 'submitted_time',
                    'score': 'score',
                    'submitted_time': 'submitted_time'
                }

                if sort_field in allowed_sorts:
                    db_sort_field = allowed_sorts[sort_field]
                    if sort_order.lower() == 'desc':
                        db_sort_field = '-' + db_sort_field
                    queryset = queryset.order_by(db_sort_field)
            except ValueError:
                queryset = queryset.order_by('-submitted_time') # 默认排序
        else:
            queryset = queryset.order_by('-submitted_time')

        # === 新增：应用 query_counts 限制 ===
        if query_counts is not None:
            queryset = queryset[:query_counts]
        # ==================================

        # 6. 计算分页
        total_count = queryset.count()

        # 使用 Paginator 处理分页
        paginator = Paginator(queryset, limit)

        # 如果传入了 offset，则计算对应的 page
        if request.GET.get('offset') is not None:
            page = (offset // limit) + 1

        try:
            current_page = paginator.page(page)
        except Exception:
            # 如果页码超出范围，返回空列表或最后一页，这里选择返回空列表
            return {
                'data': [],
                'total_count': total_count,
                'page': page,
                'limit': limit,
                'has_more': False
            }, 200

        # 7. 序列化数据
        # 关联查询 problem 以获取题目名称
        submissions_data = []
        for sub in current_page.object_list:
            submissions_data.append({
                'record_id': sub.id,
                'question_id': sub.problem.id,
                'question_title': sub.problem.title,
                'user_answer': sub.submitted_text or sub.choose_answer or (sub.submitted_image.url if sub.submitted_image else ""),
                'is_correct': sub.is_correct,
                'student_score': sub.score,
                'question_score': sub.problem.points,
                'score': sub.score,
                'problem_type_name': sub.problem.problem_type.name if sub.problem.problem_type else '',
                'problem_type_code': sub.problem.problem_type.code if sub.problem.problem_type else '',
                'knowledge_points': list(sub.problem.knowledge_points.values_list('name', flat=True)),
                'status': sub.status, # 状态码，与其余接口保持一致
                'status_text': sub.get_status_display(),
                'created_at': sub.submitted_time.strftime('%Y-%m-%d %H:%M:%S')
            })

        response_data = {
            'data': submissions_data,
            'total_count': total_count,
            'page': page,
            'limit': limit,
            'has_more': current_page.has_next()
        }

        return response_data, 200

    except ValueError:
        return {'error': 'Invalid parameters'}, 400
    except Exception as e:
        logger.error(f"Error in showMySubmissions: {str(e)}")
        return {'error': 'Internal Server Error'}, 500


def get_submission_for_user(request, submission_id):
    """getASubmission 的归属校验与详情序列化。

    返回 (payload, status)，由视图转换为 JsonResponse。
    """
    try:
        # 获取对应的提交记录
        submission = Submission.objects.get(id=submission_id)

        # 归属校验：学生只能看自己的提交，教师/管理员可看全部
        current_user = request.user
        if current_user.user_attribute < 2 and submission.student_id != current_user.id:
            return {"error": "无权查看他人的提交记录"}, 403

        if submission.submitted_image:
            image_url = request.build_absolute_uri(submission.submitted_image.url)
        else:
            image_url = None
        # 提取需要的字段
        problem_content_text = ""
        if hasattr(submission.problem, 'content') and submission.problem.content:
            problem_content_text = submission.problem.content.content

        data = {
            "problem_title": submission.problem.title,
            "problem_id": submission.problem.id,
            "problem_content": problem_content_text,
            "submitted_time": submission.submitted_time.strftime("%Y-%m-%d %H:%M:%S"),
            "submitted_image": image_url,
            "status": submission.status,
            "status_text": submission.get_status_display(),
            "is_correct": submission.is_correct,
            "score": submission.score,
            "feedback": submission.feedback,
            "justification": submission.justification,
            "choose_answer": submission.choose_answer,
            "submitted_text": submission.submitted_text,
            "problem_type": submission.problem.problem_type.name,
            "problem_type_code": submission.problem.problem_type.code if submission.problem.problem_type else '',
            "question_score": submission.problem.points,
        }
        # 返回JSON格式的数据
        return data, 200
    except Submission.DoesNotExist:
        # 如果提交记录不存在，返回错误信息
        return {"error": "Submission not found"}, 404


def get_assignment_submissions(request, assignment_id):
    """getSubmissionsByAssignmentId 的角色校验、查询与序列化。

    返回 (payload, status)，payload 成功时为列表，由视图使用 safe=False 输出。
    """
    # 该接口返回某次作业下全班学生的作答，属于教师视角数据，
    # 之前没有任何认证与角色校验，匿名即可拉取，已修复。
    if request.user.user_attribute < 2:
        return {"error": "无权查看该作业的提交列表"}, 403

    try:
        # 根据assignment_id获取相关的提交记录
        # 正确的方法是通过AssignmentStatus表连接Assignment和Submission
        from assignmentAndClassModule.models import AssignmentStatus, Assignment

        # 获取所有与该作业相关的AssignmentStatus记录
        assignment_statuses = AssignmentStatus.objects.filter(
            assignment_id=assignment_id
        ).select_related('submission', 'submission__problem', 'submission__student')

        # 提取相关的提交记录
        data = []
        for assignment_status in assignment_statuses:
            submission = assignment_status.submission
            if submission:  # 确保submission存在
                if submission.submitted_image:
                    image_url = request.build_absolute_uri(submission.submitted_image.url)
                else:
                    image_url = None
                data.append({
                    "record_id": submission.id,
                    "problem_title": submission.problem.title,
                    "submitted_time": submission.submitted_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "submitted_image": image_url,
                    "status": submission.status,
                    "status_text": submission.get_status_display(),
                    "is_correct": submission.is_correct,
                    "score": submission.score,
                    "feedback": submission.feedback,
                    "justification": submission.justification,
                    "choose_answer": submission.choose_answer,
                    "submitted_text": submission.submitted_text,
                    "problem_type": submission.problem.problem_type.name,
                    "student_name": submission.student.wx_nickName or submission.student.username,  # 添加学生姓名
                })

        # 返回JSON格式的数据
        return data, 200
    # 如果提交记录不存在，返回错误信息
    except Assignment.DoesNotExist:
        return {"error": "Assignment not found"}, 404
    except AssignmentStatus.DoesNotExist:
        return {"error": "No submissions found for this assignment"}, 404
    # 处理异常
    except Exception as e:
        logger.error(f"Error in getSubmissionsByAssignmentId: {str(e)}")
        return {"error": "Internal Server Error"}, 500


def redo_problem(request):
    """wx_redo_problem 的资格校验（只读，不修改历史数据）。

    返回 (payload, status)，由视图转换为 JsonResponse。
    """
    if request.method != 'POST':
        return {'code': 405, 'error': '仅支持 POST'}, 405

    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body or '{}')
        except json.JSONDecodeError:
            return {'code': 400, 'error': 'JSON 解析错误'}, 400
    else:
        data = request.POST

    problem_id = data.get('problem_id') or data.get('questionId')
    if not problem_id:
        return {'code': 400, 'error': '缺少 problem_id'}, 400

    problem = Problem.objects.filter(id=problem_id, is_active=True).first()
    if not problem:
        return {'code': 404, 'error': '题目不存在或已下架'}, 404

    user = request.user
    # 学生（user_attribute == 1）只能重做被授权科目的题目
    if user.user_attribute == 1 and not user.authorized_subjects.filter(id=problem.subject_id).exists():
        return {'code': 403, 'error': '您没有权限作答该题目'}, 403

    last = Submission.objects.filter(student=user, problem=problem).order_by('-submitted_time').first()

    return {
        'code': 200,
        'success': True,
        'can_redo': True,
        'problem_id': problem.id,
        'previous_submission_id': last.id if last else None,
        'message': '可以重新作答，本次作答将生成新的提交记录',
    }, 200
