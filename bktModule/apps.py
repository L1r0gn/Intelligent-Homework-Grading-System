from django.apps import AppConfig


class BktModuleConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'bktModule'
    # 历史迁移与 django_migrations 使用 app_label 'BKTModule'，必须保留。
    label = 'BKTModule'
    verbose_name = '贝叶斯知识追踪模块'


# 兼容旧类名引用（目录改名前的 BktmoduleConfig）。
BktmoduleConfig = BktModuleConfig