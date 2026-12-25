"""轻量进程内事件总线（可选解耦手段）。

注意：
- 仅在调用方明确选择「事件订阅」时使用；批改链路对 BKT/掌握度的降级
  目前优先采用函数内延迟导入，行为保持不变。
- publish 同步执行并隔离单个 handler 的异常，绝不影响发布方的主流程。
"""
import logging

logger = logging.getLogger(__name__)

_handlers = {}


def subscribe(event_name, handler):
    """注册事件处理器（同一 handler 重复注册只保留一份）。"""
    bucket = _handlers.setdefault(event_name, [])
    if handler not in bucket:
        bucket.append(handler)
    return handler


def unsubscribe(event_name, handler):
    bucket = _handlers.get(event_name)
    if bucket and handler in bucket:
        bucket.remove(handler)


def publish(event_name, **payload):
    """同步发布事件；handler 异常被记录并吞掉。"""
    handlers = list(_handlers.get(event_name, ()))
    if not handlers:
        logger.warning('事件 %s 没有订阅者（payload keys=%s）', event_name, sorted(payload))
        return 0
    for handler in handlers:
        try:
            handler(**payload)
        except Exception:
            logger.exception('事件 %s 的处理器 %r 执行失败', event_name, handler)
    return len(handlers)


def clear(event_name=None):
    """清理订阅（测试用）。"""
    if event_name is None:
        _handlers.clear()
    else:
        _handlers.pop(event_name, None)
