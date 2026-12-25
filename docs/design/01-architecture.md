# DOC-01 系统架构总览

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-01 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构提示（DOC-10）**：目录已按 [DOC-10](./10-modularization.md) 更名并分层：`BKTModule/` → `bktModule/`、`dkt_app/` → `dktModule/`、`api/` → `apiModule/`，新增共享内核 `coreModule/`；`bktModule` 的 AppConfig `label` 仍保留历史值 `BKTModule`（历史迁移与 `django_migrations` 兼容），DKT 页面命名空间由 `dkt_app` 改为 `dkt`（路径 `/dkt/` 不变）。本卷正文中的目录路径已按新名同步；重构前基线（`d315997`）的 as-built 结论保留，对与现状冲突的条目已就地补充「重构后」说明（顶层导入方式、模块边界、测试规模、已知问题状态等），**模块化重构后的结构、分层与兼容 shim 见 [DOC-10](./10-modularization.md) 与当前代码**。

## 1. 目的与范围

本卷是智能作业批改系统（Intelligent Homework Grading System，IHGS）重构的**架构基线**，描述基线提交处的实际形态（as-built），用于统一后续重构、代码评审与交接时的全局认知。

**包含：**

- 系统定位、系统上下文与双通道请求链路。
- 顶层目录与业务模块职责划分、模块间依赖关系。
- 技术栈与版本清单、运行时配置项、启动与部署方式。
- 横切约定：双认证、角色模型、AI 批改异步化、题目详情缓存、软删除、时区与编码、跨 App 导入与降级约定。
- 核心数据表关系概览与管理后台/接口命名空间概览。
- `docs/PROJECT_MEMORY.md` 风险台账 R1–R10 的逐条复核，以及本次核实中新发现的架构级约束。

**不包含（Out of Scope）：**

- 各业务模块的内部流程与规则细节：见 [DOC-03](./03-user-and-auth.md) ~ [DOC-07](./07-dkt-and-recommendation.md)。
- 逐表字段、索引、枚举与迁移说明：见 [DOC-02](./02-data-model.md)；本卷只给关系概览。
- 全量接口路由与请求/响应约定：见 [DOC-08](./08-api-spec.md)；本卷只说明命名空间与命名现状。
- 未落地规划：URL 规范化规划文档 `docs/URL_SPEC.md` 仅作为背景引用（其第 9 节已记录实施结果）。
- 旧文档结论：根目录 `database_models.md`、`api_structure.md`、`project_structure.md`、`BKTModule/README.md`、`questionManageModule/info.md`、`dkt_app/BUGFIX_REPORT.md`、`dkt_app/templates/dkt_app/README.md` 已过时并在本次整理中移除（见 [DOC-00 第 10 节](./00-document-standard.md)），本卷不引用其结论。

**写作口径：** 代码与文档不一致时以代码为准，差异应登记到 `docs/design/99-doc-code-diff.md`。本卷不写代码行号，不写任何密钥或配置值。

## 2. 术语与缩写

通用术语见 [DOC-00 第 6 节](./00-document-standard.md)，此处只列架构层术语。

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| IHGS | Intelligent Homework Grading System | 智能作业批改系统，本卷指仓库根目录 `IntelligentHomeworkGradingSystem/` 所在项目 |
| 项目包 | `IntelligentHomeworkGradingSystem` | Django 配置与主路由所在包，含 `settings.py`、`urls.py`、`celery.py`、`views.py`、`wsgi.py`、`asgi.py` 及项目级模板 |
| 业务 App | 6 个应用目录 | `userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule` |
| 页面命名空间 | `/<app>/...` | 以 Session 认证、服务端渲染 HTML 为主的路由空间；命名空间名分别为 `user`、`question`、`grading`、`assignment`、`bkt`、`dkt`（DKT 由旧 `dkt_app` 改名，路径 `/dkt/` 不变，见 DOC-10） |
| API 命名空间 | `/api/v1/...` | 由 `apiModule/v1/urls.py` 聚合的 JSON 接口空间；命名空间名以 `_api` 结尾（`user_api`、`question_api`、`grading_api`、`assignment_api`、`bkt_api`、`dkt_api`） |
| 双认证通道 | Session / JWT | 网页端走 Django Session；小程序端走 `Authorization: Bearer <token>` |
| 双通道入口 | `wx_` 前缀视图 | 小程序接口传统上以 `wx_` 命名，但当前已统一收敛到 `/api/v1/`，`wx_` 仅为历史命名痕迹 |
| 跨 App 降级 | try/except 可选依赖 | 批改链路对掌握度服务与 BKT 服务采用 `try/except ImportError` 置空降级（基线在 `gradingModule/tasks.py`，重构后在 `services/grading_pipeline.py` 函数内惰性导入） |
| 活跃题目索引 | `question:active_ids` | Redis SET，保存 `Problem.is_active=True` 的题目 id，替代早期的进程内布隆过滤器，用于缓存穿透防护 |
| 缓存三件套 | 穿透 / 击穿 / 雪崩 | 分别由活跃题目索引、单飞锁、TTL 随机抖动防护，见 `questionManageModule/cache_utils.py` |
| 视觉大模型 | VLM | 阿里云百炼（DashScope 兼容模式）视觉模型 `qwen-vl-plus`，经 `openai` SDK 调用 |
| 部署脚本 | `deploy.py` | 跨平台启动/自检/迁移/生产模式脚本；`start.bat`、`start.sh` 为其外层包装 |
| 旧部署脚本 | `runserver.bat`、`deploy.bat`、`deploy.sh` | 早期脚本，硬编码 `.venv` 路径并依赖 `requirements_py3.10.txt`，仍保留在仓库 |
| 活跃路由数 | 约 96 条业务路由 | 不含 Django Admin：页面 54 条、`/api/v1/` 42 条（按基线各 `urls.py`/`api_urls.py` 的 `path(` 统计） |

## 3. 概述

### 3.1 系统定位与形态

IHGS 是一套面向中学/高校作业场景的**单体后端**系统，当前形态为：

- **Django 4.2.21 单体应用**：一个进程同时承担服务端渲染、JSON 接口、ORM 访问与静态资源托管。
- **双端共用一套后端**：教师/管理员使用服务端渲染管理后台（Django Templates + Bootstrap），学生使用微信小程序（JSON + JWT）。
- **分层结构（重构后）**：各业务模块按 `views/`（参数解析与响应）、`services/`（业务编排/事务/外部调用）、`selectors.py`（只读查询与响应组装）组织，另有 `MasteryService`、`BKTService`、`BKTDataMigrationService`、`BKTParameterInitializationService` 与 DKT 的 `ml/`、`services/` 子包；重构前基线为视图函数直接编排 ORM 与少量服务类，无独立 Service/Repository 层（见 [DOC-10](./10-modularization.md)）。
- **异步化边界清晰**：只有 AI 批改走 Celery（`gradingModule.tasks.process_and_grade_submission`），其余逻辑均在请求线程内同步完成。
- **存储与外部依赖**：MySQL（库名 `ihgs`）、Redis（端口 6380，`db0` 供 Celery、`db1` 供 Django Cache）、本地文件系统 `media/`、阿里云百炼视觉模型、微信 `jscode2session` 登录接口。
- **知识追踪双实现**：`bktModule`（概率图模型，ORM 表 5 张，AppConfig `label` 保留历史值 `BKTModule`）与 `dktModule`（PyTorch GRU 序列模型，无 ORM 表，权重文件 `dktModule/trained_models/dkt_model.pth`）并存互补。

### 3.2 系统上下文图

下图给出系统与外部参与者、外部服务及数据存储之间的关系。实线表示同步调用或数据访问，虚线表示异步或外部拉取。

```mermaid
flowchart LR
  subgraph actors["参与者"]
    T["教师 / 管理员（浏览器）"]
    S["学生（微信小程序）"]
  end

  subgraph ihgs["IHGS 单体应用（Django 4.2.21）"]
    WEB["页面命名空间：Session 认证 + 模板渲染"]
    API["/api/v1/ 接口命名空间：JWT 为主"]
    TASK["Celery Worker：process_and_grade_submission"]
    CACHE["Django Cache：Redis 6380 db1"]
    JSON_CACHE["题目详情缓存 + 活跃题目索引"]
  end

  subgraph infra["数据存储"]
    MYSQL["MySQL：库 ihgs"]
    REDIS["Redis：localhost:6380"]
    MEDIA["本地磁盘：media/"]
  end

  subgraph external["外部服务"]
    WECHAT["微信登录接口 jscode2session"]
    VLM["阿里云百炼 VLM（qwen-vl-plus，DashScope 兼容模式）"]
  end

  T --> WEB
  S --> API
  WEB --> MYSQL
  API --> MYSQL
  API -->|"登录换 openid"| WECHAT
  API -->|"读取 / 写入缓存"| CACHE
  CACHE --> JSON_CACHE
  REDIS --> CACHE
  WEB --> MEDIA
  API --> MEDIA
  API -->|"投递任务（broker db0）"| REDIS
  REDIS -->|"消费任务"| TASK
  TASK --> MYSQL
  TASK --> MEDIA
  TASK -->|"评分请求（图片 URL 或 base64）"| VLM
  VLM -.->|"公网可达时拉取 /api/v1/submissions/{id}/image/"| API
```

### 3.3 双通道请求链路

系统对外暴露两条并行的请求通道，共用同一套 URL Router、ORM 与数据表，但认证方式、视图风格与响应格式不同。

| 维度 | 页面通道 | 接口通道 |
| --- | --- | --- |
| 入口前缀 | `/`、`/admin/`、`/student/assignments/`、`/user/`、`/question/`、`/grading/`、`/assignment/`、`/bkt/`、`/dkt/` | `/api/v1/` |
| 主要用户 | 教师、管理员（少量学生页面，如 `/student/assignments/`、`/dkt/my-mastery/`） | 微信小程序、少量 AJAX |
| 认证方式 | Django Session（`login_required`、各模块 `admin_required`/`student_required`/`teacher_required`；`LOGIN_URL='/user/login/'`） | 自定义装饰器 `userManageModule/decorators.py::jwt_login_required` 解析 `Authorization: Bearer`；少数 DRF 视图使用 `REST_FRAMEWORK` 默认认证类（`JWTAuthentication` + `SessionAuthentication`） |
| 视图风格 | 普通 Django 函数视图；成功渲染模板或 `redirect`，失败 `messages` + 重定向 | 普通 Django 函数视图返回 `JsonResponse`，或 DRF `APIView`/`@api_view` 返回 `Response`；返回体常见 `{success, data}` 或 `{error}` / `{code, error}`，无统一包装 |
| 路由注册 | 各 App `urls.py`，主路由 `include(..., namespace=...)` | 各 App `api_urls.py`，经 `apiModule/v1/urls.py` 以空前缀聚合 |
| 认证失败行为 | 重定向到 `/user/login/?next=...` 或业务列表页 | JSON 401/403（`jwt_login_required` 返回 `code` 为 `401`、`40101`~`40104` 或 `500`） |
| 例外 | `/bkt/learning-events/` 在页面命名空间下返回 DRF 响应；`/student/assignments/` 为页面但会向模板注入 JWT | `/api/v1/auth/token/`、`/api/v1/auth/token/refresh/`、`/api/v1/users/me/` 使用 DRF 视图与 DRF 认证类 |

请求从入口到数据落的完整链路见下图。

