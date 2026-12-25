"""questionManageModule 只读查询与响应组装。"""
from django.db.models import Count, Q

from .models import Problem, ProblemType, Subject
from .services.subject_service import get_authorized_subjects


def get_question_list_queryset():
    """后台题目列表的基础 queryset（预取标签与知识点）。"""
    return Problem.objects.select_related(
        'subject', 'problem_type'
    ).prefetch_related('tags', 'knowledge_points').order_by('-create_time')


def filter_question_list_queryset(
    queryset,
    search_query='',
    subject_id=None,
    type_id=None,
    difficulty_val=None,
):
    """按列表页筛选条件过滤题目 queryset。"""
    if search_query:
        queryset = queryset.filter(
            Q(title__icontains=search_query) |
            Q(content__content__icontains=search_query) |  # 同时也搜内容
            Q(tags__name__icontains=search_query) |
            Q(knowledge_points__name__icontains=search_query)
        ).distinct()

    if subject_id:
        queryset = queryset.filter(subject_id=subject_id)

    if type_id:
        queryset = queryset.filter(problem_type_id=type_id)

    if difficulty_val:
        queryset = queryset.filter(difficulty=difficulty_val)

    return queryset


def get_question_list_filter_options():
    """列表页筛选项：科目（带题目计数）、题型、难度 choices。"""
    all_subjects = Subject.objects.annotate(question_count=Count('problem'))
    all_types = ProblemType.objects.all()
    difficulty_choices = Problem.DIF_CHOICES
    return all_subjects, all_types, difficulty_choices


def get_active_question_detail_payload(question_id):
    """题目详情缓存回源 loader：查激活题目并构造与 random 接口一致的数据结构。"""
    try:
        question = Problem.objects.get(id=question_id, is_active=True)
    except Problem.DoesNotExist:
        return None
    return {
        'id': question.id,
        'subject_id': question.subject_id,
        'content': question.content.content,
        'content_data': question.content.content_data if question.content else {},
        'problem_type': question.problem_type.name,
        'problem_type_code': question.problem_type.code if question.problem_type else '',
        'points': question.points,
        'difficulty': question.get_difficulty_display(),
        'answer': question.answer.content if question.answer else '',
        'analysis': question.answer.explanation if question.answer else '',
    }


def get_wx_search_questions_queryset(
    user,
    keyword='',
    kp_id=None,
    subject_id=None,
    problem_type_id=None,
):
    """微信端题目搜索查询集：仅激活题目，学生按授权科目过滤。"""
    # 只查询激活的题目
    questions = Problem.objects.filter(is_active=True).select_related('problem_type', 'subject')

    # 学生只能看到被授权科目的题目
    authorized = get_authorized_subjects(user)
    if authorized is not None:
        if authorized.exists():
            questions = questions.filter(subject__in=authorized)
        else:
            questions = questions.none()

    # 按知识点筛选
    if kp_id:
        questions = questions.filter(knowledge_points__id=kp_id)

    # 按科目筛选
    if subject_id:
        questions = questions.filter(subject_id=subject_id)

    # 按题型筛选
    if problem_type_id:
        questions = questions.filter(problem_type_id=problem_type_id)

    # 按关键词筛选（同时搜标题、内容、知识点名称）
    if keyword:
        questions = questions.filter(
            Q(title__icontains=keyword) |
            Q(content__content__icontains=keyword) |
            Q(knowledge_points__name__icontains=keyword)
        ).distinct()

    return questions


def build_wx_search_questions_payload(questions, page):
    """按页组装微信端题目搜索响应数据。"""
    total_count = questions.count()

    page_size = 21
    total_pages = max(1, (total_count + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))

    questions = questions.order_by('-create_time')
    start = (page - 1) * page_size
    end = start + page_size
    page_questions = questions[start:end]

    data = []
    for q in page_questions:
        kp_names = [kp.name for kp in q.knowledge_points.all()[:3]]

        data.append({
            'id': q.id,
            'title': q.title if q.title else f'题目 #{q.id}',
            'problem_type': q.problem_type.name,
            'problem_type_code': q.problem_type.code if q.problem_type else '',
            'difficulty': q.get_difficulty_display(),
            'knowledge_points': kp_names,
            'content_preview': q.content.content[:30] + '...' if q.content else ''
        })

    return {
        'success': True,
        'data': data,
        'total': total_count,
        'page': page,
        'total_pages': total_pages,
    }
