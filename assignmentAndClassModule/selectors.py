"""作业与班级模块的只读查询与响应 payload 组装。"""
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404

from gradingModule.models import Submission

from .models import Assignment, AssignmentStatus

# 学生端「作业状态」的展示文案 = 批改状态（取自 Submission）+ 一个真正属于作业侧的状态
SUBMISSION_STATUS_TEXT = dict(Submission.STATUS_CHOICES)
SUBMISSION_STATUS_TEXT[AssignmentStatus.NOT_SUBMITTED] = '待完成'


def get_assignment_list_context(query_params):
    """后台管理：作业列表视图的查询、筛选、分页与模板上下文。"""
    assignments = Assignment.objects.all().select_related('teacher', 'target_class', 'problem').order_by('-created_at')

    # 筛选逻辑
    search_query = query_params.get('search_query', '').strip() or query_params.get('q', '').strip()
    class_filter = query_params.get('class_filter', '').strip()
    teacher_filter = query_params.get('teacher_filter', '').strip()
    # 模板下拉框的 name 是 status，这里统一取 status
    status_filter = query_params.get('status', '').strip() or query_params.get('status_filter', '').strip()

    if search_query:
        assignments = assignments.filter(
            Q(title__icontains=search_query)
            | Q(target_class__name__icontains=search_query)
            | Q(teacher__wx_nickName__icontains=search_query)
            | Q(teacher__username__icontains=search_query)
        )

    if class_filter:
        assignments = assignments.filter(target_class__name__icontains=class_filter)

    if teacher_filter:
        assignments = assignments.filter(
            Q(teacher__username__icontains=teacher_filter) |
            Q(teacher__wx_nickName__icontains=teacher_filter)
        )

    if status_filter:
        # 作业本身没有状态字段，这里的「状态」指该作业下提交记录的批改状态。
        assignments = assignments.filter(
            assignmentstatus__submission__status__in=Submission.status_filter_values(status_filter)
        ).distinct()

    # 汇总批改进度：状态列与统计都用这三个注解，避免逐行再查库
    assignments = assignments.annotate(
        member_count=Count('target_class__members', distinct=True),
        submitted_count=Count(
            'assignmentstatus',
            filter=Q(assignmentstatus__submission__isnull=False),
            distinct=True,
        ),
        graded_count=Count(
            'assignmentstatus',
            filter=Q(assignmentstatus__submission__status=Submission.STATUS_GRADED),
            distinct=True,
        ),
    )

    # 分页
    paginator = Paginator(assignments, 20)  # 每页20条
    page_number = query_params.get('page')
    page_obj = paginator.get_page(page_number)

    return {
        'page_obj': page_obj,
        'total_count': paginator.count,
        'search_query': search_query,
        'query': search_query,
        'class_filter': class_filter,
        'teacher_filter': teacher_filter,
        'status_filter': status_filter,
        # 状态筛选的候选项直接来自模型，和提交记录页共用同一套枚举
        'status_choices': Submission.STATUS_CHOICES,
    }


def get_assignment_detail_context(assignment_id):
    """后台管理：作业详情视图的查询、统计与模板上下文。"""
    assignment = get_object_or_404(Assignment, id=assignment_id)

    # 获取该作业的所有学生状态
    student_statuses = AssignmentStatus.objects.filter(assignment=assignment).select_related('student', 'submission')

    # 统计数据
    total_students = student_statuses.count()
    submitted_count = student_statuses.filter(submission__isnull=False).count()
    graded_count = student_statuses.filter(submission__status=Submission.STATUS_GRADED).count()

    # 计算平均分（仅计算已提交且有分数的）
    average_score_data = student_statuses.filter(submission__score__isnull=False).aggregate(Avg('submission__score'))
    average_score = average_score_data['submission__score__avg']
    if average_score is not None:
        average_score = round(average_score, 1)
    else:
        average_score = 0

    # 提交率
    submission_rate = 0
    if total_students > 0:
        submission_rate = round((submitted_count / total_students) * 100, 1)

    return {
        'assignment': assignment,
        'student_statuses': student_statuses,
        'total_students': total_students,
        'submitted_count': submitted_count,
        'pending_count': total_students - submitted_count,
        'graded_count': graded_count,
        'average_score': average_score,
        'submission_rate': submission_rate,
    }