```mermaid
flowchart TD
  B1["浏览器（Session Cookie）"] --> R["Django URL Router（ROOT_URLCONF = IntelligentHomeworkGradingSystem.urls）"]
  B2["小程序（Authorization: Bearer）"] --> R
  R --> P["页面命名空间（Session 认证）"]
  R --> A["/api/v1/ 聚合入口（apiModule/v1/urls.py）"]
  P --> PV["视图函数 / DRF @api_view"]
  A --> AV["视图函数 / DRF 视图"]
  PV --> DB["ORM → MySQL ihgs"]
  AV --> DB
  AUTH["AccessToken 解析 → request.user"] -.->|"认证结果"| AV
  AV -->|"投递 process_and_grade_submission.delay()"| Q["Redis 6380 db0（Celery broker）"]
  Q --> W["Celery Worker"]
  W --> DB
  W --> VLM["DashScope 兼容接口（openai SDK，qwen-vl-plus）"]
  AV --> C["Redis 6380 db1（Django Cache）"]
  C --> K1["question:detail:{id}"]
  C --> K2["bkt_refresh_limit_{user_id}_{student_id}"]
  RD["Redis 6380 db1（直连客户端）"] --> K3["question:active_ids（SET）"]
```

## 4. 详细设计

### 4.1 顶层目录与模块职责

| 目录 / 模块 | 职责 | 主要文件与模型 | 路由挂载 |
| --- | --- | --- | --- |
| `IntelligentHomeworkGradingSystem/` | 项目配置、主路由、Celery 入口、工作台 Dashboard、全局模板 | `settings.py`、`urls.py`、`celery.py`、`__init__.py`、`views.py`（`dashboard`、`_dashboard_scope`、`_weak_knowledge_points`）、`wsgi.py`、`asgi.py`、`templates/` | `/`（`dashboard`）、`/admin/`、`/student/assignments/`、`/api/v1/` 与 6 个 App include |
| `apiModule/` | 纯路由聚合包，不含视图、模型或迁移 | `apiModule/v1/urls.py` 依次以空前缀 include 6 个 App 的 `api_urls.py` | `/api/v1/`（对外 URL 前缀不变） |
| `coreModule/` | 共享内核（普通 Python 包，不是 Django App）：上传校验、日志入口、JSON 响应、进程内事件总线 | `uploads.py`（`save_image`、`MAX_IMAGE_SIZE`、`ALLOWED_IMAGE_EXT`）、`logging.py`（`get_logger`）、`responses.py`（`json_success`、`json_error`）、`events.py`（`subscribe`、`unsubscribe`、`publish`、`clear`） | — |
| `userManageModule/` | 用户与认证（`AUTH_USER_MODEL`）、角色 `user_attribute`、微信登录、教师注册审核、班级与任课教师、个人中心 | `models.py`（`User`、`className`、`ClassTeacher`）、`views/` 包（`auth_views`、`user_views`、`class_views`）、顶层 `class_views.py`（re-export shim）、`decorators.py`（`jwt_login_required`、`admin_required`、`student_required`、`teacher_required`，权限装饰器唯一来源）、`services/`（`auth_service`、`user_service`、`class_service`）、`selectors.py`、`forms.py`、`serializers.py`、`static/plugins/bootstrap/` | 页面 22 条 + API 13 条 |
| `questionManageModule/` | 题库 CRUD、科目/题型/标签/知识点树、题目内容/答案/得分点/附件、批量导入、小程序检索与随机出题、掌握度表 `StudentMastery`、题目详情缓存与活跃题目索引 | `models.py`（10 个模型）、`views/` 包（`problem_views`、`import_views`、`wx_views`、`knowledge_point_views`、`meta_views`）、`services/`（`problem_service`、`import_service`、`random_question_service`、`stats_service`、`subject_service`）、`selectors.py`、`cache_utils.py`、`management/commands/import_questions.py` | 页面 13 条 + API 8 条 |
| `assignmentAndClassModule/` | 作业发布与管理、目标班级、截止时间、自定义评分提示词、学生作业状态、作业元数据接口 | `models.py`（`Assignment`、`AssignmentStatus`）、`views/` 包（`api_student`、`api_teacher`、`pages`）、`services/assignment_service.py`、`selectors.py`（`serializers.py` 已删除） | 页面 2 条 + API 9 条 |
| `gradingModule/` | 提交入库、AI 批改任务编排、VLM 调用与降级、成绩复核/重批、批量操作、提交图片服务、掌握度计算 `MasteryService`、评分提示词配置 | `models.py`（`Submission`）、`views/` 包（`pages`、`api`、`media`）、`tasks.py`（薄 Celery 入口，re-export `_run_grading` 等）、`services/`（`grading_pipeline.py`、`ai/`、`mastery_service.py`、`regrade_service.py`、`submission_service.py`）、`analysis_logic.py`（`MasteryService` 兼容 shim）、`skills.py`（`get_vlm_skill_config` 兼容 shim）、`forms.py`（`skill.py`、`serializers.py` 已删除） | 页面 4 条 + API 5 条 |
| `bktModule/`（AppConfig `label` 保留 `BKTModule`） | 贝叶斯知识追踪：参数模型、学习轨迹、学生状态、班级分析、迁移历史、数据迁移与参数初始化服务、看板与接口 | `models.py`（5 个模型，表名 `bkt_*`）、`bkt_engine.py`、`services/` 包（`BKTService` 门面与 `state.py`、`profile.py`、`analytics.py`）、`data_migration.py`、`views/` 包（`pages.py`、`api.py`）（`migration_models.py` 已删除） | 页面 8 条 + API 6 条 |
| `dktModule/` | GRU 深度知识追踪：模型定义（`DKTModel`/`DKT`）、数据加载、训练/推理、掌握度预测、题目推荐、离线管理命令 | `ml/`（`network.py` 定义 PyTorch 模块 `DKTModel`/`DKT`、`data.py`、`predict.py`）、`services/`（`prediction_service.py`、`recommendation.py`）、`views/` 包（`pages.py`、`api.py`）、`models.py`/`dkt_utils.py`/`recommendation_utils.py`（兼容 shim）、`management/commands/`（`train_dkt`、`test_dkt_prediction`、`create_test_data`）、`trained_models/dkt_model.pth`、`templates/dktModule/` | 页面 3 条 + API 1 条；无数据库表 |
| `tests/` | 项目级测试包（URL 规范、越权、迁移健康度、P1 加固、命名与架构守护、装饰器契约；共 7 个测试模块 / 57 个测试方法） | `test_url_convention.py`、`test_authorization.py`、`test_migrations.py`、`test_p1_hardening.py`、`test_module_naming.py`、`test_architecture.py`、`test_decorators.py` | — |
| 根目录共享文件 | 示例配置、启动脚本、依赖清单、静态页面；上传兼容 shim | 根 `file_uploads.py`（兼容 shim，仅 re-export `coreModule/uploads.py`；上传校验实现：`save_image`、5MB 上限、扩展名白名单、UUID 命名）、`config.example.py`、`deploy.py`、`start.bat`、`start.sh`、`runserver.bat`、`deploy.bat`、`deploy.sh`、`requirements*.txt`、`static/homework/index.html` | — |

`dktModule` 虽然注册在 `INSTALLED_APPS`，但不含任何 Django ORM 模型，`tests/test_migrations.py` 也把它排除在「有模型必须有迁移」检查之外。

> 模块化重构后的结构（目录命名、`views`/`services`/`selectors` 分层、`coreModule` 共享内核、兼容 shim）见 [DOC-10](./10-modularization.md)；本表已按重构后结构同步（职责划分与基线一致，文件组织以重构后代码为准）。

### 4.2 模块依赖关系

**路由层依赖：** 项目主路由 `include` 6 个 App 的页面 `urls.py` 与 `apiModule/v1/urls.py`；`apiModule/v1/urls.py` 再 `include` 6 个 App 的 `api_urls.py`。`questionManageModule/api_urls.py` 的 `questions/meta/` 在基线复用 `assignmentAndClassModule.views.problem_meta_data`，是唯一跨 App 挂载视图的路由；重构后 `assignmentAndClassModule/views/meta.py` 已删除，`problem_meta_data` 由 `questionManageModule/views/meta_views.py` 提供并由 `questionManageModule/api_urls.py` 路由（见 [DOC-10](./10-modularization.md)）。

**Python 导入层依赖（按实际 import 归纳）：**

> 以下以基线 `d315997` 的导入依赖为底，逐项标注重构后变化；完整的分层与降级规则见 [DOC-10](./10-modularization.md) 第 7 节。

- `userManageModule/views.py` 顶层导入 `questionManageModule.models.Subject`（重构后 `userManageModule/views/user_views.py` 改为函数内导入）。
- `questionManageModule/models.py` 顶层导入 `userManageModule.models.User`；基线 `questionManageModule/views.py` 顶层导入 `userManageModule.decorators`、`file_uploads`、`numpy`，并顶层导入 `dktModule.recommendation_utils`（其顶层导入 `torch`）。重构后：顶层不再导入 `torch`/`numpy`/`dktModule`；`numpy` 移入 `services/random_question_service.py` 函数内，`get_user_mastery_probabilities` 改为函数内延迟导入，上传统一 `coreModule.uploads`，由 `tests/test_architecture.py` 守护（见 DOC-10）。
- `assignmentAndClassModule` 顶层依赖 `questionManageModule.models`、`gradingModule.models.Submission`、`userManageModule.models`、`userManageModule.decorators`，基线并从 `gradingModule.views` 导入 `logger`（重构后已移除该导入，各模块使用 `logging.getLogger(__name__)`）。
- `gradingModule/tasks.py` 顶层导入 `assignmentAndClassModule.models`（重构后该导入位于 `services/grading_pipeline.py`，`tasks.py` 仅保留 Celery 薄入口与兼容 re-export）；`gradingModule/views.py` 在函数内延迟导入 `assignmentAndClassModule.models` 以规避循环依赖；`gradingModule/models.py` 依赖 `questionManageModule.models.Problem` 与 `userManageModule.models.User`。
- `gradingModule/tasks.py` 对 `gradingModule.analysis_logic.MasteryService` 与 `bktModule.services.BKTService` 使用 `try/except ImportError` 降级（置 `None` 并记 warning；重构后该降级位于 `services/grading_pipeline.py` 的函数内惰性导入，语义不变）。
- `bktModule` 顶层依赖 `userManageModule.models`、`questionManageModule.models`、`gradingModule.models`（重构后位于 `services/` 包与 `data_migration.py`），部分查询在函数内延迟导入。
- `dktModule` 顶层依赖 `userManageModule.models`、`questionManageModule.models`、`gradingModule.models` 与 `torch`/`numpy`；重构后仅 `dktModule/ml/network.py` 在顶层 `import torch`，`models.py`/`dkt_utils.py`/`recommendation_utils.py` 变为惰性/兼容 shim。
- 项目包 `IntelligentHomeworkGradingSystem/views.py` 顶层导入 4 个 App 的模型；`urls.py` 顶层导入 `assignmentAndClassModule.views.student_homework`。

下图按依赖方向绘制，虚线表示带 `try/except` 的可选依赖，点线表示硬依赖但无降级保护的跨模块耦合。

