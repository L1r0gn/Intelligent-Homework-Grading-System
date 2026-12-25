"""班级 CRUD、加入退出与成员管理业务逻辑。"""
from ..models import className, ClassTeacher


def create_class_from_form(form, user):
    new_class = form.save(commit=False)
    new_class.created_by = user
    new_class.save()
    return new_class


def update_class_from_form(form):
    return form.save()


def delete_class(class_obj, *, has_members, confirm_unlink=False):
    if has_members:
        if not confirm_unlink:
            return False
        # 解除成员关联（ClassTeacher 由外键 CASCADE 随班级删除）
        class_obj.members.clear()
    class_obj.delete()
    return True


def add_student_to_class(class_obj, student):
    if student in class_obj.members.all():
        return False
    class_obj.members.add(student)
    return True


def remove_student_from_class(class_obj, student):
    class_obj.members.remove(student)


def add_teacher_to_class(class_obj, teacher, subject):
    if ClassTeacher.objects.filter(class_obj=class_obj, teacher=teacher).exists():
        return False
    ClassTeacher.objects.create(class_obj=class_obj, teacher=teacher, subject=subject)
    return True


def remove_teacher_relation(relation):
    relation.delete()


def join_class_by_code(student, class_code):
    """
    通过班级码加入班级，返回 (target_class, joined)。

    班级不存在时由 className.objects.get 抛出 className.DoesNotExist。
    """
    target_class = className.objects.get(code=class_code)
    if target_class in student.class_in.all():
        return target_class, False
    student.class_in.add(target_class)
    student.save()
    return target_class, True


def leave_class(user, class_obj):
    """退出班级；不在班级中返回 False，成功移除返回 True。"""
    if user not in class_obj.members.all():
        return False
    user.class_in.remove(class_obj)
    user.save()
    return True


def can_manage_class_members(operator, class_obj):
    return (
        operator.user_attribute >= 3
        or class_obj.created_by_id == operator.id
        or class_obj.homeroom_teacher_id == operator.id
    )


def remove_class_member(class_obj, member):
    member.class_in.remove(class_obj)
