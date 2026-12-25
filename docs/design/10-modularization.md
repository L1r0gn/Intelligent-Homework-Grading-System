# DOC-10 模块化重构：目标结构与约定

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-10 |
| 版本 | v1.0 |
| 状态 | 重构记录（生效中） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 模块化重构（在 v1.0 重构基线 `d315997` 之后） |

> 本卷不属于 v1.0 基线八卷（DOC-00 ~ DOC-08）的 as-built 描述，记录本次模块化并行重构**已确定的目录改名、命名规范、分层约束与兼容面**。涉及具体文件是否已拆分的细节，以最终代码为准；本卷与重构共享契约保持一致。

---

## 1. 目的与范围

本次模块化重构在**不改变对外行为**的前提下，统一目录与包命名、拆分视图层、新增共享内核 `coreModule`，并为历史迁移与既有导入路径保留兼容面。

**包含：**

- 命名规范：小驼峰 + `Module` 后缀（6 个业务模块 + `coreModule` + `apiModule`）。
- 目录改名映射（`BKTModule/` → `bktModule/`、`dkt_app/` → `dktModule/`、`api/` → `apiModule/`）与新增 `coreModule/`。
- `bktModule` 的 AppConfig `label='BKTModule'` 历史兼容说明，以及 `dktModule` 页面路由 namespace 由 `dkt_app` 改为 `dkt`。
- `coreModule` 的职责与边界；各模块 `views` / `services` / `selectors` 分层与依赖规则。
- 兼容 shim 清单、测试守护（`tests/test_module_naming.py`、`tests/test_architecture.py`、`tests/test_decorators.py`、`tests/test_ci_guard.py`）与后续待办。

**不包含（Out of Scope）：**

- 逐文件实现细节与行号；具体文件划分以最终代码为准。
- 业务逻辑变更、权限判断调整、缺陷修复与安全加固：本轮红线是**行为等价**，缺陷与安全修复另立项（见第 10 节）。
- 数据层变更：不改模型字段、表名、`Meta.db_table`、`app_label`、迁移文件，不生成新迁移。
- URL 契约变更：不改 UUID 路径、路由 `name`、URL 参数；仅按第 5.3 节变更 DKT 页面命名空间。
- 各卷业务设计：见 [DOC-01](./01-architecture.md) ~ [DOC-08](./08-api-spec.md)。

**写作口径：** 重构过程中本卷与共享契约保持一致；如代码与本卷不一致，以最终代码与守护测试为准，并把差异登记到 [99-doc-code-diff.md](./99-doc-code-diff.md)。

## 2. 术语与缩写

通用术语见 [DOC-00 第 6 节](./00-document-standard.md)，此处只列本次重构相关术语。

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| 业务模块 | `<name>Module` | 6 个 Django App：`userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule` |
| 共享内核 | `coreModule` | 跨模块公共能力（上传、日志、响应、事件），**普通 Python 包，不是 Django App** |
| API 聚合包 | `apiModule` | `/api/v1/` 路由聚合包，不含视图、模型或迁移 |
| 项目配置包 | `IntelligentHomeworkGradingSystem` | Django 约定保留的配置与主路由包（`settings.py`、`urls.py`、`celery.py` 等） |
| AppConfig label | `AppConfig.label` | Django 用于迁移应用标识的应用标签；`bktModule` 保留历史值 `BKTModule` |
| 页面命名空间 | `urls.py::app_name` | 页面路由反向解析用命名空间；DKT 模块由 `dkt_app` 改为 `dkt`，URL 路径前缀 `/dkt/` 不变 |
| 兼容 shim | compat shim | 旧导入路径的转发模块，通过 re-export 保持既有 `import` 可用 |
| 分层 | views / services / selectors | 视图层（参数解析 + 渲染/响应）、服务层（业务编排/事务/外部调用）、选择器层（只读查询与响应组装） |

## 3. 目标结构

### 3.1 目录清单与职责

