# -*- coding: utf-8 -*-
"""questionManageModule 模块级 CI 测试。

仅使用 django.test.SimpleTestCase：不访问数据库、网络与 Redis，也不调用缓存，
可在无 MySQL / Redis 的 CI 环境中独立运行。
"""
import ast
from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse

# 基于仓库根定位模块目录（tests.py 位于 questionManageModule/ 下）。
MODULE_DIR = Path(__file__).resolve().parent.parent / 'questionManageModule'

# 模块顶层禁止的依赖：torch/numpy 会拖慢或打断导入，
# dktModule（及其 recommendation_utils）间接依赖 torch，必须函数内延迟导入。
FORBIDDEN_TOP_LEVEL_ROOTS = {'numpy', 'torch', 'dktModule'}


def _iter_module_level_imports(node):
    """只产出模块加载时就会执行的 import；函数/方法/λ 体内的惰性导入跳过。"""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child
        else:
            yield from _iter_module_level_imports(child)


def _imported_roots(node):
    """返回一条 import 语句涉及的顶层包名；相对 import 不指向禁止的顶层包。"""
    if isinstance(node, ast.Import):
        return [alias.name.split('.')[0] for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level or not node.module:
            return []
        return [node.module.split('.')[0]]
    return []


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_question_page_routes(self):
        cases = (
            ('question:problem_list', [], '/question/problems/'),
            ('question:problem_detail', [1], '/question/problems/1/'),
            ('question:kp_list', [], '/question/knowledge-points/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)

    def test_question_api_routes(self):
        cases = (
            ('question_api:question_meta', [], '/api/v1/questions/meta/'),
            ('question_api:question_detail', [1], '/api/v1/questions/1/'),
            ('question_api:question_random', [], '/api/v1/questions/random/'),
            ('question_api:student_stats', [], '/api/v1/students/me/stats/'),
            ('question_api:subject_create', [], '/api/v1/subjects/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)


class ModuleExportTest(SimpleTestCase):
    """模块公开导出与兼容层测试。"""

    def test_views_package_exports(self):
        from questionManageModule import views

        for name in (
            'question_list',
            'question_create',
            'problem_meta_data',
            'wx_question_detail_random',
            'wx_get_question_by_id',
            'handle_problem_creation',
            'admin_required',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(views, name))

    def test_services_and_selectors_importable(self):
        import importlib

        for module_name in (
            'questionManageModule.services.problem_service',
            'questionManageModule.services.import_service',
            'questionManageModule.services.subject_service',
            'questionManageModule.services.random_question_service',
            'questionManageModule.services.stats_service',
            'questionManageModule.selectors',
            'questionManageModule.cache_utils',
        ):
            with self.subTest(module=module_name):
                module = importlib.import_module(module_name)
                self.assertEqual(module.__name__, module_name)

    def test_cache_utils_exports(self):
        from questionManageModule import cache_utils

        # _redis_client 初始为 None（或已被设置），只需存在该模块级属性。
        self.assertTrue(hasattr(cache_utils, '_redis_client'))
        for name in (
            'question_may_exist',
            'rebuild_question_index',
            'get_cached',
            'delete_question_detail_cache',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(cache_utils, name)))

    def test_service_exports(self):
        from questionManageModule.services import (
            import_service,
            problem_service,
            random_question_service,
            stats_service,
        )

        expectations = (
            (import_service, ('parse_import_json', 'import_review_items')),
            (problem_service, ('handle_problem_creation',)),
            (random_question_service, ('select_random_question',)),
            (stats_service, ('get_student_stats',)),
        )
        for module, names in expectations:
            for name in names:
                with self.subTest(module=module.__name__, name=name):
                    self.assertTrue(callable(getattr(module, name)))


class LazyImportSourceTest(SimpleTestCase):
    """顶层导入约束：模块加载时不得引入 numpy / torch / dktModule。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source_files = cls._collect_source_files()

    @staticmethod
    def _collect_source_files():
        """收集 views / services 下所有 .py 以及 selectors.py。"""
        files = []
        for directory in (MODULE_DIR / 'views', MODULE_DIR / 'services'):
            if directory.is_dir():
                files.extend(
                    path for path in directory.rglob('*.py')
                    if '__pycache__' not in path.parts
                )
        selectors = MODULE_DIR / 'selectors.py'
        if selectors.is_file():
            files.append(selectors)
        return sorted(set(files))

    @staticmethod
    def _module_import_roots(path):
        source = path.read_text(encoding='utf-8-sig')
        tree = ast.parse(source, filename=str(path))
        roots = []
        for node in _iter_module_level_imports(tree):
            for root in _imported_roots(node):
                roots.append((root, node.lineno))
        return roots

    def test_source_files_collected(self):
        self.assertTrue(
            self.source_files,
            '未找到 questionManageModule 待检查的源码文件',
        )
        relative = {
            path.relative_to(MODULE_DIR).as_posix()
            for path in self.source_files
        }
        self.assertTrue(
            any(rel.startswith('views/') for rel in relative),
            f'缺少 views 目录下的源码：{sorted(relative)}',
        )
        self.assertTrue(
            any(rel.startswith('services/') for rel in relative),
            f'缺少 services 目录下的源码：{sorted(relative)}',
        )

    def test_no_forbidden_top_level_imports(self):
        violations = []
        for path in self.source_files:
            rel = path.relative_to(MODULE_DIR).as_posix()
            for root, lineno in self._module_import_roots(path):
                if root in FORBIDDEN_TOP_LEVEL_ROOTS:
                    violations.append(f'{rel}:{lineno}: {root}')
        self.assertEqual(violations, [], f'发现禁止的顶层导入：{violations}')

    def test_function_level_imports_are_ignored(self):
        """函数内惰性 import（selectors / random_question_service 等）不得被误判。"""
        lazy_source = (
            'def lazy_select():\n'
            '    import numpy as np\n'
            '    from dktModule.recommendation_utils import get_mastery\n'
            '    import torch\n'
            '    return lambda: np\n'
        )
        tree = ast.parse(lazy_source)
        roots = [
            root
            for node in _iter_module_level_imports(tree)
            for root in _imported_roots(node)
        ]
        self.assertEqual(roots, [])

        top_level_source = 'import numpy\nfrom dktModule import something\n'
        tree = ast.parse(top_level_source)
        roots = [
            root
            for node in _iter_module_level_imports(tree)
            for root in _imported_roots(node)
        ]
        self.assertEqual(roots, ['numpy', 'dktModule'])
