"""跨业务模块共享内核（普通 Python 包，不是 Django App）。

约定：
- 本包不得 import 任何业务模块（userManageModule / questionManageModule /
  assignmentAndClassModule / gradingModule / bktModule / dktModule）；
- 只放与业务无关的横切工具：上传、日志、兼容式响应、事件、时间格式化。
"""