| 目录 | 类型 | 职责 |
| --- | --- | --- |
| `userManageModule/` | Django App | 用户与认证（`AUTH_USER_MODEL`）、角色 `user_attribute`、班级与任课教师、微信登录、教师注册审核、个人中心；**`decorators.py` 为权限装饰器唯一来源** |
| `questionManageModule/` | Django App | 题库 CRUD、科目/题型/标签/知识点树、题目内容/答案/得分点/附件、批量导入、小程序检索与随机出题、掌握度表 `StudentMastery`、题目详情缓存与活跃题目索引 |
| `assignmentAndClassModule/` | Django App | 作业发布与管理、目标班级、截止时间、自定义评分提示词、学生作业状态、作业元数据接口 |
| `gradingModule/` | Django App | 提交入库、Celery 批改任务编排、VLM 调用与降级、成绩复核/重批、批量操作、提交图片服务、掌握度计算 `MasteryService`、评分提示词配置 |
| `bktModule/` | Django App（`label='BKTModule'`） | 贝叶斯知识追踪：参数模型、学习轨迹、学生状态、班级分析、迁移历史、数据迁移与参数初始化服务、看板与接口（表名 `bkt_*`，迁移保持历史 app_label） |
| `dktModule/` | Django App（无 ORM 模型/迁移） | GRU 深度知识追踪：模型定义、数据加载、训练/推理、掌握度预测、题目推荐概率、离线管理命令、权重文件 |
| `coreModule/` | 普通 Python 包 | 共享内核：`uploads`（上传校验与保存）、`logging`（日志入口）、`responses`（JSON 响应助手）、`events`（进程内事件总线） |
| `apiModule/` | 普通 Python 包 | 纯路由聚合：`apiModule/v1/urls.py` 以空前缀 include 6 个业务模块的 `api_urls.py`，对外路径前缀仍为 `/api/v1/` |
| `IntelligentHomeworkGradingSystem/` | Django 项目配置包 | `settings.py`、`urls.py`、`celery.py`、`wsgi.py`、`asgi.py`、项目级 `views.py` 与模板；保持 Django 约定命名 |

`coreModule` 与 `apiModule` **不加入** `INSTALLED_APPS`；`INSTALLED_APPS` 中的业务 App 仍为 6 个。

### 3.2 分层结构（按模块按需）

```
<module>/
  views.py 或 views/{__init__.py, ...}   # 仅参数解析 / 调 service、selector / 渲染或响应
  services/ 或 services.py               # 业务编排 / 事务 / 外部调用（写入口）
  selectors.py                           # 只读查询与响应组装
  ml/ 等（按需）                          # 算法子包，小写目录名
```

- `views.py` 拆为 `views/` 包时删除原 `views.py`，`views/__init__.py` 必须 re-export 全部外部引用名与必要的模块属性（见第 8 节）。
- 不强制一次性搬完所有函数；但胖逻辑（`handle_problem_creation`、`push_assignment` 事务、批改 pipeline、BKT 服务、导入流程）必须搬出视图/任务。
- 需要异常类型时才建 `exceptions` 模块，不需要则不建。

### 3.3 模块依赖方向

下图给出重构后的依赖方向概览：入口路由只依赖各模块的 `views` 层，业务模块共用 `coreModule`，`coreModule` 不反向依赖任何业务模块。

```mermaid
flowchart LR
  ROOT["IntelligentHomeworkGradingSystem/urls.py"] --> PAGE["6 个业务模块的页面 urls.py（DKT namespace 为 dkt）"]
  ROOT --> APIV1["apiModule/v1/urls.py"] --> APIURLS["6 个业务模块的 api_urls.py"]
  PAGE --> VIEWS["各模块 views / services / selectors"]
  APIURLS --> VIEWS
  VIEWS --> CORE["coreModule（uploads / logging / responses / events）"]
  VIEWS --> MODELS["各模块 models.py"]
  CORE -.->|"禁止反向 import"| VIEWS
```

## 4. 命名规范

| 对象 | 规范 | 示例 |
| --- | --- | --- |
| 业务模块 / Django App 目录 | 小驼峰 + `Module` 后缀 | `userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule` |
| 共享内核目录 | 小驼峰 + `Module` | `coreModule` |
| API 聚合包目录 | 小驼峰 + `Module` | `apiModule` |
| 项目配置包 | Django 约定，保持 | `IntelligentHomeworkGradingSystem` |
| Python 文件名 | `snake_case.py` | `cache_utils.py`、`data_migration.py` |
| 新增包目录 | 小写 | `views/`、`services/`、`ml/`、`management/commands/` |
| 函数 / 变量 | `snake_case` | 新增函数必须 `snake_case` |
| 类名 | `PascalCase` | `BktModuleConfig`、`DktModuleConfig`、`BKTService` |
| AppConfig 类名 | `PascalCase` | `BktModuleConfig`（可保留 `BktmoduleConfig` 别名）、`DktModuleConfig` |

约束：

- **禁止新增** `*_app`、`BKT*` 这类不符合约定的业务模块目录名。
- 既有的对外视图函数名与 URL 路由 `name` 保持不变，本轮不重命名路由；新增函数必须 `snake_case`。
- 历史兼容例外：`bktModule` 的 AppConfig `label` 保持 `BKTModule`（第 5.2 节）；`dktModule` 的模板目录同步改名为 `dktModule/templates/dktModule/`。
- Python 3.10 兼容；不引入新第三方依赖；不新增打印/emoji 日志。

