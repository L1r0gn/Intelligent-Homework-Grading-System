# -*- coding: utf-8 -*-
"""gradingModule 模块级 CI 测试。

仅使用 django.test.SimpleTestCase：不访问数据库、网络与 Redis，
也不调用 Celery 任务的 .delay()，可在无 MySQL / Redis 的 CI 环境中独立运行。
"""
import ast
from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse

MODULE_DIR = Path(__file__).resolve().parent.parent / 'gradingModule'

# gradingModule/tasks.py 顶层禁止的依赖：BKT 与掌握度实现必须在调用点惰性导入。
FORBIDDEN_TASKS_IMPORT_ROOTS = {'bktModule', 'BKTModule'}
FORBIDDEN_TASKS_IMPORT_PATH = 'gradingModule.analysis_logic'


def _iter_module_level_imports(node):
    """只产出模块加载时就会执行的 import；函数/方法/λ 体内的惰性导入跳过。"""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child
        else:
            yield from _iter_module_level_imports(child)


def _resolve_import_from_base(node):
    """把 ImportFrom 的 module 解析为绝对点分路径（相对 import 以 gradingModule 为包根）。"""
    if node.level == 0:
        return node.module or ''
    package_parts = ['gradingModule']
    drop = node.level - 1
    if drop > len(package_parts):
        return ''
    base_parts = package_parts[:len(package_parts) - drop]
    if node.module:
        base_parts.extend(node.module.split('.'))
    return '.'.join(base_parts)


def _import_targets(node):
    """列出一条 import 语句涉及的候选模块路径（from X import Y 含 X.Y）。"""
    targets = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            targets.append(alias.name)
    elif isinstance(node, ast.ImportFrom):
        base = _resolve_import_from_base(node)
        if not base:
            return targets
        targets.append(base)
        for alias in node.names:
            if alias.name != '*':
                targets.append(f'{base}.{alias.name}')
    return targets


def _is_forbidden_tasks_import(target):
    if target.split('.')[0] in FORBIDDEN_TASKS_IMPORT_ROOTS:
        return True
    return (
        target == FORBIDDEN_TASKS_IMPORT_PATH
        or target.startswith(FORBIDDEN_TASKS_IMPORT_PATH + '.')
    )


class ModuleRouteTest(SimpleTestCase):
    """模块路由解析测试：只校验 URL 反向解析结果。"""

    def test_grading_page_routes(self):
        cases = (
            ('grading:submission_list', [], '/grading/submissions/'),
            ('grading:submission_detail', [1], '/grading/submissions/1/'),
            ('grading:submission_regrade', [1], '/grading/submissions/1/regrade/'),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)

    def test_grading_api_routes(self):
        cases = (
            ('grading_api:submission_collection', [], '/api/v1/submissions/'),
            ('grading_api:submission_detail', [1], '/api/v1/submissions/1/'),
            ('grading_api:submission_image', [1], '/api/v1/submissions/1/image/'),
            (
                'grading_api:assignment_submissions',
                [1],
                '/api/v1/assignments/1/submissions/',
            ),
        )
        for name, args, expected in cases:
            with self.subTest(route=name):
                self.assertEqual(reverse(name, args=args), expected)


