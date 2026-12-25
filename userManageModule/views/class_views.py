"""班级管理视图（网页端与小程序接口）。"""
import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt

from .. import selectors
from ..decorators import admin_required, jwt_login_required, student_required, teacher_required
from ..forms import AddStudentToClassForm, ClassForm, ClassTeacherForm
from ..models import ClassTeacher, User, className
from ..services import class_service

logger = logging.getLogger(__name__)


@login_required
def search_students_api(request):
    """
    API: 搜索学生
    GET 参数: q (关键词)
    返回: {results: [{id: 1, text: "Name (username)"}, ...]}
    """
    # 学生查询情况
    if request.user.user_attribute == 1:
        return JsonResponse({'results': [selectors.format_student_search_result(request.user)]})

    # 管理员/其他角色查询情况
    query = request.GET.get('q', '').strip()
    students = selectors.get_students_for_search(query)
    results = [selectors.format_student_search_result(s) for s in students]
    return JsonResponse({'results': results})


@login_required
def my_class_list_view(request):
    """
    显示当前用户所在的班级列表
    """
    # 需要json数据时
    # headers: {'Accept': 'application/json'}
    if request.headers.get('Accept') == 'application/json':
        # 仅返回班级id和名称
        my_classes = selectors.get_classes_for_json(request.user)
        class_list = [{'id': c.id, 'name': c.name} for c in my_classes]
        return JsonResponse({'results': class_list})

    # 其他情况返回HTML页面
    query = request.GET.get('q', '')
    # 获取当前用户所在的班级
    my_classes = selectors.get_my_classes(request.user, query)

    paginator = Paginator(my_classes, 10)  # 10 classes per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'my_class_list.html', {
        'page_obj': page_obj,
        'query': query
    })


@admin_required(on_denied='dashboard')
def class_list_view(request):
    """
    Display list of all classes with pagination and search.
    """
    # 获取搜索参数
    search_query = request.GET.get('q', '')
    grade_filter = request.GET.get('grade', '')

    classes, all_grades = selectors.get_class_list(search_query, grade_filter)

    paginator = Paginator(classes, 10)  # 10 classes per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'class_list.html', {
        'page_obj': page_obj,
        'search_query': search_query,
        'current_grade': grade_filter,
        'all_grades': all_grades,
    })


@teacher_required
def class_create_view(request):
    """
    Create a new class.
    """
    if request.method == 'POST':
        form = ClassForm(request.POST)
        if form.is_valid():
            new_class = class_service.create_class_from_form(form, request.user)
            messages.success(request, f'班级 "{new_class.name}" 创建成功。')
            return redirect('user:class_list')
    else:
        form = ClassForm()

    return render(request, 'class_form.html', {'form': form, 'title': '创建班级'})


@admin_required(on_denied='dashboard')
def class_edit_view(request, class_id):
    """
    Edit an existing class.
    """
    class_obj = get_object_or_404(className, id=class_id)
    if request.method == 'POST':
        form = ClassForm(request.POST, instance=class_obj)
        if form.is_valid():
            updated_class = class_service.update_class_from_form(form)
            messages.success(request, f'班级 "{updated_class.name}" 更新成功。')
            return redirect('user:class_list')
    else:
        form = ClassForm(instance=class_obj)

    return render(request, 'class_form.html', {'form': form, 'title': '编辑班级'})


@admin_required(on_denied='dashboard')
def class_delete_view(request, class_id):
    """
    Delete a class with confirmation.
    """
    class_obj = get_object_or_404(className, id=class_id)

    # Check for associated students and teachers
    student_count, teacher_count = selectors.get_class_member_counts(class_obj)
    has_members = student_count > 0 or teacher_count > 0

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'delete':
            deleted = class_service.delete_class(
                class_obj,
                has_members=has_members,
                confirm_unlink=request.POST.get('confirm_unlink') == 'yes',
            )
            if deleted:
                if has_members:
                    messages.success(request, '班级已删除，相关关联已解除。')
                else:
                    messages.success(request, '班级已删除。')
                return redirect('user:class_list')
            messages.error(request, '该班级仍有成员，请确认解除关联后再删除。')

    return render(request, 'class_confirm_delete.html', {
        'class_obj': class_obj,
        'student_count': student_count,
        'teacher_count': teacher_count
    })