## 5. 目录改名映射与兼容说明

### 5.1 目录改名映射

| 旧路径 / 名称 | 新路径 / 名称 | 类型 | 说明 |
| --- | --- | --- | --- |
| `BKTModule/` | `bktModule/` | Django App | `name = 'bktModule'`，**保留 `label = 'BKTModule'`**；迁移 `bktModule/migrations/0001_initial.py`、`0002_alter_bktclassanalytics_unique_together.py` 与 `db_table` 内容不改，不生成新迁移 |
| `dkt_app/` | `dktModule/` | Django App（无 ORM 模型/迁移） | `DktModuleConfig`，`name = 'dktModule'`；页面 namespace `dkt_app` → `dkt`；`api_urls.py` 保持 `app_name = 'dkt_api'`；权重路径引用从 `'dkt_app'` 改为 `'dktModule'`；模板目录与 render 路径改为 `dktModule/templates/dktModule/` |
| `api/` | `apiModule/` | 路由聚合包 | `apiModule/v1/urls.py` 的 include 更新为 `bktModule.api_urls`、`dktModule.api_urls`；对外路径仍为 `/api/v1/` |
| （新增）`coreModule/` | — | 普通 Python 包 | 共享内核，见第 6 节 |
| 根 `file_uploads.py` | 保留为兼容 shim | 兼容模块 | 实现位于 `coreModule/uploads.py`，根文件只做 re-export |

文档中的路径引用约定：

- 目录与 Python 模块路径使用新名：`bktModule/`、`dktModule/`、`apiModule/`、`coreModule/`。
- 凡指 Django `app_label`、迁移标识（如 `BKTModule.0001_initial`）、数据库 `django_migrations` 记录或历史迁移文件内容时，`BKTModule` 为**历史兼容保留值**，不是目录名，不得改写。

### 5.2 `bktModule` AppConfig 与 `label='BKTModule'`

- `bktModule/apps.py` 的 AppConfig 类名为 `BktModuleConfig`，`name = 'bktModule'`，**必须保留 `label = 'BKTModule'`**；可保留 `BktmoduleConfig = BktModuleConfig` 别名以兼容旧引用。
- 原因：`bktModule` 的两个历史迁移文件与数据库 `django_migrations` 表使用 app_label `BKTModule`，迁移依赖也以 `('BKTModule', '0001_initial')` 形式引用该标识。若把 `label` 改成 `bktModule`，Django 会按新的 app 标识查找迁移历史，与现有 `django_migrations` 记录对不上，存在重复建表/迁移状态不一致风险。
- 冻结项：**不修改**迁移文件内容、`Meta.db_table`（5 张表仍为 `bkt_knowledge_model`、`bkt_learning_trace`、`bkt_student_state`、`bkt_class_analytics`、`bkt_migration_history`）与历史 `app_label`；本轮不生成新迁移。
- 文档与代码中出现的 `BKTModule` 需按语境区分：`bktModule` 是目录 / `name` / Python 模块路径；`BKTModule` 是 `label` / 迁移标识 / `django_migrations` 记录值。

### 5.3 `dktModule` 页面命名空间变更

| 项 | 变更前 | 变更后 | 是否影响 URL 路径 |
| --- | --- | --- | --- |
| 页面路由 `app_name` | `dkt_app` | `dkt` | 否，页面路径仍在 `/dkt/` 下 |
| 根路由 include | `path('dkt/', include('dkt_app.urls', namespace='dkt_app'))` | `path('dkt/', include('dktModule.urls', namespace='dkt'))` | 否 |
| 接口路由 `app_name` | `dkt_api` | `dkt_api`（不变） | 否，仍在 `/api/v1/` 下 |
| 反向解析引用 | `{% url 'dkt_app:...' %}`、`reverse('dkt_app:...')` | `{% url 'dkt:...' %}`、`reverse('dkt:...')` | — |

- 路由 `name`（`student_list`、`student_mastery`、`my_mastery`、`student_mastery`）不变，仅命名空间前缀变化。
- 页面路径（`/dkt/students/`、`/dkt/students/<int:student_id>/mastery/`、`/dkt/my-mastery/`）与 JSON 接口路径（`/api/v1/students/<int:student_id>/mastery/`）保持不变。
- 引用方需同步：`IntelligentHomeworkGradingSystem/urls.py`、`dktModule/urls.py`、模板中的 `{% url %}`（如后台导航的 `my_mastery` 入口）以及相关测试断言。
- 权重文件路径引用由 `'dkt_app'` 改为 `'dktModule'`（`dktModule/trained_models/dkt_model.pth` 文件保持原位随目录迁移）。

