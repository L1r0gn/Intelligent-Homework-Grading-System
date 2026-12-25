# -*- coding: utf-8 -*-
"""
权限装饰器契约测试（唯一来源：userManageModule/decorators.py）。

契约来源：docs/design/_wip/modularization-contract.md §3.1
- admin_required(view_func=None, *, on_denied='question:problem_list',
  preserve_next=False, log_denial=False)
  - 支持 @admin_required 与 @admin_required(...) 两种写法；
  - 未登录：preserve_next=True 时跳 user:login?next=<request.path>，否则跳 user:login；
  - user_attribute < 3：messages.error("您没有权限访问该页面。")，
    log_denial=True 时记录 logger.info，随后 redirect(on_denied)。
- student_required：未登录跳 user:login；user_attribute != 1 报错并跳 dashboard。
- teacher_required：未登录跳 user:login；user_attribute < 2 报错并跳 dashboard。

测试不访问数据库：使用 RequestFactory + 假 user，并 mock messages.error。
"""
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from userManageModule.decorators import admin_required, student_required, teacher_required


class _FakeUser:
    def __init__(self, *, authenticated=True, user_attribute=1, username='tester'):
        self.is_authenticated = authenticated
        self.user_attribute = user_attribute
        self.username = username
        self.is_active = True


def _ok_view(request, *args, **kwargs):
    return HttpResponse('ok')


class DecoratorContractTestBase(SimpleTestCase):

    def setUp(self):
        super().setUp()
        self.factory = RequestFactory()

    def _request(self, user, path='/protected/'):
        request = self.factory.get(path)
        request.user = user
        return request

    def _assert_redirect(self, response, expected_url):
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, expected_url)

    def _assert_denied_message(self, mock_error, request, expected_text):
        mock_error.assert_called_once_with(request, expected_text)


class AdminRequiredTest(DecoratorContractTestBase):

    def test_bare_decorator_allows_admin(self):
        view = admin_required(_ok_view)
        request = self._request(_FakeUser(user_attribute=3))
        response = view(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')

    def test_bare_decorator_allows_higher_admin_level(self):
        view = admin_required(_ok_view)
        request = self._request(_FakeUser(user_attribute=4))
        self.assertEqual(view(request).status_code, 200)

    def test_parenthesized_decorator_without_args(self):
        view = admin_required()(_ok_view)
        request = self._request(_FakeUser(user_attribute=3))
        self.assertEqual(view(request).status_code, 200)

    def test_unauthenticated_redirects_to_login_without_next_by_default(self):
        view = admin_required(_ok_view)
        request = self._request(
            _FakeUser(authenticated=False, user_attribute=0),
            path='/secure/page/',
        )
        response = view(request)
        self._assert_redirect(response, reverse('user:login'))
        self.assertNotIn('?next=', response.url)

    def test_preserve_next_appends_current_path(self):
        view = admin_required(preserve_next=True)(_ok_view)
        path = '/question/problems/new/'
        request = self._request(
            _FakeUser(authenticated=False, user_attribute=0),
            path=path,
        )
        response = view(request)
        self._assert_redirect(response, f"{reverse('user:login')}?next={path}")

    def test_default_denied_redirects_to_question_list_without_log(self):
        view = admin_required(_ok_view)
        request = self._request(_FakeUser(user_attribute=2, username='teacher_a'))
        with self.assertNoLogs('userManageModule.decorators', level='INFO'), \
                patch('django.contrib.messages.error') as mock_error:
            response = view(request)
        self._assert_redirect(response, reverse('question:problem_list'))
        self._assert_denied_message(mock_error, request, '您没有权限访问该页面。')

    def test_custom_on_denied_redirect_target(self):
        view = admin_required(on_denied='dashboard')(_ok_view)
        request = self._request(_FakeUser(user_attribute=1, username='student_a'))
        with patch('django.contrib.messages.error') as mock_error:
            response = view(request)
        self._assert_redirect(response, reverse('dashboard'))
        self._assert_denied_message(mock_error, request, '您没有权限访问该页面。')

    def test_question_preset_preserve_next_and_dashboard(self):
        view = admin_required(on_denied='dashboard', preserve_next=True)(_ok_view)
        unauth_request = self._request(
            _FakeUser(authenticated=False, user_attribute=0),
            path='/question/problems/',
        )
        unauth_response = view(unauth_request)
        self._assert_redirect(
            unauth_response,
            f"{reverse('user:login')}?next=/question/problems/",
        )

        denied_request = self._request(_FakeUser(user_attribute=1, username='student_b'))
        with patch('django.contrib.messages.error') as mock_error:
            denied_response = view(denied_request)
        self._assert_redirect(denied_response, reverse('dashboard'))
        self._assert_denied_message(mock_error, denied_request, '您没有权限访问该页面。')

    def test_log_denial_logs_at_info(self):
        view = admin_required(log_denial=True)(_ok_view)
        request = self._request(_FakeUser(user_attribute=2, username='teacher_log'))
        with self.assertLogs('userManageModule.decorators', level='INFO') as logs, \
                patch('django.contrib.messages.error') as mock_error:
            response = view(request)
        self._assert_redirect(response, reverse('question:problem_list'))
        self.assertTrue(logs.records, 'log_denial=True 时应记录 info 日志')
        self.assertTrue(
            any(record.levelname == 'INFO' for record in logs.records),
            f'日志级别应为 INFO：{logs.output}',
        )
        self._assert_denied_message(mock_error, request, '您没有权限访问该页面。')


class StudentRequiredTest(DecoratorContractTestBase):

    def test_anonymous_redirects_to_login(self):
        view = student_required(_ok_view)
        request = self._request(_FakeUser(authenticated=False, user_attribute=0))
        self._assert_redirect(view(request), reverse('user:login'))

    def test_student_is_allowed(self):
        view = student_required(_ok_view)
        request = self._request(_FakeUser(user_attribute=1))
        self.assertEqual(view(request).status_code, 200)

    def test_non_student_redirects_to_dashboard_with_error(self):
        view = student_required(_ok_view)
        for attribute in (2, 3, 4):
            with self.subTest(user_attribute=attribute):
                request = self._request(_FakeUser(user_attribute=attribute, username=f'u{attribute}'))
                with patch('django.contrib.messages.error') as mock_error:
                    response = view(request)
                self._assert_redirect(response, reverse('dashboard'))
                self._assert_denied_message(mock_error, request, '只有学生可以执行此操作。')


class TeacherRequiredTest(DecoratorContractTestBase):

    def test_anonymous_redirects_to_login(self):
        view = teacher_required(_ok_view)
        request = self._request(_FakeUser(authenticated=False, user_attribute=0))
        self._assert_redirect(view(request), reverse('user:login'))

    def test_teacher_and_admin_are_allowed(self):
        view = teacher_required(_ok_view)
        for attribute in (2, 3, 4):
            with self.subTest(user_attribute=attribute):
                request = self._request(_FakeUser(user_attribute=attribute))
                self.assertEqual(view(request).status_code, 200)

    def test_below_teacher_redirects_to_dashboard_with_error(self):
        view = teacher_required(_ok_view)
        for attribute in (0, 1):
            with self.subTest(user_attribute=attribute):
                request = self._request(
                    _FakeUser(user_attribute=attribute, username=f'not_teacher_{attribute}')
                )
                with patch('django.contrib.messages.error') as mock_error:
                    response = view(request)
                self._assert_redirect(response, reverse('dashboard'))
                self._assert_denied_message(mock_error, request, '您没有权限访问该页面。')
