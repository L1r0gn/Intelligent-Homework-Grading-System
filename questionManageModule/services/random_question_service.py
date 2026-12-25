"""小程序随机选题 / 基于 DKT 掌握度的题目推荐。"""
import logging

from ..models import Problem
from .subject_service import get_authorized_subjects

logger = logging.getLogger(__name__)


def select_random_question(request):
    """随机推荐题目，返回 (payload, status_code)。

    保持原 wx_question_detail_random 的全部分支、日志与错误返回。
    """
    try:
        user = request.user
        logger.info(f"当前用户ID: {user.id}，发起了随机问题请求")

        # 学生只能看到被授权科目的题目
        base_filters = {'is_active': True}
        authorized = get_authorized_subjects(user)
        if authorized is not None:
            if authorized.exists():
                base_filters['subject__in'] = authorized
            else:
                return {'error': 'No questions available'}, 404

        subject_id = request.GET.get('subject_id')
        problem_type_id = request.GET.get('problem_type_id')
        kp_id = request.GET.get('kp_id')

        # 如果指定了知识点，直接在该知识点下随机选题，跳过 DKT
        if kp_id:
            filters = {'is_active': True, 'knowledge_points': kp_id}
            authorized = get_authorized_subjects(user)
            if authorized is not None:
                if authorized.exists():
                    filters['subject__in'] = authorized
                else:
                    return {'error': 'No questions available'}, 404
            if subject_id:
                filters['subject_id'] = subject_id
            if problem_type_id:
                filters['problem_type_id'] = problem_type_id
            question = Problem.objects.filter(**filters).order_by('?').first()
            if question:
                data = {
                    'id': question.id,
                    'content': question.content.content,
                    'problem_type': question.problem_type.name,
                }
                return {'question': data}, 200
            else:
                return {'error': 'No questions available'}, 404

        # 构建公共的额外筛选条件（不含知识点）
        extra_filters = {}
        if subject_id:
            extra_filters['subject_id'] = subject_id
        if problem_type_id:
            extra_filters['problem_type_id'] = problem_type_id

        from dktModule.recommendation_utils import get_user_mastery_probabilities

        mastery_probs_raw = get_user_mastery_probabilities(user)

        mastery_threshold_T = 0.7
        alpha = 0.7

        eligible_kps_with_mastery = {}
        for kp, mastery in mastery_probs_raw.items():
            if mastery < mastery_threshold_T:
                eligible_kps_with_mastery[kp] = mastery

        if not eligible_kps_with_mastery:
            logger.info(f"用户 {user.id} 没有掌握度低于 {mastery_threshold_T} 的知识点，进行随机推荐。")
            filters = {'is_active': True, **extra_filters}
            authorized = get_authorized_subjects(user)
            if authorized is not None:
                if authorized.exists():
                    filters['subject__in'] = authorized
                else:
                    return {'error': 'No questions available'}, 404
            question = Problem.objects.filter(**filters).order_by('?').first()
            if question:
                logger.info(f"为用户 {user.id} 随机推荐了题目: {question.id} ({question.problem_type.name})")
                data = {
                    'id': question.id,
                    'content': question.content.content,
                    'problem_type': question.problem_type.name,
                }
                return {'question': data}, 200
            else:
                logger.warning(f"用户 {user.id} 随机推荐失败，没有可用题目。")
                return {'error': 'No questions available'}, 404

        import numpy as np

        knowledge_points = list(eligible_kps_with_mastery.keys())
        weaknesses = np.array([1 - mastery for mastery in eligible_kps_with_mastery.values()])

        if np.all(weaknesses == 0):
            selection_probabilities = np.ones(len(weaknesses)) / len(weaknesses)
        else:
            weighted_weaknesses = weaknesses ** alpha
            selection_probabilities = weighted_weaknesses / np.sum(weighted_weaknesses)

        selected_question = None
        max_attempts = 5
        attempts = 0

        while selected_question is None and attempts < max_attempts:
            attempts += 1
            try:
                chosen_kp = np.random.choice(knowledge_points, p=selection_probabilities)
                logger.info(f"尝试 {attempts}/{max_attempts}: 选中知识点 '{chosen_kp.name}' (掌握度: {eligible_kps_with_mastery[chosen_kp]:.2f})。")

                candidate_questions = Problem.objects.filter(
                    is_active=True,
                    knowledge_points=chosen_kp,
                    **extra_filters
                )
                authorized = get_authorized_subjects(user)
                if authorized is not None:
                    if authorized.exists():
                        candidate_questions = candidate_questions.filter(subject__in=authorized)
                    else:
                        continue
                candidate_questions = candidate_questions.order_by('?')

                if candidate_questions.exists():
                    selected_question = candidate_questions.first()
                    logger.info(f"成功为用户 {user.id} 推荐了基于薄弱知识点 '{chosen_kp.name}' 的题目: {selected_question.id}.")
                else:
                    logger.warning(f"知识点 '{chosen_kp.name}' 没有找到可用题目，尝试重新选择。")
            except ValueError as ve:
                logger.error(f"选择知识点或题目时发生ValueError: {ve}")
                break

        if selected_question:
            logger.info(f"最终为用户 {user.id} 推荐了题目: {selected_question.id} ({selected_question.problem_type.name})。")
            data = {
                'id': selected_question.id,
                'content': selected_question.content.content,
                'problem_type': selected_question.problem_type.name,
            }
            return {'question': data}, 200
        else:
            logger.warning(f"经过 {max_attempts} 次尝试，未能为用户 {user.id} 找到基于薄弱知识点的题目。最终进行随机推荐。")
            fallback_filters = {'is_active': True, **extra_filters}
            authorized = get_authorized_subjects(user)
            if authorized is not None:
                if authorized.exists():
                    fallback_filters['subject__in'] = authorized
                else:
                    return {'error': 'No questions available'}, 404
            question = Problem.objects.filter(**fallback_filters).order_by('?').first()
            if question:
                logger.info(f"最终 fallback: 为用户 {user.id} 随机推荐了题目: {question.id} ({question.problem_type.name})")
                data = {
                    'id': question.id,
                    'content': question.content.content,
                    'problem_type': question.problem_type.name,
                }
                return {'question': data}, 200
            else:
                logger.warning(f"最终 fallback 失败: 用户 {user.id} 没有可用题目。")
                return {'error': 'No questions available'}, 404

    except Exception as e:
        logger.error(f"Error in random_question view: {str(e)}")
        return {'error': 'Internal server error'}, 500
