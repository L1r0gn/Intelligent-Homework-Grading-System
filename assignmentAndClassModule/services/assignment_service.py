"""作业写操作业务服务（从 views.py 迁出，保持行为一致）。"""
import logging

from rest_framework import status

from questionManageModule.models import (
    Answer,
    Problem,
    ProblemContent,
    ProblemTag,
    ProblemType,
    Subject,
)
from userManageModule.models import className

from ..models import Assignment, AssignmentStatus

logger = logging.getLogger(__name__)


def ensure_assignment_status(assignment, student):
    """获取或补齐学生作业状态记录（保持原学生作业详情 GET 的 get_or_create 行为）。"""
    # AssignmentStatus 自迁移 0007 起已没有 status 字段（状态由关联的 Submission 决定），
    # 这里再传 defaults={'status': ...} 会直接 TypeError，学生一点开作业详情就 500。
    return AssignmentStatus.objects.get_or_create(
        assignment=assignment,
        student=student,
    )


def create_assignment_with_problem(request):
    """老师发布新作业（创建题目 + 发布作业 + 批量创建学生状态）。

    返回 (payload, status_code)，由视图转换为 Response。
    """
    teacher = request.user
    data = request.data

    # --- 1. 从 data 中提取数据 ---
    class_id = data.get('class_id')

    # 作业信息
    assignment_title = data.get('title')  # 作业标题 (前端复用了'title')
    assignment_description = data.get('description')  # 作业描述 (前端可能没有，用题目内容代替)
    deadline = data.get('deadline')  # 假设前端会传来 deadline

    # 题目信息
    problem_content_text = data.get('content')
    problem_type_id = data.get('problem_type')
    subject_id = data.get('subject')
    difficulty = data.get('difficulty')
    tag_ids = data.get('tags', [])  # 标签ID列表
    # === 修改点 2：接收前端传来的知识点 ID 列表 ===
    knowledge_point_ids = data.get('knowledge_points', [])

    estimated_time = data.get('estimated_time')
    points = data.get('points')

    # 答案和解析信息
    answer_text = data.get('answer')
    explanation_text = data.get('explanation')

    # 自定义评分提示词
    custom_prompt = data.get('custom_prompt', '')

    # --- 2. 验证并获取关联对象 ---
    try:
        target_class = className.objects.get(id=class_id)
        problem_type = ProblemType.objects.get(id=problem_type_id)
        subject = Subject.objects.get(id=subject_id)

        # --- 3. 创建 Problem 及其依赖项 ---

        # 3.1 创建答案 (Answer)
        answer_obj = Answer.objects.create(
            content=answer_text,
            explanation=explanation_text
        )

        # 3.2 创建题目内容 (ProblemContent)
        problem_content_obj = ProblemContent.objects.create(
            content=problem_content_text
        )

        # 3.3 创建题目 (Problem)
        new_problem = Problem.objects.create(
            title=assignment_title,  # 我们复用作业标题作为题目标题
            content=problem_content_obj,
            problem_type=problem_type,
            creator=teacher,
            difficulty=difficulty,
            subject=subject,
            points=points,
            answer=answer_obj,
            estimated_time=estimated_time
        )

        # 3.4 关联 题目标签 (Tags)
        if tag_ids:
            tags = ProblemTag.objects.filter(id__in=tag_ids)
            new_problem.tags.set(tags)

        # === 修改点 3：关联 知识点 (Knowledge Points) ===
        if knowledge_point_ids:
            # 这一步会自动处理多对多关系
            new_problem.knowledge_points.set(knowledge_point_ids)

        # --- 4. 创建 作业 (Assignment) ---
        assignment = Assignment.objects.create(
            teacher=teacher,
            target_class=target_class,
            title=assignment_title,  # 作业标题
            description=assignment_description or problem_content_text,  # 描述
            deadline=deadline,
            problem=new_problem,  # --- 核心：关联刚创建的题目 ---
            custom_prompt=custom_prompt  # 自定义评分提示词
        )

        # --- 5. 为学生创建状态 (AssignmentStatus) ---
        students = target_class.members.all()
        status_list = []
        for student in students:
            status_list.append(
                AssignmentStatus(
                    assignment=assignment,
                    student=student
                    # submission 字段在学生提交作业时再设置
                )
            )
        AssignmentStatus.objects.bulk_create(status_list)  # 批量创建，效率更高

        return ({
            'success': True,
            'assignment_id': assignment.id,
            'problem_id': new_problem.id,
            'message': '作业发布成功，知识点已关联'
        }, status.HTTP_200_OK)

    except className.DoesNotExist:
        return ({'success': False, 'error': '班级不存在'}, status.HTTP_400_BAD_REQUEST)
    except ProblemType.DoesNotExist:
        return ({'success': False, 'error': '题目类型不存在'}, status.HTTP_400_BAD_REQUEST)
    except Subject.DoesNotExist:
        return ({'success': False, 'error': '科目不存在'}, status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        # 捕获其他未知错误
        logger.error(f"创建作业失败: {str(e)}")
        return ({'success': False, 'error': f'创建失败: {str(e)}'},
                status.HTTP_500_INTERNAL_SERVER_ERROR)


def batch_create_assignments(request):
    """批量发布作业（从题库选题逻辑）。

    返回 (payload, status_code)，由视图转换为 Response。
    """
    teacher = request.user
    data = request.data

    class_id = data.get('class_id')
    deadline = data.get('deadline')
    problems = data.get('problems')
    title_prefix = data.get('title_prefix')

    if not problems:
        return ({'success': False, 'error': '未选择任何题目'}, 400)

    try:
        # 验证班级
        target_class = className.objects.get(id=class_id)
        students = target_class.members.all()
        created_count = 0

        for p_item in problems:
            problem_id = p_item.get('id')
            if not problem_id:
                continue

            # 获取题库中已有的题目
            try:
                problem_obj = Problem.objects.get(id=problem_id)
            except Problem.DoesNotExist:
                logger.error(f"题目不存在: {problem_id}")
                return ({'success': False, 'error': f'题目不存在: {problem_id}'}, 400)

            # 创建作业
            assignment = Assignment.objects.create(
                teacher=teacher,
                target_class=target_class,
                title=f"{title_prefix} - {problem_obj.title or '题目'}",
                description=p_item.get('description') or problem_obj.title,
                deadline=deadline,
                problem=problem_obj  # 核心：关联已有题目
            )

            # --- 为该班级所有学生创建 AssignmentStatus ---
            status_list = []
            for student in students:
                status_list.append(
                    AssignmentStatus(
                        assignment=assignment,
                        student=student
                    )
                )
            AssignmentStatus.objects.bulk_create(status_list)  # 批量创建，效率更高
            created_count += 1

        return ({
            'success': True,
            'message': f'成功发布 {created_count} 个作业',
            'count': created_count
        }, 200)

    except className.DoesNotExist:
        return ({'success': False, 'error': '目标班级不存在'}, 400)
    except Exception as e:
        logger.error(f"批量发布失败: {str(e)}")
        return ({'success': False, 'error': f'发布失败: {str(e)}'}, 500)


def update_assignment_details(request, assignment_id):
    """编辑/更新作业信息（作业 + 关联题目）。

    接收 request 以保持原视图在 try 内读取 request.user / request.data 的异常捕获范围。
    返回 (payload, status_code)，由视图转换为 Response。
    """
    try:
        teacher = request.user
        data = request.data

        # 1. 获取作业对象，并检查权限
        # 使用 select_related 预加载 problem、problem_content、answer，减少数据库查询
        assignment = Assignment.objects.select_related(
            'problem', 'problem__content', 'problem__answer', 'problem__problem_type', 'problem__subject'
        ).get(id=assignment_id)

        if assignment.teacher != teacher:
            return ({'success': False, 'message': '无权修改此作业'}, status.HTTP_403_FORBIDDEN)

        # 2. 获取前端提交的数据
        # 作业基础信息
        title = data.get('title')
        description = data.get('description')
        deadline = data.get('deadline')  # 格式: "2023-11-30 23:59"
        custom_prompt = data.get('custom_prompt')  # 自定义评分提示词

        # 题目相关信息
        content = data.get('content')  # 题目内容
        answer = data.get('answer')  # 正确答案
        explanation = data.get('explanation')  # 答案解析
        knowledge_points = data.get('knowledge_points')  # 知识点ID列表
        difficulty = data.get('difficulty')  # 难度
        points = data.get('points')  # 分值
        subject_id = data.get('subject')  # 科目ID
        problem_type_id = data.get('problem_type')  # 题目类型ID

        # 3. 更新 Assignment 表
        if title:
            assignment.title = title
        if description is not None:
            assignment.description = description
        if deadline:
            assignment.deadline = deadline
        if custom_prompt is not None:
            assignment.custom_prompt = custom_prompt
        assignment.save()

        # 4. 更新关联的 Problem 表 (如果存在)
        if assignment.problem:
            problem = assignment.problem

            # 更新题目标题
            if title:
                problem.title = title

            # 更新难度
            if difficulty is not None:
                problem.difficulty = difficulty

            # 更新分值
            if points is not None:
                problem.points = points

            # 更新科目
            if subject_id:
                try:
                    subject = Subject.objects.get(id=subject_id)
                    problem.subject = subject
                except Subject.DoesNotExist:
                    pass

            # 更新题目类型
            if problem_type_id:
                try:
                    problem_type = ProblemType.objects.get(id=problem_type_id)
                    problem.problem_type = problem_type
                except ProblemType.DoesNotExist:
                    pass

            # 更新知识点
            if knowledge_points is not None:
                problem.knowledge_points.set(knowledge_points)

            # 更新题目内容 (ProblemContent)
            if content is not None and problem.content:
                problem.content.content = content
                problem.content.save()

            # 更新答案和解析 (Answer)
            if problem.answer:
                if answer is not None:
                    problem.answer.content = answer
                if explanation is not None:
                    problem.answer.explanation = explanation
                problem.answer.save()

            problem.save()

        return ({
            'success': True,
            'message': '作业修改成功',
            'data': {
                'id': assignment.id,
                'title': assignment.title
            }
        }, status.HTTP_200_OK)

    except Assignment.DoesNotExist:
        return ({'success': False, 'message': '作业不存在'}, status.HTTP_404_NOT_FOUND)
    except Exception as e:
        logger.error(f"更新作业失败: {str(e)}")
        return ({'success': False, 'message': f'更新失败: {str(e)}'},
                status.HTTP_500_INTERNAL_SERVER_ERROR)


def delete_assignment_record(request, assignment_id):
    """删除作业。仅布置该作业的教师本人或管理员可操作。

    返回 (payload, status_code)，由视图转换为 JsonResponse。
    """
    assignment = Assignment.objects.filter(id=assignment_id).first()
    if not assignment:
        return {'code': 404, 'error': '作业不存在'}, 404

    user = request.user
    if user.user_attribute < 2:
        return {'code': 403, 'error': '仅教师及以上可删除作业'}, 403
    if user.user_attribute == 2 and assignment.teacher_id != user.id:
        return {'code': 403, 'error': '只能删除自己布置的作业'}, 403

    title = assignment.title
    assignment.delete()
    return {'code': 200, 'success': True, 'message': f'作业《{title}》已删除'}, 200
