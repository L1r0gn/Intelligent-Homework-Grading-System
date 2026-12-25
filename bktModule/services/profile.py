# BKT 学生知识画像与表现预测服务。
from ..bkt_engine import BKTEngine
from ..models import BKTKnowledgeModel, BKTStudentState


class BKTProfileServiceMixin:
    @classmethod
    def get_student_knowledge_profile(cls, student_id: int) -> dict:
        """
        获取学生的完整知识掌握画像
        Args:
            student_id: 学生ID
        Returns:
            包含各知识点掌握情况的字典
        """
        # 获取学生的所有BKT状态
        student_states = BKTStudentState.objects.filter(
            student_id=student_id
        ).select_related('knowledge_point', 'knowledge_point__subject')
        
        profile = {
            'student_id': student_id,
            'total_knowledge_points': student_states.count(),
            'knowledge_points': [],
            'summary': {
                'mastered_count': 0,  # 掌握度 > 0.8
                'learning_count': 0,  # 掌握度 0.5-0.8
                'struggling_count': 0,  # 掌握度 < 0.5
                'average_mastery': 0.0
            }
        }
        
        total_mastery = 0
        
        for state in student_states:
            kp_info = {
                'id': state.knowledge_point.id,
                'name': state.knowledge_point.name,
                'subject': state.knowledge_point.subject.name,
                'mastery_probability': state.mastery_probability,
                'total_attempts': state.total_attempts,
                'correct_attempts': state.correct_attempts,
                'predicted_performance': state.predicted_performance,
                'level': cls._classify_mastery_level(state.mastery_probability)
            }
            
            profile['knowledge_points'].append(kp_info)
            total_mastery += state.mastery_probability
            
            # 统计分类
            if state.mastery_probability >= 0.8:
                profile['summary']['mastered_count'] += 1
            elif state.mastery_probability >= 0.5:
                profile['summary']['learning_count'] += 1
            else:
                profile['summary']['struggling_count'] += 1
        
        # 计算平均掌握度
        if student_states.count() > 0:
            profile['summary']['average_mastery'] = total_mastery / student_states.count()
        
        return profile
    
    @classmethod
    def _classify_mastery_level(cls, mastery_prob: float) -> str:
        """分类掌握水平"""
        if mastery_prob >= 0.8:
            return 'mastered'
        elif mastery_prob >= 0.5:
            return 'learning'
        else:
            return 'struggling'
    
    @classmethod
    def predict_student_performance(cls, student_id: int, 
                                  knowledge_point_ids: list) -> dict:
        """
        预测学生在指定知识点上的表现
        
        Args:
            student_id: 学生ID
            knowledge_point_ids: 知识点ID列表
            
        Returns:
            预测结果字典
        """
        predictions = {}
        
        for kp_id in knowledge_point_ids:
            try:
                # 获取学生状态
                student_state = BKTStudentState.objects.get(
                    student_id=student_id,
                    knowledge_point_id=kp_id
                )
                
                # 获取BKT参数
                bkt_model = BKTKnowledgeModel.objects.get(knowledge_point_id=kp_id)
                engine = BKTEngine(bkt_model.to_dict())
                
                # 预测表现
                predicted_accuracy = engine.predict_next_performance(
                    student_state.mastery_probability
                )
                
                predictions[kp_id] = {
                    'knowledge_point_id': kp_id,
                    'current_mastery': student_state.mastery_probability,
                    'predicted_accuracy': predicted_accuracy,
                    'confidence_level': cls._calculate_confidence_level(
                        student_state.total_attempts
                    )
                }
                
            except (BKTStudentState.DoesNotExist, BKTKnowledgeModel.DoesNotExist):
                predictions[kp_id] = {
                    'knowledge_point_id': kp_id,
                    'current_mastery': 0.0,
                    'predicted_accuracy': 0.0,
                    'confidence_level': 'low'
                }
        
        return predictions
    
    @classmethod
    def _calculate_confidence_level(cls, attempts: int) -> str:
        """根据答题次数计算置信度等级"""
        if attempts >= 20:
            return 'high'
        elif attempts >= 10:
            return 'medium'
        else:
            return 'low'
