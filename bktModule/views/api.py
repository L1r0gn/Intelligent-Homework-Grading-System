# BKT 模块微信小程序 JSON 接口视图（JWT 认证）。
from datetime import timedelta
import logging

from django.core.cache import cache
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from ..models import BKTStudentState, LearningTrace
from ..services import BKTService
from userManageModule.decorators import jwt_login_required

logger = logging.getLogger(__name__)

# ==================== 微信小程序API (使用JWT认证) ====================

@api_view(['GET'])
@jwt_login_required
def wx_student_knowledge_profile(request, student_id):
    """
    获取学生的知识掌握画像（微信小程序）
    支持智能刷新控制：
    - 学生用户：30分钟内只能刷新一次
    - 教师/管理员：无限制刷新
    """
    try:
        # 验证权限（学生只能查看自己的数据，教师可以查看班级学生数据）
        current_user = request.user
        if current_user.user_attribute == 1 and current_user.id != student_id:
            return Response({
                'success': False,
                'error': '权限不足，无法查看其他学生数据'
            }, status=status.HTTP_403_FORBIDDEN)

        # 检查是否需要强制刷新
        force_refresh = request.GET.get('refresh', 'false').lower() == 'true'
        refresh_allowed = True
        time_left = 0

        # 学生用户需要检查刷新频率限制
        if current_user.user_attribute == 1:  # 学生
            cache_key = f"bkt_refresh_limit_{current_user.id}_{student_id}"
            last_refresh = cache.get(cache_key)

            if last_refresh:
                # 计算剩余冷却时间（30分钟）
                time_since_last = timezone.now() - last_refresh
                cooldown_period = timedelta(minutes=30)

                if time_since_last < cooldown_period:
                    refresh_allowed = False
                    time_left = int((cooldown_period - time_since_last).total_seconds())

        # 如果不允许刷新且请求强制刷新，则返回错误
        if force_refresh and not refresh_allowed:
            minutes_left = time_left // 60
            seconds_left = time_left % 60
            return Response({
                'success': False,
                'error': f'刷新过于频繁，请在 {minutes_left}分{seconds_left}秒 后再次尝试',
                'time_left': time_left,
                'can_refresh_at': (timezone.now() + timedelta(seconds=time_left)).isoformat()
            }, status=status.HTTP_429_TOO_MANY_REQUESTS)

        # 执行数据刷新（如果允许）
        if force_refresh and refresh_allowed:
            # 调用服务层刷新数据（基于提交记录重建）
            profile = BKTService.refresh_student_profile(student_id)

            # 记录刷新时间（仅对学生用户）
            if current_user.user_attribute == 1:
                cache_key = f"bkt_refresh_limit_{current_user.id}_{student_id}"
                cache.set(cache_key, timezone.now(), timeout=1800)  # 缓存30分钟

            refreshed = True
        else:
            # 获取现有数据
            profile = BKTService.get_student_knowledge_profile(student_id)
            refreshed = False

        return Response({
            'success': True,
            'data': profile,
            'refreshed': refreshed,
            'time_left': time_left if not refresh_allowed else 0
        })

    except Exception as e:
        logger.error(f"获取学生知识画像失败: {e}")
        return Response({
            'success': False,
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@jwt_login_required
def wx_predict_student_performance(request, student_id):
    """
    预测学生在指定知识点上的表现（微信小程序）
    """
    try:
        data = request.data
        knowledge_point_ids = data.get('knowledge_point_ids', [])
        
        if not knowledge_point_ids:
            return Response({
                'success': False,
                'error': '请提供知识点ID列表'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        predictions = BKTService.predict_student_performance(student_id, knowledge_point_ids)
        
        return Response({
            'success': True,
            'data': predictions
        })
        
    except Exception as e:
        logger.error(f"预测学生表现失败: {e}")
        return Response({
            'success': False,
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@jwt_login_required
def wx_class_knowledge_analytics(request, class_id):
    """
    获取班级知识点掌握分析（微信小程序）
    """
    try:
        # 验证权限（只有教师可以查看班级数据）
        current_user = request.user
        if current_user.user_attribute < 2:
            return Response({
                'success': False,
                'error': '权限不足，只有教师可以查看班级分析'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # 更新班级分析数据
        from userManageModule.models import className
        current_class = className.objects.get(id=class_id)
        BKTService.update_class_analytics(class_identifier=current_class.code)
        
        # 获取分析结果
        from ..models import BKTClassAnalytics
        analytics = BKTClassAnalytics.objects.filter(class_identifier=str(current_class.code))
        
        result = []
        for item in analytics:
            result.append({
                'knowledge_point_id': item.knowledge_point.id,
                'knowledge_point_name': item.knowledge_point.name,
                'student_count': item.student_count,
                'average_mastery': item.average_mastery,
                'mastery_std': item.mastery_std,
                'proficiency_rate': item.proficiency_rate
            })
        
        return Response({
            'success': True,
            'data': result
        })
        
    except Exception as e:
        logger.error(f"获取班级分析失败: {e}")
        return Response({
            'success': False,
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def wx_process_learning_event(request):
    """
    处理学习事件（微信小程序内部API，由作业批改系统调用）
    """
    try:
        data = request.data
        
        student_id = data.get('student_id')
        knowledge_point_id = data.get('knowledge_point_id')
        is_correct = data.get('is_correct')
        submission_id = data.get('submission_id')
        
        if not all([student_id, knowledge_point_id, is_correct is not None]):
            return Response({
                'success': False,
                'error': '缺少必要参数'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        result = BKTService.process_learning_event(
            student_id, knowledge_point_id, is_correct, submission_id
        )
        
        return Response({
            'success': True,
            'data': {
                'mastery_probability': result['student_state'].mastery_probability,
                'probability_change': result['probability_change'],
                'improvement': result['improvement']
            }
        })
        
    except Exception as e:
        logger.error(f"处理学习事件失败: {e}")
        return Response({
            'success': False,
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@jwt_login_required
def wx_student_kp_state(request, student_id, kp_id):
    """
    获取学生在某个知识点上的 BKT 掌握状态。

    GET /api/v1/students/<student_id>/knowledge-points/<kp_id>/state/
    学生只能查自己；无记录时返回 404（前端据此提示“暂无学习记录”）。
    """
    current_user = request.user
    if current_user.user_attribute == 1 and current_user.id != student_id:
        return Response({'success': False, 'error': '只能查看自己的学习数据'}, status=403)

    state = BKTStudentState.objects.filter(
        student_id=student_id, knowledge_point_id=kp_id
    ).first()
    if not state:
        return Response({'success': False, 'error': '暂无该知识点的学习记录'}, status=404)

    return Response({
        'success': True,
        'student_id': student_id,
        'knowledge_point_id': kp_id,
        'mastery_probability': state.mastery_probability,
        'total_attempts': state.total_attempts,
        'correct_attempts': state.correct_attempts,
        'streak_length': state.streak_length,
        'predicted_performance': state.predicted_performance,
        'last_updated': state.last_updated.strftime('%Y-%m-%d %H:%M:%S'),
    }, status=200)


@api_view(['GET'])
@jwt_login_required
def wx_student_kp_traces(request, student_id, kp_id):
    """
    获取学生在某个知识点上的学习轨迹（按时间正序）。

    GET /api/v1/students/<student_id>/knowledge-points/<kp_id>/traces/
    返回 {"success": true, "data": [...], "count": n}
    """
    current_user = request.user
    if current_user.user_attribute == 1 and current_user.id != student_id:
        return Response({'success': False, 'error': '只能查看自己的学习数据'}, status=403)

    traces = LearningTrace.objects.filter(
        student_id=student_id, knowledge_point_id=kp_id
    ).order_by('attempt_time')

    data = [{
        'id': t.id,
        'outcome': t.outcome,
        'submission_id': t.submission_id,
        'attempt_time': t.attempt_time.strftime('%Y-%m-%d %H:%M:%S'),
        'predicted_mastery_before': t.predicted_mastery_before,
        'predicted_mastery_after': t.predicted_mastery_after,
    } for t in traces]

    return Response({'success': True, 'count': len(data), 'data': data}, status=200)
