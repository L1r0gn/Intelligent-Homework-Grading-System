"""题目管理视图：列表 / 详情 / 创建 / 更新 / 删除 / 批量操作。"""
import logging

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from userManageModule.decorators import admin_required

from ..models import KnowledgePoint, Problem, ProblemType, Subject
from ..selectors import (
    filter_question_list_queryset,
    get_question_list_filter_options,
    get_question_list_queryset,
)
from ..services.problem_service import (
    batch_apply_problem_action,
    create_problem_from_form,
    delete_problem,
    update_problem_from_post,
)

logger = logging.getLogger(__name__)


@admin_required(preserve_next=True, on_denied='dashboard')
def question_list(request):
    """问题列表"""
    # 增加 prefetch_related('knowledge_points') 以优化查询
    question_queryset = get_question_list_queryset()

    # 获取所有可用的筛选选项
    all_subjects, all_types, difficulty_choices = get_question_list_filter_options()

    # --- 筛选逻辑 ---
    search_query = request.GET.get('q', '').strip()
    subject_id = request.GET.get('subject')
    type_id = request.GET.get('type')
    difficulty_val = request.GET.get('difficulty')

    question_queryset = filter_question_list_queryset(
        question_queryset,
        search_query=search_query,
        subject_id=subject_id,
        type_id=type_id,
        difficulty_val=difficulty_val,
    )

    per_page = request.GET.get('per_page', 10)
    try:
        per_page = min(int(per_page), 200)
    except (ValueError, TypeError):
        per_page = 10
    if per_page < 1:
        per_page = 10

    paginator = Paginator(question_queryset, per_page)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'per_page': per_page,
        'search_query': search_query,
        'all_subjects': all_subjects,
        'all_types': all_types,
        'difficulty_choices': difficulty_choices,
        # 回显当前选中的值
        'current_subject': int(subject_id) if subject_id else None,
        'current_type': int(type_id) if type_id else None,
        'current_difficulty': int(difficulty_val) if difficulty_val else None,
    }
    return render(request, 'question_list.html', context)


@admin_required(preserve_next=True, on_denied='dashboard')
def question_detail(request, question_id):
    question = get_object_or_404(Problem, id=question_id)
    return render(request, 'question_detail.html', {'question': question})


@admin_required(preserve_next=True, on_denied='dashboard')
def question_create(request):
    # 默认值
    context = {
        'problem_types': ProblemType.objects.all(),
        'subjects': Subject.objects.annotate(question_count=Count('problem')),
        'knowledge_points': KnowledgePoint.objects.all().order_by('subject'),  # 传递所有知识点
        'existing_questions': Problem.objects.all()
    }

    if request.method == 'POST':
        try:
            # 基础字段
            title = request.POST.get('title')
            difficulty = request.POST.get('difficulty')
            problem_type = request.POST.get('problem_type')
            subject = request.POST.get('subject')
            estimated_time = request.POST.get('estimated_time')
            content = request.POST.get('content')  # 注意：这里要获取 content
            content_data = request.POST.get('content_data', '{}')
            points = request.POST.get('points', 0)

            # 获取选中的知识点 ID 列表
            kp_ids = request.POST.getlist('knowledge_points')

            answer_data = {
                'content': request.POST.get('answer_content', ''),
                'explanation': request.POST.get('answer_explanation', ''),
                'content_data': request.POST.get('answer_content_data', '{}')
            }

            create_problem_from_form(
                title=title,
                content=content,
                difficulty=difficulty,
                problem_type=problem_type,
                subject=subject,
                estimated_time=estimated_time,
                content_data=content_data,
                creator=request.user if request.user.is_authenticated else None,
                points=points,
                answer_data=answer_data if answer_data['content'] else None,
                knowledge_point_ids=kp_ids  # 传递知识点
            )

            messages.success(request, '问题创建成功')
            return redirect('question:problem_list')

        except Exception as e:
            logger.error('问题创建失败:%s', str(e), exc_info=True)
            messages.error(request, f'创建失败: {str(e)}')
            context.update(request.POST.dict())  # 回填表单数据
            return render(request, 'question_update.html', context)  # 注意：这里如果失败可能需要专门的 create 模板或者复用 update

    return render(request, 'question_create.html', context)


@admin_required(preserve_next=True, on_denied='dashboard')
def question_update(request, question_id):
    question = get_object_or_404(Problem, id=question_id)

    # 准备上下文
    problem_types = ProblemType.objects.all()
    subjects = Subject.objects.annotate(question_count=Count('problem'))
    all_kps = KnowledgePoint.objects.all().order_by('subject')  # 所有知识点

    # 获取当前题目已选的知识点ID，用于前端回显
    selected_kp_ids = list(question.knowledge_points.values_list('id', flat=True))

    context = {
        'question': question,
        'problem_types': problem_types,
        'subjects': subjects,
        'knowledge_points': all_kps,
        'selected_kp_ids': selected_kp_ids
    }

    if request.method == 'POST':
        try:
            if not update_problem_from_post(question, request.POST):
                messages.error(request, "答案数据 JSON 格式无效")
                return render(request, 'question_update.html', context)

            messages.success(request, f'问题 #{question.id} 更新成功')
            return redirect('question:problem_detail', question_id=question.id)

        except Exception as e:
            logger.error(f"更新错误: {e}")
            messages.error(request, f"更新过程中发生错误: {e}")
            return render(request, 'question_update.html', context)

    return render(request, 'question_update.html', context)


@admin_required(preserve_next=True, on_denied='dashboard')
def question_delete(request, question_id):
    question = get_object_or_404(Problem, id=question_id)
    if request.method == 'POST':
        delete_problem(question, problem_id=question_id)
        messages.success(request, '问题删除成功')
        return redirect('question:problem_list')
    return render(request, 'question_confirm_delete.html', {'question': question})


@admin_required(preserve_next=True, on_denied='dashboard')
def question_batch_action(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        selected_ids = request.POST.getlist('selected_ids')
        if not action or not selected_ids:
            return redirect('question:problem_list')

        batch_apply_problem_action(action, selected_ids)

    return redirect('question:problem_list')
