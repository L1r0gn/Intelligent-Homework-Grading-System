# -*- coding: utf-8 -*-
"""dktModule 模块级 CI 测试。

仅使用 django.test.SimpleTestCase：不访问数据库、网络与 Redis，
也不触发 torch 加载（不访问 dktModule.models 的延迟属性、不调用
_load_dkt_model / get_user_mastery_probabilities），
可在无 MySQL / Redis 的 CI 环境中独立运行。
"""
import ast
import importlib
import os
import sys
from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse

# 基于 tests.py 所在目录定位 dktModule 模块目录。
MODULE_DIR = Path(__file__).resolve().parent

# 模块顶层禁止的依赖：torch/numpy 会拖慢或打断导入，必须函数内延迟导入。
FORBIDDEN_TOP_LEVEL_ROOTS = {'torch', 'numpy'}

# 唯一允许在模块顶层 import torch 的文件（DKTModel / DKT 网络定义）。
ALLOWED_TORCH_TOP_LEVEL_FILES = {'ml/network.py'}


def _torch_module_names():
    """返回当前已加载的 torch 相关模块名集合。

    用于断言导入 shim / 服务模块不会顺带触发 torch 加载：
    若导入前 torch 尚未加载，导入后也必须仍未加载。
    """
    return {
        name for name in sys.modules
        if name == 'torch' or name.startswith('torch.')
    }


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


