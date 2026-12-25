# -*- coding: utf-8 -*-
"""
架构依赖守护测试（只使用标准库 ast，不引入任何新依赖）。

契约来源：docs/design/_wip/modularization-contract.md

规则：
1. 跨 App 禁止 import 其他 app 的 views / urls / api_urls / tasks，
   并禁止 `from X.views import logger`；
   豁免：*/models.py、*/urls.py、*/api_urls.py、migrations、tests 自身、
   IntelligentHomeworkGradingSystem/ 项目组合根、gradingModule 对
   assignmentAndClassModule.{models,services,selectors} 与
   questionManageModule.{models,selectors,services} 的依赖，以及 models 的跨 app FK 导入。
2. coreModule 不得 import 任何业务模块。
3. questionManageModule 下所有 .py 的顶层 import 不得 import
   torch、numpy、dktModule（migrations 除外；函数内惰性 import 允许）。
4. gradingModule/tasks.py 顶层 import 不得 import bktModule 或
   gradingModule.analysis_logic（函数内惰性 import 允许）。
5. 全仓（排除 userManageModule/decorators.py、tests、migrations）顶层
   不得再出现 `def admin_required`。
"""
import ast
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

BUSINESS_MODULES = (
    'userManageModule',
    'questionManageModule',
    'assignmentAndClassModule',
    'gradingModule',
    'bktModule',
    'dktModule',
)

MODULE_DIRS = BUSINESS_MODULES + ('coreModule', 'apiModule')

PROJECT_ROOT_PACKAGE = 'IntelligentHomeworkGradingSystem'

# 跨 App 禁止导入的编排层子模块：views（页面/接口实现）、urls / api_urls（路由）、
# tasks（Celery 任务入口）。依赖它们会把模块锁死在另一个 App 的展示/路由/任务实现上。
FORBIDDEN_CROSS_APP_SUBMODULES = {'views', 'urls', 'api_urls', 'tasks'}

# questionManageModule 顶层禁止的依赖：torch/numpy 会拖慢或打断导入，
# dktModule（及其 recommendation_utils）间接依赖 torch，必须函数内延迟导入。
QUESTION_FORBIDDEN_TOP_LEVEL_ROOTS = {'torch', 'numpy', 'dktModule'}

# gradingModule/tasks.py 顶层不得直接依赖 BKT 与掌握度实现（契约 §3.2 降级语义）。
GRADING_TASKS_FORBIDDEN_BKT_ROOTS = {'bktModule', 'BKTModule'}
ANALYSIS_LOGIC_MODULE = 'gradingModule.analysis_logic'

# 跳过非源码 / 历史迁移目录：
# - migrations 里的 'BKTModule' 是历史 app_label，不是 import；
# - docs 是设计文档，不是可执行源码。
SKIP_DIR_NAMES = {
    'migrations',
    '__pycache__',
    '.git',
    '.venv',
    'venv',
    'node_modules',
    'site-packages',
    'docs',
}


def _is_test_file(rel):
    """仓库里的测试文件 / 测试包：root tests/、App 内 tests.py、test_*.py。"""
    parts = rel.parts
    name = rel.name
    return (
        'tests' in parts
        or name == 'tests.py'
        or name.startswith('test_')
    )


def _iter_repo_python_files(skip_tests=False):
    for path in sorted(REPO_ROOT.rglob('*.py')):
        rel = path.relative_to(REPO_ROOT)
        if any(part in SKIP_DIR_NAMES for part in rel.parts):
            continue
        if skip_tests and _is_test_file(rel):
            continue
        yield path, rel


def _parse(path):
    return ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))


def _resolve_import_from_base(node, package_parts):
    """把 ImportFrom 的 module 解析成绝对点分路径（处理相对 import）。"""
    if node.level == 0:
        return node.module or ''
    drop = node.level - 1
    if drop > len(package_parts):
        return ''
    base_parts = list(package_parts[:len(package_parts) - drop])
    if node.module:
        base_parts.extend(node.module.split('.'))
    return '.'.join(base_parts)


def _import_targets(node, package_parts):
    """产出 import 语句涉及的候选模块路径（含 from X import Y -> X.Y）。"""
    targets = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            targets.append(alias.name)
    elif isinstance(node, ast.ImportFrom):
        base = _resolve_import_from_base(node, package_parts)
        if not base:
            return targets
        targets.append(base)
        for alias in node.names:
            if alias.name != '*':
                targets.append(f'{base}.{alias.name}')
    return targets


