"""题目 JSON 批量导入视图。"""
import json
import logging

from django.contrib import messages
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import redirect, render

from userManageModule.decorators import admin_required

from ..models import ProblemType, Subject
from ..services.import_service import import_review_items, parse_import_json

logger = logging.getLogger(__name__)


@admin_required(preserve_next=True, on_denied='dashboard')
def download_import_template(request):
    template_data = [
        {
            "title": "示例题目1 - 勾股定理",
            "question": "<p>直角三角形两直角边分别为3和4，求斜边长。</p>",
            "answer": "5",
            "analysis": "根据勾股定理 a² + b² = c²，3² + 4² = 9 + 16 = 25，c = √25 = 5。",
            "category": "勾股定理",
            "difficulty": 2,
            "estimated_time": 10,
            "score": 5
        },
        {
            "title": "示例题目2 - 一元二次方程",
            "question": "<p>解方程：x² - 5x + 6 = 0</p>",
            "answer": "x₁=2, x₂=3",
            "analysis": "因式分解得 (x-2)(x-3)=0，所以 x=2 或 x=3。",
            "category": "一元二次方程",
            "difficulty": 3,
            "estimated_time": 15,
            "score": 10
        }
    ]
    response = JsonResponse(template_data, safe=False, json_dumps_params={'ensure_ascii': False, 'indent': 2})
    response['Content-Disposition'] = 'attachment; filename="import_template.json"'
    return response


@admin_required(preserve_next=True, on_denied='dashboard')
def question_batch_import_json(request):
    """
    处理JSON文件的初始上传，解析文件，
    然后重定向到审核页面。
    """
    if request.method == 'POST':
        json_file = request.FILES.get('json_file')
        default_subject_id = request.POST.get('default_subject_id')
        default_problem_type_id = request.POST.get('default_problem_type_id')

        # ... (文件和参数校验部分保持不变) ...

        try:
            # ... (json.load 和类型检查部分保持不变) ...
            review_items = parse_import_json(json_file, default_subject_id, default_problem_type_id)

            # 现在Session中每一项都包含了它自己的科目和题型ID
            request.session['import_review_data'] = review_items
            # 这一行可以删掉或保留，新逻辑不再依赖它
            # request.session['import_defaults'] = { ... }

            messages.info(request, f'JSON文件已解析。请审核并修改以下 {len(review_items)} 条待导入题目。')
            return redirect('question:problem_import_review')

        except (json.JSONDecodeError, TypeError) as e:
            messages.error(request, f'JSON格式错误: {e}')
        except Exception as e:
            logger.error(f'批量导入预处理失败：{str(e)}', exc_info=True)
            messages.error(request, f'处理文件时发生严重错误：{str(e)}')

        return redirect('question:problem_import')
    else:
        # GET 请求逻辑不变
        subjects = Subject.objects.annotate(question_count=Count('problem'))
        problem_types = ProblemType.objects.all()
        return render(request, 'question_batch_import_json.html', {
            'subjects': subjects,
            'problem_types': problem_types,
        })


@admin_required(preserve_next=True, on_denied='dashboard')
def question_import_review(request):
    """
    展示待审核的题目，并处理最终的创建请求。
    """
    review_items = request.session.get('import_review_data', [])

    if not review_items:
        messages.warning(request, '没有待审核的题目数据，请先上传文件。')
        return redirect('question:problem_import')

    if request.method == 'POST':
        success_count, error_items = import_review_items(
            review_items,
            request.POST,
            request.user if request.user.is_authenticated else None,
        )

        # 处理完毕后，清理session数据
        if 'import_review_data' in request.session:
            del request.session['import_review_data']

        if success_count > 0:
            messages.success(request, f'成功导入 {success_count} 条问题。')
        if error_items:
            error_html = '<ul>' + ''.join(f'<li>{error}</li>' for error in error_items) + '</ul>'
            messages.error(request, f'导入失败 {len(error_items)} 条，详情如下：{error_html}', extra_tags='safe')

        return redirect('question:problem_list')

    # GET请求时，需要传递所有可选的科目和题型到模板，用于生成下拉框
    else:
        all_subjects = Subject.objects.annotate(question_count=Count('problem'))
        all_problem_types = ProblemType.objects.all()
        return render(request, 'question_import_review.html', {
            'review_items': review_items,
            'all_subjects': all_subjects,
            'all_problem_types': all_problem_types,
        })