## 6. `coreModule` 共享内核

`coreModule` 是普通 Python 包（不是 Django App），**不得 import 任何业务模块**，为业务模块提供无业务语义的公共能力。

| 子模块 | 对外提供 | 说明 |
| --- | --- | --- |
| `coreModule/uploads.py` | `save_image(upload, subdir)`、`MAX_IMAGE_SIZE`、`ALLOWED_IMAGE_EXT` | 与旧根 `file_uploads.py` 等价：`upload is None`、超过 5MB、扩展名不在白名单（`.jpg`/`.jpeg`/`.png`/`.gif`/`.webp`/`.bmp`）时抛 `ValueError`，由调用方转 400；保存路径 `<subdir>/<uuid4 hex><ext>`，使用 `default_storage.save` |
| `coreModule/logging.py` | `get_logger(name)` | `logging.getLogger` 的薄封装；不要在模块导入时调用 `logging.basicConfig` |
| `coreModule/responses.py` | `json_success(data=None, **extra)`、`json_error(message, *, status=400, code=None, **extra)` | 兼容式 JSON 响应助手；只为减少重复，不得改变既有字段名、顶层结构与状态码 |
| `coreModule/events.py` | `subscribe(event_name, handler)`、`unsubscribe(event_name, handler)`、`publish(event_name, **payload)`、`clear(event_name=None)` | 轻量进程内事件总线（可选）；`publish` 同步执行并隔离单个 handler 异常，不影响发布方主流程；本轮默认不接入，不强制把 grading→BKT 改为事件订阅 |

使用约定：

- 新代码上传统一 `from coreModule.uploads import save_image`；根 `file_uploads.py` 仅作为兼容 shim 保留，不再是实现来源。
- 日志统一使用 `logging.getLogger(__name__)`（可用 `coreModule.logging.get_logger`），不得从其它模块的 `views` 导入 `logger`。
- `coreModule.events` 是否接入由后续单独评估；接入前必须保证与现有降级语义等价。

## 7. 分层与依赖规则

### 7.1 各层职责

| 层 | 职责 | 约束 |
| --- | --- | --- |
| `views`（`views.py` 或 `views/` 包） | 参数解析、调用 service/selector、渲染模板或返回响应 | 不写胖业务逻辑；不直接跨模块 import 视图；不承载事务编排 |
| `services`（`services/` 或 `services.py`） | 业务编排、事务边界、外部调用（写入口） | 不依赖视图层；跨模块服务调用遵守 7.2 的降级规则 |
| `selectors.py` | 只读查询与响应组装 | 不产生写副作用；不渲染模板 |
| `models.py` | ORM 模型定义 | 字段、表名、`Meta`、迁移文件本轮不动 |

### 7.2 依赖规则

1. **共享内核单向依赖**：`coreModule` 不得 import 任何业务模块；业务模块可以依赖 `coreModule`。
2. **禁止从其它模块的 `views` 导入**：包括但不限于 `logger`、视图函数、局部工具；确需复用的逻辑应下沉到 `services` / `selectors` / `coreModule`。
3. **跨模块算法依赖降级**：被依赖模块属于算法/分析类（易故障或重依赖）时，必须函数级延迟导入并沿用 `try/except ImportError` + 空值检查的降级语义。
4. **`gradingModule/tasks.py`**：模块顶层不得 import `bktModule` 或 `gradingModule.analysis_logic`；改为函数内惰性获取（保留 `try/except ImportError` → `None` + warning 的降级语义），只在原调用点调用（落地为 `services/grading_pipeline.py` 内的惰性获取函数，`tasks.py` 仅保留薄 Celery 入口与兼容 re-export）：
   - 选择题判分保存后 / 主观题 AI 成功保存后：先 `MasteryService.update_mastery_after_grading(submission)`（若可用），再仅在 `problem.knowledge_points.exists()` 时对每个知识点调用 `BKTService.process_learning_event(student_id=..., knowledge_point_id=..., is_correct=submission.is_correct, submission_id=submission.id)`，逐知识点 `try/except` 记录错误。
   - 早退分支（未选答案、无标准答案、无图、AI 不可用、解析失败）不得触发掌握度或 BKT 更新。
   - 保留 `process_and_grade_submission` 任务路径/签名与既有 re-export（见第 8 节）。
