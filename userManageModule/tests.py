from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from .models import className, ClassTeacher
from .forms import UserAddForm, ClassForm

User = get_user_model()

class UserModelTest(TestCase):
    def test_create_user(self):
        user = User.objects.create_user(username='testuser', password='password123', user_attribute=1)
        self.assertEqual(user.username, 'testuser')
        self.assertTrue(user.check_password('password123'))
        self.assertEqual(user.user_attribute, 1)

class ClassNameModelTest(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='teacher', password='password', user_attribute=2)

    def test_create_class_auto_code(self):
        cls = className.objects.create(name='Test Class', created_by=self.teacher)
        self.assertIsNotNone(cls.code)
        self.assertEqual(len(cls.code), 6)
        self.assertEqual(cls.created_by, self.teacher)

    def test_class_string_representation(self):
        cls = className.objects.create(name='Test Class', created_by=self.teacher)
        self.assertEqual(str(cls), 'Test Class')

class UserFormTest(TestCase):
    def test_user_add_form_valid(self):
        form_data = {
            'username': 'newuser',
            'password': 'password123',
            'password_confirm': 'password123',
            'user_attribute': 1,
            'wx_nickName': 'New User'
        }
        form = UserAddForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_user_add_form_password_mismatch(self):
        form_data = {
            'username': 'newuser',
            'password': 'password123',
            'password_confirm': 'password456',
            'user_attribute': 1
        }
        form = UserAddForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)

class ClassFormTest(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='teacher', password='password', user_attribute=2)
        self.existing_class = className.objects.create(name='Existing Class', code='ABC123', created_by=self.teacher)

    def test_class_form_valid(self):
        form_data = {
            'name': 'New Class',
            'grade': '2024',
            'description': 'Test Description'
        }
        form = ClassForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_class_form_duplicate_code(self):
        form_data = {
            'name': 'Duplicate Class',
            'code': 'ABC123' # Same as existing
        }
        form = ClassForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('code', form.errors)

class AdminViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin', password='password', user_attribute=3)
        self.student_user = User.objects.create_user(username='student', password='password', user_attribute=1)
        self.teacher_user = User.objects.create_user(username='teacher', password='password', user_attribute=2)

    def test_admin_access_user_list(self):
        self.client.login(username='admin', password='password')
        response = self.client.get(reverse('user:user_list'))
        self.assertEqual(response.status_code, 200)

    def test_non_admin_access_denied(self):
        self.client.login(username='student', password='password')
        response = self.client.get(reverse('user:user_list'))
        # Should redirect to question_list or dashboard depending on implementation, or show error
        # Based on admin_required decorator logic: redirect to question_list or dashboard
        self.assertEqual(response.status_code, 302) 

    def test_user_add_view(self):
        self.client.login(username='admin', password='password')
        response = self.client.post(reverse('user:user_create'), {
            'username': 'createduser',
            'password': 'password123',
            'password_confirm': 'password123',
            'user_attribute': 1,
            'wx_nickName': 'Created User'
        })
        self.assertEqual(response.status_code, 302) # Redirects on success
        self.assertTrue(User.objects.filter(username='createduser').exists())

class ClassViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin', password='password', user_attribute=3)
        self.teacher_user = User.objects.create_user(username='teacher', password='password', user_attribute=2)
        self.student_user = User.objects.create_user(username='student', password='password', user_attribute=1)
        self.client.login(username='admin', password='password')
        self.cls = className.objects.create(name='Test Class', created_by=self.admin_user)

    def test_class_list_view(self):
        response = self.client.get(reverse('user:class_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Class')

    def test_class_create_view(self):
        response = self.client.post(reverse('user:class_create'), {
            'name': 'New Web Class',
            'grade': '2025'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(className.objects.filter(name='New Web Class').exists())

    def test_class_detail_view(self):
        response = self.client.get(reverse('user:class_detail', args=[self.cls.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.cls.name)

    def test_add_student_to_class(self):
        response = self.client.post(reverse('user:class_student_add', args=[self.cls.id]), {
            'student': self.student_user.id
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn(self.student_user, self.cls.members.all())

    def test_add_teacher_to_class(self):
        response = self.client.post(reverse('user:class_teacher_add', args=[self.cls.id]), {
            'teacher': self.teacher_user.id,
            'subject': 'Math'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(ClassTeacher.objects.filter(class_obj=self.cls, teacher=self.teacher_user, subject='Math').exists())

    def test_search_student_api(self):
        response = self.client.get(reverse('user_api:student_search'), {'q': 'student'})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(len(data['results']) > 0)
        self.assertEqual(data['results'][0]['id'], self.student_user.id)


# ---------------------------------------------------------------------------
# 模块级 CI 测试：仅使用 SimpleTestCase（不访问数据库、网络与 Redis）
# 以下为追加内容，不修改上方既有测试。
# ---------------------------------------------------------------------------
from django.test import SimpleTestCase  # noqa: E402


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_user_page_routes(self):
        from django.urls import reverse

        self.assertEqual(reverse('user:login'), '/user/login/')
        self.assertEqual(reverse('user:user_list'), '/user/users/')
        self.assertEqual(reverse('user:class_list'), '/user/classes/')
        self.assertEqual(
            reverse('user:class_detail', args=[1]),
            '/user/classes/1/',
        )

    def test_user_api_routes(self):
        from django.urls import reverse

        self.assertEqual(reverse('user_api:user_me'), '/api/v1/users/me/')
        self.assertEqual(reverse('user_api:token'), '/api/v1/auth/token/')
        self.assertEqual(
            reverse('user_api:student_search'),
            '/api/v1/students/search/',
        )


class ModuleExportTest(SimpleTestCase):
    """模块公开导出与兼容层测试。"""

    def test_views_package_exports(self):
        from userManageModule import views

        for name in (
            'login_view',
            'user_list',
            'class_list_view',
            'wx_login',
            'UserProfileUpdateView',
            'serializeUserInfo',
            'admin_required',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(views, name))

    def test_class_views_shim_exports(self):
        from userManageModule import class_views

        self.assertTrue(hasattr(class_views, 'class_list_view'))
        self.assertTrue(hasattr(class_views, 'class_detail_view'))

    def test_decorators_are_callable(self):
        from userManageModule import decorators

        for name in (
            'jwt_login_required',
            'admin_required',
            'student_required',
            'teacher_required',
        ):
            with self.subTest(name=name):
                decorator = getattr(decorators, name)
                self.assertTrue(callable(decorator))

    def test_services_and_selectors_importable(self):
        import importlib

        for module_name in (
            'userManageModule.services.auth_service',
            'userManageModule.services.user_service',
            'userManageModule.services.class_service',
            'userManageModule.selectors',
        ):
            with self.subTest(module=module_name):
                module = importlib.import_module(module_name)
                self.assertTrue(hasattr(module, '__name__'))
                self.assertEqual(module.__name__, module_name)

    def test_app_config(self):
        from userManageModule.apps import UserManageModuleConfig

        self.assertEqual(
            UserManageModuleConfig.__name__,
            'UserManageModuleConfig',
        )
        self.assertEqual(UserManageModuleConfig.name, 'userManageModule')