@admin_required(on_denied='dashboard')
def class_detail_view(request, class_id):
    """
    Show class details, students, and teachers.
    """
    class_obj = get_object_or_404(className, id=class_id)
    students, teachers = selectors.get_class_detail_data(class_obj)

    add_student_form = AddStudentToClassForm()
    add_teacher_form = ClassTeacherForm()

    return render(request, 'class_detail.html', {
        'class_obj': class_obj,
        'students': students,
        'teachers': teachers,
        'add_student_form': add_student_form,
        'add_teacher_form': add_teacher_form
    })


@admin_required(on_denied='dashboard')
def class_add_student_view(request, class_id):
    class_obj = get_object_or_404(className, id=class_id)
    if request.method == 'POST':
        form = AddStudentToClassForm(request.POST)
        if form.is_valid():
            student = form.cleaned_data['student']
            if class_service.add_student_to_class(class_obj, student):
                messages.success(request, f'成功将学生 {student.username} 添加到班级。')
            else:
                messages.warning(request, f'学生 {student.username} 已经在该班级中。')
        else:
            messages.error(request, '添加学生失败，请检查输入。')
    return redirect('user:class_detail', class_id=class_id)


@admin_required(on_denied='dashboard')
def class_remove_student_view(request, class_id, student_id):
    class_obj = get_object_or_404(className, id=class_id)
    student = get_object_or_404(User, id=student_id)
    if request.method == 'POST':
        class_service.remove_student_from_class(class_obj, student)
        messages.success(request, f'已将学生 {student.username} 从班级移除。')
    return redirect('user:class_detail', class_id=class_id)


@admin_required(on_denied='dashboard')
def class_add_teacher_view(request, class_id):
    class_obj = get_object_or_404(className, id=class_id)
    if request.method == 'POST':
        form = ClassTeacherForm(request.POST)
        if form.is_valid():
            teacher = form.cleaned_data['teacher']
            subject = form.cleaned_data['subject']

            if class_service.add_teacher_to_class(class_obj, teacher, subject):
                messages.success(request, f'成功添加任课教师 {teacher.username}。')
            else:
                messages.warning(request, f'教师 {teacher.username} 已经在该班级任教。')
        else:
            messages.error(request, '添加教师失败，请检查输入。')
    return redirect('user:class_detail', class_id=class_id)


@admin_required(on_denied='dashboard')
def class_remove_teacher_view(request, class_id, teacher_id):
    class_obj = get_object_or_404(className, id=class_id)
    # teacher_id 这里指 ClassTeacher 关系记录 ID
    relation = get_object_or_404(ClassTeacher, id=teacher_id, class_obj=class_obj)
    if request.method == 'POST':
        class_service.remove_teacher_relation(relation)
        messages.success(request, '已移除任课教师。')
    return redirect('user:class_detail', class_id=class_id)


@student_required
def class_join_by_code_view(request):
    """
    通过班级码加入班级（网页端）
    """
    if request.method == 'POST':
        class_code = request.POST.get('class_code', '').strip().upper()

        # 由于装饰器已经验证了权限，这里可以省略重复检查
        if not class_code:
            messages.error(request, '请输入班级码。')
            return render(request, 'class_join_by_code.html')

        try:
            target_class, joined = class_service.join_class_by_code(request.user, class_code)
        except className.DoesNotExist:
            messages.error(request, '班级码无效，未找到对应的班级。')
            return render(request, 'class_join_by_code.html')

        # 检查是否已经加入该班级
        if not joined:
            messages.warning(request, f'您已经加入了班级 "{target_class.name}"。')
            return redirect('user:class_mine')

        messages.success(request, f'成功加入班级 "{target_class.name}"！')
        return redirect('user:class_mine')

    return render(request, 'class_join_by_code.html')