5. **`questionManageModule` 顶层依赖**：不得在模块顶层 import `torch`、`numpy`、`dktModule`；`numpy` 移到具体 service 函数内；`get_user_mastery_probabilities` 改为函数内延迟 `from dktModule.recommendation_utils import get_user_mastery_probabilities`，保持原调用与失败语义。
6. **`dktModule` 重依赖**：保留 `recommendation_utils.py`、`dkt_utils.py`、`models.py` 兼容 shim（re-export），但尽量在函数内 import `torch`/`numpy`，使 `django.setup()` + URLConf 加载不导入 `torch`。
7. **权限装饰器唯一来源**：`userManageModule/decorators.py` 提供 `jwt_login_required`、`student_required`、`teacher_required`、`admin_required`；删除 `userManageModule/views.py`、`userManageModule/class_views.py`、`questionManageModule/views.py`、`gradingModule/views.py` 中的本地副本。`admin_required` 的参数用法按契约保持各模块既有行为：
   - `questionManageModule` 管理视图：`@admin_required(preserve_next=True, on_denied='dashboard')`；
   - `gradingModule` 管理视图：`@admin_required(log_denial=True)`（旧行为跳 `question:problem_list` 并记 `logger.info`）；
   - `userManageModule/class_views.py`：`@admin_required(on_denied='dashboard')`；
   - 其他模块（`assignmentAndClassModule`、`bktModule` 等）：默认 `@admin_required`。
8. **行为等价红线**：不改业务逻辑、不改权限判断、不修 bug（安全/幂等/缓存缺口等不在本轮修）；URL 契约不变（仅 DKT namespace 按 5.3 调整）；数据层不动；对外响应不变（JSON 字段名、顶层结构、状态码、HTML context key、模板名）；所有既有被外部引用的名字必须继续可导入。

## 8. 兼容 shim 清单

| 兼容路径 / 兼容面 | 保留形式 | 说明 |
| --- | --- | --- |
| 根 `file_uploads.py` | re-export `coreModule.uploads` 的 `save_image`、`MAX_IMAGE_SIZE`、`ALLOWED_IMAGE_EXT` | 新代码用 `from coreModule.uploads import save_image`；旧导入路径继续可用 |
| `userManageModule/class_views.py` | 保留为顶层模块；内容可改为 re-export 自 `views/class_views.py` | `userManageModule/urls.py` 执行 `from userManageModule import class_views`，不可删除该顶层文件 |
| `userManageModule/views.py` → `views/` 包 | `views/__init__.py` re-export | `from userManageModule import views as user_views` 与 `views.<name>` 必须继续可用 |
| 各模块 `views/__init__.py` | re-export 全部既有视图函数名与必要模块属性 | 拆分 `views.py` 后旧属性访问不得失效 |
| `questionManageModule/views.handle_problem_creation` | 保持可导入 | `questionManageModule/management/commands/import_questions.py` 引用 |
| `questionManageModule/cache_utils.py` | 保留原文件、原函数名与模块级 `_redis_client` 属性 | `tests/test_p1_hardening.py` 读写 `_redis_client` |
| `gradingModule/analysis_logic.py` | 保留同名 shim，re-export `MasteryService` | 避免旧路径静默失效 |
| `gradingModule/tasks.py` | 保留 `process_and_grade_submission` 任务路径与签名；re-export `_run_grading`（实现在 `services/grading_pipeline.py`）、`build_image_payload`、`is_publicly_reachable`、`encode_image_to_base64`、`grade_submission_with_ai` | `tests/test_p1_hardening.py` 与旧内部引用依赖这些名字；`tasks.py` 已变薄 |
| `gradingModule/views/__init__.py` | 暴露 `process_and_grade_submission` 属性 | `tests/test_authorization.py` patch `gradingModule.views.process_and_grade_submission.delay` |
| `dktModule/recommendation_utils.py`、`dktModule/dkt_utils.py`、`dktModule/models.py` | 保留兼容 shim（re-export 到 `services/recommendation.py`、`ml/data.py` + `ml/predict.py`、`ml/network.py`），`models.py` 惰性转发；仅 `ml/network.py` 顶层 `import torch` | 旧路径可导入；`django.setup()` + URLConf 加载不导入 `torch` |
| `assignmentAndClassModule/views/meta.py`（已删除） | 不再保留 | `problem_meta_data` 仅存在于 `questionManageModule/views/meta_views.py`，由 `questionManageModule/api_urls.py` 路由；不再从 `assignmentAndClassModule.views` 导入 |
| `dktModule/trained_models/dkt_model.pth` | 文件保持原位（随目录改名迁移） | 权重路径引用改为 `'dktModule'`，文件名不变 |
| `bktModule` AppConfig `label='BKTModule'` | 保留 `label`，不修改迁移与 `db_table` | 历史迁移与 `django_migrations` 兼容，详见 5.2 |
| `dktModule/templates/dktModule/` | 模板目录与 render 路径同步改为 `dktModule/...` | 目录改名与模块命名保持一致；URL 路径与模板内容结构不变 |

