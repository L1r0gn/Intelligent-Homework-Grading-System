# -*- coding: utf-8 -*-
"""assignmentAndClassModule 模块级 CI 测试。

仅使用 django.test.SimpleTestCase：不访问数据库、网络与 Redis，
可在无 MySQL / Redis 的 CI 环境中独立运行。
"""
from django.test import SimpleTestCase
from django.urls import reverse


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_assignment_page_routes(self):
        cases = (
            ('assignment:list', [], '/assignment/assignments/'),
            ('assignment:detail', [1], '/assignment/assignments/1/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)

    def test_assignment_api_routes(self):
        cases = (
            ('assignment_api:assignment_create', [], '/api/v1/assignments/'),
            ('assignment_api:assignment_batch', [], '/api/v1/assignments/batch/'),
            ('assignment_api:assignment_detail', [1], '/api/v1/assignments/1/'),
            ('assignment_api:student_assignments', [], '/api/v1/students/me/assignments/'),
            ('assignment_api:class_assignments', [1], '/api/v1/classes/1/assignments/'),
            ('assignment_api:class_assignment_detail', [1, 2], '/api/v1/classes/1/assignments/2/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)


class ModuleExportTest(SimpleTestCase):
    """模块公开导出与兼容层测试。"""

    def test_views_package_exports(self):
        from assignmentAndClassModule import views

        for name in (
            'assignment_list_web',
            'assignment_detail_web',
            'student_homework',
            'push_assignment',
            'batch_push_assignments',
            'update_assignment',
            'delete_assignment',
            'student_assignments',
            'get_student_homework_detail',
            'teacher_get_assignments',
            'teacher_get_assignments_detail',
            'teacher_get_students_assignments_list',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(views, name))

    def test_views_problem_meta_data_removed(self):
        from assignmentAndClassModule import views

        self.assertFalse(hasattr(views, 'problem_meta_data'))
        self.assertIsNone(getattr(views, 'problem_meta_data', None))

    def test_selectors_exports(self):
        from assignmentAndClassModule import selectors

        self.assertTrue(hasattr(selectors, 'SUBMISSION_STATUS_TEXT'))
        self.assertIsInstance(selectors.SUBMISSION_STATUS_TEXT, dict)

    def test_assignment_service_exports(self):
        from assignmentAndClassModule.services import assignment_service

        self.assertEqual(
            assignment_service.__name__,
            'assignmentAndClassModule.services.assignment_service',
        )
        for name in (
            'create_assignment_with_problem',
            'batch_create_assignments',
            'update_assignment_details',
            'delete_assignment_record',
            'ensure_assignment_status',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(assignment_service, name)))

    def test_app_config(self):
        from assignmentAndClassModule.apps import AssignmentandclassmoduleConfig

        self.assertEqual(
            AssignmentandclassmoduleConfig.name,
            'assignmentAndClassModule',
        )
