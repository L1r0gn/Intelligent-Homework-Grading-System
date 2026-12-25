"""DKT 模型加载、缓存与降级（服务层）。

从原 views.py 抽取 _load_dkt_model 与模块级模型缓存。
"""
import logging
import os

from django.conf import settings
from questionManageModule.models import KnowledgePoint

from ..ml.data import Data_Loader

logger = logging.getLogger(__name__)

# 内存中的模型缓存
_dkt_model_cache = None
_knowledge_dim_cache = None
_knowledge_point_map_reverse_cache = None


def _load_dkt_model():
    """
    加载训练好的DKT模型和知识点维度。
    缓存模型和知识点维度以提高性能。
    """
    global _dkt_model_cache, _knowledge_dim_cache, _knowledge_point_map_reverse_cache

    if _dkt_model_cache is not None and _knowledge_dim_cache is not None and _knowledge_point_map_reverse_cache is not None:
        return _dkt_model_cache, _knowledge_dim_cache, _knowledge_point_map_reverse_cache

    # 惰性导入 torch 与网络定义，避免模块导入即加载 torch
    import torch

    from ..ml.network import DKT

    # 1. 加载 Data_Loader 以获取知识点维度和知识点映射
    data_loader = Data_Loader() # 这将从数据库加载数据并设置知识点维度
    knowledge_dim = data_loader.knowledge_dim

    all_knowledge_points = KnowledgePoint.objects.all().order_by('id')
    knowledge_point_map_reverse = {i: kp.name for i, kp in enumerate(all_knowledge_points)}

    # 2. 初始化 DKT 模型
    dkt_model = DKT(knowledge_dim)

    # 3. 加载训练好的权重
    model_path = os.path.join(settings.BASE_DIR, 'dktModule', 'trained_models', 'dkt_model.pth')
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"未找到训练好的 DKT 模型：{model_path}。请先运行 `python manage.py train_dkt`。")

    dkt_model.load_state_dict(torch.load(model_path))
    dkt_model.eval() # 设置模型为评估模式

    _dkt_model_cache = dkt_model
    _knowledge_dim_cache = knowledge_dim
    _knowledge_point_map_reverse_cache = knowledge_point_map_reverse

    return _dkt_model_cache, _knowledge_dim_cache, _knowledge_point_map_reverse_cache