补充（最终落地状态）：

- 死代码已逐项确认无引用后删除：`gradingModule/skill.py`（`skills.py` 保留为 `services/ai/prompts.py` 的 re-export shim）、`bktModule/migration_models.py`、`assignmentAndClassModule/serializers.py`、`gradingModule/serializers.py`、`userManageModule` 的未路由旧函数（`create_class`、`class_add`、`class_detail`、`generate_class_code`）、`IntelligentHomeworkGradingSystem/views.py` 的 `helloWorld` 与 `logging.basicConfig`、`IntelligentHomeworkGradingSystem/test.py` 均已删除。
- `gradingModule/views/` 仍保留 `submissionprocess` / `showMySubmissions`（`submission_collection` 仍分派它们），位于 `views/api.py`。
- `assignmentAndClassModule/views/meta.py` 已删除，`problem_meta_data` 仅存在于 `questionManageModule/views/meta_views.py`。
- `gradingModule/tasks.py` 已变薄为 Celery 入口，并 re-export `_run_grading`（实现位于 `services/grading_pipeline.py`）；`gradingModule/views/__init__.py` 暴露 `process_and_grade_submission` 属性。

## 9. 测试守护

本次重构新增三个架构/命名/装饰器守护测试模块（位于仓库根 `tests/`），均已落地并纳入 CI 全量测试：

| 测试模块 | 实际断言（以测试源码为准） |
| --- | --- |
| `tests/test_module_naming.py`（6 个方法） | 6 个业务模块 + `coreModule/` + `apiModule/` 目录存在且匹配 `^[a-z][A-Za-z0-9]*Module$`；根目录不得再出现 `*_app`/`BKT*` 等不符合命名约定的模块目录；旧目录 `BKTModule`、`dkt_app`、`api` 不存在；仓库 `.py`（跳过 `migrations/`、缓存/环境/文档目录）不得 import `BKTModule`/`dkt_app`/`api`；`INSTALLED_APPS` 必须引用新模块路径且不得引用旧根；`DktModuleConfig.name == 'dktModule'`、`dktModule.urls.app_name == 'dkt'`、`reverse('dkt:my_mastery') == '/dkt/my-mastery/'`、`BktModuleConfig.name == 'bktModule'` 且 `BktModuleConfig.label == 'BKTModule'` |
| `tests/test_architecture.py`（7 个方法） | 跨 App 禁止 import 其他业务模块的 `views`/`urls`/`api_urls`/`tasks`（豁免 `models.py`/`urls.py`/`api_urls.py`、迁移、测试、项目组合根与仓库根脚本）；禁止 `from X.views import logger`；`coreModule` 不得 import 任何业务模块；`questionManageModule` 下所有 `.py` 的模块级 import 不得包含 `torch`/`numpy`/`dktModule`（函数内惰性 import 允许）；`gradingModule/tasks.py` 顶层不得 import `bktModule`/`BKTModule` 或 `gradingModule.analysis_logic`；`admin_required` 仅在 `userManageModule/decorators.py` 定义；旧导入路径与兼容 shim 可导入：`userManageModule.class_views`、`userManageModule.serializers`、`questionManageModule.views`、`assignmentAndClassModule.views`、`gradingModule.views`、`gradingModule.analysis_logic`、`gradingModule.skills`、`bktModule.services`、`dktModule.models`、`dktModule.dkt_utils`、`dktModule.recommendation_utils`、`file_uploads`，以及 `from assignmentAndClassModule.views import student_homework`、`from gradingModule.tasks import build_image_payload, is_publicly_reachable`、`from gradingModule.views import process_and_grade_submission`、`from questionManageModule.views import handle_problem_creation`、`from userManageModule.class_views import class_list_view` |
| `tests/test_decorators.py`（15 个方法） | `admin_required` 的裸装饰器/带参写法、`user_attribute >= 3` 放行、默认未登录跳 `user:login`且不带 `?next=`、`preserve_next=True` 带当前路径、默认无权跳 `question:problem_list` 且不记日志、自定义 `on_denied`、question 预设参数组合、`log_denial=True` 记录 INFO 日志；`student_required`（非学生报“只有学生可以执行此操作。”并跳 `dashboard`）与 `teacher_required`（`< 2` 报“您没有权限访问该页面。”并跳 `dashboard`） |

