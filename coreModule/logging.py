"""统一日志入口：各模块使用 logging.getLogger(__name__) 的薄封装。"""
import logging


def get_logger(name):
    """返回标准 logger；不要在模块导入时调用 logging.basicConfig。"""
    return logging.getLogger(name)
