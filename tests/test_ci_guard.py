# -*- coding: utf-8 -*-
"""
CI 配置与各业务模块测试入口守护测试（只使用标准库，不依赖 PyYAML）。

契约：
1. `.github/workflows/ci.yml` 是统一门禁入口，必须包含：
   - job：secret-scan、static-checks、no-torch-smoke、django-tests、windows-smoke；
   - django-tests 矩阵：MySQL + Redis 服务、Python 3.10 / 3.11；
   - 命令：manage.py check、makemigrations --check、manage.py test --noinput；
   - 触发：push branches '**' / pull_request / workflow_dispatch；
   - 不得使用 paths / paths-ignore 过滤（任何改动都要进门禁）。
   旧 `.github/workflows/url-ci.yml` 必须删除，避免两套 CI 漂移。
2. `.github/workflows/release.yml` 由 tag 触发（tags:），用 `gh release create`
   创建 Release，且标题包含「正式版」。
3. 6 个业务模块（userManageModule / questionManageModule /
   assignmentAndClassModule / gradingModule / bktModule / dktModule）各自必须
   存在可被 `manage.py test` 发现的测试入口（`tests.py` 或 `tests/` 包），
   文件非空、语法合法，且至少定义一个类名带 Test 的测试类。

说明：这里不 import 各模块的 tests.py，也不调用 unittest discovery 真正加载
它们——模块测试可能 import Django 模型或第三方依赖，加载会产生副作用；因此
只用 ast 解析源码，确认语法合法且存在测试类定义。
"""
import ast
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS_DIR = REPO_ROOT / '.github' / 'workflows'
CI_WORKFLOW = WORKFLOWS_DIR / 'ci.yml'
RELEASE_WORKFLOW = WORKFLOWS_DIR / 'release.yml'
LEGACY_URL_CI_WORKFLOW = WORKFLOWS_DIR / 'url-ci.yml'

BUSINESS_MODULES = (
    'userManageModule',
    'questionManageModule',
    'assignmentAndClassModule',
    'gradingModule',
    'bktModule',
    'dktModule',
)

# ci.yml 必须出现的 job 名 / 命令 / 配置关键词。
REQUIRED_CI_KEYWORDS = (
    'secret-scan',
    'static-checks',
    'no-torch-smoke',
    'django-tests',
    'windows-smoke',
    'mysql',
    'redis',
    'manage.py check',
    'makemigrations --check',
    'manage.py test --noinput',
    'python-version',
    'workflow_dispatch',
)

# django-tests 矩阵必须覆盖的两个 Python 版本（引号形式不限）。
REQUIRED_PYTHON_VERSIONS = ('3.10', '3.11')

# ci.yml 触发配置必须覆盖的事件/分支（'**' 表示所有分支）。
REQUIRED_CI_TRIGGERS = ('push', 'pull_request', 'workflow_dispatch', '**')

# release.yml 必须出现的关键词。
REQUIRED_RELEASE_KEYWORDS = (
    'tags:',
    'gh release create',
    '正式版',
)

# 行首出现 paths / paths-ignore 即视为给 CI 加了路径过滤：
# 模块化重构后旧 url-ci.yml 的 paths 过滤必须取消，否则部分改动会被门禁漏掉。
FORBIDDEN_PATHS_FILTER_PATTERN = re.compile(
    r'^[ \t]*(?:paths|paths-ignore)[ \t]*:', re.MULTILINE
)


def _read_text(path):
    """统一按 UTF-8（容忍 BOM）读取文本。"""
    return path.read_text(encoding='utf-8-sig')


def _module_test_files(module):
    """返回模块可被测试发现器发现的测试入口文件列表。

    优先 `module/tests.py`；若不存在，则接受 `module/tests/` 测试包中
    符合 unittest 发现规则（`test*.py`）的文件。
    """
    module_dir = REPO_ROOT / module
    tests_py = module_dir / 'tests.py'
    if tests_py.is_file():
        return [tests_py]
    tests_package = module_dir / 'tests'
    if tests_package.is_dir():
        return sorted(
            path for path in tests_package.glob('test*.py') if path.is_file()
        )
    return []