def _references_nn_module(tree):
    """AST 中是否出现 nn.Module / torch.nn.Module 属性访问（字符串字面量不算）。"""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or node.attr != 'Module':
            continue
        value = node.value
        if isinstance(value, ast.Name) and value.id == 'nn':
            return True
        if isinstance(value, ast.Attribute) and value.attr == 'nn':
            return True
    return False


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_dkt_page_routes(self):
        cases = (
            ('dkt:student_list', [], '/dkt/students/'),
            ('dkt:student_mastery', [1], '/dkt/students/1/mastery/'),
            ('dkt:my_mastery', [], '/dkt/my-mastery/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)

    def test_dkt_api_routes(self):
        cases = (
            (
                'dkt_api:student_mastery',
                [1],
                '/api/v1/students/1/mastery/',
            ),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)


class ModuleExportTest(SimpleTestCase):
    """模块公开导出、兼容 shim 与静态资源测试。"""

    def test_views_package_exports(self):
        from dktModule import views

        for name in (
            'get_student_mastery_view',
            'my_mastery_view',
            'student_list_view',
            'view_student_mastery',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(views, name, None)))

    def test_models_shim_exports_without_loading_torch(self):
        before = _torch_module_names()
        from dktModule import models
        after = _torch_module_names()

        # 只检查 __all__，不 getattr：避免触发 __getattr__ 加载 ml.network / torch。
        self.assertIn('DKTModel', models.__all__)
        self.assertIn('DKT', models.__all__)
        self.assertEqual(after, before, '导入 dktModule.models 不应加载 torch')

    def test_dkt_utils_shim_exports_without_loading_torch(self):
        before = _torch_module_names()
        from dktModule import dkt_utils
        after = _torch_module_names()

        for name in (
            'get_student_predictions',
            'Data_Loader',
            'Item',
            'train',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(dkt_utils, name))
        self.assertEqual(after, before, '导入 dktModule.dkt_utils 不应加载 torch')

    def test_recommendation_utils_shim_exports_without_loading_torch(self):
        before = _torch_module_names()
        from dktModule import recommendation_utils
        after = _torch_module_names()

        self.assertTrue(
            callable(
                getattr(recommendation_utils, 'get_user_mastery_probabilities', None)
            )
        )
        self.assertEqual(
            after,
            before,
            '导入 dktModule.recommendation_utils 不应加载 torch',
        )

    def test_app_config(self):
        from dktModule.apps import DktModuleConfig

        self.assertEqual(DktModuleConfig.name, 'dktModule')

    def test_route_namespaces(self):
        from dktModule import api_urls
        from dktModule import urls as dkt_urls

        self.assertEqual(dkt_urls.app_name, 'dkt')
        self.assertEqual(api_urls.app_name, 'dkt_api')

    def test_trained_model_weights_exist(self):
        from django.conf import settings

        model_path = os.path.join(
            settings.BASE_DIR, 'dktModule', 'trained_models', 'dkt_model.pth'
        )
        self.assertTrue(
            os.path.exists(model_path),
            f'缺少训练好的 DKT 权重文件：{model_path}',
        )

    def test_ml_and_services_modules_importable_without_loading_torch(self):
        before = _torch_module_names()
        for module_name in (
            'dktModule.ml.data',
            'dktModule.ml.predict',
            'dktModule.services.prediction_service',
            'dktModule.services.recommendation',
        ):
            with self.subTest(module=module_name):
                module = importlib.import_module(module_name)
                self.assertEqual(module.__name__, module_name)
        self.assertEqual(
            _torch_module_names(),
            before,
            '导入 ml / services 模块不应在模块顶层加载 torch',
        )


class LazyTorchSourceTest(SimpleTestCase):
    """源码约束：仅 ml/network.py 允许在模块顶层导入 torch，其它文件必须惰性导入。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sources = {}
        cls.trees = {}
        for path in cls._collect_source_files():
            rel = path.relative_to(MODULE_DIR).as_posix()
            source = path.read_text(encoding='utf-8-sig')
            cls.sources[rel] = source
            cls.trees[rel] = ast.parse(source, filename=str(path))

    @staticmethod
    def _collect_source_files():
        """收集 dktModule 下所有 .py（排除 migrations / __pycache__）。"""
        files = []
        for path in MODULE_DIR.rglob('*.py'):
            rel_parts = path.relative_to(MODULE_DIR).parts
            if 'migrations' in rel_parts or '__pycache__' in rel_parts:
                continue
            files.append(path)
        return sorted(files)

    def _module_level_import_roots(self, rel):
        return [
            (root, node.lineno)
            for node in _iter_module_level_imports(self.trees[rel])
            for root in _imported_roots(node)
        ]

    def test_source_files_collected(self):
        self.assertTrue(self.sources, '未找到 dktModule 待检查的源码文件')
        for required in (
            'ml/network.py',
            'urls.py',
            'api_urls.py',
            'views/__init__.py',
            'services/prediction_service.py',
        ):
            with self.subTest(required=required):
                self.assertIn(required, self.sources)
        for rel in self.sources:
            parts = rel.split('/')
            with self.subTest(rel=rel):
                self.assertNotIn('__pycache__', parts)
                self.assertNotIn('migrations', parts)

    def test_no_forbidden_top_level_imports(self):
        violations = []
        for rel in sorted(self.sources):
            for root, lineno in self._module_level_import_roots(rel):
                if root not in FORBIDDEN_TOP_LEVEL_ROOTS:
                    continue
                if root == 'torch' and rel in ALLOWED_TORCH_TOP_LEVEL_FILES:
                    continue
                violations.append(f'{rel}:{lineno}: import {root}')
        self.assertEqual(
            violations,
            [],
            'dktModule 顶层 import 不得引入 torch / numpy（应函数内惰性导入）：\n'
            + '\n'.join(violations),
        )

    def test_only_network_imports_torch_at_top_level(self):
        torch_importers = sorted({
            rel
            for rel in self.sources
            if any(
                root == 'torch'
                for root, _lineno in self._module_level_import_roots(rel)
            )
        })
        self.assertEqual(
            torch_importers,
            ['ml/network.py'],
            '仅 ml/network.py 允许在模块顶层 import torch，'
            f'当前实际为：{torch_importers}',
        )

    def test_only_network_references_nn_module(self):
        nn_module_files = sorted(
            rel
            for rel, tree in self.trees.items()
            if _references_nn_module(tree)
        )
        self.assertEqual(
            nn_module_files,
            ['ml/network.py'],
            '仅 ml/network.py 应定义 nn.Module（DKTModel / DKT），'
            f'当前实际为：{nn_module_files}',
        )

    def test_function_level_imports_are_ignored(self):
        """函数内惰性 import 不得被误判为模块顶层导入。"""
        lazy_source = (
            'def lazy_predict():\n'
            '    import numpy as np\n'
            '    import torch\n'
            '    from torch import nn\n'
            '    return lambda: (np, torch, nn)\n'
        )
        tree = ast.parse(lazy_source)
        roots = [
            root
            for node in _iter_module_level_imports(tree)
            for root in _imported_roots(node)
        ]
        self.assertEqual(roots, [])

        top_level_source = 'import torch\nimport numpy as np\nfrom torch import nn\n'
        tree = ast.parse(top_level_source)
        roots = sorted(
            root
            for node in _iter_module_level_imports(tree)
            for root in _imported_roots(node)
        )
        self.assertEqual(roots, ['numpy', 'torch', 'torch'])