```mermaid
flowchart LR
  subgraph entry["入口"]
    WEB["页面路由 / 模板"]
    API["apiModule/v1/urls.py"]
  end

  subgraph apps["业务 App"]
    USER["userManageModule"]
    Q["questionManageModule"]
    ASN["assignmentAndClassModule"]
    GRD["gradingModule"]
    BKT["bktModule"]
    DKT["dktModule"]
  end

  subgraph external["外部依赖"]
    TORCH["torch / numpy"]
    VLM["openai SDK → DashScope VLM"]
    CELERY["Celery"]
  end

  WEB --> USER
  WEB --> Q
  WEB --> ASN
  WEB --> GRD
  WEB --> BKT
  WEB --> DKT
  API --> USER
  API --> Q
  API --> ASN
  API --> GRD
  API --> BKT
  API --> DKT

  USER -->|"Subject"| Q
  Q -->|"User / 装饰器 / 上传"| USER
  Q -.->|"wx_get_student_stats 延迟导入"| GRD
  Q -->|"重构前 api_urls 复用 problem_meta_data"| ASN
  ASN -->|"Problem / 题目模型"| Q
  ASN -->|"Submission"| GRD
  ASN -->|"User / 装饰器"| USER
  GRD -->|"Problem / StudentMastery"| Q
  GRD -->|"AssignmentStatus / Assignment"| ASN
  GRD -->|"User / 装饰器"| USER
  GRD -.->|"try/except ImportError"| BKT
  BKT -->|"User / KnowledgePoint / Submission"| USER
  BKT -->|"KnowledgePoint"| Q
  BKT -->|"Submission"| GRD
  DKT -->|"User / Problem / Submission"| USER
  DKT -->|"Problem / KnowledgePoint"| Q
  DKT -->|"Submission"| GRD
  Q -.->|"函数内延迟导入 recommendation_utils（重构后）"| DKT
  Q -.->|"函数内 import numpy"| TORCH
  DKT --> TORCH
  GRD --> CELERY
  GRD --> VLM
```

### 4.3 技术栈与版本清单

以 `requirements.txt`、`settings.py`、`deploy.py`、`README.md` 与实际 import 为准逐项核实（`requirements.txt` 为 UTF-8，共 61 个包声明）。

| 类别 | 组件 | 版本 | 依据与说明 |
| --- | --- | --- | --- |
| 运行时 | Python | 3.10 – 3.11 | `deploy.py::check_python` 要求 ≥3.10 且拒绝 ≥3.12（按 3.10/3.11 验证口径提示）；`settings.py` 已移除 `distutils` 导入；README 要求 3.10/3.11 |
| Web 框架 | Django | 4.2.21 | `requirements.txt`；`settings.py` 文件头注明 4.2.21 |
| API 框架 | djangorestframework | 3.15.2 | `requirements.txt`；提供 `@api_view`、`Response`、`UpdateAPIView` |
| JWT | djangorestframework-simplejwt | 5.3.1（`PyJWT` 2.9.0） | `settings.py::SIMPLE_JWT`、`userManageModule/decorators.py` |
| 数据库 | MySQL | 5.7+ / 8.x | 库名 `ihgs`；README 要求 `utf8mb4`；实际版本不在仓库内声明 |
| DB 驱动 | PyMySQL | 1.1.1 | `settings.py` 调用 `pymysql.install_as_MySQLdb()` 伪装为 MySQLdb |
| 异步任务 | Celery | 5.5.3 | `kombu` 5.5.4、`billiard` 4.2.1、`vine` 5.1.0、`amqp` 5.3.1 |
| 缓存 / 队列客户端 | redis | 6.1.1 | `settings.py::CACHES` 使用 `RedisCache`；`cache_utils.py` 直连 Redis |
| Redis 服务 | Redis | 6.x（README / PROJECT_MEMORY） | 端口 6380；`db0` 给 Celery，`db1` 给 Django Cache |
| 大模型 | openai | 2.0.0 | `gradingModule/tasks.py::grade_submission_with_ai`，`base_url` 为 DashScope 兼容模式，模型 `qwen-vl-plus`，`response_format=json_object`，`timeout=120` |
| 数值计算 | numpy | 2.2.6 | `requirements.txt` 末尾声明；重构前 `questionManageModule/views.py` 顶层 `import numpy`，重构后移入 `services/random_question_service.py` 函数内 |
| 深度学习 | torch | 2.14.1 | `requirements.txt` 末尾声明；重构后仅 `dktModule/ml/network.py` 顶层 `import torch`，`questionManageModule` 经 `services/random_question_service.py` 函数内延迟导入 `recommendation_utils`（见 DOC-10）；`requirements_py3.10.txt` / `requirements_py3.8.txt` 未包含 |
| 图像处理 | pillow | 10.4.0 | `ImageField` 支持；`deploy.py` 检查 `PIL` |
| HTTP 客户端 | requests / httpx | 2.32.4 / 0.28.1 | 微信登录用 `requests`；`httpx` 为 `openai` 依赖链 |
| 时序/装饰 | python-dateutil 2.9.0.post0、pytz 2025.2、tzdata 2025.2 | 见左 | 时区/时间处理 |
| 前端 | Django Templates + Bootstrap | 无构建链 | 本地 Bootstrap 3 位于 `userManageModule/static/plugins/bootstrap/`；`static/homework/index.html` 使用 CDN（Bootstrap 5.3.3、Font Awesome 6.5.1） |
| 导入导出 | django-import-export | 4.1.1 | 已声明，仓库代码未 `import import_export`；批量导入实际由 `questionManageModule/views.py` 与 `import_questions` 命令实现 |
| OCR | pytesseract | 0.3.13 | 已声明，仓库代码未使用，主链路未接入 |
| 监控/工具 | flower 2.0.1、prometheus_client 0.21.1、humanize 4.10.0、tqdm 4.67.1 | 见左 | 已声明；`deploy.py` 未启动 flower，仓库无 flower 配置 |
| 生产 WSGI | gunicorn | 未声明 | `deploy.py prod` 运行时 `import gunicorn` 检查，缺失即中止 |
| 缓存组件 | pybloom-live | 未声明 | 代码已不使用（活跃题目索引用 Redis SET）；重构后 `deploy.py::REQUIRED_MODULES` 已移除 `pybloom_live` 检查（改为检查 numpy/torch） |

依赖文件现状：

- `requirements.txt`：UTF-8，包含 `Django==4.2.21`、`celery==5.5.3`、`openai==2.0.0`，末尾追加 `numpy==2.2.6`、`torch==2.14.1`；**不含** `pybloom-live` 与 `gunicorn`。
- `requirements_py3.10.txt`、`requirements_py3.8.txt`：均为历史快照，内容彼此一致，**不含** `numpy`、`torch`、`pybloom-live`、`gunicorn`。
- README 已同步更新（现说明 Python 3.10/3.11、`requirements.txt` 已含 torch/numpy）；「依赖清单缺 torch / numpy」的旧描述已过期。
- `deploy.bat` / `deploy.sh` 建新虚拟环境时安装的是 `requirements_py3.10.txt`，因此仍会缺 `torch`/`numpy`。

### 4.4 运行时配置

配置来源为 `IntelligentHomeworkGradingSystem/settings.py` 与仓库根目录的 `config.py`（被 `.gitignore` 排除，新环境必须由 `config.example.py` 复制后填写）。下表只列配置项名与生效行为，不写任何密钥值。

| 配置项 | 现状 | 说明 |
| --- | --- | --- |
| `BASE_DIR` | `Path(__file__).resolve().parent.parent` | 项目根目录 |
| `SECRET_KEY` | 读取顺序：环境变量 `DJANGO_SECRET_KEY` → `config.SECRET_KEY`（`getattr`，缺省空串）→ 以 `django-insecure` 开头的开发兜底值 | 仓库不再硬编码生产密钥；`deploy.py::check_security_settings` 对兜底值告警 |
| `DEBUG` | 环境变量 `DJANGO_DEBUG`，缺省 `true` | 值为 `1/true/yes/on`（不区分大小写）视为开启；生产必须设为 `false` |
| `AUTH_USER_MODEL` | `'userManageModule.User'` | 实际表名 `userManageModule_user` |
| `ALLOWED_HOSTS` | 环境变量 `DJANGO_ALLOWED_HOSTS`（逗号分隔），缺省包含 `127.0.0.1`、`localhost` 与两个历史公网地址 | 换域名/隧道地址必须同步维护 |
| `DATABASES` | `ENGINE='django.db.backends.mysql'`、`NAME='ihgs'`、`USER='root'`、`HOST='localhost'`、`PORT='3306'`、`PASSWORD=config.DATABASES_PASSWORD` | 密码只来自 `config.py` |
| `INSTALLED_APPS` | 6 个 Django 内置应用 + 6 个业务 App（均用 `apps.py` 的 `*Config` 类注册）+ `rest_framework` + `rest_framework_simplejwt` | 新增 App 必须在此注册 |
| `MIDDLEWARE` | Django 默认 7 项（Security、Session、Common、Csrf、Authentication、Messages、XFrameOptions） | 无自定义中间件 |
| `ROOT_URLCONF` | `'IntelligentHomeworkGradingSystem.urls'` | — |
| `WSGI_APPLICATION` | `'IntelligentHomeworkGradingSystem.wsgi.application'` | `asgi.py` 存在但启动脚本只用 WSGI |
| `TEMPLATES` | `DjangoTemplates`，`DIRS=[BASE_DIR/IntelligentHomeworkGradingSystem/templates]`，`APP_DIRS=True` | 项目级模板与各 App `templates/` 并存 |
| `LOGIN_URL` | `'/user/login/'` | 未配置时 `@login_required` 会跳到不存在的 `/accounts/login/` |
| `LANGUAGE_CODE` / `TIME_ZONE` / `USE_I18N` / `USE_TZ` | `'en-us'` / `'Asia/Shanghai'` / `True` / `True` | 界面文案为中文但 `LANGUAGE_CODE` 仍为英文；库内存 UTC |
| `CACHES` | `default`：`BACKEND='django.core.cache.backends.redis.RedisCache'`、`LOCATION='redis://localhost:6380/1'`、`TIMEOUT=300` | 与 Celery 的 `db0` 隔离；`cache_utils.py` 复用该 `LOCATION` 直连 Redis |
| `CELERY_BROKER_URL` | `'redis://localhost:6380/0'` | Celery broker |
| `CELERY_RESULT_BACKEND` | `'redis://localhost:6380/0'` | Celery 结果后端，与 broker 同库 |
| `CELERY_ACCEPT_CONTENT` / `CELERY_TASK_SERIALIZER` / `CELERY_RESULT_SERIALIZER` | `['json']` / `'json'` / `'json'` | — |
| `CELERY_TIMEZONE` | `'Asia/Shanghai'` | Celery 入口在 `IntelligentHomeworkGradingSystem/celery.py`（`config_from_object('django.conf:settings', namespace='CELERY')`、`autodiscover_tasks()`） |
| `SIMPLE_JWT` | `ACCESS_TOKEN_LIFETIME=7 天`、`REFRESH_TOKEN_LIFETIME=15 天`、`ROTATE_REFRESH_TOKENS=False`、`BLACKLIST_AFTER_ROTATION=True`、`ALGORITHM='HS256'`、`SIGNING_KEY=SECRET_KEY`、`AUTH_HEADER_TYPES=('Bearer',)`、`USER_ID_FIELD='id'`、`USER_ID_CLAIM='user_id'`、`AUTH_TOKEN_CLASSES` 为 `AccessToken`、`TOKEN_TYPE_CLAIM='token_type'` | 未启用黑名单应用（`rest_framework_simplejwt.token_blacklist` 未在 `INSTALLED_APPS`） |
| `REST_FRAMEWORK` | `DEFAULT_PARSER_CLASSES`：`JSONParser`、`FormParser`、`MultiPartParser`；`DEFAULT_AUTHENTICATION_CLASSES`：`JWTAuthentication`、`SessionAuthentication` | 仅影响 DRF 视图；大量接口是普通 Django 视图，走 `jwt_login_required` |
| `STATIC_URL` / `STATICFILES_DIRS` / `STATIC_ROOT` | `'/static/'` / `[BASE_DIR/'static']` / `BASE_DIR/'staticfiles'` | App 内 `static/` 由 `APP_DIRS` 的静态文件查找器收集 |
| `MEDIA_URL` / `MEDIA_ROOT` | `'/media/'` / `BASE_DIR/'media'` | `DEBUG=True` 时由 `IntelligentHomeworkGradingSystem/urls.py` 追加 `static()` 路由提供访问 |
| `DATA_UPLOAD_MAX_NUMBER_FIELDS` | `10000` | 放宽表单字段数上限 |
| `LOGGING` | root：`console` + `RotatingFileHandler`（`logs/app.log`，UTF-8，10MB 滚动，保留 5 份），级别 `INFO` | `LOGS_DIR = BASE_DIR/'logs'` 在导入时自动 `mkdir` |
| `SERVER_BASE_URL` | 指向公网部署地址的 HTTP 基地址（含端口 8000） | `gradingModule/tasks.py::build_image_payload` 用它拼接图片 URL；换域名必须同步 |
| `CSRF_TRUSTED_ORIGINS` | 包含 `nyat.app` 通配子域（HTTP/HTTPS）、一个具体子域、一个公网 IP、`http://localhost:8000`、`http://127.0.0.1:8000`、一个带端口的 HTTPS 地址 | 手工维护；隧道/IP 变化必须同步 |
| `DEFAULT_AUTO_FIELD` | `'django.db.models.BigAutoField'` | — |
| `WECHAT_APPID` / `WECHAT_SECRET` / `OPENROUTER_API_KEY` | 直接取自 `config.py` 同名属性 | 无环境变量覆盖；缺键会在导入 `settings.py` 时抛 `AttributeError` |