class ModuleExportTest(SimpleTestCase):
    """模块公开导出与兼容层测试。"""

    def test_views_package_exports(self):
        from gradingModule import views

        for name in (
            'submission_list',
            'submission_detail',
            'submission_batch_action',
            'regrade_submission_view',
            'submission_collection',
            'submissionprocess',
            'showMySubmissions',
            'wx_redo_problem',
            'getASubmission',
            'getSubmissionsByAssignmentId',
            'serve_submission_image',
            'process_and_grade_submission',
            'logger',
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(views, name))

    def test_tasks_exports_and_reexports(self):
        from gradingModule import tasks

        self.assertTrue(hasattr(tasks, 'process_and_grade_submission'))
        self.assertTrue(
            hasattr(tasks.process_and_grade_submission, 'delay'),
            'process_and_grade_submission 必须是带 .delay 的 Celery 任务',
        )
        for name in (
            'build_image_payload',
            'is_publicly_reachable',
            'encode_image_to_base64',
            'grade_submission_with_ai',
            '_run_grading',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(tasks, name)))

    def test_grading_pipeline_exports(self):
        from gradingModule.services import grading_pipeline

        for name in ('run_grading', '_run_grading'):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(grading_pipeline, name)))

    def test_mastery_service_and_compat_exports(self):
        from gradingModule import analysis_logic
        from gradingModule.services import mastery_service

        for name in ('calculate_mastery', 'update_mastery_after_grading'):
            with self.subTest(name=name):
                self.assertTrue(
                    callable(getattr(mastery_service.MasteryService, name))
                )
        self.assertIs(
            analysis_logic.MasteryService,
            mastery_service.MasteryService,
        )

    def test_ai_service_exports(self):
        from gradingModule.services.ai import image_payload, prompts, vlm_client

        expectations = (
            (prompts, 'get_vlm_skill_config'),
            (image_payload, 'build_image_payload'),
            (vlm_client, 'grade_submission_with_ai'),
        )
        for module, name in expectations:
            with self.subTest(module=module.__name__, name=name):
                self.assertTrue(callable(getattr(module, name)))

    def test_skills_shim_exports(self):
        from gradingModule import skills

        self.assertTrue(hasattr(skills, 'get_vlm_skill_config'))
        self.assertTrue(callable(skills.get_vlm_skill_config))

    def test_forms_importable(self):
        from gradingModule import forms

        self.assertTrue(hasattr(forms, 'SubmissionFilterForm'))
        self.assertTrue(callable(forms.SubmissionFilterForm))


class TasksTopLevelImportTest(SimpleTestCase):
    """顶层导入约束：tasks.py 加载时不得引入 BKT 与 analysis_logic。"""

    def test_no_forbidden_top_level_imports(self):
        tasks_path = MODULE_DIR / 'tasks.py'
        self.assertTrue(tasks_path.is_file(), f'缺少源文件：{tasks_path}')
        source = tasks_path.read_text(encoding='utf-8-sig')
        tree = ast.parse(source, filename=str(tasks_path))
        violations = []
        for node in _iter_module_level_imports(tree):
            for target in _import_targets(node):
                if _is_forbidden_tasks_import(target):
                    violations.append(f'tasks.py:{node.lineno}: {target}')
        self.assertEqual(
            violations,
            [],
            f'gradingModule/tasks.py 顶层禁止导入 BKT / analysis_logic：{violations}',
        )

    def test_grading_pipeline_import_is_not_misreported(self):
        """from .services.grading_pipeline import _run_grading 不得被误判。"""
        tree = ast.parse(
            'from .services.grading_pipeline import _run_grading\n'
        )
        targets = [
            target
            for node in _iter_module_level_imports(tree)
            for target in _import_targets(node)
        ]
        self.assertIn(
            'gradingModule.services.grading_pipeline._run_grading',
            targets,
        )
        self.assertEqual(
            [t for t in targets if _is_forbidden_tasks_import(t)],
            [],
        )

    def test_detects_forbidden_top_level_imports(self):
        forbidden_source = (
            'import bktModule\n'
            'from .analysis_logic import MasteryService\n'
            'from gradingModule.analysis_logic import MasteryService as MS\n'
        )
        tree = ast.parse(forbidden_source)
        flags = [
            target
            for node in _iter_module_level_imports(tree)
            for target in _import_targets(node)
            if _is_forbidden_tasks_import(target)
        ]
        self.assertTrue(flags, 'AST 检查应识别 bktModule / analysis_logic 顶层导入')

    def test_function_level_imports_are_ignored(self):
        lazy_source = (
            'def lazy_import():\n'
            '    import bktModule\n'
            '    from bktModule.services import BKTService\n'
            '    from .analysis_logic import MasteryService\n'
            '    return bktModule, BKTService, MasteryService\n'
        )
        tree = ast.parse(lazy_source)
        targets = [
            target
            for node in _iter_module_level_imports(tree)
            for target in _import_targets(node)
        ]
        self.assertEqual(targets, [])
