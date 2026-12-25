# BKT 学生状态与学习事件处理服务。
import logging

from django.db import transaction

from ..bkt_engine import BKTEngine
from ..models import BKTKnowledgeModel, BKTStudentState, LearningTrace

logger = logging.getLogger(__name__)


class BKTStateServiceMixin:
    @classmethod
    def initialize_student_state(cls, student_id: int, knowledge_point_id: int) -> BKTStudentState:
        """
        初始化学生在某个知识点上的BKT状态
        
        Args:
            student_id: 学生ID
            knowledge_point_id: 知识点ID
            
        Returns:
            BKTStudentState实例
        """
        # 获取或创建BKT模型参数
        bkt_model, created = BKTKnowledgeModel.objects.get_or_create(
            knowledge_point_id=knowledge_point_id
        )
        
        # 获取该学生在此知识点上的所有历史答题记录
        historical_traces = LearningTrace.objects.filter(
            student_id=student_id,
            knowledge_point_id=knowledge_point_id
        ).order_by('attempt_time')
        
        # 如果没有历史记录，使用初始参数
        if not historical_traces.exists():
            initial_prob = bkt_model.p_L0
            total_attempts = 0
            correct_attempts = 0
            streak_length = 0
        else:
            # 基于历史记录计算初始状态
            initial_prob = bkt_model.p_L0
            total_attempts = historical_traces.count()
            correct_attempts = historical_traces.filter(outcome='CORRECT').count()
            
            # 计算连续正确次数
            streak_length = 0
            recent_traces = historical_traces.order_by('-attempt_time')[:5]
            for trace in recent_traces:
                if trace.outcome == 'CORRECT':
                    streak_length += 1
                else:
                    break
        
        # 创建或更新学生状态
        student_state, created = BKTStudentState.objects.update_or_create(
            student_id=student_id,
            knowledge_point_id=knowledge_point_id,
            defaults={
                'mastery_probability': initial_prob,
                'total_attempts': total_attempts,
                'correct_attempts': correct_attempts,
                'streak_length': streak_length
            }
        )
        
        # 如果有历史记录，重新计算掌握概率
        if historical_traces.exists():
            cls._recalculate_mastery_from_history(student_state, bkt_model, historical_traces)
        
        return student_state
    
    @classmethod
    def _recalculate_mastery_from_history(cls, student_state: BKTStudentState, 
                                        bkt_model: BKTKnowledgeModel, 
                                        traces) -> None:
        """
        基于历史轨迹重新计算掌握概率
        """
        engine = BKTEngine(bkt_model.to_dict())
        current_prob = bkt_model.p_L0
        
        for trace in traces:
            is_correct = trace.outcome == 'CORRECT'
            current_prob = engine.update_mastery_probability(current_prob, is_correct)
        
        student_state.mastery_probability = current_prob
        student_state.predicted_performance = engine.predict_next_performance(current_prob)
        student_state.save()
    
    @classmethod
    def process_learning_event(cls, student_id: int, knowledge_point_id: int, 
                             is_correct: bool, submission_id: int = None) -> dict:
        """
        处理学习事件（学生答题）
        
        Args:
            student_id: 学生ID
            knowledge_point_id: 知识点ID
            is_correct: 答题是否正确
            submission_id: 关联的提交记录ID（可选）
            
        Returns:
            包含更新信息的字典
        """
        try:
            with transaction.atomic():
                # 1. 获取或初始化学生状态
                student_state = cls.initialize_student_state(student_id, knowledge_point_id)
                
                # 2. 获取BKT参数
                bkt_model, created = BKTKnowledgeModel.objects.get_or_create(
                    knowledge_point_id=knowledge_point_id
                )
                
                # 3. 记录学习轨迹
                outcome = 'CORRECT' if is_correct else 'INCORRECT'
                trace = LearningTrace.objects.create(
                    student_id=student_id,
                    knowledge_point_id=knowledge_point_id,
                    outcome=outcome,
                    submission_id=submission_id
                )
                
                # 4. 更新掌握概率
                old_probability = student_state.mastery_probability
                new_probability = student_state.update_from_outcome(outcome, bkt_model.to_dict())
                
                # 5. 更新轨迹的前后概率
                trace.predicted_mastery_before = old_probability
                trace.predicted_mastery_after = new_probability
                trace.save()
                
                result = {
                    'student_state': student_state,
                    'learning_trace': trace,
                    'probability_change': new_probability - old_probability,
                    'improvement': new_probability > old_probability,
                    'bkt_params': bkt_model.to_dict()
                }
                
                logger.info(f"BKT处理完成: 学生{student_id}-知识点{knowledge_point_id}, "
                          f"概率变化: {old_probability:.3f}→{new_probability:.3f}")
                
                return result
                
        except Exception as e:
            logger.error(f"BKT学习事件处理失败: {e}")
            raise

    @classmethod
    def refresh_student_profile_from_submissions(cls, student_id: int) -> dict:
        """
        基于学生的所有提交记录重新构建BKT档案
        这会清空现有学习轨迹并根据提交记录重新生成
        
        Args:
            student_id: 学生ID
        Returns:
            更新后的知识掌握画像
        """
        logger.info(f"开始基于提交记录重建学生 {student_id} 的BKT档案...")
        
        from gradingModule.models import Submission
        from questionManageModule.models import KnowledgePoint
        from django.db import transaction
        
        try:
            with transaction.atomic():
                # 1. 删除该学生现有的所有学习轨迹和状态
                from ..models import LearningTrace, BKTStudentState
                LearningTrace.objects.filter(student_id=student_id).delete()
                BKTStudentState.objects.filter(student_id=student_id).delete()
                logger.info(f"已清理学生 {student_id} 的旧BKT数据")
                
                # 2. 获取该学生的所有已批改提交记录（按时间顺序）
                submissions = Submission.objects.filter(
                    student_id=student_id,
                    status=Submission.STATUS_GRADED  # 只有已批改的记录能进 BKT
                ).select_related('problem').order_by('submitted_time')
                
                logger.info(f"找到 {submissions.count()} 条提交记录")
                
                processed_count = 0
                error_count = 0
                
                # 3. 按时间顺序处理每条提交记录
                for submission in submissions:
                    try:
                        # 获取题目关联的知识点
                        knowledge_points = submission.problem.knowledge_points.all()
                        
                        if not knowledge_points.exists():
                            continue
                            
                        # 判断答题是否正确：口径统一走 Submission.is_correct
                        # （客观题满分即正确；主观题按统一阈值判定），
                        # 不再按题型各写一套规则，否则重算结果和实时批改结果会对不上。
                        is_correct = submission.is_correct
                        
                        # 为每个知识点创建学习事件
                        for kp in knowledge_points:
                            cls.process_learning_event(
                                student_id=student_id,
                                knowledge_point_id=kp.id,
                                is_correct=is_correct,
                                submission_id=submission.id
                            )
                        
                        processed_count += 1
                        
                    except Exception as e:
                        logger.error(f"处理提交记录 {submission.id} 失败: {e}")
                        error_count += 1
                        continue
                
                logger.info(f"BKT重建完成: 成功处理 {processed_count} 条记录, 失败 {error_count} 条")
                
                # 4. 返回更新后的档案
                return cls.get_student_knowledge_profile(student_id)
                
        except Exception as e:
            logger.error(f"基于提交记录重建BKT档案失败: {e}")
            raise

    @classmethod
    def refresh_student_profile(cls, student_id: int) -> dict:
        """
        刷新学生的完整知识掌握画像（基于提交记录重新构建）
        
        Args:
            student_id: 学生ID
        Returns:
            更新后的知识掌握画像
        """
        # 调用基于提交记录的重建方法
        return cls.refresh_student_profile_from_submissions(student_id)