class CIWorkflowGuardTest(unittest.TestCase):

    def setUp(self):
        super().setUp()
        self.assertTrue(
            CI_WORKFLOW.is_file(),
            f'缺少统一 CI 工作流：{CI_WORKFLOW}（应替代旧的 url-ci.yml）',
        )
        self.content = _read_text(CI_WORKFLOW)

    def test_ci_workflow_is_not_empty(self):
        self.assertTrue(
            self.content.strip(),
            f'{CI_WORKFLOW} 内容为空',
        )

    def test_required_jobs_commands_and_keywords_present(self):
        missing = [
            keyword for keyword in REQUIRED_CI_KEYWORDS
            if keyword not in self.content
        ]
        self.assertEqual(
            missing, [],
            f'.github/workflows/ci.yml 缺少守门关键词：{missing}',
        )

    def test_python_version_matrix_covers_310_and_311(self):
        missing = [
            version for version in REQUIRED_PYTHON_VERSIONS
            if version not in self.content
        ]
        self.assertEqual(
            missing, [],
            'ci.yml 的 django-tests 矩阵必须覆盖 Python 3.10 / 3.11'
            f'（python-version），当前缺少：{missing}',
        )

    def test_triggers_cover_push_pr_and_manual_dispatch(self):
        for keyword in REQUIRED_CI_TRIGGERS:
            with self.subTest(keyword=keyword):
                self.assertIn(
                    keyword, self.content,
                    f'ci.yml 触发配置缺少 {keyword!r}：'
                    "要求 push branches '**' / pull_request / workflow_dispatch",
                )

    def test_no_paths_filter(self):
        matches = FORBIDDEN_PATHS_FILTER_PATTERN.findall(self.content)
        self.assertEqual(
            matches, [],
            'ci.yml 不允许再使用 paths / paths-ignore 过滤'
            '（任何 Python / 模板 / 配置改动都必须触发 CI）：\n'
            + '\n'.join(matches),
        )


class LegacyCIWorkflowCleanupTest(unittest.TestCase):

    def test_legacy_url_ci_workflow_removed(self):
        self.assertFalse(
            LEGACY_URL_CI_WORKFLOW.exists(),
            '旧工作流 .github/workflows/url-ci.yml 必须删除，'
            '统一由 ci.yml 承担门禁，否则两套 CI 会逐渐漂移',
        )


class ReleaseWorkflowGuardTest(unittest.TestCase):

    def setUp(self):
        super().setUp()
        self.assertTrue(
            RELEASE_WORKFLOW.is_file(),
            f'缺少发布工作流：{RELEASE_WORKFLOW}',
        )
        self.content = _read_text(RELEASE_WORKFLOW)

    def test_release_workflow_is_not_empty(self):
        self.assertTrue(
            self.content.strip(),
            f'{RELEASE_WORKFLOW} 内容为空',
        )

    def test_release_trigger_and_command_present(self):
        missing = [
            keyword for keyword in REQUIRED_RELEASE_KEYWORDS
            if keyword not in self.content
        ]
        self.assertEqual(
            missing, [],
            '.github/workflows/release.yml 缺少守门关键词：'
            f'{missing}（要求 tags: 触发、gh release create、标题含「正式版」）',
        )


class ModuleTestEntryGuardTest(unittest.TestCase):

    def _entries(self):
        return {
            module: _module_test_files(module)
            for module in BUSINESS_MODULES
        }

    def test_all_business_modules_have_discoverable_test_entry(self):
        missing = [
            f'{module}/tests.py（或 {module}/tests/ 测试包）'
            for module, files in self._entries().items()
            if not files
        ]
        self.assertEqual(
            missing, [],
            '以下业务模块缺少可被 manage.py test 发现的测试入口：\n'
            + '\n'.join(missing),
        )

    def test_module_test_entries_are_non_empty(self):
        problems = []
        for module, files in self._entries().items():
            if not files:
                problems.append(f'{module}: 缺少 tests.py（或 tests 包）')
                continue
            for path in files:
                rel = path.relative_to(REPO_ROOT).as_posix()
                if not _read_text(path).strip():
                    problems.append(f'{rel}: 文件为空')
        self.assertEqual(
            problems, [],
            '模块测试入口文件不得为空：\n' + '\n'.join(problems),
        )

    def test_module_test_entries_parse_and_define_test_classes(self):
        problems = []
        for module, files in self._entries().items():
            if not files:
                problems.append(f'{module}: 缺少 tests.py（或 tests 包）')
                continue
            test_classes = []
            for path in files:
                rel = path.relative_to(REPO_ROOT).as_posix()
                source = _read_text(path)
                if not source.strip():
                    problems.append(f'{rel}: 文件为空，无法定义测试类')
                    continue
                try:
                    tree = ast.parse(source, filename=rel)
                except SyntaxError as exc:
                    problems.append(
                        f'{rel}:{exc.lineno}: 语法错误（{exc.msg}）'
                    )
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef) and 'Test' in node.name:
                        test_classes.append(f'{rel}::{node.name}')
            if not test_classes:
                problems.append(
                    f'{module}: 未发现测试类定义'
                    '（至少需要一个类名包含 Test 的 SimpleTestCase/TestCase 子类）'
                )
        self.assertEqual(
            problems, [],
            '模块测试入口必须语法合法且定义测试类：\n' + '\n'.join(problems),
        )