`config.py` 配置项名（仅列名称，不写值）：

| 配置项名 | 必需性 | 使用位置 |
| --- | --- | --- |
| `DATABASES_PASSWORD` | 必需 | `settings.py::DATABASES['default']['PASSWORD']` |
| `OPENROUTER_API_KEY` | 必需 | `settings.py::OPENROUTER_API_KEY`，供 VLM 调用；变量名为历史命名，实际服务为阿里云百炼 |
| `WECHAT_APPID` | 必需 | `settings.py::WECHAT_APPID`，微信登录 |
| `WECHAT_SECRET` | 必需 | `settings.py::WECHAT_SECRET`，微信登录 |
| `SECRET_KEY` | 可选 | `settings.py` 通过 `getattr(config, 'SECRET_KEY', '')` 读取；经 `DJANGO_SECRET_KEY` 环境变量可优先覆盖 |
| `DOMAIN_ID` | 未被读取 | 仅出现在 `config.example.py` |
| `DOMAIN_NAME` | 未被读取 | 仅出现在 `config.example.py` |

`config.example.py` 含全部配置项的占位模板；`deploy.py::check_config` 只检查 `config.py` 是否存在，不校验键是否齐全。

### 4.5 启动与部署

#### 4.5.1 `deploy.py`

跨平台入口，一律用 `sys.executable` 启动子进程（不写死 `.venv`），子进程由 `Supervisor` 托管：任一子进程退出则停止其余服务，`Ctrl+C` 触发 `terminate()` 并在 8 秒后 `kill()`。

| 子命令 | 行为 |
| --- | --- |
| `check` | 依次检查：Python 版本（3.10/3.11，<3.10 或 ≥3.12 拒绝）、核心依赖 import（django/drf/simplejwt/pymysql/celery/redis/openai/PIL/numpy/torch，已无 `pybloom_live`）、`config.py` 是否存在、MySQL 连通性（走 Django 连接层）、安全配置告警（`DEBUG`、兜底 `SECRET_KEY`）、Redis 6380 端口、`makemigrations --check --dry-run`（仅告警）、`manage.py check`。前三项任一失败即中止 |
| `migrate` | 前置检查 Python/依赖/config/MySQL 后执行 `manage.py migrate --noinput` |
| `dev` | 前置检查 → 未运行时拉起 `redis-server --port 6380 --save '' --appendonly no`（需 PATH 中有 `redis-server`）→ 默认执行迁移（`--skip-migrate` 跳过）→ 启动 Celery（`--no-celery` 跳过）→ 启动 `manage.py runserver 127.0.0.1:8000`（`--host`/`--port` 可改）。默认附加 `--noreload`，`--reload` 可开启自动重载 |
| `prod` | 前置检查 → 检查 `gunicorn` 可导入 → 拉起 Redis（同上）→ 迁移 → `collectstatic --noinput`（失败仅告警）→ 启动 Celery → `gunicorn IntelligentHomeworkGradingSystem.wsgi:application -b 0.0.0.0:<port> -w <workers> --timeout 120`（默认 port 8000、workers 3）。脚本提示静态文件需由 Nginx 转发 `/static/` 与 `/media/` |

Celery 启动命令为 `python -m celery -A IntelligentHomeworkGradingSystem worker -l info`，在 Windows 上自动追加 `--pool=solo`。

#### 4.5.2 外层脚本与旧脚本

| 脚本 | 实际行为 |
| --- | --- |
| `start.bat` | ASCII-only（注释说明中文在 UTF-8 下会破坏 cmd 解析）。按顺序探测可 `import django` 的解释器：环境变量 `IHGS_PYTHON` → 项目 `.venv` → 已激活的 `CONDA_PREFIX` → 具名 conda 环境 `IntelligentHomeworkGradingSystem`（解析其 `sys.executable`）→ `py -3.10` → PATH 上的 `python`；找到后调用 `deploy.py` 并透传参数；双击（无参数）结束时暂停 |
| `start.sh` | 切到脚本目录；优先 `.venv/bin/python`，否则 `python3`；`exec "$PY" deploy.py dev "$@"` |
| `runserver.bat` | 旧脚本：要求项目根存在 `.venv\Scripts\activate.bat`，否则报错退出；开 3 个 `cmd` 窗口分别启动 `redis-server --port 6380`、`celery -A IntelligentHomeworkGradingSystem worker -l info --pool=solo`、`python manage.py runserver` |
| `deploy.bat` / `deploy.sh` | 旧脚本：要求系统 Python ≥3.10（无上限检查）；`.venv` 不存在则创建，新建时 `pip install -r requirements_py3.10.txt`；执行 `makemigrations` + `migrate`；交互式询问是否 `createsuperuser`；再以独立窗口/终端启动 Redis 6380、Celery（`--pool=solo`）与 `runserver` |
| README 手动方式 | `redis-server --port 6380` → `python manage.py migrate` → `celery -A IntelligentHomeworkGradingSystem worker -l info --pool=solo`（Windows 需要）→ `python manage.py runserver`；访问 `http://127.0.0.1:8000`，接口统一在 `/api/v1/` 下 |

#### 4.5.3 静态文件与媒体文件

- **静态文件**：开发模式由 Django 静态文件查找器从 `STATICFILES_DIRS`（根 `static/`）与各 App 的 `static/` 目录（如 `userManageModule/static/plugins/bootstrap/`）直接提供；`deploy.py prod` 会执行 `collectstatic` 输出到 `staticfiles/`，仓库内**没有** Nginx 配置或容器编排文件，生产静态文件托管未在本仓库验证。
- **媒体文件**：`MEDIA_ROOT=BASE_DIR/'media'`，使用 Django 默认文件存储本地落盘；`DEBUG=True` 时 `/media/` 由 `urls.py` 的 `static()` 路由直接提供。**提交图片不走静态目录**，而是由 `gradingModule/views/media.py::serve_submission_image` 在 `/api/v1/submissions/<id>/image/` 上读取文件流返回（该视图当前无认证装饰器，见第 7、8 节）。
- 上传校验集中在 `coreModule/uploads.py::save_image`（5MB 上限、扩展名 `jpg/jpeg/png/gif/webp/bmp`、UUID 文件名），被头像上传与题库图片上传复用；根 `file_uploads.py` 保留为兼容 shim（re-export `coreModule.uploads`）。

#### 4.5.4 部署拓扑图

下图描述典型运行拓扑：单机部署，Django 进程、Celery Worker、Redis、MySQL 与本地媒体目录同机，公网访问经域名或隧道转发。

```mermaid
flowchart TD
  CLIENT["浏览器（Session） / 微信小程序（JWT）"] --> EDGE["公网域名或隧道（ALLOWED_HOSTS 与 CSRF_TRUSTED_ORIGINS 手工维护）"]
  EDGE --> DJANGO["Django 进程：dev 为 deploy.py → runserver（默认 --noreload）；prod 为 gunicorn（默认 3 workers，timeout 120）"]
  DJANGO --> MYSQL["MySQL：库 ihgs（utf8mb4）"]
  DJANGO --> REDIS["Redis：localhost:6380"]
  REDIS --> DB0["db0：Celery broker / result"]
  REDIS --> DB1["db1：Django Cache 与活跃题目索引"]
  DB0 --> WORKER["Celery Worker：process_and_grade_submission（Windows 使用 --pool=solo）"]
  WORKER --> MYSQL
  WORKER --> MEDIA["本地磁盘 media/（MEDIA_ROOT）"]
  WORKER -->|"评分请求"| VLM["阿里云百炼 VLM：qwen-vl-plus（DashScope 兼容模式）"]
  VLM -.->|"仅公网可达时拉取图片 URL"| IMG["GET /api/v1/submissions/{id}/image/"]
  IMG --> DJANGO
  DJANGO --> MEDIA
  DJANGO --> LOG["logs/app.log（RotatingFileHandler，10MB × 5）"]
  DJANGO --> STATIC["开发：static/ 与各 App static/；生产：collectstatic → staticfiles/（Nginx 期望，仓库未提供配置）"]
  OFFLINE["离线管理命令：import_questions、train_dkt、test_dkt_prediction、create_test_data"] --> MYSQL
  OFFLINE --> PTH["dktModule/trained_models/dkt_model.pth"]
```

### 4.6 横切约定

#### 4.6.1 双认证

- **Session 通道**：网页端登录 `userManageModule/views/auth_views.py::login_view` 使用 Django `AuthenticationForm` + `login()`；未登录访问页面由 `@login_required` 跳转 `LOGIN_URL='/user/login/'` 或视图内 `redirect('user:login')`。教师账号注册后 `is_active=False`，需管理员在 `/user/teachers/pending/` 审核通过后才能登录与通过 JWT 校验。
- **JWT 通道**：`/api/v1/auth/token/`（`TokenObtainPairView`）与 `/api/v1/auth/token/refresh/`（`TokenRefreshView`）签发/刷新；微信登录 `/api/v1/auth/wechat/` 在 `wx_login` 内用 `RefreshToken.for_user(user)` 直接签发 Access 7 天 / Refresh 15 天令牌。
- **接口鉴权实现**：绝大多数 `/api/v1/` 视图是普通 Django 函数视图，靠 `userManageModule/decorators.py::jwt_login_required` 手工解析 `Authorization: Bearer`（`AccessToken(token)` → `user_id` → `User.objects.get`），校验 `is_active` 后把 `request.user` 赋值为业务用户对象。该装饰器返回 JSON 错误码：`401`（缺头/格式错/空令牌）、`40101`（过期）、`40102`（无效）、`40103`（用户不存在）、`40104`（账号未审核）、`500`（其他异常）。
- **DRF 认证**：`REST_FRAMEWORK` 默认认证类为 `JWTAuthentication` + `SessionAuthentication`，仅 `/api/v1/auth/token*`、`/api/v1/users/me/`（`UserProfileUpdateView`，`permission_classes=[IsAuthenticated]`）等 DRF 视图直接使用；`@api_view` 视图若再叠加 `jwt_login_required`（如 BKT 模块），两套机制会同时存在。
- **约定**：新增页面路由用 Session 装饰器；新增 JSON 接口挂 `/api/v1/` 并用 `jwt_login_required` 或 DRF 认证，不得信任请求体中的 `userId`（提交接口已改为以 `request.user` 为准，见 `tests/test_authorization.py`）。

