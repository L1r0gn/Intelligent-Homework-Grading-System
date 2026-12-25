"""用户与班级模块的只读查询与响应组装。"""
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

from .models import User, className


def serializeClassInfo(user_id):
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return JsonResponse({'error': '用户不存在'}, status=404)
    class1user = [
        {
            'id': c.id,
            'name': c.name,
            'code': c.code,
            'created_by_id':c.created_by.id,
            'created_by_name':c.created_by.wx_nickName,
            'created_at':c.created_at,
            'studentCount':c.members.count(),
            'grade':c.grade,
            'description':c.description,
            'homeroom_teacher_name':c.homeroom_teacher.wx_nickName if c.homeroom_teacher else None,


        }
        for c in user.class_in.all()
    ]
    return class1user


def serializeUserInfo(user_id):
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return JsonResponse({'error': '用户不存在'}, status=404)
        # 处理关联字段和枚举值转换（关键优化）
    class1user = serializeClassInfo(user_id)
    user.last_login_time = timezone.now()
    user.save()
    data = {
        'id': user.id,
        'uid':user.uid,
        'username': user.username,
        'wx_nickName': user.wx_nickName,
        'wx_avatar': user.wx_avatar,
        'phone': user.phone,
        'gender': user.gender,  # 返回转换后的文本（男/女/None）
        'user_attribute': user.user_attribute,  # 返回转换后的文本（student/teacher/None）
        'class_in':class1user,
        'wx_country': user.wx_country,
        'wx_province': user.wx_province,
        'wx_city': user.wx_city,
        'last_login_time': user.last_login_time.strftime('%Y-%m-%d %H:%M:%S'),  # 格式化时间
        'date_joined': user.date_joined.strftime('%Y-%m-%d'),  # 格式化时间
    }
    return data


def get_user_list_queryset(search_query='', user_attribute='', gender='', status_filter=''):
    """按网页端筛选条件返回用户列表查询集。"""
    queryset = User.objects.all()

    if search_query:
        queryset = queryset.filter(
            Q(username__icontains=search_query) |
            Q(wx_nickName__icontains=search_query) |
            Q(phone__icontains=search_query)
        )

    if user_attribute:
        try:
            queryset = queryset.filter(user_attribute=int(user_attribute))
        except ValueError:
            pass

    if status_filter == 'active':
        queryset = queryset.filter(is_active=True)
    elif status_filter == 'pending':
        queryset = queryset.filter(is_active=False)

    if gender:
        try:
            queryset = queryset.filter(gender=int(gender))
        except ValueError:
            pass

    return queryset


def format_student_search_result(student):
    display_name = student.wx_nickName if student.wx_nickName else student.username
    text = f"{display_name} ({student.username})"
    if student.phone:
        text += f" - {student.phone}"
    return {'id': student.id, 'text': text}


def get_students_for_search(query):
    """返回学生检索接口的候选学生查询集（带关键词时限制前 20 条）。"""
    if not query:
        return User.objects.filter(user_attribute=1)
    return User.objects.filter(user_attribute=1).filter(
        Q(username__icontains=query) |
        Q(wx_nickName__icontains=query) |
        Q(phone__icontains=query)
    )[:20]


def get_my_classes(user, query=''):
    my_classes = user.class_in.all().order_by('-created_at')
    if query:
        my_classes = my_classes.filter(
            Q(name__icontains=query) |
            Q(code__icontains=query) |
            Q(grade__icontains=query)
        )
    return my_classes


def get_classes_for_json(user):
    my_classes = className.objects.none()
    if user.user_attribute == 2:
        my_classes = user.class_in.all().order_by('-created_at')
    elif user.user_attribute == 3 or user.user_attribute == 4:
        my_classes = className.objects.all().order_by('-created_at')
    return my_classes


def get_class_list(search_query='', grade_filter=''):
    classes = className.objects.all().order_by('-created_at')

    if search_query:
        classes = classes.filter(
            Q(name__icontains=search_query) |
            Q(code__icontains=search_query) |
            Q(grade__icontains=search_query)
        )

    if grade_filter:
        classes = classes.filter(grade=grade_filter)

    all_grades = className.objects.values_list('grade', flat=True).distinct().order_by('grade')
    return classes, all_grades


def get_class_member_counts(class_obj):
    return class_obj.members.count(), class_obj.teachers.count()


def get_class_detail_data(class_obj):
    students = class_obj.members.all()
    teachers = class_obj.teachers.all().select_related('teacher')
    return students, teachers


def get_class_members_data(target_class):
    members = target_class.members.all().values('id', 'wx_nickName', 'wx_avatar', 'username', 'uid')
    member_list = []
    for m in members:
        member_list.append({
            'id': m['id'],
            'name': m['wx_nickName'] or m['username'],
            'avatar': m['wx_avatar'],
            'uid': m['uid'],
        })
    return member_list


def find_class_by_id(class_id):
    return className.objects.filter(id=class_id).first()


def find_class_member(class_obj, user_id):
    return User.objects.filter(id=user_id, class_in=class_obj).first()


def get_pending_teachers():
    return User.objects.filter(is_active=False, user_attribute=2)


def get_user_class_summaries(user):
    return [
        {
            'id': c.id,
            'name': c.name,
        }
        for c in user.class_in.all()
    ]


def build_wx_user_edit_get_data(user):
    classNameList = className.objects.all().values('id', 'name')
    class1user = get_user_class_summaries(user)
    response_data = {
        'user': {
            'username': user.username,
            'wx_nickName': user.wx_nickName,
            'wx_avatar': user.wx_avatar,
            'gender': user.gender,
            'user_attribute': user.user_attribute,
            'class_in': class1user,
            'phone': user.phone,
            'last_login_time': user.last_login_time.strftime('%Y-%m-%d %H:%M:%S'),
        },
        'classNameList': list(classNameList)
    }
    return response_data


def build_wx_user_edit_post_data(user):
    class1user = get_user_class_summaries(user)
    response_data = {
        'user': {
            'username': user.username,
            'wx_nickName': user.wx_nickName,
            'wx_avatar': user.wx_avatar,
            'gender': user.gender,
            'user_attribute': user.user_attribute,
            'class_in': class1user,
            'phone': user.phone,
            'last_login_time': user.last_login_time
        }
    }
    return response_data
