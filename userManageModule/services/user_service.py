"""用户 CRUD、资料更新与头像上传业务逻辑。"""
from django.conf import settings

from coreModule.uploads import save_image

from ..models import className


def create_user_from_form(form):
    return form.save()


def update_profile_from_post(user, nick_name, phone):
    if nick_name:
        user.wx_nickName = nick_name
    if phone:
        user.phone = int(phone)
    user.save()
    return user


def update_user_by_admin(
    user,
    operator,
    *,
    nickname,
    password,
    username,
    phone,
    gender,
    user_attribute,
    class_in_id,
    subject_ids,
):
    """管理员在网页端编辑用户信息。"""
    user.wx_nickName = nickname  # 修正字段名
    user.username = username

    # 只有当输入了密码时才更新，且使用 set_password 加密
    if password and password.strip():
        user.set_password(password)

    user.phone = int(phone) if phone else None
    user.gender = int(gender) if gender else None

    # 处理用户属性和权限
    if user_attribute:
        new_attribute = int(user_attribute)
        # 权限检查：防止非超管提权为超管
        if new_attribute == 4 and operator.user_attribute != 4:
            raise PermissionError("只有超级管理员可以设置超级管理员权限。")
        user.user_attribute = new_attribute
        user.is_staff = new_attribute in (3, 4)

    # 保存基本信息
    user.save()

    # 处理班级关联 (M2M)
    if class_in_id:
        selected_class = className.objects.get(id=class_in_id)
        user.class_in.set([selected_class])  # 使用 set 方法更新 M2M
    else:
        user.class_in.clear()  # 如果未选择，清空班级

    # 处理科目权限 (M2M)
    normalized_subject_ids = [int(sid) for sid in subject_ids if str(sid).isdigit()]
    user.authorized_subjects.set(normalized_subject_ids)
    return user


def update_user_from_wx(user, data):
    """小程序端用户编辑自己的信息。"""
    if 'gender' in data:
        user.gender = data['gender']
    if 'attribute' in data:
        user.user_attribute = data['attribute']
    if 'phone' in data:
        user.phone = data['phone']
    if 'nickName' in data:
        user.wx_nickName = data['nickName']
    if 'avatarUrl' in data:
        user.wx_avatar = data['avatarUrl']
    if 'class_in_id' in data:
        selected_class = className.objects.get(id=data['class_in_id'])
        user.class_in.set([selected_class])
    user.save()
    return user


def delete_user(user):
    user.delete()


def update_user_avatar(user, upload, build_absolute_uri):
    rel_path = save_image(upload, f'avatars/{user.id}')
    url = build_absolute_uri(settings.MEDIA_URL + rel_path)
    user.wx_avatar = url
    user.save(update_fields=['wx_avatar'])
    return url
