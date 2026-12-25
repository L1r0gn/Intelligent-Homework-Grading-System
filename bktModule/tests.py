# -*- coding: utf-8 -*-
"""bktModule 模块级 CI 测试。

仅使用 django.test.SimpleTestCase：不访问数据库、网络与 Redis，
可在无 MySQL / Redis 的 CI 环境中独立运行。
"""
import importlib
import importlib.util

from django.test import SimpleTestCase
from django.urls import reverse


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_bkt_page_routes(self):
        cases = (
            ('bkt:student_dashboard', [], '/bkt/students/dashboard/'),
            ('bkt:class_dashboard', [], '/bkt/classes/dashboard/'),
            ('bkt:student_profile', [1], '/bkt/students/1/'),
            ('bkt:student_prediction', [1], '/bkt/students/1/prediction/'),
            (
                'bkt:kp_parameters',
                [1],
                '/bkt/knowledge-points/1/parameters/',
            ),
            ('bkt:migrate', [], '/bkt/maintenance/migrate/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)

    def test_bkt_api_routes(self):
        cases = (
            (
                'bkt_api:student_knowledge_profile',
                [1],
                '/api/v1/students/1/knowledge-profile/',
            ),
            (
                'bkt_api:student_prediction',
                [1],
                '/api/v1/students/1/prediction/',
            ),
            (
                'bkt_api:class_analytics',
                ['1'],
                '/api/v1/classes/1/analytics/',
            ),
            ('bkt_api:learning_event', [], '/api/v1/learning-events/'),
            (
                'bkt_api:student_kp_state',
                [1, 2],
                '/api/v1/students/1/knowledge-points/2/state/',
            ),
            (
                'bkt_api:student_kp_traces',
                [1, 2],
                '/api/v1/students/1/knowledge-points/2/traces/',
            ),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)


class ModuleExportTest(SimpleTestCase):
    """模块公开导出与兼容层测试。"""

    def test_views_package_exports(self):
        from bktModule import views

        for name in (
            'bkt_student_dashboard',
            'bkt_class_dashboard',
            'student_knowledge_profile',
            'predict_student_performance',
            'class_knowledge_analytics',
            'knowledge_point_parameters',
            'process_learning_event',
            'migrate_bkt_data',
            'wx_student_knowledge_profile',
            'wx_predict_student_performance',
            'wx_class_knowledge_analytics',
            'wx_student_kp_state',
            'wx_student_kp_traces',
            'wx_process_learning_event',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(views, name))

    def test_bkt_service_methods(self):
        from bktModule.services import BKTService

        for name in (
            'initialize_student_state',
            '_recalculate_mastery_from_history',
            'process_learning_event',
            'get_student_knowledge_profile',
            '_classify_mastery_level',
            'predict_student_performance',
            '_calculate_confidence_level',
            'refresh_student_profile_from_submissions',
            'refresh_student_profile',
            'update_class_analytics',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(BKTService, name, None)))

    def test_app_config(self):
        from bktModule.apps import BktModuleConfig

        self.assertEqual(BktModuleConfig.name, 'bktModule')
        self.assertEqual(BktModuleConfig.label, 'BKTModule')

    def test_migrations_package_importable(self):
        module = importlib.import_module('bktModule.migrations')
        self.assertEqual(module.__name__, 'bktModule.migrations')

    def test_legacy_migration_models_removed(self):
        self.assertIsNone(
            importlib.util.find_spec('bktModule.migration_models'),
            'bktModule.migration_models 已删除，不应再被导入',
        )

    def test_data_migration_exports(self):
        from bktModule import data_migration

        for name in (
            'BKTDataMigrationService',
            'BKTParameterInitializationService',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(data_migration, name))