#### 4.6.2 角色模型 `user_attribute`

- 角色不使用 Django 权限体系，统一用 `User.user_attribute` 整型枚举：`0` 未定义、`1` 学生、`2` 老师、`3` 管理员、`4` 超级管理员（`userManageModule/models.py`）。
- 判定约定：`>= 2` 视为教师及以上，`>= 3` 视为管理员，`== 1` 视为学生；多处视图直接写数值比较。
- 学生可见题目边界由 `Subject.authorized_students` 的反向关系 `User.authorized_subjects` 控制，而不是班级关系；题目详情接口在**缓存命中后仍复查科目权限**（`questionManageModule/views/wx_views.py::wx_get_question_by_id`），这是刻意设计。
- 角色相关细节（注册、审核、班级成员、微信登录）见 [DOC-03](./03-user-and-auth.md)。
- 业务规则：
  - **BR-01-01** 新增 JSON 接口必须注册在 `/api/v1/` 下并使用 `*_api` 命名空间；页面路由必须注册在页面命名空间。
  - **BR-01-02** 权限判断必须基于 `request.user.user_attribute` 与对象归属校验，不得信任客户端传入的用户 ID。

#### 4.6.3 AI 批改异步化

- 请求线程只负责：校验参数与作业存在性 → 在 `transaction.atomic()` 内创建 `Submission(status=STATUS_PENDING)` 并按需 `get_or_create`/更新 `AssignmentStatus` → 调用 `process_and_grade_submission.delay(submission_id=...)` 投递任务 → 立即返回 JSON（轮询 `GET /api/v1/submissions/<id>/` 取结果）。
- Worker 执行 `gradingModule/services/grading_pipeline.py::run_grading`（`gradingModule/tasks.py` 以 `_run_grading` re-export 兼容旧名）：先把状态推进为 `STATUS_GRADING`；选择题走文本比较，主观题调用 `grade_submission_with_ai`（构造 prompt + 图片参数 → `openai.OpenAI(base_url=DashScope 兼容地址)` 请求 `qwen-vl-plus` → 解析 `{score, justification}`）；成功写回 `STATUS_GRADED`，失败写 `STATUS_RUNTIME_ERROR`。
- 批改成功后：`MasteryService.update_mastery_after_grading` 重算 `StudentMastery`（1.0–5.0 分制）；`BKTService.process_learning_event` 为每个关联知识点写 `LearningTrace` 并更新 `BKTStudentState`。对错由 `Submission.is_correct`（`score / problem.points >= CORRECT_RATIO_THRESHOLD = 0.6`）派生，不占用状态位。
- 图片参数：`build_image_payload` 在 `SERVER_BASE_URL` 指向的主机为回环/私有/链路本地/`.local` 域名时改用 base64 data URL 内联，公网可达时传 URL；无法取得图片返回 `None`，任务标记 `STATUS_RUNTIME_ERROR`。
- 任务包装 `process_and_grade_submission` 捕获未预期异常，把仍处于非终态的提交置为 `STATUS_RUNTIME_ERROR` 后重新抛出；当前**没有幂等或去重保护**（重批会重复追加 `LearningTrace`）。
- 业务规则：**BR-01-03** AI 批改必须在 Celery Worker 中执行，请求线程不得同步调用视觉大模型。

#### 4.6.4 题目详情缓存（概要）

实现集中在 `questionManageModule/cache_utils.py`，摘要如下，完整规则见 [DOC-04](./04-question-bank.md)：

- **穿透**：活跃题目 id 集合存于 Redis SET `question:active_ids`，由 `rebuild_question_index()` 全量重建；`question_may_exist(pid)` 先查集合，集合不存在时自愈重建一次；Redis 不可用或非 Redis 缓存后端时退化为直查 `Problem` 表，避免误判。
- **击穿**：`get_cached(key, base_ttl, loader)` 使用 `cache.add(key + ':lock', '1', timeout=5)` 做单飞占锁，抢不到锁等待 50ms 后重读一次，`finally` 释放锁。
- **雪崩**：`_rand_ttl()` 在基础 TTL 上做 ±20% 随机抖动。
- 缓存键 `question:detail:{id}`，基础 TTL 300s；`delete_question_detail_cache(id)` 用于失效。
- 写路径：题库创建/删除/批量上下架调用 `rebuild_question_index()`；更新/删除调用 `delete_question_detail_cache()`。注意 `questionManageModule/admin.py` 为空，绕过视图直接改库不会触发重建。
- 其他缓存使用：BKT 画像刷新限流使用缓存键 `bkt_refresh_limit_{user_id}_{student_id}`，`timeout=1800`（`bktModule/views/pages.py`）。
- 业务规则：**BR-01-04** 题目详情读取必须经过缓存与活跃题目索引；任何改变题目可见性或内容的写路径必须同步清缓存并重建索引。

#### 4.6.5 软删除

- `Problem.is_active`（默认 `True`）是题目上下架标记；小程序侧的随机/搜索/详情与重做资格查询均带 `is_active=True` 过滤（后台 `question_list` 仍列出全部题目），`question_batch_action` 的 `disable`/`enable` 通过批量 `update(is_active=...)` 实现软删除。
- 存在例外：`question_delete` 执行物理删除 `question.delete()`。`Assignment.problem` 为 `PROTECT`（已布置为作业的题目阻止删除），`Submission.problem` 为 `CASCADE`（物理删题会级联删除提交记录）；删除模板未对 `ProtectedError` 做捕获。历史 `Submission` 依赖 `Problem`，重构时应优先沿用 `is_active=False` 下架语义。

#### 4.6.6 时区与编码

- `USE_TZ=True`、`TIME_ZONE='Asia/Shanghai'`、`CELERY_TIMEZONE='Asia/Shanghai'`；数据库存 UTC，展示层应转本地时间；`IntelligentHomeworkGradingSystem/views.py` 使用 `timezone.now()`、`timezone.localdate()`、`timezone.localtime()`。
- 多数源码/模板为 UTF-8；`settings.py` 日志文件显式 `encoding='utf-8'`；`start.bat` 明确要求 ASCII-only，`deploy.bat`/`deploy.sh`/`runserver.bat` 使用 `chcp 65001`。
- 现状缺口：部分 JSON 响应直接对 aware UTC 时间调用 `strftime`（如 `gradingModule/services/submission_service.py` 的 `submitted_time`、`userManageModule/serializers.py` 的 `last_login_time`/`date_joined`），未调用 `timezone.localtime`；`LANGUAGE_CODE` 仍为 `'en-us'` 而界面为中文。重构时应统一（见 DOC-05、DOC-08 核对）。
- 时间展示规则：时间字段统一 `Asia/Shanghai`，接口时间格式与是否带时区标识由 DOC-08 统一约定。

#### 4.6.7 跨 App 导入与 try/except 降级

- **唯一显式降级点**：`gradingModule/tasks.py` 对 `MasteryService`（`gradingModule.analysis_logic`）与 `BKTService`（`bktModule.services`）使用 `try/except ImportError`，失败时置 `None` 并记 warning；重构后该降级位于 `gradingModule/services/grading_pipeline.py` 的函数内惰性导入（语义不变），批改流程以 `if MasteryService` / `if BKTService` 跳过，且每个知识点的 BKT 处理再包一层 `try/except Exception`。
- **项目首页降级**：`IntelligentHomeworkGradingSystem/views.py::_weak_knowledge_points` 在函数内延迟导入 `BKTStudentState` 并以 `except Exception` 吞掉异常，BKT 表缺失时首页仍可渲染。
- **缓存层降级**：`cache_utils.py::_redis` 连接失败或非 Redis 缓存后端时返回 `None`，题目存在性判断（`question_may_exist`）退化为直查 `Problem` 表；`get_cached` 的 Django Cache 读写不做降级，Redis 故障时异常向上抛出（`wx_get_question_by_id` 由外层 `try/except` 转 500）。
- **硬依赖（基线，重构后已部分解除）**：基线 `questionManageModule/views.py` 顶层导入 `dktModule.recommendation_utils`（继而导入 `torch`）与 `numpy`，任一缺失会导致题库模块导入失败；`assignmentAndClassModule/views.py` 从 `gradingModule.views` 导入 `logger`；`userManageModule/views.py` 顶层导入 `questionManageModule.models.Subject`；`questionManageModule/views.py::wx_get_student_stats` 在函数内延迟导入 `gradingModule.models.Submission`。重构后：`questionManageModule` 顶层不再导入 `torch`/`numpy`/`dktModule`（`numpy` 与 `get_user_mastery_probabilities` 移入 `services/random_question_service.py` 函数内），`assignmentAndClassModule` 不再从 `gradingModule.views` 导入 `logger`，`userManageModule` 的 `Subject` 改为函数内导入；由 `tests/test_architecture.py` 守护。PROJECT_MEMORY 中「跨 App import 均做 try/except 降级」的表述仍过于宽泛，实际只覆盖批改链路对掌握度/BKT 的可选依赖与首页 BKT 读取。
- 约定：新增跨 App 服务依赖时，若被依赖模块属于算法/分析类（易故障或重依赖），必须沿用 `try/except ImportError` + 空值检查的降级模式；其它跨 App 导入应优先走模型与接口，避免导入对方 `views`。

#### 4.6.8 状态机与状态常量

- `Submission.status` 只表示批改进度，取值为 `STATUS_PENDING`、`STATUS_GRADING`、`STATUS_GRADED`、`STATUS_COMPILE_ERROR`、`STATUS_RUNTIME_ERROR`，另有 `STATUS_IN_PROGRESS`、`STATUS_FAILED`、`STATUS_TERMINAL` 集合与 `LEGACY_STATUS_ALIASES`（`SUBMITTED`/`ACCEPTED`/`WRONG_ANSWER` 归一化）；新代码必须引用常量。
- `AssignmentStatus` 自迁移 `0007` 起没有 `status` 字段，未提交用常量 `AssignmentStatus.NOT_SUBMITTED='NOT_SUBMITTED'` 表示，该值不属于 `Submission.status` 取值域。状态机细节见 [DOC-05](./05-assignment-and-grading.md)。

#### 4.6.9 上传与文件约定

- 上传统一走 `coreModule/uploads.py::save_image(upload, subdir)`（根 `file_uploads.py` 为兼容 shim）：`upload is None`、超过 5MB、扩展名不在白名单时抛 `ValueError`，由调用方转换为 400；保存路径为 `<subdir>/<uuid4 hex><ext>`，使用 `default_storage.save`。
- 文件字段：`Submission.submitted_image`（`upload_to='submissions/'`，`default=None`）、`Assignment.attachment`（`upload_to='assignments/'`）、`ProblemAttachment.file`（`upload_to='problem_attachments/%Y/%m/%d/'`）。

### 4.7 异步任务与缓存概览

**异步任务（详见 DOC-05）：**