说明：

- 以上列出的是实际守护范围，具体断言以测试源码为准；本轮已实现 `dkt` 命名空间、`bktModule` AppConfig `name`/`label` 与旧导入路径（shim）可导入的守护断言，全部断言无条件执行，不存在按实现进度跳过的分支。
- 既有测试继续守护：`tests/test_url_convention.py`（8 个方法，路由规范、页面/接口命名空间）、`tests/test_authorization.py`（8 个方法，越权与 patch 路径）、`tests/test_migrations.py`（3 个方法，迁移健康度；已适配新名称/label，断言本地 AppConfig `name` 为新模块名、`bktModule` 保留 `label='BKTModule'`，`dktModule` 无 ORM 模型仍被排除在「有模型必须有迁移」检查之外，且 `LOCAL_APPS`/`HISTORICAL_APP_LABELS` 两套命名都覆盖 pending model changes 检查）、`tests/test_p1_hardening.py`（10 个方法，缓存/图片与 re-export 契约）、`userManageModule/tests.py`（16 个方法）。
- 各业务模块新增/补齐模块级 `tests.py`：6 个业务模块均需提供可被 `manage.py test` 发现的测试入口（`tests.py` 或 `tests/` 包中的 `test*.py`），入口非空、语法合法且至少定义一个类名包含 `Test` 的测试类；模块级测试以 `django.test.SimpleTestCase` 为主（不访问数据库、网络与 Redis），覆盖路由反向解析、公开导出/兼容 shim 可导入与模块级导入边界；`userManageModule/tests.py` 保留既有模型/表单/页面 `TestCase` 并补充模块级 `SimpleTestCase`。
- 新增 `tests/test_ci_guard.py`（11 个测试方法）：只使用标准库与 `ast`（不 import 各模块 `tests.py`，不依赖 PyYAML），守护统一 CI 入口 `.github/workflows/ci.yml` 的 5 个 job、MySQL/Redis 服务、关键命令、Python 3.10/3.11 矩阵与 `push`/`pull_request`/`workflow_dispatch` 触发，禁止 `paths`/`paths-ignore` 过滤，并断言旧 `.github/workflows/url-ci.yml` 已删除；同时守护 `release.yml` 的 `tags:`、`gh release create` 与“正式版”，以及 6 个业务模块测试入口存在、非空、语法合法且含测试类。
- CI（`.github/workflows/ci.yml`，已替代并删除旧 `.github/workflows/url-ci.yml`）已取消 paths 过滤，五个 job 覆盖密钥扫描、静态检查、无 torch 冒烟、MySQL 8 + Redis 7 下的 Python 3.10/3.11 全量测试与 Windows 冒烟；`static-checks` 先 `python -m compileall` 并校验模块目录命名，`django-tests` 依次执行 `python manage.py check`、`python manage.py makemigrations --check --dry-run` 与 `python manage.py test --noinput -v 2`；详见 [docs/CI.md](../CI.md)。
- 新增或调整测试时不得放宽既有 URL 契约与越权断言；DKT 命名空间断言已同步为 `dkt`（路径不变）。

## 10. 后续待办