def _iter_module_level_imports(tree):
    """只产出模块加载时就会执行的 import（跳过函数/方法体内的惰性 import）。

    class 体、if/try 等语句在模块导入时也会执行，因此继续向下遍历；
    FunctionDef / AsyncFunctionDef / Lambda 内部属于调用时执行，跳过。
    """
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child
        else:
            yield from _iter_module_level_imports(child)


def _is_cross_app_exempt(rel):
    """跨 App 检查的豁免文件（契约列出的组合根、路由、模型、测试、迁移）。"""
    parts = rel.parts
    if not parts:
        return True
    if parts[0] == PROJECT_ROOT_PACKAGE:
        # 项目组合根（urls / views / settings）允许编排各模块
        return True
    if _is_test_file(rel):
        return True
    if rel.name in {'models.py', 'urls.py', 'api_urls.py'}:
        # urls/api_urls 负责挂载视图；models 负责跨 app FK 导入
        return True
    if parts[0] not in MODULE_DIRS:
        # 仓库根/脚本（如 deploy.py、file_uploads.py）不参与业务模块跨 App 检查；
        # coreModule 的隔离由独立规则覆盖
        return True
    return False


def _iter_cross_app_violations():
    violations = []
    for path, rel in _iter_repo_python_files():
        if _is_cross_app_exempt(rel):
            continue
        source_module = rel.parts[0]
        package_parts = list(rel.parts[:-1])
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for target in _import_targets(node, package_parts):
                target_parts = target.split('.')
                if len(target_parts) < 2:
                    continue
                target_module, target_sub = target_parts[0], target_parts[1]
                if target_module not in BUSINESS_MODULES:
                    continue
                if target_module == source_module:
                    continue
                if target_sub not in FORBIDDEN_CROSS_APP_SUBMODULES:
                    continue
                violations.append(
                    f'{rel}:{node.lineno}: {source_module} 跨 App 导入了 '
                    f'{target_module}.{target_sub}（禁止 views/urls/api_urls/tasks）'
                )
    return sorted(violations)


def _iter_logger_from_views_violations():
    violations = []
    for path, rel in _iter_repo_python_files():
        if _is_cross_app_exempt(rel):
            continue
        package_parts = list(rel.parts[:-1])
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            base = _resolve_import_from_base(node, package_parts)
            if not base or base.split('.')[-1] != 'views':
                continue
            for alias in node.names:
                if alias.name == 'logger':
                    violations.append(
                        f'{rel}:{node.lineno}: 禁止从 {base} 导入 logger，'
                        '请使用 logging.getLogger(__name__)'
                    )
    return sorted(violations)


def _iter_core_module_violations():
    violations = []
    forbidden_roots = set(BUSINESS_MODULES) | {'BKTModule', 'dkt_app'}
    for path, rel in _iter_repo_python_files():
        if rel.parts[0] != 'coreModule':
            continue
        package_parts = list(rel.parts[:-1])
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for target in _import_targets(node, package_parts):
                if target.split('.')[0] in forbidden_roots:
                    violations.append(
                        f'{rel}:{node.lineno}: coreModule 不得 import 业务模块 {target}'
                    )
    return sorted(violations)


def _iter_question_heavy_import_violations():
    violations = []
    for path, rel in _iter_repo_python_files():
        if rel.parts[0] != 'questionManageModule':
            continue
        if any(part in SKIP_DIR_NAMES for part in rel.parts):
            continue  # migrations 已由 _iter_repo_python_files 排除
        package_parts = list(rel.parts[:-1])
        tree = _parse(path)
        for node in _iter_module_level_imports(tree):
            for target in _import_targets(node, package_parts):
                if target.split('.')[0] in QUESTION_FORBIDDEN_TOP_LEVEL_ROOTS:
                    violations.append(
                        f'{rel}:{node.lineno}: 顶层禁止 import {target}'
                        '（应移到具体函数内惰性导入）'
                    )
    return sorted(violations)


def _iter_grading_tasks_violations():
    tasks_path = REPO_ROOT / 'gradingModule' / 'tasks.py'
    if not tasks_path.is_file():
        return [f'gradingModule/tasks.py 不存在：{tasks_path}']
    rel = tasks_path.relative_to(REPO_ROOT)
    package_parts = list(rel.parts[:-1])
    tree = _parse(tasks_path)
    violations = []
    for node in _iter_module_level_imports(tree):
        for target in _import_targets(node, package_parts):
            root = target.split('.')[0]
            if root in GRADING_TASKS_FORBIDDEN_BKT_ROOTS:
                violations.append(
                    f'{rel}:{node.lineno}: 顶层禁止 import {target}'
                    '（BKTService 应在调用点函数内惰性导入并保留降级语义）'
                )
            elif target == ANALYSIS_LOGIC_MODULE or target.startswith(ANALYSIS_LOGIC_MODULE + '.'):
                violations.append(
                    f'{rel}:{node.lineno}: 顶层禁止 import {target}'
                    '（MasteryService 应在调用点函数内惰性导入并保留降级语义）'
                )
    return sorted(violations)


