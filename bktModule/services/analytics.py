# BKT 班级知识点掌握分析服务。
import logging

from questionManageModule.models import KnowledgePoint

from ..models import BKTClassAnalytics, BKTStudentState

logger = logging.getLogger(__name__)


class BKTAnalyticsServiceMixin:
    @classmethod
    def update_class_analytics(cls, class_identifier: str, class_type: str = 'CLASS'):
        """
        更新班级知识点掌握分析
        
        Args:
            class_identifier: 班级标识符 （班级id）
            class_type: 班级类型 ('CLASS' 或 'GRADE')
        """
        from userManageModule.models import User, className
        
        try:
            # 获取班级学生
            total_student_count = 0
            if class_type == 'CLASS':
                try:
                    class_obj = className.objects.get(code=class_identifier)
                    students = class_obj.members.filter(user_attribute=1)  # 只统计学生
                    total_student_count = students.count()
                except className.DoesNotExist:
                    logger.warning(f"班级 {class_identifier} 不存在")
                    return
            else:
                # 年级级别分析
                students = User.objects.filter(user_attribute=1)  # 所有学生
                total_student_count = students.count()

            # 获取所有知识点
            knowledge_points = KnowledgePoint.objects.all()

            for kp in knowledge_points:
                # 获取该班级所有学生在此知识点上的状态
                student_states = BKTStudentState.objects.filter(
                    student__in=students,
                    knowledge_point=kp
                )
                
                if not student_states.exists():
                    continue
                
                # 计算统计指标
                mastery_values = [state.mastery_probability for state in student_states]
                student_count = len(mastery_values)
                average_mastery = sum(mastery_values) / student_count
                
                # 计算标准差
                if student_count > 1:
                    variance = sum((x - average_mastery) ** 2 for x in mastery_values) / (student_count - 1)
                    mastery_std = variance ** 0.5
                else:
                    mastery_std = 0.0
                
                # 计算熟练率（掌握度>0.8的比例）
                proficient_count = sum(1 for x in mastery_values if x > 0.8)
                proficiency_rate = proficient_count / student_count if student_count > 0 else 0.0
                # 更新或创建班级分析记录
                BKTClassAnalytics.objects.update_or_create(
                    class_identifier=class_identifier,
                    class_type=class_type,
                    knowledge_point=kp,
                    defaults={
                        'average_mastery': average_mastery,
                        'student_count': total_student_count,
                        'mastery_std': mastery_std,
                        'proficiency_rate': proficiency_rate
                    }
                )
            
            logger.info(f"班级 {class_identifier} 的BKT分析更新完成")
        except Exception as e:
            logger.error(f"更新班级分析失败: {e}")
            raise
