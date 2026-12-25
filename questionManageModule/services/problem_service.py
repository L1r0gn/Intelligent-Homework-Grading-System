"""题目写操作：创建 / 更新 / 删除 / 批量操作与缓存失效。"""
import json

from django.db import transaction
from django.utils.html import strip_tags

from ..cache_utils import delete_question_detail_cache, rebuild_question_index
from ..models import Answer, Problem, ProblemContent


def handle_problem_creation(
        title, content, difficulty, problem_type, subject,
        estimated_time, content_data, creator=None, points=0,
        answer_data=None, tags_to_add=None, knowledge_point_ids=None  # 新增参数
):
    with transaction.atomic():
        if not content:
            raise ValueError("题目内容(content)不能为空")
        content_obj = ProblemContent.objects.create(content=content)

        answer_obj = None
        if answer_data and answer_data.get('content'):
            answer_obj = Answer.objects.create(
                content=strip_tags(answer_data['content']),
                explanation=answer_data.get('explanation', '')
            )

        problem = Problem.objects.create(
            title=title,
            content=content_obj,
            problem_type_id=problem_type,
            difficulty=difficulty,
            subject_id=subject,
            estimated_time=estimated_time,
            creator=creator,
            points=points,
            answer=answer_obj,
        )

        if tags_to_add:
            problem.tags.add(*tags_to_add)

        # --- 新增：关联知识点 ---
        if knowledge_point_ids:
            problem.knowledge_points.set(knowledge_point_ids)

        return problem


def create_problem_from_form(
        title, content, difficulty, problem_type, subject,
        estimated_time, content_data, creator=None, points=0,
        answer_data=None, tags_to_add=None, knowledge_point_ids=None
):
    """创建题目，成功后重建激活题目索引（与原 question_create 行为一致）。"""
    problem = handle_problem_creation(
        title=title,
        content=content,
        difficulty=difficulty,
        problem_type=problem_type,
        subject=subject,
        estimated_time=estimated_time,
        content_data=content_data,
        creator=creator,
        points=points,
        answer_data=answer_data,
        tags_to_add=tags_to_add,
        knowledge_point_ids=knowledge_point_ids,
    )

    # 新题创建后重建布隆，使其 id 立即"可能存在"
    rebuild_question_index()
    return problem


def update_problem_from_post(problem, post_data):
    """按 POST 数据更新题目。

    返回 True 表示更新完成（已清理详情缓存）；返回 False 表示答案 JSON 格式无效
    （保持旧行为：事务正常提交此前已执行的修改，由视图提示错误）。
    """
    with transaction.atomic():
        # 基础信息更新
        problem.title = post_data.get('title', '').strip()
        problem.difficulty = post_data.get('difficulty')
        problem.points = post_data.get('points', 0)
        problem.estimated_time = post_data.get('estimated_time') or 0
        problem.subject_id = post_data.get('subject')

        # 题型更新
        problem_type_id = post_data.get('problem_type')
        if problem_type_id:
            problem.problem_type_id = problem_type_id
        else:
            problem.problem_type = None

        # 内容更新
        content_text = post_data.get('content', '').strip()
        if problem.content:
            problem.content.content = content_text
            problem.content.save()
        elif content_text:
            new_content = ProblemContent.objects.create(content=content_text)
            problem.content = new_content

        # --- 知识点更新 (核心修改) ---
        kp_ids = post_data.getlist('knowledge_points')
        problem.knowledge_points.set(kp_ids)  # 自动处理增删

        # 答案更新
        answer_content = post_data.get('answer_content', '').strip()
        answer_explanation = post_data.get('answer_explanation', '').strip()
        answer_content_data_str = post_data.get('answer_content_data', '').strip()

        answer_data = {}
        if answer_content_data_str:
            try:
                answer_data = json.loads(answer_content_data_str)
            except json.JSONDecodeError:
                return False

        if answer_content or answer_explanation or answer_data:
            if problem.answer:
                ans = problem.answer
                ans.content = strip_tags(answer_content)
                ans.explanation = answer_explanation
                ans.content_data = answer_data
                ans.save()
            else:
                new_ans = Answer.objects.create(
                    content=strip_tags(answer_content),
                    explanation=answer_explanation,
                    content_data=answer_data,
                )
                problem.answer = new_ans
        elif problem.answer:
            problem.answer.delete()
            problem.answer = None

        problem.save()

        # 更新后删除该题的详情缓存，下次请求重新回源
        delete_question_detail_cache(problem.id)

    return True


def delete_problem(problem, problem_id=None):
    """删除题目：清理详情缓存并重建激活题目索引。"""
    pid = problem_id if problem_id is not None else problem.id
    problem.delete()
    # 删除后：清缓存 key 并重建布隆（该 id 不再"可能存在"）
    delete_question_detail_cache(pid)
    rebuild_question_index()


def batch_apply_problem_action(action, selected_ids):
    """批量删除 / 下架 / 上架，并清理相关题目缓存、重建激活题目索引。"""
    queryset = Problem.objects.filter(pk__in=selected_ids)
    if action == 'delete':
        queryset.delete()
    elif action == 'disable':
        queryset.update(is_active=False)
    elif action == 'enable':
        queryset.update(is_active=True)

    # 批量操作后：清相关题的缓存 key，并重建布隆（delete/disable/enable 都影响"激活集合"）
    for pid in selected_ids:
        delete_question_detail_cache(pid)
    rebuild_question_index()
