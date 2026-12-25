"""兼容 shim：实现已迁移到 dktModule.services.recommendation。

保留旧导入路径（dktModule.recommendation_utils）的对外函数与模型缓存属性。
"""
from .services.recommendation import (
    _load_dkt_model_and_mappings,
    get_user_mastery_probabilities,
)

__all__ = [
    'get_user_mastery_probabilities',
]

_CACHE_ATTRIBUTES = (
    '_dkt_model_cache',
    '_knowledge_dim_cache',
    '_knowledge_point_id_to_idx_map_cache',
    '_knowledge_point_map_reverse_cache',
    '_knowledge_point_id_to_obj_map_cache',
)


def __getattr__(name):
    # 缓存由 services.recommendation 持有，动态转发读取以保持旧路径可用
    if name in _CACHE_ATTRIBUTES:
        from .services import recommendation
        return getattr(recommendation, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
