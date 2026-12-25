"""微信端学情统计（能力画像）服务。"""
import logging

from ..models import StudentMastery

logger = logging.getLogger(__name__)


def get_student_stats(student):
    """组装学生答题与知识点掌握度统计数据。"""
    # 1. 获取基础统计
    # 总做题数 (已批改的提交)
    from gradingModule.models import Submission
    total_submissions = Submission.objects.filter(
        student=student,
        status=Submission.STATUS_GRADED  # 只有已批改的才算"做过题"
    ).count()

    # 2. 获取知识点掌握度列表
    stats_list = []

    if StudentMastery:
        # 查询该学生的所有掌握度记录，按分数降序排列
        mastery_records = StudentMastery.objects.filter(
            student=student
        ).select_related('knowledge_point').order_by('-mastery_level')

        logger.info(f"发送的所有知识点掌握记录为{mastery_records}")

        for record in mastery_records:
            stats_list.append({
                'id': record.knowledge_point.id,
                'name': record.knowledge_point.name,
                'score': round(record.mastery_level, 1),  # 保留1位小数
                'score_percent': int((record.mastery_level / 5.0) * 100),  # 用于前端进度条宽度
                'count': record.total_questions_attempted if hasattr(record, 'total_questions_attempted') else 0
            })

    # 计算平均能力值
    avg_score = 0
    if stats_list:
        total_score = sum(item['score'] for item in stats_list)
        avg_score = round(total_score / len(stats_list), 1)
    logger.info(f"发送的用户的能力值数据为{stats_list}")
    return {
        'success': True,
        'data': {
            'total_questions': total_submissions,
            'avg_mastery': avg_score,
            'stats_list': stats_list
        }
    }