def get_student_assignments_payload(student, class_id):
    """学生作业列表的查询与响应 payload 组装。"""
    student_classes = student.class_in.all()

    # 1. 检查学生是否加入班级
    if not student_classes.exists():
        return {
            'success': True,
            'data': [],
            'message': '您还没有加入任何班级'
        }

    # 2. 查询所有班级的作业
    assignments = Assignment.objects.filter(
        target_class__in=student_classes
    ).select_related('teacher', 'target_class', 'problem').order_by('-created_at')

    # 3. 筛选班级
    if class_id:
        assignments = assignments.filter(target_class__id=class_id)

    # 4. 格式化作业数据，对应关系为
    assignments_data = []
    for assignment in assignments:
        assignmentStatusOfThisAssignment = assignment.assignmentstatus_set.filter(assignment=assignment).first()
        # 5. 处理作业状态
        # 【关键区分】"学生还没交作业" 和 "作业交了但等着批改" 是两件事。
        # 过去两者都返回 'PENDING'，前端只能靠猜；现在未提交用 NOT_SUBMITTED 单独表示，
        # 已提交才回落到 Submission 的批改状态。
        submission = assignmentStatusOfThisAssignment.submission if assignmentStatusOfThisAssignment else None
        if submission:
            assignment_status = submission.status
            submitted_at = assignmentStatusOfThisAssignment.submitted_at.strftime(
                '%Y-%m-%d %H:%M') if assignmentStatusOfThisAssignment.submitted_at else None
        else:
            assignment_status = AssignmentStatus.NOT_SUBMITTED
            submitted_at = None

        assignments_data.append({
            'id': assignment.id,
            'title': assignment.title,
            'description': assignment.description,
            'teacher_name': assignment.teacher.wx_nickName or assignment.teacher.username,
            'class_name': assignment.target_class.name,
            'created_at': assignment.created_at.strftime('%Y-%m-%d %H:%M'),
            'deadline': assignment.deadline.strftime('%Y-%m-%d %H:%M') if assignment.deadline else None,
            'problem_id': assignment.problem.id if assignment.problem else None,
            'problem_title': assignment.problem.title if assignment.problem else '传统作业',
            'score': submission.score if submission else None,
            'student_count': assignment.assignmentstatus_set.count(),
            'submit_count': assignment.assignmentstatus_set.filter(submission__isnull=False).count(),
            'submitted': submission is not None,
            # status 是学生的作业完成状态；grading_status 只在已提交时给出，语义不再混用
            'status': assignment_status,
            'grading_status': submission.status if submission else None,
            'is_correct': submission.is_correct if submission else None,
            'status_text': SUBMISSION_STATUS_TEXT.get(assignment_status, '未提交' if not submission else '未知'),
            'submitted_at': submitted_at,
        })
    return {
        'success': True,
        'data': assignments_data
    }


def get_student_homework_assignment(student, assignment_id):
    """学生作业详情的作业查询与班级成员校验。

    返回 (assignment, None) 或 (None, (payload, status_code))。
    """
    # 获取作业
    try:
        assignment = Assignment.objects.select_related(
            'teacher', 'target_class', 'problem', 'problem__problem_type'
        ).get(id=assignment_id)
    except Assignment.DoesNotExist:
        return None, ({'success': False, 'error': '作业不存在'}, 404)
    # 判断学生是否属于该作业对应的班级
    if not student.class_in.filter(id=assignment.target_class.id).exists():
        return None, ({'success': False, 'error': '您不是该班级成员，无法查看此作业'}, 403)
    return assignment, None


def build_student_homework_detail_payload(assignment, status_obj):
    """学生作业详情响应 payload 组装（只读）。"""
    # 获取题目状态
    problem = assignment.problem

    submission = status_obj.submission
    if submission:
        status = submission.status
        score = submission.score
    else:
        # 未提交 ≠ 待批改，用独立取值表达
        status = AssignmentStatus.NOT_SUBMITTED
        score = None

    data = {
        'assignment_id': assignment.id,
        'assignment_title': assignment.title,
        'teacher_name': assignment.teacher.wx_nickName or assignment.teacher.username,
        'deadline': assignment.deadline.strftime('%Y-%m-%d %H:%M') if assignment.deadline else None,
        'assignment_status_id': status_obj.id,
        'status': status,
        'status_text': SUBMISSION_STATUS_TEXT.get(status, '未知'),
        'grading_status': submission.status if submission else None,
        'is_correct': submission.is_correct if submission else None,
        'submitted': submission is not None,
        'score': score,
        'submitted_at': status_obj.submitted_at.strftime('%Y-%m-%d %H:%M') if status_obj.submitted_at else None,
    }

    if status_obj.submission:
        data.update({
            'submission_id': status_obj.submission.id,
            'submission_image': status_obj.submission.submitted_image.url if status_obj.submission.submitted_image else None,
            'submission_text': status_obj.submission.submitted_text,
            'ai_justification': status_obj.submission.justification,  # AI 评语
            'choose_answer': status_obj.submission.choose_answer
        })

    if problem:
        problem_content_text = ""
        if hasattr(problem, 'content') and problem.content:
            problem_content_text = problem.content.content

        data.update({
            'problem_id': problem.id,
            'problem_title': problem.title,
            'problem_points': problem.points,
            'problem_type': problem.problem_type.name,
            'problem_type_code': problem.problem_type.code if problem.problem_type else '',
            'problem_content': problem_content_text,
            'content_data': problem.content.content_data if problem.content else {},
            'standard_answer': problem.answer.content if problem.answer else '',
            'explanation': problem.answer.explanation if problem.answer else '',
        })
    else:
        data['problem_content'] = assignment.description or "请查看附件完成作业。"

    return {'data': data}


