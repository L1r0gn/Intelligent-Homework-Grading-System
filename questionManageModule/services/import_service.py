"""题目 JSON 批量导入：解析与审核写入逻辑。"""
import json
import logging

from django.utils.html import strip_tags

from ..models import ProblemTag
from .problem_service import handle_problem_creation

logger = logging.getLogger(__name__)


def parse_import_json(json_file, default_subject_id, default_problem_type_id):
    """解析上传的 JSON 文件，返回待审核条目列表。"""
    json_data = json.load(json_file)
    if not isinstance(json_data, list):
        raise TypeError('JSON文件顶层必须是数组格式 (e.g., [...])')

    review_items = []
    for idx, item in enumerate(json_data, start=1):
        # ... (解析 title, answer_content, category_name 等逻辑保持不变) ...
        if not item.get('question'):
            logger.warning(f"因缺少 'question' 字段，已跳过第 {idx} 条数据。")
            continue

        title = item.get('title')
        if not title:
            title = f"{item.get('year', '')} {item.get('category', '')} - 题 {item.get('index', idx)}".strip()

        answer_content = strip_tags(item.get('answer', '')).strip()
        answer_explanation = item.get('analysis', '')
        category_name = item.get('category', '').strip()

        review_items.append({
            'title': title,
            'content': item.get('question', ''),
            'difficulty': item.get('difficulty', 2),
            'estimated_time': item.get('estimated_time', 10),
            'points': item.get('score', 0),
            'answer_content': answer_content,
            'answer_explanation': answer_explanation,
            'tags': category_name,
            # --- 新增：将默认ID存入每一项 ---
            'subject_id': default_subject_id,
            'problem_type_id': default_problem_type_id,
        })

    return review_items


def import_review_items(review_items, post_data, creator=None):
    """按审核页 POST 数据逐条创建题目，返回 (成功数, 错误信息列表)。"""
    success_count = 0
    error_items = []

    # 获取待处理题目的总数
    num_items = len(review_items)

    for i in range(num_items):
        try:
            # 根据索引从 request.POST 中解析每一道题的数据
            title = post_data.get(f'item_{i}_title', '')
            content = post_data.get(f'item_{i}_content', '')
            subject_id = post_data.get(f'item_{i}_subject')
            problem_type_id = post_data.get(f'item_{i}_problem_type')
            difficulty = post_data.get(f'item_{i}_difficulty', 2)
            points = post_data.get(f'item_{i}_points', 0)
            tags_str = post_data.get(f'item_{i}_tags', '')

            answer_content = post_data.get(f'item_{i}_answer_content', '')
            answer_explanation = post_data.get(f'item_{i}_answer_explanation', '')

            # 准备标签数据
            tags_to_add = []
            if tags_str:
                tag, created = ProblemTag.objects.get_or_create(name=tags_str.strip())
                tags_to_add.append(tag)

            # 准备答案数据
            answer_data = None
            if answer_content:
                answer_data = {
                    'content': answer_content,
                    'explanation': answer_explanation
                }

            # 调用核心函数创建题目
            handle_problem_creation(
                title=title,
                content=content,
                difficulty=difficulty,
                problem_type=problem_type_id,
                subject=subject_id,
                estimated_time=10,  # 暂时写死，也可在表单中添加
                creator=creator,
                points=points,
                answer_data=answer_data,
                tags_to_add=tags_to_add,
                content_data='{}'
            )
            success_count += 1
        except Exception as e:
            error_title = post_data.get(f'item_{i}_title', f'第 {i + 1} 条数据')
            error_items.append(f"数据 '{error_title}' 导入失败: {str(e)}")
            continue

    return success_count, error_items
