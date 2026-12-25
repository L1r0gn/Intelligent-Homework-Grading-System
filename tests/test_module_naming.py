# -*- coding: utf-8 -*-
"""
模块目录命名与旧名称清理守护测试。

契约来源：docs/design/_wip/modularization-contract.md §0 / §1
- 根目录模块目录统一为「小驼峰 + Module」：
  userManageModule、questionManageModule、assignmentAndClassModule、
  gradingModule、bktModule、dktModule、coreModule、apiModule；
- 旧目录 BKTModule、dkt_app、api 必须不存在；
- 模块目录下的 .py 不得再 import 旧目录（BKTModule / dkt_app）。
  migrations 里的 'BKTModule' 是历史 app_label 字符串（不是 import），且整个
  migrations 目录跳过；__pycache__ 等非源码目录也跳过；
- INSTALLED_APPS 必须引用新模块路径，不再引用旧目录。
"""
import ast
import os
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

REPO_ROOT = Path(__file__).resolve().parent.parent

MODULE_DIRS = (
    'userManageModule',
    'questionManageModule',
    'assignmentAndClassModule',
    'gradingModule',
    'bktModule',
    'dktModule',
    'coreModule',
    'apiModule',
)

BUSINESS_APPS = (
    'userManageModule',
    'questionManageModule',
    'assignmentAndClassModule',
    'gradingModule',
    'bktModule',
    'dktModule',
)

LEGACY_MODULE_DIRS = ('BKTModule', 'dkt_app', 'api')
LEGACY_IMPORT_ROOTS = {'BKTModule', 'dkt_app', 'api'}
LEGACY_INSTALLED_APP_ROOTS = {'BKTModule', 'dkt_app', 'api'}

MODULE_DIR_PATTERN = re.compile(r'^[a-z][A-Za-z0-9]*Module$')

# 不参与 import 扫描的目录名：
# - migrations：历史迁移里的 'BKTModule' 是 app_label 字符串，不是模块导入；
# - 缓存/虚拟环境/第三方/文档目录不是可执行源码。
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


def _repo_python_files():
    """遍历仓库内所有 .py（排除 migrations/__pycache__/环境/文档目录）。"""
    for path in sorted(REPO_ROOT.rglob('*.py')):
        rel = path.relative_to(REPO_ROOT)
        if any(part in SKIP_DIR_NAMES for part in rel.parts):
            continue
        yield path, rel


def _import_roots(node):
    """返回一条 import 语句涉及的顶层包名；相对 import 不会指向旧顶层包。"""
    if isinstance(node, ast.Import):
        return [alias.name.split('.')[0] for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level or not node.module:
            return []
        return [node.module.split('.')[0]]
    return []


class ModuleNamingTest(SimpleTestCase):

    def setUp(self):
        super().setUp()
        self.root_entries = set(os.listdir(REPO_ROOT))

    def test_module_directories_exist_and_match_naming_pattern(self):
        """8 个模块目录必须存在且匹配 ^[a-z][A-Za-z0-9]*Module$。"""
        missing = []
        for name in MODULE_DIRS:
            self.assertRegex(name, MODULE_DIR_PATTERN)
            if name not in self.root_entries or not (REPO_ROOT / name).is_dir():
                missing.append(name)
        self.assertEqual(missing, [], f'根目录缺少模块目录：{missing}')

    def test_no_legacy_style_module_directories_at_repo_root(self):
        """根目录不得再出现 *_app / BKT* / 其他不符合命名约定的 Module 目录。"""
        bad_names = []
        for entry in sorted(self.root_entries):
            path = REPO_ROOT / entry
            if not path.is_dir():
                continue
            # 只约束「看起来像模块 / 旧式 app」的根目录，避免误伤 media/static/docs 等
            looks_like_module = (
                entry.endswith('Module')
                or entry.endswith('_app')
                or entry.startswith('BKT')
            )
            if looks_like_module and entry not in MODULE_DIRS:
                bad_names.append(entry)
        self.assertEqual(
            bad_names, [],
            f'根目录存在不符合命名约定的模块目录：{bad_names}',
        )

    def test_legacy_directories_are_removed(self):
        """旧目录 BKTModule、dkt_app、api 必须不存在。"""
        # 用 os.listdir 的精确大小写判断（Windows 对大小写不敏感，
        # Path('BKTModule').exists() 在只剩 bktModule 时也会误判为 True）。
        present = sorted(name for name in LEGACY_MODULE_DIRS if name in self.root_entries)
        self.assertEqual(present, [], f'旧模块目录不应再存在：{present}')

    def test_no_legacy_imports_in_python_sources(self):
        """模块源码不得再 import BKTModule / dkt_app（migrations 已跳过）。"""
        offenders = []
        for path, rel in _repo_python_files():
            try:
                source = path.read_text(encoding='utf-8-sig')
                tree = ast.parse(source, filename=str(rel))
            except SyntaxError as exc:
                offenders.append(f'{rel}:{exc.lineno}: 无法解析（{exc.msg}）')
                continue
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Import, ast.ImportFrom)):
                    continue
                for root in _import_roots(node):
                    if root in LEGACY_IMPORT_ROOTS:
                        offenders.append(f'{rel}:{node.lineno}: import {root} ...')
        self.assertEqual(
            offenders, [],
            '发现指向旧目录的 import（BKTModule / dkt_app 已不存在）：\n'
            + '\n'.join(offenders),
        )

    def test_installed_apps_reference_new_modules(self):
        """INSTALLED_APPS 必须引用新模块路径，不再引用旧目录。"""
        installed = list(settings.INSTALLED_APPS)

        missing = [
            app for app in BUSINESS_APPS
            if not any(entry == app or entry.startswith(app + '.') for entry in installed)
        ]
        self.assertEqual(
            missing, [],
            f'INSTALLED_APPS 缺少新模块路径：{missing}；当前值：{installed}',
        )

        legacy = [
            entry for entry in installed
            if entry.split('.')[0] in LEGACY_INSTALLED_APP_ROOTS
        ]
        self.assertEqual(
            legacy, [],
            f'INSTALLED_APPS 仍引用旧目录：{legacy}',
        )

    def test_dkt_namespace_and_appconfig_names(self):
        """dkt 页面 namespace 改为 dkt；bktModule 保留历史 label，AppConfig.name 为新模块名。"""
        from django.urls import reverse
        from bktModule.apps import BktModuleConfig
        from dktModule import urls as dkt_urls
        from dktModule.apps import DktModuleConfig

        self.assertEqual(DktModuleConfig.name, 'dktModule')
        self.assertEqual(dkt_urls.app_name, 'dkt')
        self.assertEqual(reverse('dkt:my_mastery'), '/dkt/my-mastery/')
        self.assertEqual(BktModuleConfig.name, 'bktModule')
        self.assertEqual(BktModuleConfig.label, 'BKTModule')