def _iter_admin_required_violations():
    decorators_rel = Path('userManageModule') / 'decorators.py'
    violations = []
    for path, rel in _iter_repo_python_files(skip_tests=True):
        if rel == decorators_rel:
            continue
        tree = _parse(path)
        # 递归检查（模块级 if/try/class 或嵌套定义都不得再出现 admin_required）
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == 'admin_required'
            ):
                violations.append(
                    f'{rel}:{node.lineno}: 重复定义 admin_required'
                    '（唯一来源应为 userManageModule/decorators.py）'
                )
    return sorted(violations)


class CrossAppImportGuardTest(unittest.TestCase):

    def test_no_cross_app_views_urls_tasks_imports(self):
        violations = _iter_cross_app_violations()
        self.assertEqual(
            violations, [],
            '跨 App 不得 import 其他 app 的 views / urls / api_urls / tasks：\n'
            + '\n'.join(violations),
        )

    def test_no_logger_imported_from_views(self):
        violations = _iter_logger_from_views_violations()
        self.assertEqual(
            violations, [],
            '不得从 views 模块导入 logger（应使用 logging.getLogger(__name__)）：\n'
            + '\n'.join(violations),
        )


class CoreModuleIsolationTest(unittest.TestCase):

    def test_core_module_does_not_import_business_modules(self):
        self.assertTrue(
            (REPO_ROOT / 'coreModule').is_dir(),
            'coreModule 目录不存在',
        )
        violations = _iter_core_module_violations()
        self.assertEqual(
            violations, [],
            'coreModule 不得 import 任何业务模块：\n' + '\n'.join(violations),
        )


class QuestionModuleLazyImportTest(unittest.TestCase):

    def test_question_module_top_level_imports_avoid_torch_numpy_dkt(self):
        self.assertTrue(
            (REPO_ROOT / 'questionManageModule').is_dir(),
            'questionManageModule 目录不存在',
        )
        violations = _iter_question_heavy_import_violations()
        self.assertEqual(
            violations, [],
            'questionManageModule 顶层 import 不得依赖 torch / numpy / dktModule：\n'
            + '\n'.join(violations),
        )


class GradingTasksLazyImportTest(unittest.TestCase):

    def test_grading_tasks_top_level_imports_avoid_bkt_and_analysis_logic(self):
        violations = _iter_grading_tasks_violations()
        self.assertEqual(
            violations, [],
            'gradingModule/tasks.py 顶层不得 import bktModule 或 gradingModule.analysis_logic：\n'
            + '\n'.join(violations),
        )


class AdminRequiredSingleDefinitionTest(unittest.TestCase):

    def test_admin_required_defined_only_in_decorators(self):
        decorators_path = REPO_ROOT / 'userManageModule' / 'decorators.py'
        self.assertTrue(
            decorators_path.is_file(),
            'userManageModule/decorators.py 不存在（admin_required 唯一来源）',
        )
        tree = _parse(decorators_path)
        defined = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == 'admin_required'
        ]
        self.assertTrue(
            defined,
            'userManageModule/decorators.py 必须定义 admin_required',
        )

        violations = _iter_admin_required_violations()
        self.assertEqual(
            violations, [],
            '全仓顶层不得再出现 def admin_required（唯一来源 userManageModule/decorators.py）：\n'
            + '\n'.join(violations),
        )


class CompatibilityShimTest(unittest.TestCase):
    """旧导入路径 / patch 目标 / re-export 必须继续可用。"""

    def test_legacy_import_paths_still_importable(self):
        import importlib

        modules = [
            'userManageModule.class_views',
            'userManageModule.serializers',
            'questionManageModule.views',
            'assignmentAndClassModule.views',
            'gradingModule.views',
            'gradingModule.analysis_logic',
            'gradingModule.skills',
            'bktModule.services',
            'dktModule.models',
            'dktModule.dkt_utils',
            'dktModule.recommendation_utils',
            'file_uploads',
        ]
        for module_name in modules:
            with self.subTest(module=module_name):
                importlib.import_module(module_name)

        from assignmentAndClassModule.views import student_homework  # noqa: F401
        from gradingModule.tasks import build_image_payload, is_publicly_reachable  # noqa: F401
        from gradingModule.views import process_and_grade_submission  # noqa: F401
        from questionManageModule.views import handle_problem_creation  # noqa: F401
        from userManageModule.class_views import class_list_view  # noqa: F401