| 事项 | 现状 | 后续处理 |
| --- | --- | --- |
| `settings.py` 拆包 | 仍为单文件 `IntelligentHomeworkGradingSystem/settings.py` | 拆包另立项（具体拆分方式届时另定）；本轮不改配置项与行为 |
| 事件总线接入 | `coreModule.events` 已提供 `subscribe`/`unsubscribe`/`publish`/`clear`，默认未接入 | 评估是否用事件订阅解耦 grading→BKT/掌握度；接入前需保持降级与行为等价，不强制改造 |
| 安全修复 | 已知缺口：无鉴权端点（`serve_submission_image`、`dktModule/views/api.py::get_student_mastery_view`、BKT learning-event 端点）、`wx_user_edit` 越权/提权、`/api/v1/` 混入 Session 路由等 | 另立项修复，详见 [DOC-03](./03-user-and-auth.md)、[DOC-05](./05-assignment-and-grading.md)、[DOC-06](./06-bkt.md)、[DOC-07](./07-dkt-and-recommendation.md)、[DOC-08](./08-api-spec.md) 与 [99-doc-code-diff.md](./99-doc-code-diff.md) |
| 批改幂等与去重 | 无幂等键，重批会重复追加 `LearningTrace` | 另立项（按 `submission_id` 去重） |
| 死代码清理 | `gradingModule/skill.py`、`bktModule/migration_models.py`、`assignmentAndClassModule/serializers.py`、`gradingModule/serializers.py`、未路由旧视图函数（`create_class`、`class_add`、`class_detail`、`generate_class_code`）、`IntelligentHomeworkGradingSystem/test.py`、`helloWorld` 与 `logging.basicConfig` 均已删除（见第 8 节） | 后续新增死代码按同口径确认无引用后再删 |
| 测试补齐 | 6 个业务模块均已补齐模块级 `tests.py`（`SimpleTestCase`，不访问数据库/网络与 Redis）；根 `tests/` 已含 8 个测试模块（URL/越权/迁移/P1 加固 + 命名/架构/装饰器守护 + CI 配置/测试入口守护 `test_ci_guard.py`）；批改状态机、BKT 状态更新、掌握度计算等行为回归测试仍缺 | 在后续迭代补齐行为回归测试 |
| 响应与时间格式统一 | 响应信封风格、时间字段时区输出尚未统一 | 由 DOC-08 收敛口径后另立项改造 |
| 根 `file_uploads.py` shim 退场 | 业务代码已统一改用 `coreModule.uploads`；根 shim 仅在 `tests/test_architecture.py` 作为旧导入路径兼容断言被引用 | 保守保留根 shim（旧导入路径继续可用）；如需移除另评估 |
| 文档与过程文件 | 本卷与 DOC-01~08、99 已按最终代码同步（含旧路径→新路径、删除文件/函数、测试规模与 CI 口径）；重构期共享契约 `_wip/modularization-contract.md` 为过程文件 | 重构完成后归档过程文件；后续改动继续同步各卷与 [99-doc-code-diff.md](./99-doc-code-diff.md) |

## 11. 关联文档

**设计文档**

- [DOC-00 设计文档规范](./00-document-standard.md)：文档规范、数据表注册表、统一术语表。
- [DOC-01 系统架构总览](./01-architecture.md)：架构、模块划分、技术栈、部署与横切约定。
- [DOC-02 数据模型](./02-data-model.md)：21 张业务表、迁移与 `app_label` 说明。
- [DOC-03 用户与认证](./03-user-and-auth.md)：用户、班级、权限装饰器与认证。
- [DOC-04 题库](./04-question-bank.md)：题库、知识点、导入与缓存。
- [DOC-05 作业与批改](./05-assignment-and-grading.md)：作业、提交与 Celery + VLM 批改链路。
- [DOC-06 贝叶斯知识追踪](./06-bkt.md)：BKT 参数、状态更新与迁移历史。
- [DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)：GRU 知识追踪、训练、推理与推荐。
- [DOC-08 接口规范](./08-api-spec.md)：接口约定、认证、响应与全量路由。
- [99-doc-code-diff.md](./99-doc-code-diff.md)：文档与代码差异清单。
- `docs/PROJECT_MEMORY.md`、`docs/URL_SPEC.md`：项目记忆与 URL 规范化背景资料；CI 与发布流程见 [docs/CI.md](../CI.md)。

**代码目录**

- 业务模块：`userManageModule/`、`questionManageModule/`、`assignmentAndClassModule/`、`gradingModule/`、`bktModule/`、`dktModule/`。
- 共享内核与聚合：`coreModule/`、`apiModule/`。
- 项目配置：`IntelligentHomeworkGradingSystem/`（`settings.py`、`urls.py`、`celery.py`、`views.py`）。
- 兼容与部署：根 `file_uploads.py`（shim）、`config.example.py`、`deploy.py`、`requirements*.txt`。
- 测试：`tests/`（含新增 `test_module_naming.py`、`test_architecture.py`、`test_decorators.py`、`test_ci_guard.py`，另有既有 `test_url_convention.py`、`test_authorization.py`、`test_migrations.py`、`test_p1_hardening.py`）。

## 12. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿：记录模块化重构目标结构、命名规范、改名映射、共享内核、分层规则、兼容 shim、测试守护与后续待办 |
| v1.1 | 2026-12-25 | 项目组 | 同步最终落地：§8 记录 `assignmentAndClassModule/views/meta.py` 已删除与 `gradingModule/tasks.py` re-export `_run_grading` 等细节，补充死代码已删除状态；§9 改为与 tests 实际断言一致（三个守护测试模块、实际方法数与断言）；§10/§11 同步测试与文档状态 |
| v1.2 | 2026-12-25 | 项目组 | 补充模块级 `tests.py` 与 `tests/test_ci_guard.py` 守护说明，同步统一 CI 工作流 `.github/workflows/ci.yml` 并标注旧 `.github/workflows/url-ci.yml` 已删除；关联 [docs/CI.md](../CI.md) |