| 项 | 现状 |
| --- | --- |
| Celery 入口 | `IntelligentHomeworkGradingSystem/celery.py`：`CELERY_*` 配置来自 Django settings（`namespace='CELERY'`），`autodiscover_tasks()`；`__init__.py` 仅 `from .celery import app as celery_app` 并 `__all__ = ('celery_app',)`（不再另建同名实例） |
| 已注册任务 | `gradingModule/tasks.py::process_and_grade_submission`（`@shared_task`）与 `celery.py::debug_task`；无 `CELERY_BEAT_SCHEDULE`，无定时任务 |
| 投递点 | `gradingModule/views/` 包经 `services/submission_service.py`、`services/regrade_service.py` 投递：提交接口（POST `/api/v1/submissions/`）、单条重批（页面 `/grading/submissions/<id>/regrade/`）、批量重批（页面 `/grading/submissions/batch/`） |
| 结果后端 | Redis `db0`，但任务未读取 `AsyncResult`，状态推进完全依赖 `Submission.status` 字段 |
| 失败语义 | 任务内可预期失败写 `STATUS_RUNTIME_ERROR`；任务包装兜底未预期异常并重新抛出；无自动重试配置 |
| 管理命令 | 离线命令：`import_questions`（题库导入）、`train_dkt`、`test_dkt_prediction`、`create_test_data`（DKT），不走 Celery |

**缓存（详见 DOC-04）：**

| 键 / 机制 | 后端 | 用途与失效 |
| --- | --- | --- |
| `question:detail:{id}` | Django Cache（Redis `db1`） | 题目详情 JSON；基础 TTL 300s，±20% 抖动；`delete_question_detail_cache` 失效 |
| `question:detail:{id}:lock` | Django Cache（Redis `db1`） | 单飞锁，`cache.add` 占锁，超时 5s |
| `question:active_ids` | Redis `db1` 直连（`redis.Redis.from_url(settings.CACHES['default']['LOCATION'])`） | 活跃题目 id 集合；`rebuild_question_index()` 重建，键缺失时自愈；非 Redis 后端时退化查库 |
| `bkt_refresh_limit_{user_id}_{student_id}` | Django Cache | 学生刷新 BKT 画像的 30 分钟限流，`timeout=1800` |

Django Session 未配置自定义 `SESSION_ENGINE`，使用默认数据库会话表 `django_session`，不占用上述缓存。

## 5. 数据模型

数据表注册表以 [DOC-00 第 5 节](./00-document-standard.md) 为冻结依据，字段级字典以 [DOC-02](./02-data-model.md) 为准；本卷只给出核心表关系概览。`dktModule` 无 ORM 表，DKT 为 PyTorch 模型（`DKT` / `DKTModel`），其输入维度等于 `KnowledgePoint` 行数，权重文件为 `dktModule/trained_models/dkt_model.pth`。

下列关系图中的实体名与代码模型名一致（`TBL-001` ~ `TBL-021`）。

```mermaid
erDiagram
  User ||--o{ className : "created_by / homeroom_teacher"
  User }o--o{ className : "class_in (M2M-01)"
  className ||--o{ ClassTeacher : "class_obj"
  User ||--o{ ClassTeacher : "teacher"
  Subject ||--o{ KnowledgePoint : "subject"
  Subject }o--o{ User : "authorized_students (M2M-06)"
  KnowledgePoint ||--o{ KnowledgePoint : "parent"
  Subject ||--o{ Problem : "subject"
  ProblemType ||--o{ Problem : "problem_type (PROTECT)"
  ProblemContent ||--o{ Problem : "content (SET_NULL)"
  Answer ||--o{ Problem : "answer (SET_NULL)"
  ScoringPoint ||--o{ Problem : "scoringPoint (SET_NULL)"
  ProblemAttachment ||--o{ Problem : "attachment (SET_NULL)"
  Problem }o--o{ ProblemTag : "tags (M2M-04)"
  Problem }o--o{ KnowledgePoint : "knowledge_points (M2M-05)"
  User ||--o{ Problem : "creator (PROTECT)"
  User ||--o{ Submission : "student (CASCADE)"
  Problem ||--o{ Submission : "problem (CASCADE)"
  User ||--o{ StudentMastery : "student"
  KnowledgePoint ||--o{ StudentMastery : "knowledge_point"
  Assignment }o--o| Problem : "problem (可空, PROTECT)"
  User ||--o{ Assignment : "teacher"
  className ||--o{ Assignment : "target_class"
  Assignment ||--o{ AssignmentStatus : "assignment"
  User ||--o{ AssignmentStatus : "student"
  Submission |o--o{ AssignmentStatus : "submission (可空, 指向最近一次)"
  KnowledgePoint ||--o| BKTKnowledgeModel : "knowledge_point (OneToOne)"
  User ||--o{ LearningTrace : "student"
  KnowledgePoint ||--o{ LearningTrace : "knowledge_point"
  User ||--o{ BKTStudentState : "student"
  KnowledgePoint ||--o{ BKTStudentState : "knowledge_point"
  KnowledgePoint ||--o{ BKTClassAnalytics : "knowledge_point"
```

关键约束与关系要点（细节见 DOC-02 对应 TBL 小节）：

- `User` 继承 `AbstractUser`，`uid`（6 位字符串）、`openid` 唯一；`className.code` 唯一；`ClassTeacher` 有 `(class_obj, teacher, subject)` 唯一约束。
- `Problem` 关联 `ProblemContent`、`Answer`、`ScoringPoint`、`ProblemAttachment`（均为 `SET_NULL`，关系由 `Problem` 正向外键持有），`problem_type` 与 `subject`、`creator` 为 `PROTECT`；索引覆盖 `problem_type`、`subject`、`difficulty`。
- `StudentMastery` 唯一约束 `(student, knowledge_point)`，分制 1.0–5.0；`AssignmentStatus` 唯一约束 `(assignment, student)`（`uniq_assignmentstatus_assignment_student`），`submission` 可空并指向最近一次提交；无 `status` 字段。
- `bktModule` 五张表显式 `db_table`：`bkt_knowledge_model`、`bkt_learning_trace`、`bkt_student_state`、`bkt_class_analytics`、`bkt_migration_history`；`BKTStudentState` 唯一 `(student, knowledge_point)`；`BKTClassAnalytics` 唯一 `(class_identifier, class_type, knowledge_point)`（迁移 `bktModule/migrations/0002_alter_bktclassanalytics_unique_together.py` 补入 `class_type` 并清理重复行）。该 App 的 AppConfig `label` 保留历史值 `BKTModule`（历史迁移与 `django_migrations` 使用），目录名与 `name` 为 `bktModule`，见 [DOC-10](./10-modularization.md)。
- 基线 `MigrationHistory` 同时定义于 `bktModule/models.py` 与 `bktModule/migration_models.py`（同一 `db_table='bkt_migration_history'`），后者未被任何模块导入；重构后 `migration_models.py` 已删除，仅保留 `models.py` 定义。
- 自动中间表 `M2M-01`（`User.class_in`）与 `M2M-06`（`Subject.authorized_students`）分别见 DOC-02 附录与 DOC-03 / DOC-04。

## 6. 接口

系统路由分为两个命名空间，二者由 `IntelligentHomeworkGradingSystem/urls.py` 分流：

| 命名空间 | 聚合入口 | 命名空间名 | 路由条数 | 认证与风格 |
| --- | --- | --- | --- | --- |
| 页面 | 根路由直接分派 `/user/`、`/question/`、`/grading/`、`/assignment/`、`/bkt/`、`/dkt/`，以及 `/`、`/student/assignments/`、`/admin/` | `user`、`question`、`grading`、`assignment`、`bkt`、`dkt`（DKT 旧名 `dkt_app`，见 DOC-10）（Admin 无自定义命名空间） | 54 条业务页面路由（不含 Admin） | Session 认证为主，模板渲染 / `redirect` |
| 接口 | `apiModule/v1/urls.py`（6 个 App 的 `api_urls.py` 以空前缀聚合） | `user_api`、`question_api`、`grading_api`、`assignment_api`、`bkt_api`、`dkt_api` | 42 条 `/api/v1/` 路由 | `jwt_login_required` 为主，少数 DRF 视图走 `REST_FRAMEWORK` 认证；返回 JSON |

命名现状（以当前代码为准）：

- URL 规范化已按 `docs/URL_SPEC.md` 落地（其第 9 节「实施结果」记录了落地差异）：路径参数统一 `/<int:xxx>/` 或 `/<str:xxx>/`，无 `key=value`；全部业务路由带尾斜杠；路由名 snake_case；全限定名与完整路径均无重复；`/api/v1/` 下路由命名空间均以 `_api` 结尾。上述规则由 `tests/test_url_convention.py` 守护。`docs/URL_SPEC.md` 头部状态仍写「待执行」，属于文档滞后（实现已在基线代码中）。
- 例：`GET /api/v1/questions/<int:question_id>/`（`questionManageModule/views/wx_views.py::wx_get_question_by_id`，`@jwt_login_required`）；`POST /api/v1/submissions/` 与 `GET /api/v1/submissions/` 由 `gradingModule/views/api.py::submission_collection` 按 HTTP 方法分派到 `submissionprocess` / `showMySubmissions`（二者各自带 `@jwt_login_required`）。
- 路径参数例外：BKT 班级相关路由使用 `<str:class_id>`（`/bkt/classes/<str:class_id>/analytics/`、`/api/v1/classes/<str:class_id>/analytics/`），对应 `BKTClassAnalytics.class_identifier` 自由文本语义，不是整型主键。
- `me` 别名现状：仅 `GET /api/v1/students/me/stats/` 与 `GET /api/v1/students/me/assignments/` 为字面量路由；`/api/v1/users/me/`、`/api/v1/users/me/avatar/` 为字面量路由；BKT/DKT 的 `students/<int:student_id>/...` 未实现运行时 `me` 解析（URL_SPEC 4.9 节设想的 `<str:student_id>` + `me` 分支未落地）。
- 全量路由清单、请求/响应字段与错误码由 [DOC-08](./08-api-spec.md) 统一登记；本卷不列全量路由，也不自行分配 `API-*` 编号。
- 页面命名空间中的 JSON 例外：`/bkt/learning-events/` 与 `/bkt/maintenance/migrate/` 为 DRF `@api_view`，仍挂在 `/bkt/` 下；`/student/assignments/` 为页面但会向模板注入 JWT（`student_homework`）。

## 7. 权限、事务与异常

### 7.1 全局权限模型

- **角色层级**：`User.user_attribute` 0–4，`>=3` 管理员、`>=2` 教师、`==1` 学生；管理员可访问用户/班级/题库/作业/批改/BKT 的管理视图，教师可访问部分班级与作业视图（具体以各视图装饰器为准），学生通过 `/api/v1/` 访问个人数据。
- **装饰器**：页面路由用 `django.contrib.auth.decorators.login_required`（跳转 `LOGIN_URL`）与 `userManageModule/decorators.py` 提供的 `admin_required` / `student_required` / `teacher_required`；接口路由用同文件的 `jwt_login_required`。基线 `admin_required` 存在多份实现（`userManageModule/decorators.py`、`userManageModule/views.py`、`questionManageModule/views.py`、`gradingModule/views.py`、`userManageModule/class_views.py`），失败跳转目标不一致（`user:login`、`dashboard`、`question:problem_list` 等）；重构后已收敛为 `userManageModule/decorators.py` 唯一定义，通过 `on_denied` / `preserve_next` / `log_denial` 参数保持各模块既有行为（`tests/test_decorators.py`、`tests/test_architecture.py` 守护）。
- **对象级校验**（抽样核实）：`gradingModule/views/api.py::getASubmission` 对学生校验 `submission.student_id == user.id`；`assignmentAndClassModule/views/api_teacher.py::delete_assignment` 校验教师本人或管理员；`bktModule/views/` 学生只能看自己的 `student_id`，班级分析要求 `user_attribute >= 2`；题目详情在缓存命中后复查 `authorized_subjects`。
- **已知鉴权缺口**（基线现状，详见 DOC-05/DOC-06/DOC-08）：`GET /api/v1/submissions/<int:submission_id>/image/`（`serve_submission_image`）无认证装饰器；`GET /api/v1/students/<int:student_id>/mastery/`（`dktModule/views/api.py::get_student_mastery_view`）无认证装饰器；`POST /api/v1/learning-events/` 与 `POST /bkt/learning-events/`（`wx_process_learning_event`、`process_learning_event`）无认证装饰器；`/student/assignments/` 页面允许匿名渲染（已登录时注入 JWT）。
- 权限规则细节见 [DOC-03](./03-user-and-auth.md)，对象级权限与接口鉴权矩阵见 [DOC-08](./08-api-spec.md)。

