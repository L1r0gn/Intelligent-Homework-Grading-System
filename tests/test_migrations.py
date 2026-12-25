# -*- coding: utf-8 -*-
"""
迁移健康度守护测试。

背景：`.gitignore` 里曾有一条 `*/migrations/`，把新生成的迁移文件全部挡在仓库之外。
后果是 bktModule（历史 app_label `BKTModule`）长期没有迁移，本机能跑（表是手工建的），
换台机器 `migrate` 不会报错，但根本不会创建那 5 张 bkt_* 表，页面运行时才 500。

注意：`makemigrations --check` **抓不到**这种情况 —— 没有 migrations 包的 app
不会进入迁移图，autodetector 直接跳过它。所以必须单独检查「有模型但没迁移」。

模块化重构后的命名约定（docs/design/_wip/modularization-contract.md §0）：
- 目录 / AppConfig.name 使用小驼峰 + Module：`bktModule`、`dktModule`；
- `bktModule` 的 AppConfig 必须保留 `label = 'BKTModule'`：既有迁移文件与数据库
  `django_migrations` 记录都使用 app_label `BKTModule`，改掉会导致迁移图对不上；
- 因此这里区分两套名字：
  * `LOCAL_APPS`：AppConfig.name / 真实包路径（如 `bktModule`、`dktModule`）；
  * `LOCAL_APP_LABELS`：app_label（`bktModule` 的历史 label 是 `BKTModule`）。
  `apps.get_app_configs()` 检查必须用 config.name 才能导入真实的 `migrations` 包；
  `MigrationAutodetector.changes()` 返回的 pending changes 以 app_label 为 key，
  所以两套命名都要覆盖到。
"""
import importlib

from django.apps import apps
from django.test import SimpleTestCase

# 本项目自己的 app 包名（AppConfig.name；排除 django.contrib.* 与第三方）
LOCAL_APPS = {
    'userManageModule',
    'questionManageModule',
    'gradingModule',
    'assignmentAndClassModule',
    'bktModule',
    'dktModule',
}

# bktModule 保留历史 app_label 'BKTModule'（迁移文件、django_migrations、
# MigrationLoader 的 graph 节点都用这个 label）；dktModule 无 ORM 模型/迁移。
HISTORICAL_APP_LABELS = {
    'bktModule': 'BKTModule',
}

# 同时接受 config.name（包路径）与历史/普通 app_label，供两类检查共用。
LOCAL_APP_LABELS = set(LOCAL_APPS) | set(HISTORICAL_APP_LABELS.values())


def _is_local_config(config):
    """AppConfig 是否属于本项目：config.name 或历史 config.label 命中即可。"""
    return (
        config.name.split('.')[0] in LOCAL_APPS
        or config.label in LOCAL_APP_LABELS
    )


def _is_local_app_label(app_label):
    """autodetector / 迁移图使用的 app_label 是否属于本项目。"""
    root = (app_label or '').split('.')[0]
    return root in LOCAL_APP_LABELS


class MigrationHygieneTest(SimpleTestCase):

    def test_local_apps_registered_with_new_names(self):
        """本地 app 的 AppConfig.name 必须是新模块名，bktModule 保留历史 label。"""
        configs = list(apps.get_app_configs())
        registered_names = {config.name.split('.')[0] for config in configs}
        missing = sorted(LOCAL_APPS - registered_names)
        self.assertEqual(
            missing, [],
            f'以下本地 app 未注册到 INSTALLED_APPS（或 AppConfig.name 仍是旧名）：{missing}',
        )

        labels = {config.label: config for config in configs}
        self.assertIn(
            'BKTModule', labels,
            'bktModule 必须保留历史 label=BKTModule，否则既有迁移与数据库记录对不上',
        )
        self.assertEqual(
            labels['BKTModule'].name, 'bktModule',
            'bktModule 的 AppConfig.name 应为 bktModule（label=BKTModule）',
        )

    def test_apps_with_models_have_migrations_package(self):
        """有 ORM 模型的 app 必须存在 migrations 包。"""
        offenders = []
        for config in apps.get_app_configs():
            if not _is_local_config(config):
                continue
            if not list(config.get_models()):
                continue  # dktModule 只有 PyTorch 模型，没有 ORM 表，跳过
            try:
                # 用真实包路径（config.name）导入，例如 bktModule.migrations
                importlib.import_module(f'{config.name}.migrations')
            except ModuleNotFoundError as exc:
                # 仅把“缺少 migrations 包本身”识别为迁移缺包；
                # 包内 import 错误应直接暴露，不能被误报成缺 migrations。
                if exc.name == f'{config.name}.migrations':
                    offenders.append(config.name)
                else:
                    raise

        self.assertEqual(
            offenders, [],
            f'以下 app 有模型但缺少 migrations 包，新环境 migrate 不会建表：{offenders}',
        )

    def test_no_pending_model_changes(self):
        """
        模型改动必须已经生成迁移文件。

        不用 `call_command('makemigrations', '--check')`：它会读 django_migrations 表，
        在 SimpleTestCase 里被禁止，也要求 CI 有数据库。
        这里直接用 autodetector 对比「磁盘上的迁移」与「当前模型」，全程不连库。
        """
        from django.db.migrations.autodetector import MigrationAutodetector
        from django.db.migrations.loader import MigrationLoader
        from django.db.migrations.state import ProjectState

        loader = MigrationLoader(None, ignore_no_migrations=True)
        autodetector = MigrationAutodetector(loader.project_state(), ProjectState.from_apps(apps))
        changes = autodetector.changes(graph=loader.graph)

        # changes 的 key 是 app_label：bktModule 对应 'BKTModule'，其他模块与包名一致。
        pending = {
            app_label: [op.__class__.__name__ for migration in ops for op in migration.operations]
            for app_label, ops in changes.items()
            if _is_local_app_label(app_label)
        }

        self.assertEqual(
            pending, {},
            f'以下 app 的模型改动还没有生成迁移：{pending}；'
            '请执行 python manage.py makemigrations 并提交生成的文件',
        )
