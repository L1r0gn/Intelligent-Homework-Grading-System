# BKT 核心服务门面。实现按职责拆分到 state / profile / analytics 子模块，
# 对外仍通过 BKTService 暴露原有类方法接口。
from .analytics import BKTAnalyticsServiceMixin
from .profile import BKTProfileServiceMixin
from .state import BKTStateServiceMixin


class BKTService(
    BKTStateServiceMixin,
    BKTProfileServiceMixin,
    BKTAnalyticsServiceMixin,
):
    """
    BKT核心服务类
    提供BKT相关的业务逻辑接口
    """


__all__ = ['BKTService']