### 7.2 事务边界要点

| 位置 | 事务范围 | 说明 |
| --- | --- | --- |
| `gradingModule/views/api.py::submissionprocess`（`services/submission_service.py`） | `Submission.objects.create` + `AssignmentStatus.get_or_create`/更新 | 同一事务，避免「有提交无作业状态」；提交成功后事务外 `.delay()` |
| `assignmentAndClassModule/views/api_teacher.py::push_assignment`、`batch_push_assignments`、`update_assignment`（`services/assignment_service.py`） | `@transaction.atomic` 装饰整个视图 | 创建/更新题目与作业的组合写操作 |
| `questionManageModule/services/problem_service.py::handle_problem_creation`、`views/problem_views.py::question_update` | `transaction.atomic()` | 题目、内容、答案、标签、知识点关联的组合写 |
| `bktModule/services/state.py::BKTService.process_learning_event` | `transaction.atomic()` | 单个学习事件内：建轨迹、更新学生状态、写前后概率 |
| `bktModule/data_migration.py` | 各迁移步骤内 `transaction.atomic()` | 批量初始化/迁移 |
| 其它 | 无显式事务 | 如 `MasteryService.calculate_mastery`（读提交统计后 `get_or_create` + `save`）、`_run_grading` 的状态多次 `save(update_fields=...)`、多知识点循环中的多次 BKT 调用（每个知识点各自事务） |

要点：

- 全仓库未使用 `select_for_update`；并发一致性主要依赖唯一约束（`AssignmentStatus` 的 `(assignment, student)`、`StudentMastery`、`BKTStudentState`、`BKTClassAnalytics`）与 `get_or_create`。
- 批改任务的状态推进不是单一事务，异常路径由包装层兜底标记 `STATUS_RUNTIME_ERROR`；重复执行缺少幂等保护（可能重复追加 `LearningTrace`）。
- 事务边界细节分别见 [DOC-04](./04-question-bank.md)、[DOC-05](./05-assignment-and-grading.md)、[DOC-06](./06-bkt.md)。

### 7.3 异常与降级约定

- **算法依赖降级**：`MasteryService`、`BKTService` 导入失败时置空并跳过；BKT 单知识点处理失败记录日志但不影响批改结果写入（见 4.6.7）。首页薄弱知识点读取失败返回空列表。
- **缓存降级**：Redis 连接失败或非 Redis 后端时，题目存在性判断退化为数据库查询；`get_cached` 中若 `cache.add` 未抢到锁则等待 50ms 重读，仍未命中继续回源；缓存后端本身故障不降级，异常交由视图的 `try/except` 处理。
- **AI 调用失败**：`grade_submission_with_ai` 捕获异常返回 `None`，`_run_grading` 将提交置为 `STATUS_RUNTIME_ERROR` 并写 `justification='AI 评分服务暂时不可用'`；AI 返回非 JSON 或缺字段时解析异常同样置 `STATUS_RUNTIME_ERROR`。
- **图片不可用**：无提交图片、本地文件缺失且 URL 不可达时返回 `None`，提交置 `STATUS_RUNTIME_ERROR`。
- **任务兜底**：`process_and_grade_submission` 捕获未预期异常，仅把非终态提交置为 `STATUS_RUNTIME_ERROR` 后重新抛出，不覆盖已写入的终态结果。
- **HTTP 层**：页面视图多用 `messages` + 重定向或 `render` 模板；接口视图捕获异常后返回 JSON 错误（常见 `{'error': ...}`、`{'success': False, 'error': ...}`、`{'code': 400/401/403/404/405, 'error': ...}` 三种风格并存），状态码与错误体格式尚未统一，需在 DOC-08 收敛。
- **部署自检**：`deploy.py` 对 Redis 未启动、迁移不一致、安全配置仅告警不阻断启动；Python 版本、核心依赖、`config.py`、MySQL 不满足则阻断。

## 8. 约束与已知问题

### 8.1 `docs/PROJECT_MEMORY.md` 风险 R1–R10 复核

复核以当前分支代码与配置为准。状态取值：**仍成立** / **已修复** / **已过期**（部分修复的条目在说明中写清残留部分）。

| 编号 | 原风险摘要 | 复核结论 | 依据 |
| --- | --- | --- | --- |
| R1 | `requirements.txt` 损坏（UTF-16、末行拼接），`pybloom-live` 未装导致缓存模块导入失败 | **已修复** | `requirements.txt` 现为 UTF-8，末行为 `wcwidth==0.2.13`，无拼接；`questionManageModule/cache_utils.py` 已不依赖 `pybloom_live`，活跃题目索引改用 Redis SET；仓库内无 `pybloom` 引用（重构后 `deploy.py` 自检项也已移除，8.2 的 N1 已关闭） |
| R2 | `settings.py` 的 `distutils` 导入与 `gradingModule/views.py` 的 `audioop` 导入会使高版本 Python 启动失败 | **已修复**（重构后） | `IntelligentHomeworkGradingSystem/settings.py` 已移除 `distutils` 导入；`gradingModule/views` 已无 `audioop` 导入；`deploy.py::check_python` 将版本限制在 3.10/3.11 |
| R3 | 密钥与配置管理脆弱：`config.py` 缺失、`SECRET_KEY` 硬编码、`DEBUG=True`、公网地址与通配 CSRF | **仍成立**（部分缓解） | `config.example.py` 已提供；`SECRET_KEY` 改为环境变量 → `config.py` → 开发兜底，`DEBUG` 由 `DJANGO_DEBUG` 控制（缺省仍为 `true`）；但 `config.py` 仍为明文且未入库、新环境缺文件即启动失败；`ALLOWED_HOSTS` 与 `CSRF_TRUSTED_ORIGINS` 缺省仍含公网地址与通配子域，需手工维护 |
| R4 | 依赖清单缺 `torch`/`numpy`，换机器启动失败；torch 版本与模型权重绑定 | **已修复**（部分） | `requirements.txt` 末尾已声明 `numpy==2.2.6`、`torch==2.14.1`；但 `requirements_py3.10.txt`、`requirements_py3.8.txt` 仍未包含，而 `deploy.bat`/`deploy.sh` 安装的是 `requirements_py3.10.txt`；`requirements.txt` 也未声明 `gunicorn`。torch 与 `dkt_model.pth` 的序列化兼容性约束仍成立 |
| R5 | 布隆过滤器为进程内状态，多 Worker 不一致，绕视图改库不重建 | **已过期** | 实现已替换：`cache_utils.py` 改为 Redis SET `question:active_ids`，多 worker 共享；`question_may_exist` 在索引键缺失时自愈重建，Redis 不可用时退化为直查数据库。残留：仅视图层调用 `rebuild_question_index()`，`questionManageModule/admin.py` 为空（未注册 Problem），直接改库仍不会重建索引 |
| R6 | `wx_get_question_by_id` 原地 `data.pop('subject_id')` 污染缓存 | **已修复** | `questionManageModule/views/wx_views.py::wx_get_question_by_id`（基线路径 `questionManageModule/views.py`）改为字典推导生成 `payload`；`tests/test_p1_hardening.py::QuestionDetailContractTest` 锁定「不返回 `subject_id` 且不改缓存」契约 |
| R7 | AI 批改依赖服务端图片公网可达，内网/本地部署批改静默失败 | **已修复** | `gradingModule/services/ai/image_payload.py::is_publicly_reachable`（`gradingModule/tasks.py` re-export）判定回环/私有网段/链路本地/`.local`，`build_image_payload` 自动改用 base64 data URL；无法取图返回 `None` 并标记 `STATUS_RUNTIME_ERROR`；`tests/test_p1_hardening.py` 覆盖。残留：`SERVER_BASE_URL` 仍为固定公网地址；图片接口无鉴权（见 N5） |
| R8 | 测试覆盖极低，缓存/BKT/批改无回归保护 | **仍成立**（部分缓解） | 重构后 `tests/` 共 7 个测试模块（`test_url_convention`、`test_authorization`、`test_migrations`、`test_p1_hardening`、`test_module_naming`、`test_architecture`、`test_decorators`，共 57 个测试方法）；`userManageModule/tests.py` 有 16 个测试方法；但 `questionManageModule`、`bktModule` 仍无 `tests.py`，`assignmentAndClassModule/tests.py`、`gradingModule/tests.py`、`dktModule/tests.py` 为空壳，批改状态机、BKT 状态更新、掌握度计算仍无回归测试 |
| R9 | 部署与运维约束：Windows Celery solo、静态文件未验证、隧道白名单手工维护、日志仅控制台 | **仍成立**（部分修复） | Windows `--pool=solo` 在 `deploy.py` 与旧脚本中仍存在；静态文件仍依赖开发模式，仓库无 Nginx 配置，`collectstatic` 生产链路未验证；外网仍依赖隧道/域名与手工 `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`；日志已增加 `RotatingFileHandler`（`logs/app.log`，10MB × 5）——该子项已修复；`runserver.bat`、`deploy.bat`、`deploy.sh` 仍硬编码 `.venv` |
| R10 | URL 命名四套体系并存、`key=value` 参数、缺尾斜杠、同操作多路径 | **已修复** | 当前路由已按 `docs/URL_SPEC.md` 全量重写：`apiModule/v1/urls.py` 聚合 6 个 `api_urls.py`，页面路由带 namespace，无 `key=value`，全部带尾斜杠，路由名 snake_case 且全限定名唯一；`tests/test_url_convention.py` 守护；`docs/URL_SPEC.md` 第 9 节记录实施结果与差异。其遗留的 `/assignment/assignments/` 缺 `custom_prompt` 列问题已由 `assignmentAndClassModule/migrations/0008_assignment_custom_prompt.py` 补齐 |

### 8.2 新发现的架构级约束

