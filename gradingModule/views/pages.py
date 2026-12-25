"""后台页面视图：提交列表/详情、单条重批与批量操作。"""
from django.contrib import messages
from django.shortcuts import redirect, render

from userManageModule.decorators import admin_required

from ..services import regrade_service, submission_service


@admin_required(log_denial=True)
def submission_list(request):
    context = submission_service.get_submission_list_context(request.GET)
    return render(request, 'submission_list.html', context)


@admin_required(log_denial=True)
def submission_detail(request, submission_id):
    context = submission_service.get_submission_detail_context(submission_id)
    return render(request, 'submission_detail.html', context)


@admin_required(log_denial=True)
def regrade_submission_view(request, submission_id):
    """处理重新批改作业的视图函数"""
    # 我们只处理POST请求
    if request.method == 'POST':
        regrade_service.regrade_submission(submission_id)
        # 将用户重定向回作业详情页
        return redirect('grading:submission_list')
    # 如果是GET或其他方法的请求，直接重定向走，不处理
    return redirect('grading:submission_list')


@admin_required(log_denial=True)
def submission_batch_action(request):
    """处理提交记录的批量操作"""
    if request.method == 'POST':
        action = request.POST.get('action')
        selected_ids = request.POST.getlist('selected_ids')

        if not action or not selected_ids:
            messages.error(request, "请选择要操作的记录和操作类型")
            return redirect('grading:submission_list')

        level, message = regrade_service.perform_batch_action(action, selected_ids)
        if level == 'success':
            messages.success(request, message)
        else:
            messages.error(request, message)

    return redirect('grading:submission_list')
