"""兼容 shim：DKTModel / DKT 已迁移到 dktModule.ml.network。

注意：本模块不是 Django 模型模块；惰性转发，导入本模块不会导入 torch。
"""

__all__ = ['DKTModel', 'DKT']


def __getattr__(name):
    if name in __all__:
        from .ml import network
        return getattr(network, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