| 编号 | 约束 / 问题 | 依据与影响 |
| --- | --- | --- |
| N1 | ~~`deploy.py` 依赖自检仍要求 `pybloom_live`~~（重构后已修复） | 重构后 `deploy.py::REQUIRED_MODULES` 已移除 `pybloom_live` 检查，改为包含 `numpy`、`torch` 等实际依赖，与 `requirements.txt` 一致 |
| N2 | `gunicorn` 未在依赖清单中 | `deploy.py::cmd_prod` 运行时才 `import gunicorn` 并提示安装；`requirements*.txt` 均未声明，生产模式无法仅靠依赖文件复现 |
| N3 | 三份依赖清单漂移 | `requirements.txt` 含 `numpy`/`torch`；`requirements_py3.10.txt`、`requirements_py3.8.txt` 不含；旧脚本安装 `requirements_py3.10.txt`。重构后 README 已更新为 Python 3.10/3.11 且说明 `requirements.txt` 已含 torch/numpy，旧描述不再出现 |
| N4 | 题库模块对 `torch` 的硬耦合（重构后已解除） | 基线 `questionManageModule/views.py` 顶层 `import numpy` 且导入 `dktModule.recommendation_utils`（顶层 `import torch`）；重构后 `numpy` 与 `get_user_mastery_probabilities` 均移入 `services/random_question_service.py` 函数内惰性导入，`tests/test_architecture.py` 守护顶层禁导入 `torch`/`numpy`/`dktModule` |
| N5 | 无鉴权端点（重构未改变行为） | `serve_submission_image`（提交图片）、`dktModule/views/api.py::get_student_mastery_view`（DKT 掌握度）、`bktModule/views/` 的两个 learning-event 端点（`pages.py::process_learning_event`、`api.py::wx_process_learning_event`）均未加认证装饰器；`dktModule` 页面 `view_student_mastery` 内部复用该无鉴权函数。重构后行为等价保留，仍应在 DOC-05/06/08 明确是否保留匿名访问（VLM 拉图场景在 base64 降级后不再必需） |
| N6 | 装饰器重复实现且行为不一致（重构后已收敛） | 基线 `admin_required` 在 5 个文件中各定义一份；重构后唯一来源为 `userManageModule/decorators.py`（`admin_required(view_func=None, *, on_denied='question:problem_list', preserve_next=False, log_denial=False)`），各模块按既有行为传参：question 管理视图 `preserve_next=True, on_denied='dashboard'`、grading 管理视图 `log_denial=True`、`userManageModule/class_views` `on_denied='dashboard'`、其他默认；`teacher_required` 也迁入 `decorators.py`。由 `tests/test_decorators.py` 与 `tests/test_architecture.py` 守护 |
| N7 | 跨 App 视图/模型层循环耦合（重构后已解耦） | 基线：`assignmentAndClassModule/views.py` 从 `gradingModule.views` 导入 `logger`、`questionManageModule/api_urls.py` 直接挂 `assignmentAndClassModule.views.problem_meta_data`、`userManageModule/views.py` 顶层导入 `questionManageModule.models.Subject`、`gradingModule/views.py` 只能在函数内导入 `assignmentAndClassModule.models`。重构后：`problem_meta_data` 移入 `questionManageModule/views/meta_views.py`（`assignmentAndClassModule/views/meta.py` 已删除）、`logger` 跨 views 导入已移除、`Subject` 改为函数内导入；`tests/test_architecture.py` 禁止跨 App 导入 views/urls/api_urls/tasks 与从 views 导入 logger |
| N8 | Celery 应用重复创建（重构后已修复） | `IntelligentHomeworkGradingSystem/celery.py` 定义 `app`；`IntelligentHomeworkGradingSystem/__init__.py` 现仅 `from .celery import app as celery_app` 并声明 `__all__ = ('celery_app',)`，不再另建同名实例 |
| N9 | 日志配置双写（重构后已修复） | `settings.py::LOGGING` 配置 `logs/app.log` 轮转文件；`IntelligentHomeworkGradingSystem/views.py` 已移除 `logging.basicConfig(filename='app.log', ...)`，不再产生额外日志文件 |
| N10 | 重复/死代码（重构后多已清理） | `gradingModule/skill.py`、`bktModule/migration_models.py`、`gradingModule/serializers.py`、`assignmentAndClassModule/serializers.py`、`IntelligentHomeworkGradingSystem/test.py` 已删除；`gradingModule/skills.py` 保留为 `services/ai/prompts.py` 的 re-export shim；`IntelligentHomeworkGradingSystem/models.py` 仍为空文件；`django-import-export`、`pytesseract`、`flower` 仍为已声明未使用/未集成 |
| N11 | 批改幂等性未保证 | `process_and_grade_submission` 无幂等键与去重；重批（单条/批量）会重建 `Submission` 状态并再次调用 `BKTService.process_learning_event`，后者每次 `LearningTrace.objects.create`，会追加重复轨迹；`StudentMastery` 由提交重算所以可自愈。PROJECT_MEMORY 中该 P1 待办仍未关闭 |
| N12 | 题目物理删除与保护冲突 | `question_delete` 直接 `question.delete()`，未捕获 `Assignment.problem` 的 `PROTECT` 异常；若题目被作业引用会抛 `ProtectedError`，若仅被提交引用则会 `CASCADE` 删除历史 `Submission`。重构应统一改为 `is_active=False` 下架或显式处理冲突 |
| N13 | 迁移生成环境与依赖版本不一致 | `bktModule/migrations/0002_alter_bktclassanalytics_unique_together.py` 文件头注明由 Django 6.0.6 生成，而项目锁定 Django 4.2.21；后续迁移生成需确认使用同一版本工具链 |
| N14 | 时区展示未统一 | 多个 JSON 响应（`gradingModule/services/submission_service.py` 的 `submitted_time`、`userManageModule/serializers.py` 的 `last_login_time`/`date_joined`）直接对 aware UTC 时间 `strftime`，未用 `timezone.localtime`；`LANGUAGE_CODE='en-us'` 与中文界面不一致 |
| N15 | DKT 维度与知识点数量绑定 | `dktModule/ml/data.py` 的 `Data_Loader` 与 `services/recommendation.py` 的 `_load_dkt_model_and_mappings`（旧路径 `dkt_utils.py`/`recommendation_utils.py` 为 shim）均以 `KnowledgePoint` 全表数量作为模型维度；新增/删除知识点后旧权重不可用，必须重训 `dkt_model.pth`（PROJECT_MEMORY 7.3 的提示仍成立） |
| N16 | 旧文档与清理清单（已在本次整理处理） | DOC-00 第 10 节列出的旧文档已移除；`docs/URL_SPEC.md` 头部状态已同步为已实施说明（其第 9 节记录实施结果）；历史差异见 `99-doc-code-diff.md` |

### 8.3 重构后的演进状态（原「需评估」项）

- 统一装饰器与权限判定出口：**已完成**（`userManageModule/decorators.py` 唯一来源，`tests/test_decorators.py` / `tests/test_architecture.py` 守护）；补齐无鉴权端点：**未做**（见 N5）。
- `questionManageModule` 对 `dktModule.recommendation_utils` 的依赖：**已改为函数内延迟导入**（`services/random_question_service.py`），`numpy` 同步移入函数内；抽出不依赖 torch 的推荐接口未做。
- 收敛 HTTP 错误响应格式与时间格式（DOC-08）：**未做**（见 N14）。
- 清理重复文件与依赖清单：`gradingModule/skill.py`、`bktModule/migration_models.py`、`gradingModule/serializers.py`、`assignmentAndClassModule/serializers.py` 与 `deploy.py` 的 `pybloom_live` 检查**已清理**；`gunicorn` 未声明、`requirements_py3.10.txt` 与 `requirements.txt` 漂移仍在。
- 批改任务幂等键与状态机/BKT/缓存补测试：**未做**（仅新增命名/架构/装饰器守护测试，见 R8）。

## 9. 关联文档

**设计文档**

- [DOC-00 设计文档规范](./00-document-standard.md)：文档规范、数据表注册表、统一术语表。
- [DOC-02 数据模型](./02-data-model.md)：21 张业务表字段字典、ER 图、索引与迁移说明。
- [DOC-03 用户与认证](./03-user-and-auth.md)：用户、班级、角色权限、Session 与 JWT、微信登录。
- [DOC-04 题库](./04-question-bank.md)：题库、知识点树、批量导入、题目详情缓存。
- [DOC-05 作业与批改](./05-assignment-and-grading.md)：作业发布、学生作业状态、提交、Celery + VLM 批改链路。
- [DOC-06 贝叶斯知识追踪](./06-bkt.md)：BKT 参数、状态更新、学习轨迹、班级分析。
- [DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)：GRU 深度知识追踪、训练、推理、题目推荐。
- [DOC-08 接口规范](./08-api-spec.md)：接口约定、认证、响应与错误、全量路由清单。
- [DOC-10 模块化重构](./10-modularization.md)：目标结构、命名规范、兼容 shim 与后续待办。
- `docs/design/99-doc-code-diff.md`：文档与代码差异清单（本卷发现的差异应登记于此）。
- `docs/PROJECT_MEMORY.md`：项目记忆与风险台账（R1–R10 原始描述）。
- `docs/URL_SPEC.md`：URL 规范化规划与实施结果（背景参考）。

**数据表（TBL 引用，字段见 DOC-02）**

- `userManageModule`：[TBL-001 User](./02-data-model.md#tbl-001-user)、[TBL-002 className](./02-data-model.md#tbl-002-classname)、[TBL-003 ClassTeacher](./02-data-model.md#tbl-003-classteacher)。
- `questionManageModule`：[TBL-004 Subject](./02-data-model.md#tbl-004-subject)、[TBL-005 KnowledgePoint](./02-data-model.md#tbl-005-knowledgepoint)、[TBL-006 ProblemType](./02-data-model.md#tbl-006-problemtype)、[TBL-007 ProblemTag](./02-data-model.md#tbl-007-problemtag)、[TBL-008 ProblemContent](./02-data-model.md#tbl-008-problemcontent)、[TBL-009 Answer](./02-data-model.md#tbl-009-answer)、[TBL-010 ScoringPoint](./02-data-model.md#tbl-010-scoringpoint)、[TBL-011 ProblemAttachment](./02-data-model.md#tbl-011-problemattachment)、[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)。
- `assignmentAndClassModule` / `gradingModule`：[TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)、[TBL-015 AssignmentStatus](./02-data-model.md#tbl-015-assignmentstatus)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)。
- `bktModule`：[TBL-017 BKTKnowledgeModel](./02-data-model.md#tbl-017-bktknowledgemodel)、[TBL-018 LearningTrace](./02-data-model.md#tbl-018-learningtrace)、[TBL-019 BKTStudentState](./02-data-model.md#tbl-019-bktstudentstate)、[TBL-020 BKTClassAnalytics](./02-data-model.md#tbl-020-bktclassanalytics)、[TBL-021 MigrationHistory](./02-data-model.md#tbl-021-migrationhistory)。
- 自动中间表：`M2M-01` ~ `M2M-06` 见 DOC-00 5.2 节与 DOC-02 附录。

**代码目录与关键文件**

- 项目配置：`IntelligentHomeworkGradingSystem/`（`settings.py`、`urls.py`、`celery.py`、`views.py`、`wsgi.py`）、`apiModule/v1/urls.py`、`manage.py`。
- 业务模块：`userManageModule/`、`questionManageModule/`、`assignmentAndClassModule/`、`gradingModule/`、`bktModule/`、`dktModule/`。
- 公共与部署：根 `file_uploads.py`（兼容 shim）、`coreModule/`（`uploads.py`、`logging.py`、`responses.py`、`events.py`）、`config.example.py`、`deploy.py`、`start.bat`、`start.sh`、`runserver.bat`、`deploy.bat`、`deploy.sh`、`requirements.txt`、`requirements_py3.10.txt`、`requirements_py3.8.txt`、`static/homework/index.html`。
- 测试：`tests/`（`test_url_convention.py`、`test_authorization.py`、`test_migrations.py`、`test_p1_hardening.py`；重构守护 `test_module_naming.py`、`test_architecture.py` 见 [DOC-10](./10-modularization.md)）。

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
