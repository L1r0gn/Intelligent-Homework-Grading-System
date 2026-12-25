"""知识点管理视图。"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from userManageModule.decorators import admin_required

from ..models import KnowledgePoint, Subject


@admin_required(preserve_next=True, on_denied='dashboard')
def knowledge_point_list(request):
    """知识点列表管理"""
    kps = KnowledgePoint.objects.select_related('subject').all().order_by('subject', 'name')

    # 简单的搜索
    query = request.GET.get('q', '')
    if query:
        kps = kps.filter(Q(name__icontains=query) | Q(subject__name__icontains=query))

    paginator = Paginator(kps, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'knowledge_point_list.html', {
        'page_obj': page_obj,
        'search_query': query
    })


@admin_required(preserve_next=True, on_denied='dashboard')
def knowledge_point_create(request):
    """创建知识点"""
    if request.method == 'POST':
        name = request.POST.get('name')
        subject_id = request.POST.get('subject')
        description = request.POST.get('description', '')

        if name and subject_id:
            KnowledgePoint.objects.create(name=name, subject_id=subject_id, description=description)
            messages.success(request, '知识点创建成功')
            return redirect('question:kp_list')
        else:
            messages.error(request, '名称和所属科目不能为空')

    subjects = Subject.objects.annotate(question_count=Count('problem'))
    return render(request, 'knowledge_point_form.html', {'subjects': subjects, 'action': '创建'})


@admin_required(preserve_next=True, on_denied='dashboard')
def knowledge_point_update(request, kp_id):
    """编辑知识点"""
    kp = get_object_or_404(KnowledgePoint, id=kp_id)
    if request.method == 'POST':
        kp.name = request.POST.get('name')
        kp.subject_id = request.POST.get('subject')
        kp.description = request.POST.get('description', '')
        kp.save()
        messages.success(request, '知识点更新成功')
        return redirect('question:kp_list')

    subjects = Subject.objects.annotate(question_count=Count('problem'))
    return render(request, 'knowledge_point_form.html', {'kp': kp, 'subjects': subjects, 'action': '编辑'})


@admin_required(preserve_next=True, on_denied='dashboard')
def knowledge_point_delete(request, kp_id):
    """删除知识点"""
    kp = get_object_or_404(KnowledgePoint, id=kp_id)
    if request.method == 'POST':
        kp.delete()
        messages.success(request, '知识点已删除')
    return redirect('question:kp_list')
