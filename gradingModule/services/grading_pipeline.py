"""批改主流程：状态机推进、判分、落库与批改后处理（掌握度 / BKT）。

状态流转（唯一约定，见 gradingModule.models.Submission）：
    PENDING --任务接手--> GRADING --出结果--> GRADED
                                       \\--异常--> RUNTIME_ERROR
"""
import json
import logging

from assignmentAndClassModule.models import AssignmentStatus

from ..models import Submission
from .ai import vlm_client

logger = logging.getLogger(__name__)


def _get_mastery_service():
    """惰性获取掌握度服务，导入失败时降级为 None（保持旧降级语义）。"""
    try:
        from .mastery_service import MasteryService
    except ImportError:
        logger.warning(
            "Warning: MasteryService not found. Knowledge mastery features will be disabled.")
        return None
    return MasteryService


def _get_bkt_service():
    """惰性获取 BKT 服务，导入失败时降级为 None（保持旧降级语义）。"""
    try:
        from bktModule.services import BKTService
    except ImportError:
        logger.warning(
            "Warning: BKTService not found. BKT knowledge tracking features will be disabled.")
        return None
    return BKTService


def _update_mastery_and_bkt(submission, problem):
    """批改结果落库后的后处理：先刷新掌握度，再更新 BKT（逐知识点容错）。"""
    # === 核心：更新知识点掌握度 ===
    mastery_service = _get_mastery_service()
    if mastery_service:
        mastery_service.update_mastery_after_grading(submission)

    # === BKT：更新贝叶斯知识追踪 ===
    bkt_service = _get_bkt_service()
    if bkt_service and problem.knowledge_points.exists():
        is_correct = submission.is_correct
        for kp in problem.knowledge_points.all():
            try:
                bkt_service.process_learning_event(
                    student_id=submission.student.id,
                    knowledge_point_id=kp.id,
                    is_correct=is_correct,
                    submission_id=submission.id
                )
                logger.info(f"✅ BKT更新成功: 学生{submission.student.id}, 知识点{kp.id}")
            except Exception as e:
                logger.error(f"❌ BKT处理失败: {e}")


def _grade_choice_submission(submission, problem):
    """A. 选择题 (文本匹配)。"""
    logger.info('正在判选择题...')

    # 检查是否有选择答案
    if not submission.choose_answer:
        # 未作答也是一次有效的判定结果：已批改、0 分
        submission.status = Submission.STATUS_GRADED
        submission.score = 0
        submission.justification = '错误：未选择答案'
        logger.info("❌ 选择题未选择答案")
        submission.save(update_fields=['status', 'score', 'justification'])
        return

    student_choose = submission.choose_answer

    # 检查是否有标准答案（题目配置问题，不是学生的错，标为运行错误待人工处理）
    if not problem.answer or not problem.answer.content:
        submission.status = Submission.STATUS_RUNTIME_ERROR
        submission.justification = '错误：该题未设置标准答案'
        logger.error("❌ 选择题未设置标准答案")
        submission.save(update_fields=['status', 'justification'])
        return

    # 比较答案
    logger.info(f'标准答案: {problem.answer.content} | 学生答案: {student_choose}')
    # 对错不再单独占状态位：两种情况都是「已批改」，由分数派生 is_correct
    submission.status = Submission.STATUS_GRADED
    if student_choose.upper() == problem.answer.content.upper():
        submission.score = problem.points
        submission.justification = '答案正确'
        logger.info("✅ 选择题 - 答案正确")
    else:
        submission.score = 0
        submission.justification = f'正确答案是 {problem.answer.content}'
        logger.info("❌ 选择题 - 答案错误")

    # 保存
    submission.save(update_fields=['status', 'score', 'justification'])

    _update_mastery_and_bkt(submission, problem)


def _grade_subjective_submission(submission, problem, custom_prompt):
    """B. 主观题 (AI 图片分析)。"""
    logger.info('正在判填空/大题 (AI 图片评分)...')

    # 检查图片
    if not submission.submitted_image:
        submission.status = Submission.STATUS_RUNTIME_ERROR
        submission.justification = '错误：未找到提交的图片'
        submission.save(update_fields=['status', 'justification'])
        return

    # 调用上面合并后的 AI 函数，传入自定义提示词
    ai_response_str = vlm_client.grade_submission_with_ai(
        standard_answer=problem.answer.explanation if problem.answer else "略",
        total_score=problem.points,
        submission_id=submission.id,  # 明确传入 submission_id
        custom_prompt=custom_prompt  # 传入教师自定义提示词
    )

    if ai_response_str is None:
        submission.status = Submission.STATUS_RUNTIME_ERROR
        submission.justification = 'AI 评分服务暂时不可用'
        submission.save(update_fields=['status', 'justification'])
        return

    try:
        ai_result = json.loads(ai_response_str)
        submission.score = ai_result.get('score')
        submission.justification = ai_result.get('justification')
        submission.status = Submission.STATUS_GRADED
        submission.save(update_fields=['status', 'score', 'justification'])

        logger.info(f"✅ AI 批改完成，分数: {submission.score}")

        _update_mastery_and_bkt(submission, problem)

    except (json.JSONDecodeError, KeyError) as e:
        submission.status = Submission.STATUS_RUNTIME_ERROR
        submission.justification = f'解析 AI 结果失败: {e}'
        submission.save(update_fields=['status', 'justification'])
        logger.error(f"❌ 解析失败: {e}")


def run_grading(submission_id=None):
    """
    【批改主流程】（同步执行体，由 Celery 任务包装）

    状态流转（唯一约定，见 gradingModule.models.Submission）：
       PENDING --任务接手--> GRADING --出结果--> GRADED
                                          \\--异常--> RUNTIME_ERROR
    """
    #============初始化==============
    assignment = None
    assignment_status = None
    submission = None
    problem = None
    custom_prompt = None  # 自定义评分提示词
    #===============================
    # 1. 获取 Submission 对象和上下文
    try:
        if submission_id:
            submission = Submission.objects.get(id=submission_id)
            # 如果是单独提交，题目直接来自 submission
            problem = submission.problem
            # 尝试获取关联的 Assignment（通过 AssignmentStatus）
            try:
                assignment_status = AssignmentStatus.objects.filter(submission=submission).first()
                if assignment_status:
                    assignment = assignment_status.assignment
                    custom_prompt = assignment.custom_prompt
                    logger.info(f"获取到作业关联的自定义提示词: {custom_prompt[:50] if custom_prompt else '无'}...")
            except Exception as e:
                logger.warning(f"未找到关联的作业: {e}")
        else:
            logger.error("❌ 任务调用错误：未提供 submission id")
            return
    except Exception as e:
        logger.error(f"❌ 获取submissions对象失败: {e}")
        return

    # 检查数据
    if not submission or not problem:
        logger.error("❌ 数据不完整，无法评分")
        if submission:
            submission.status = Submission.STATUS_RUNTIME_ERROR
            submission.save(update_fields=['status'])
        return

    # 状态推进：任务已经接手，标记为「批改中」。
    # 过去从不写 GRADING，前端轮询永远看不到这一步，只能一直显示"待批改"直到跳变。
    submission.status = Submission.STATUS_GRADING
    submission.save(update_fields=['status'])

    # 2. 路由评分逻辑
    if problem.problem_type.name == "选择":
        _grade_choice_submission(submission, problem)
        return

    _grade_subjective_submission(submission, problem, custom_prompt)


# 兼容旧内部命名
_run_grading = run_grading
