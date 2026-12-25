"""小程序端题目读取视图：随机题、搜索、详情、学情统计。"""
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from userManageModule.decorators import jwt_login_required

from ..cache_utils import get_cached, question_may_exist
from ..selectors import (
    build_wx_search_questions_payload,
    get_active_question_detail_payload,
    get_wx_search_questions_queryset,
)
from ..services.random_question_service import select_random_question
from ..services.stats_service import get_student_stats

logger = logging.getLogger(__name__)


@jwt_login_required
@csrf_exempt
def wx_question_detail_random(request):
    """问题详情"""
    if request.method == 'GET':
        payload, status = select_random_question(request)
        return JsonResponse(payload, status=status)
    return None


@jwt_login_required
def wx_search_questions(request):
    """
    微信端：搜索题目接口
    支持参数：
    - keyword: 搜索标题、内容
    - kp_id: 知识点ID
    - subject_id: 科目ID
    - problem_type_id: 题型ID
    - page: 分页
    """
    keyword = request.GET.get('keyword', '').strip()
    kp_id = request.GET.get('kp_id')
    subject_id = request.GET.get('subject_id')
    problem_type_id = request.GET.get('problem_type_id')

    questions = get_wx_search_questions_queryset(
        request.user,
        keyword=keyword,
        kp_id=kp_id,
        subject_id=subject_id,
        problem_type_id=problem_type_id,
    )

    page = int(request.GET.get('page', 1))
    payload = build_wx_search_questions_payload(questions, page)
    return JsonResponse(payload)


@jwt_login_required
def wx_get_question_by_id(request, question_id):
    """
    微信端：获取指定ID的题目详情 (用于精准练习)
    """
    try:
        # 穿透防护：先查激活题目索引，确认不存在的 id 直接 404，不打 DB
        if not question_may_exist(question_id):
            return JsonResponse({'success': False, 'error': '题目不存在或已下架'}, status=404)

        # 回源 loader：查 DB 并构造与 random 接口一致的数据结构
        data = get_cached(
            f'question:detail:{question_id}',
            300,
            lambda: get_active_question_detail_payload(question_id),
        )
        if data is None:
            return JsonResponse({'success': False, 'error': '题目不存在或已下架'}, status=404)

        # 命中缓存后仍要校验学生科目权限（不同学生授权科目不同）
        if request.user.user_attribute == 1:
            if not request.user.authorized_subjects.filter(id=data['subject_id']).exists():
                return JsonResponse({'success': False, 'error': '您没有权限查看该题目'}, status=403)

        # 注意：data 是缓存里取出来的对象，不能原地 pop。
        # 换用 LocMemCache 时 pop 会直接改掉缓存内容，下一个请求就取不到 subject_id。
        payload = {k: v for k, v in data.items() if k != 'subject_id'}
        return JsonResponse({'success': True, 'question': payload})
    except Exception as e:
        logger.error(f'获取题目详情失败: {e}', exc_info=True)
        return JsonResponse({'success': False, 'error': '服务器内部错误'}, status=500)


@jwt_login_required
def wx_get_student_stats(request):
    """微信端：获取学生的学习统计数据 (能力画像)"""
    payload = get_student_stats(request.user)
    return JsonResponse(payload)
