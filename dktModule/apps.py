from django.apps import AppConfig


class DktModuleConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'dktModule'


# 兼容旧类名（settings/外部引用仍可能使用 DktAppConfig）
DktAppConfig = DktModuleConfig