def get_teacher_assignments_payload(teacher, class_id):
    """老师获取指定班级作业列表的查询与响应 payload 组装。"""
    assignments = Assignment.objects.filter(teacher=teacher, target_class__id=class_id).order_by('-created_at')
    return_assignments = []
    for assignment in assignments:
        return_assignments.append({
            'id': assignment.id,
            'title': assignment.title,
            'description': assignment.description,
            'teacher_name': assignment.teacher.wx_nickName,
            'class_name': assignment.target_class.name,
            'created_at': assignment.created_at.strftime('%Y-%m-%d %H:%M'),
            'deadline': assignment.deadline.strftime('%Y-%m-%d %H:%M') if assignment.deadline else None,
            'problem_id': assignment.problem.id if assignment.problem else None,
            'problem_title': assignment.problem.title if assignment.problem else '传统作业 (仅附件)',
        })
    return {'data': return_assignments}


def get_teacher_assignment_detail_payload(teacher, class_id, assignment_id):
    """老师获取单个作业统计详情的查询与响应 payload 组装。

    返回 (payload, status_code)。
    """
    assignment = Assignment.objects.select_related(
        'problem', 'problem__content', 'problem__answer', 'problem__problem_type', 'problem__subject'
    ).filter(id=assignment_id, teacher=teacher, target_class__id=class_id).first()
    if not assignment:
        return {'error': '作业不存在'}, 404

    submittedCount = 0
    total_members = assignment.target_class.members.count()

    for stu in assignment.target_class.members.all():
        status_obj = AssignmentStatus.objects.filter(student=stu, assignment=assignment).first()
        # 「已提交」的判据是有没有提交记录。过去比的是 status != 'PENDING'，
        # 而 PENDING 现在表示"待批改"（已经交了），那个条件会把待批改的学生漏掉。
        if status_obj and status_obj.submission:
            submittedCount += 1

    problem = assignment.problem
    return_data = {
        'id': assignment.id,
        'subject': problem.subject.id if problem and problem.subject else None,
        'subject_name': problem.subject.name if problem and problem.subject else '未知',
        'title': assignment.title,
        'description': assignment.description,
        'teacher_name': assignment.teacher.wx_nickName,
        'class_name': assignment.target_class.name,
        'created_at': assignment.created_at.strftime('%Y-%m-%d %H:%M'),
        'deadline': assignment.deadline.strftime('%Y-%m-%d %H:%M') if assignment.deadline else None,
        'totalCount': total_members,
        'submittedCount': submittedCount,
        'problem_id': problem.id if problem else None,
        'problem_title': problem.title if problem else '传统作业 (仅附件)',
        'custom_prompt': assignment.custom_prompt or '',
        # 题目详细信息（用于编辑）
        'content': problem.content.content if problem and problem.content else '',
        'answer': problem.answer.content if problem and problem.answer else '',
        'explanation': problem.answer.explanation if problem and problem.answer else '',
        'difficulty': problem.difficulty if problem else 3,
        'points': problem.points if problem else 10,
        'problem_type': problem.problem_type.id if problem and problem.problem_type else None,
        'knowledge_points': list(problem.knowledge_points.values_list('id', flat=True)) if problem else [],
    }
    return {'data': return_data}, 200


def get_students_assignments_payload(teacher, class_id, assignment_id):
    """老师获取某作业下所有学生提交列表的查询与响应 payload 组装。

    返回 (payload, status_code)。
    """
    assignment = Assignment.objects.filter(id=assignment_id, teacher=teacher, target_class__id=class_id).first()

    if not assignment:
        return {'error': '作业不存在或无权访问'}, 404

    student_list = []

    for stu in assignment.target_class.members.all():
        assignment_status = AssignmentStatus.objects.filter(
            student=stu,
            assignment=assignment
        ).first()

        is_submitted = False
        status_code = AssignmentStatus.NOT_SUBMITTED
        score = None

        if assignment_status and assignment_status.submission:
            status_code = assignment_status.submission.status
            score = assignment_status.submission.score
            # 有提交记录就是已交，与批改进度无关
            is_submitted = True

        student_data = {
            'id': stu.id,
            'name': stu.wx_nickName,
            'submitted': is_submitted,
            'status': status_code,
            'status_text': SUBMISSION_STATUS_TEXT.get(status_code, '未知'),
            'is_correct': assignment_status.submission.is_correct
            if assignment_status and assignment_status.submission else None,
            'score': score
        }
        student_list.append(student_data)

    return {'data': student_list}, 200