@csrf_exempt
@jwt_login_required
@student_required
def userAddClass(request):
    """
    处理学生通过班级码加入班级的 API 请求。
    """
    if request.method != "POST":
        return JsonResponse({'error': '仅支持POST请求'}, status=405)
    try:
        data = json.loads(request.body)
        class_code = data.get('class_code', '').strip().upper()
    except json.JSONDecodeError:
        return JsonResponse({'error': '无效的JSON格式'}, status=400)
    if not class_code:
        return JsonResponse({'error': '班级码不能为空'}, status=400)

    student = request.user

    try:
        target_class, joined = class_service.join_class_by_code(student, class_code)
    except className.DoesNotExist:
        return JsonResponse({'error': '班级码无效，未找到班级'}, status=404)

    if not joined:
        return JsonResponse({'error': '你已加入该班级'}, status=400)

    return JsonResponse({
        'success': True,
        'message': f'成功加入班级：{target_class.name}',
        'class_info': {
            'id': target_class.id,
            'name': target_class.name,
            'code': target_class.code
        }
    }, status=200)


@jwt_login_required
def get_class_members(request, class_id):
    """
    获取指定班级的成员列表。
    """
    if request.method != 'GET':
        return JsonResponse({'error': 'Method Not Allowed'}, status=405)

    try:
        # 获取班级
        target_class = className.objects.get(id=class_id)
        # 获取成员
        member_list = selectors.get_class_members_data(target_class)
        return JsonResponse({'data': member_list}, status=200)

    except className.DoesNotExist:
        return JsonResponse({'error': 'Class not found'}, status=404)


@jwt_login_required
@csrf_exempt
def quit_class(request, class_id):
    """
    处理学生退出班级的 API 请求。
    """
    # 检查请求方法是否为POST
    if request.method != 'POST':
        return JsonResponse({'error': 'Method Not Allowed'}, status=405)
    # 获取当前用户
    current_user = request.user
    # 获取目标班级
    try:
        target_class = className.objects.get(id=class_id)
    except className.DoesNotExist:
        return JsonResponse({'error': '班级不存在'}, status=404)
    try:
        left = class_service.leave_class(current_user, target_class)
    except Exception as e:
        # 处理异常
        return JsonResponse({'error': f'退出班级失败：{str(e)}'}, status=500)
    if not left:
        return JsonResponse({'error': '你不在该班级中'}, status=400)
    # 返回成功信息
    return JsonResponse({'success': True, 'message': '成功退出班级'}, status=200)


# --------------------------------------------------------------------------
# 小程序：移除班级成员
# --------------------------------------------------------------------------
@csrf_exempt
@jwt_login_required
def wx_remove_class_member(request, class_id, user_id):
    """
    将某个学生移出班级。

    DELETE /api/v1/classes/<class_id>/members/<user_id>/
    权限：管理员，或该班级的创建者/班主任。
    """
    if request.method != 'DELETE':
        return JsonResponse({'code': 405, 'error': '仅支持 DELETE'}, status=405)

    cls = selectors.find_class_by_id(class_id)
    if not cls:
        return JsonResponse({'code': 404, 'error': '班级不存在'}, status=404)

    operator = request.user
    if not class_service.can_manage_class_members(operator, cls):
        return JsonResponse({'code': 403, 'error': '无权管理该班级成员'}, status=403)

    member = selectors.find_class_member(cls, user_id)
    if not member:
        return JsonResponse({'code': 404, 'error': '该用户不在此班级中'}, status=404)

    class_service.remove_class_member(cls, member)
    return JsonResponse({'success': True, 'message': f'已将 {member.wx_nickName or member.username} 移出班级'},
                        status=200)
