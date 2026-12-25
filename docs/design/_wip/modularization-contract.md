# 模块化重构共享契约（所有模块 worker 必读）

> 本文件是并行重构的统一契约。各模块 worker 只允许修改自己负责的目录（由任务说明指定），其他目录只读参考。
> 不要执行 git commit / checkout / reset / clean 等改变仓库状态的操作；不要删除其他目录的文件。

## 0. 已完成的目录改名（不要回退）

- `BKTModule/` → `bktModule/`
  - Django AppConfig：`name = 'bktModule'`，**必须保留 `label = 'BKTModule'`**（历史迁移 `bktModule/migrations/0001_initial.py`、`0002_...py` 与数据库 `django_migrations` 使用 app_label `BKTModule`；不要改迁移文件内容与 db_table）。
  - AppConfig 类名改为 `BktModuleConfig`；可保留 `BktmoduleConfig = BktModuleConfig` 别名。
- `dkt_app/` → `dktModule/`
  - AppConfig：`class DktModuleConfig(AppConfig)`，`name = 'dktModule'`（无 Django 模型/迁移）。
  - 页面路由 namespace 由 `dkt_app` 改为 `dkt`；`urls.py` 中 `app_name = 'dkt'`；`api_urls.py` 保持 `app_name = 'dkt_api'`；URL 路径本身不变。
  - 权重路径引用从 `'dkt_app'` 改为 `'dktModule'`。
- `api/` → `apiModule/`（`apiModule/v1/urls.py` 已更新 include 为 `bktModule.api_urls`、`dktModule.api_urls`）。
- 新增共享内核 `coreModule/`（普通 Python 包，不是 Django App），已实现：
  - `coreModule.uploads`: `save_image(upload, subdir)`、`MAX_IMAGE_SIZE`、`ALLOWED_IMAGE_EXT`（与旧根目录 `file_uploads.py` 等价；根 `file_uploads.py` 已改为 shim）。
  - `coreModule.logging`: `get_logger(name)`。
  - `coreModule.responses`: `json_success(data=None, **extra)`、`json_error(message, *, status=400, code=None, **extra)`。
  - `coreModule.events`: `subscribe / unsubscribe / publish / clear`（可选，本次默认不改变行为；不要强行把 grading→BKT 改成事件订阅）。
  - **coreModule 不得 import 任何业务模块**。

## 1. 命名规范（硬要求）

- 业务模块/Django App 目录：小驼峰 + `Module` 后缀：`userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule`；共享内核 `coreModule`；API 聚合包 `apiModule`；项目配置包 `IntelligentHomeworkGradingSystem`（Django 约定，保持）。
- Python 文件名：`snake_case.py`；新增包使用小写目录名（如 `views/`、`services/`、`ml/`）。
- 函数/变量：`snake_case`（既有的对外视图函数名/URL 名保持不变，不重命名路由；新增函数必须 snake_case）；类名 `PascalCase`。
- 禁止新增 `*_app`、`BKT*` 这类不符合约定的业务模块目录名。

## 2. 红线（所有模块必须遵守）

1. **行为等价**：除任务说明明确要求的改名/搬移外，不改业务逻辑、不改权限判断、不修 bug（安全/幂等/缓存缺口等缺陷不在本轮修）。
2. **URL 契约不变**：不改 UUID 路径、路由 `name`、URL 参数；`dkt` 命名空间按 §0 改。
3. **数据层不动**：不改模型字段/表名/`Meta.db_table`/app_label/迁移文件；不生成迁移。
4. **对外响应不变**：不改变 JSON 字段名、顶层结构、状态码、HTML context key、模板名（dkt 模板目录例外按任务说明）。
5. **兼容导入路径**：所有既有被外部引用的名字必须继续可导入（re-export / shim）；拆分 `views.py` 为 `views/` 包时，`views/__init__.py` 必须 re-export 所有既有视图函数名与必要的模块属性。
6. Python 3.10 兼容；不引入新第三方依赖；不新增打印/emoji 日志。
7. 无法运行 Python 时，必须逐行静态检查语法、括号、import、拼写；不确定的改动保守处理并写入报告。

## 3. 跨模块共享契约

### 3.1 权限装饰器（`userManageModule/decorators.py` 唯一来源）

`userManageModule` worker 实现：

- `jwt_login_required(view_func)`：保持原实现与响应码。
- `student_required(view_func)`：未登录跳 `user:login`；`user_attribute != 1` 时 `messages.error("只有学生可以执行此操作。")` + 跳 `dashboard`（与现 `decorators.py` 一致）。
- `teacher_required(view_func)`：从未登录跳 `user:login`；`user_attribute < 2` 时 `messages.error("您没有权限访问该页面。")` + 跳 `dashboard`（从 `class_views.py` 迁移）。
- `admin_required(view_func=None, *, on_denied='question:problem_list', preserve_next=False, log_denial=False)`：
  - 支持 `@admin_required` 与 `@admin_required(...)` 两种写法（`view_func=None` 时返回装饰器）。
  - 未登录：`preserve_next=True` 时 `redirect(f"{reverse('user:login')}?next={request.path}")`（旧 question 行为），否则 `redirect('user:login')`。
  - `user_attribute < 3`：`messages.error("您没有权限访问该页面。")`；`log_denial=True` 时 `logger.info` 记录（兼容 grading 旧行为）；`redirect(on_denied)`。
  - 默认参数必须保持旧 `decorators.py` 行为：`redirect('question:problem_list')`，无 `?next=`，logger.info 由 `log_denial` 控制。

