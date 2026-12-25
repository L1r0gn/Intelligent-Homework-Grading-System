"""兼容 shim：实现已迁移到 dktModule.ml.data 与 dktModule.ml.predict。"""
from .ml.data import Data_Loader, Item, train
from .ml.predict import get_student_predictions

__all__ = [
    'Item',
    'Data_Loader',
    'train',
    'get_student_predictions',
]


def __getattr__(name):
    # 旧模块曾通过 `from .models import DKT` 暴露 DKT；保持可导入但不提前加载 torch
    if name in ('DKT', 'DKTModel'):
        from .ml import network
        return getattr(network, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