各模块用法：
- `questionManageModule` 的 admin 视图：`@admin_required(preserve_next=True, on_denied='dashboard')`（等价旧本地副本：未登录带 `?next=`，无权跳 dashboard）。
- `gradingModule` 的 admin 视图：`@admin_required(log_denial=True)`（旧本地副本跳 `question:problem_list` 且 logger.info）。
- `userManageModule/class_views.py` 原本地 `admin_required`：`@admin_required(on_denied='dashboard')`。
- 其他模块（assignment、bkt 等）用默认 `@admin_required`（与旧 `decorators.py` 行为一致）。
- 删除 `userManageModule/views.py`、`class_views.py`、`questionManageModule/views.py`、`gradingModule/views.py` 中的本地副本。

### 3.2 grading → BKT / MasteryService 降级

- `gradingModule/tasks.py` 不得在模块顶层 import `bktModule` 或 `gradingModule.analysis_logic`。
- 改为函数内惰性获取（保留 `try/except ImportError` → `None` + warning 的降级语义）；只在原调用点调用：
  - 选择题判分保存后：先 `MasteryService.update_mastery_after_grading(submission)`（若可用），再仅当 `problem.knowledge_points.exists()` 时对每个 kp 调 `BKTService.process_learning_event(student_id=..., knowledge_point_id=..., is_correct=submission.is_correct, submission_id=submission.id)`，逐 kp try/except 记录错误。
  - 主观题 AI 成功保存后：同上顺序。
  - 早退分支（未选答案、无标准答案、无图、AI 不可用、解析失败）不得触发。
- `gradingModule/analysis_logic.py` 保留同名 shim（re-export `MasteryService`），避免旧路径静默失效。
- `gradingModule/tasks.py` 必须保留 `process_and_grade_submission` 任务路径/签名，以及 `build_image_payload`、`is_publicly_reachable`、`encode_image_to_base64`、`grade_submission_with_ai` 的 re-export（`tests/test_p1_hardening.py` 依赖）。
- `gradingModule/views/__init__.py` 必须暴露 `process_and_grade_submission` 属性（`tests/test_authorization.py` patch `gradingModule.views.process_and_grade_submission.delay`）。

### 3.3 其它兼容 shim

- `userManageModule/class_views.py` 必须保留为顶层模块（`urls.py` 执行 `from userManageModule import class_views`），内容可改为 re-export 自 `views/class_views.py`。
- `userManageModule/views.py` 拆成 `views/` 包后，`from userManageModule import views as user_views` 与 `views.<name>` 必须继续可用。
- `questionManageModule`：`views.handle_problem_creation` 被 `management/commands/import_questions.py` 引用，必须继续可导入；`cache_utils` 保留原文件、原函数名以及模块级 `_redis_client` 属性（`tests/test_p1_hardening.py` 读写它）。
- `questionManageModule/api_urls.py` 的 `questions/meta/` 改由本模块的 `problem_meta_data` 提供（从 `assignmentAndClassModule/views.py` 复制实现到本模块 `views/meta_views.py`，可复用 `problem_meta_data` 原逻辑）；不再 `from assignmentAndClassModule.views import problem_meta_data`。
- `questionManageModule/views.py` 顶层禁止 import `torch`/`numpy`/`dktModule`：`numpy` 移到具体 service 函数内；`get_user_mastery_probabilities` 改为函数内延迟 `from dktModule.recommendation_utils import get_user_mastery_probabilities`（保持原有调用与失败语义）。
- `dktModule` 保留 `recommendation_utils.py`、`dkt_utils.py`、`models.py` 的兼容 shim（re-export），但尽量函数内 import torch/numpy，使 `django.setup()` + URLConf 加载不导入 torch；`dktModule/trained_models/dkt_model.pth` 文件保持原位（目录已随改名迁移）。
- `assignmentAndClassModule/views.py` 不再从 `gradingModule.views` 导入 `logger`；不再从 `.models` 导入 `className`（改为 `from userManageModule.models import className`）；`serializers.py` 0 引用可删除（删除前全仓 grep 确认）。
- 全仓不再使用根 `file_uploads.py` 作为实现来源：新代码 `from coreModule.uploads import save_image`；其余模块若还需兼容保留根 shim。

### 3.4 死代码处理（逐项确认无引用后删除）

- `gradingModule/skill.py`（保留 `skills.py` 或改为 re-export 到 `services/ai/prompts.py`，确保 `tasks` 引用路径最终可用）。
- `bktModule/migration_models.py`（0 引用）。
- `assignmentAndClassModule/serializers.py`、`gradingModule/serializers.py`（0 引用；确认后再删）。
- `userManageModule/views.py` 的 `create_class`、`class_add`、`class_detail` 未路由旧函数（删除前确认 urls/模板无引用；`generate_class_code` 如仅被它们引用一并删除）。
- `IntelligentHomeworkGradingSystem/views.py` 的 `helloWorld`、`IntelligentHomeworkGradingSystem/test.py`。
- 不要删除 `gradingModule/views.py` 的 `submissionprocess` / `showMySubmissions`（`submission_collection` 仍分派它们）。

## 4. 各模块目标结构

各模块统一优先按：
```
<module>/
  views.py 或 views/{__init__.py, ...}     # 仅参数解析/调 service/selector/渲染或响应
  services/ 或 services.py                 # 业务编排/事务/外部调用（写入口）
  selectors.py                             # 只读查询与响应组装
  exceptions? 不需要则不建
```
- `views.py` → `views/` 包时删除原 `views.py`，`views/__init__.py` re-export 全部外部引用名。
- service 抽取以「不改变行为、便于单测」为准，不必强行把所有函数一次性搬完；但胖逻辑（`handle_problem_creation`、`push_assignment` 事务、批改 pipeline、BKT 服务、导入流程）必须搬出视图/任务。
- 所有日志使用 `logging.getLogger(__name__)`（不要从其他模块的 views 导入 logger）。
