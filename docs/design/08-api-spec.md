# DOC-08 接口规格与全量路由清单

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-08 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构同步（DOC-10）**：本卷路由表与清单中的 `X/views.py::func` 现位于 `X/views/` 包（各模块 `views/__init__.py` re-export 同名视图函数，`X.views.func` 导入路径不变）；`api/v1/urls.py` 为 `apiModule/v1/urls.py`；`dktModule` 页面 namespace 为 `dkt`（原 `dkt_app`）、`bktModule` AppConfig `label='BKTModule'` 保留；根 `file_uploads.py` 为 `coreModule/uploads.py` 的兼容 shim。删除/迁移：`assignmentAndClassModule/views/meta.py` 已删除，`/api/v1/questions/meta/` 的 `problem_meta_data` 现由 `questionManageModule/views/meta_views.py` 提供；`IntelligentHomeworkGradingSystem/views.py::helloWorld`、`userManageModule/views.py::create_class`、`class_add`、`class_detail` 已删除；`gradingModule/skill.py`、`gradingModule/serializers.py`、`assignmentAndClassModule/serializers.py`、`bktModule/migration_models.py`、`IntelligentHomeworkGradingSystem/test.py` 已删除；`admin_required`/`teacher_required`/`student_required` 统一于 `userManageModule/decorators.py`（grading 页面 `@admin_required(log_denial=True)`，question 页面 `@admin_required(preserve_next=True, on_denied='dashboard')`，`userManageModule/class_views` `@admin_required(on_denied='dashboard')`）；`tests/` 现有 7 个测试模块（57 个测试方法）+ `userManageModule/tests.py` 16 个测试方法，CI 已取消 paths 过滤并先 `compileall` 再全量 `python manage.py test --noinput -v 2`。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

本卷描述智能作业批改系统（IHGS）在基线提交处的接口通用约定与全量路由清单（as-built 现状），并统一分配 `API-<域>-<三位序号>` 编号，作为其它卷引用接口时的唯一编号来源。

- 包含：
  - 认证通道（网页 Session 与小程序 JWT）及其在路由上的落点、角色判定与失败表现。
  - 请求格式（JSON / 表单 / multipart）、响应形态、错误与状态码、分页与过滤、CSRF 与 `APPEND_SLASH` 的现状。
  - 从根 `IntelligentHomeworkGradingSystem/urls.py` 递归展开的全量业务路由（含页面路由与 `/api/v1/` 接口路由），以及 Django Admin 与 `DEBUG` 媒体静态路由的登记。
  - 路由统计、命名与权限相关的约束、已知问题，以及与 `docs/URL_SPEC.md` 的差异核查结果（见附录 A）。
- 不包含：
  - 字段级数据字典：见 [DOC-02](./02-data-model.md)，本卷第 5 节只引用 TBL 编号。
  - 各业务模块的内部流程、状态机与算法：分别见 [DOC-01](./01-architecture.md) ~ [DOC-07](./07-dkt-and-recommendation.md)。
  - URL 规范化的目标态与实施步骤：属于背景规划，现状结论只依据代码；`docs/URL_SPEC.md` 的关系集中放在附录 A。
  - 微信开放接口、阿里云百炼模型接口等外部服务的契约：本卷只登记本仓库对外暴露的路由。

> 旧文档 `api_structure.md` 已过时：其“通用响应格式 `{success, message, data}`”、旧路径清单与认证说明均与当前代码不一致，只能作历史线索，不得作为现状引用。接口编号以本卷为准；其它卷引用接口只写 `METHOD /path/`，不自行编 `API-*` 编号。

## 2. 术语与缩写

| 术语 | 说明 |
| --- | --- |
| 页面路由 | 渲染 HTML 模板或返回 `redirect` 的路由，主要使用 Session 认证，路径通常挂在 `/<app>/` 下 |
| 接口路由 | 返回 JSON、文件或下载附件的路由；大多数挂在 `/api/v1/` 下，但 BKT 的 `/bkt/` 下也存在返回 JSON 的路由，见 §8 |
| 业务路由 | 根 URLConf 中排除 Django Admin 展开项与 `DEBUG` 媒体静态路由后的路由；本卷逐条枚举为 96 条 |
| 基础设施路由 | Django Admin 入口与 `DEBUG` 下由 `static()` 注入的媒体文件路由；本卷登记但不计入业务路由统计 |
| Session 通道 | 网页端登录后由 Django `SessionMiddleware` 与 `AuthenticationMiddleware` 维持的登录态 |
| JWT 通道 | 小程序端 `Authorization: Bearer <token>`，由 `userManageModule/decorators.py::jwt_login_required` 校验 |
| DRF | Django REST Framework；本项目使用 `@api_view`、`APIView`/`GenericAPIView` 与 SimpleJWT 视图 |
| `APPEND_SLASH` | Django `CommonMiddleware` 的自动补尾斜杠开关；`settings.py` 未显式配置，取默认值 `True` |
| `API-<域>-<三位序号>` | 本卷接口编号格式，域代码为 `AUTH` / `USR` / `CLS` / `QST` / `ASN` / `GRD` / `BKT` / `DKT` / `SYS`，规则见 [DOC-00](./00-document-standard.md) 第 4 节 |
| 公开路由 | 视图未加认证装饰器、匿名请求可进入的路由；不等同于“无副作用” |
| `me` 别名 | `docs/URL_SPEC.md` §4.9 规划的 `<str:student_id>` 解析约定；当前代码未实现 |

## 3. 概述

路由由根 URLConf 分发：页面路由进入 6 个业务 App 的 `urls.py`（均通过 `include(..., namespace='<app>')` 挂载），JSON 接口统一先进入 `apiModule/v1/urls.py`，再依次包含 6 个 App 的 `api_urls.py`（include 前缀均为空字符串）；另有 Django Admin 与 `DEBUG=True` 时的 `static()` 媒体路由。当前共 96 条业务路由：页面路由 54 条，`/api/v1/` 下的接口路由 42 条。全部路由都由显式 `path()` 注册，没有使用 DRF router，也没有 `re_path`。

下图按 URLConf 层级展示路由总览；节点中的数字为路由条数，根节点下的 `/api/v1/` 聚合了 6 个 `api_urls.py`。

```mermaid
flowchart TD
    ROOT["根 URLConf<br/>IntelligentHomeworkGradingSystem/urls.py"] --> HOME["/（API-SYS-001）<br/>dashboard"]
    ROOT --> ADMIN["/admin/（API-SYS-002）<br/>Django Admin"]
    ROOT --> STU["/student/assignments/（API-ASN-001）<br/>student_homework"]
    ROOT --> API["/api/v1/<br/>apiModule/v1/urls.py 聚合入口"]
    ROOT --> USER["/user/<br/>namespace user / 22 条"]
    ROOT --> QUESTION["/question/<br/>namespace question / 13 条"]
    ROOT --> GRADING["/grading/<br/>namespace grading / 4 条"]
    ROOT --> ASSIGN["/assignment/<br/>namespace assignment / 2 条"]
    ROOT --> BKT["/bkt/<br/>namespace bkt / 8 条"]
    ROOT --> DKT["/dkt/<br/>namespace dkt / 3 条"]
    ROOT -.->|"DEBUG=True 时 static() 注入"| MEDIA["/media/ 路径<br/>API-SYS-003"]
    API --> UAPI["userManageModule.api_urls<br/>namespace user_api / 13 条"]
    API --> QAPI["questionManageModule.api_urls<br/>namespace question_api / 8 条"]
    API --> GAPI["gradingModule.api_urls<br/>namespace grading_api / 5 条"]
    API --> AAPI["assignmentAndClassModule.api_urls<br/>namespace assignment_api / 9 条"]
    API --> BAPI["bktModule.api_urls<br/>namespace bkt_api / 6 条"]
    API --> DAPI["dktModule.api_urls<br/>namespace dkt_api / 1 条"]
```

认证路径按入口类型与装饰器分支如下图所示。页面与 `/api/v1/` 的边界并非绝对：`/api/v1/` 下存在 Session 认证的 HTML/AJAX 路由，`/bkt/` 下存在 JSON 路由，见 §4.7 与 §8。

```mermaid
flowchart LR
    REQ["HTTP 请求"] --> KIND{"入口类型"}
    KIND --> WEB["页面 /admin / BKT 页面路由"]
    KIND --> APIV1["/api/v1/ 接口路由"]
    KIND --> PUBLIC["公开入口<br/>token / wechat / image / mastery / learning-events"]
    WEB --> SESS{"Session 装饰器"}
    SESS --> LOGIN["login_required<br/>未登录 302 到 /user/login/"]
    SESS --> ADMIN["admin_required<br/>要求 user_attribute >= 3"]
    SESS --> TEACHER["teacher_required<br/>要求 user_attribute >= 2"]
    SESS --> STUDENT["student_required<br/>要求 user_attribute == 1"]
    APIV1 --> JWT{"Authorization: Bearer 头"}
    JWT -->|"jwt_login_required 校验通过"| ROLE["视图内角色 / 归属 / 科目授权校验"]
    JWT -->|"缺失 / 格式错误 / 过期 / 用户停用"| J401["JSON 401<br/>code: 401 / 40101 / 40102 / 40103 / 40104"]
    JWT -->|"DRF @api_view + IsAuthenticated"| DRF401["DRF 401/403<br/>detail 字段"]
    APIV1 --> SESSAPI["Session-only 接口<br/>/users/ /students/search/<br/>/subjects/ /problem-types/"]
    PUBLIC --> ANON["匿名可访问"]
```

补充边界：

- 根 URLConf 之外的入口只有 Django Admin 与 `DEBUG` 媒体路由；没有 `legacy_urls.py`，也没有 `ENABLE_LEGACY_URLS` 开关；URLConf 中没有 `RedirectView`/重定向型路由条目，302 全部来自视图返回值（登录、权限与表单提交等）。
- `DEBUG` 由环境变量 `DJANGO_DEBUG` 控制，未设置时默认为真；媒体路由只在 `DEBUG=True` 时注册，生产部署必须由 Web 服务器承载 `/media/` 与静态文件。
- 基线存在已定义但未挂载到 URLConf 的视图函数：`IntelligentHomeworkGradingSystem/views.py::helloWorld`、`userManageModule/views.py::class_add`、`userManageModule/views.py::create_class`、`userManageModule/views.py::class_detail`；重构后上述函数已删除，当前 URLConf 外无此类未挂载视图。

## 4. 详细设计

### 4.1 认证与权限

系统同时使用两套认证通道，互不替代：

| 通道 | 适用范围 | 凭证与校验 | 未认证/无权限的典型结果 |
| --- | --- | --- | --- |
| Web Session | 页面路由、`/api/v1/` 下 4 条 Session 路由、BKT 的 Session JSON 路由、`/admin/` | 登录 Cookie；`@login_required`、各模块自定义 `admin_required` / `teacher_required` / `student_required` | 302 跳转；部分页面渲染错误模板但返回 200 |
| JWT | 大多数 `/api/v1/` 接口与 BKT 的 `bkt_api` 接口 | `Authorization: Bearer <token>`；`jwt_login_required` 显式解析并设置 `request.user` | 401 JSON `{code, error, message}` |
| DRF SimpleJWT | `/api/v1/auth/token/`、`/api/v1/auth/token/refresh/`、`/api/v1/users/me/` | SimpleJWT 视图 / `IsAuthenticated` | 401 DRF `{detail: ...}` |
| 匿名 | 登录、注册、微信登录、提交图片、学习事件、DKT 掌握度接口等，见下方清单 | 视图未加认证装饰器 | 按业务代码执行 |

JWT 相关端点与配置：

- 获取：`POST /api/v1/auth/token/`（`TokenObtainPairView`），请求体 `username`、`password`，返回 `{refresh, access}`；认证失败返回 DRF 401 `{detail: ...}`。
- 刷新：`POST /api/v1/auth/token/refresh/`（`TokenRefreshView`），请求体 `refresh`，返回 `{access}`；因为 `ROTATE_REFRESH_TOKENS=False`，不返回新的 refresh。失败返回 DRF 401；SimpleJWT 的刷新错误体通常带有 `detail` 与 `code` 字段。
- 微信登录：`POST /api/v1/auth/wechat/`（`userManageModule/views/auth_views.py::wx_login`，`@csrf_exempt`），JSON 请求体 `{code}`；服务端调用微信 `jscode2session` 换取 `openid`，执行 `User.objects.get_or_create(openid=openid, defaults={'username': openid})`，返回 `{refresh, access, user_id}`。错误形态为 `{error: ...}`，状态码 400/401/500。新用户 `user_attribute` 使用模型默认值 `0`（未定义）；该接口本身不检查 `is_active`，但后续携带其签发的 token 访问受保护接口时会被 `jwt_login_required` 以 `40104` 拒绝。
- 请求头：`SIMPLE_JWT['AUTH_HEADER_TYPES'] = ('Bearer',)`；自定义装饰器要求请求头以精确的 `'Bearer '` 开头（大小写敏感）。token 有效期、签名密钥等配置项位于 `IntelligentHomeworkGradingSystem/settings.py` 的 `SIMPLE_JWT`（`ACCESS_TOKEN_LIFETIME`、`REFRESH_TOKEN_LIFETIME`、`ALGORITHM`、`SIGNING_KEY`、`USER_ID_FIELD`、`USER_ID_CLAIM` 等），配置语义与安全要求详见 [DOC-03](./03-user-and-auth.md)。`ROTATE_REFRESH_TOKENS=False`；`BLACKLIST_AFTER_ROTATION=True`，但 `INSTALLED_APPS` 未包含 `rest_framework_simplejwt.token_blacklist`，黑名单当前没有生效载体。

`userManageModule/decorators.py::jwt_login_required` 的失败响应统一为 `JsonResponse`，包含 `code`、`error`、`message` 三个字段：

| 情况 | HTTP 状态码 | `code` |
| --- | --- | --- |
| 缺少 `Authorization` 头 | 401 | 401 |
| 前缀不是 `Bearer ` | 401 | 401 |
| token 为空 | 401 | 401 |
| token 过期 | 401 | 40101 |
| token 无效或格式错误 | 401 | 40102 |
| `user_id` 对应用户不存在 | 401 | 40103 |
| 用户 `is_active=False`（如待审核教师） | 401 | 40104 |
| 其他认证异常 | 500 | 500 |

DRF 全局配置（`REST_FRAMEWORK`）：

- `DEFAULT_PARSER_CLASSES` 为 `JSONParser`、`FormParser`、`MultiPartParser`。
- `DEFAULT_AUTHENTICATION_CLASSES` 为 `JWTAuthentication`、`SessionAuthentication`。
- 未配置 `DEFAULT_PERMISSION_CLASSES`，因此 DRF 默认权限是 `AllowAny`；`@api_view` 视图是否拒绝匿名请求取决于是否叠加自定义装饰器或视图内部校验。
- 对于同时使用 `@api_view` 与 `@jwt_login_required` 的视图，DRF 会在进入被装饰函数前执行全局认证类：携带无效/过期 Bearer token 时可能先由 `JWTAuthentication` 返回 DRF 401 `{detail: ...}`；完全不携带 `Authorization` 时由 `jwt_login_required` 返回上表的自定义 JSON。
- `UserProfileUpdateView` 显式声明 `permission_classes = [IsAuthenticated]`，允许 JWT 或 Session 认证，只操作 `request.user`。

Web 端认证装饰器：

- `login_required`：未登录时 302 到 `settings.LOGIN_URL`（`/user/login/`）；`dashboard` 额外指定 `login_url='user:login'`。
- `admin_required` 统一由 `userManageModule/decorators.py` 提供（`admin_required(view_func=None, *, on_denied='question:problem_list', preserve_next=False, log_denial=False)`；基线在 5 个文件重复定义，重构后已收敛，本地副本全部删除）：
  - 默认：未登录跳 `user:login`（无 `next`）；`user_attribute < 3` 跳 `question:problem_list`，不记 `logger.info`。
  - `questionManageModule` 管理视图：`@admin_required(preserve_next=True, on_denied='dashboard')`，未登录跳 `user:login?next=<request.path>`；无权跳 `dashboard`。
  - `gradingModule` 管理视图：`@admin_required(log_denial=True)`，无权跳 `question:problem_list` 并记录 `logger.info`。
  - `userManageModule/class_views`：`@admin_required(on_denied='dashboard')`。
  - 其他模块（`assignmentAndClassModule`、`bktModule` 等）：默认 `@admin_required`。
- `teacher_required` 定义在 `userManageModule/decorators.py`（基线另在 `class_views.py`）：未登录跳 `user:login`；`user_attribute < 2` 跳 `dashboard`。
- `student_required` 定义在 `userManageModule/decorators.py`（基线另在 `class_views.py`）：未登录跳 `user:login`；`user_attribute != 1` 跳 `dashboard`。
- 角色编码来自 `User.user_attribute`：`0` 未定义、`1` 学生、`2` 老师、`3` 管理员、`4` 超级管理员；判定以整型比较为主（如 `>= 3` 视为管理员，`>= 2` 视为教师及以上）。

匿名可访问的业务路由共 11 条：`/user/login/`、`/user/logout/`、`/user/register/`、`/api/v1/auth/token/`、`/api/v1/auth/token/refresh/`、`/api/v1/auth/wechat/`、`/student/assignments/`、`/api/v1/submissions/<int:submission_id>/image/`、`/bkt/learning-events/`、`/api/v1/learning-events/`、`/api/v1/students/<int:student_id>/mastery/`。其中图片、学习事件与 DKT 掌握度接口属于权限缺口，详见 §8。

### 4.2 请求格式

- DRF 解析器：带 `@api_view` 或继承 `APIView`/`GenericAPIView` 的端点统一接受 JSON、`application/x-www-form-urlencoded` 与 `multipart/form-data`（`REST_FRAMEWORK['DEFAULT_PARSER_CLASSES']`）。
- 手工 JSON 解析：普通 Django 视图在需要 JSON 时直接 `json.loads(request.body)`，包括 `wx_login`、`wx_user_edit`、`userAddClass`、`quit_class`、`wx_redo_problem`、`ajax_create_subject`、`ajax_create_problem_type` 等；JSON 解析失败一般返回 400 `{error: ...}`。
- 表单请求：网页端使用 `application/x-www-form-urlencoded` 提交 Django 表单与 `request.POST` 字段，例如 `login_view` 的 `username`/`password`、`user_profile` 的 `nickName`/`phone`、`user_edit` 的用户与科目字段、班级与题目表单。
- 提交接口的兼容解析：`gradingModule/views/api.py::submissionprocess` 在 `request.content_type == 'application/json'` 时解析 JSON，否则从 `request.POST` 读取字段（`wx.uploadFile` 场景），同时从 `request.FILES` 取 `submitted_image`。`wx_redo_problem` 同样兼容 JSON 与 `request.POST`，并兼容 `problem_id`/`questionId` 两个字段名。
- 过滤器与开关头：`GET /api/v1/students/me/assignments/` 支持可选请求头 `ClassId`；`GET /user/classes/mine/` 在 `Accept: application/json` 时返回 JSON，否则返回 HTML；所有 JWT 接口使用 `Authorization: Bearer <token>`。

文件上传端点（保存逻辑统一复用 `coreModule/uploads.py::save_image`，根 `file_uploads.py` 为兼容 shim；单文件上限 5MB，允许扩展名 `.jpg` / `.jpeg` / `.png` / `.gif` / `.webp` / `.bmp`）：

| 路径 | 文件字段 | 其它字段 | 保存位置与返回 |
| --- | --- | --- | --- |
| `/api/v1/users/me/avatar/` | `avatar`（兼容 `file`） | 无 | 保存到 `avatars/<user_id>/`；写入 `User.wx_avatar`；返回 `{success: true, url: <绝对 URL>}` |
| `/api/v1/uploads/images/` | `file`（兼容 `image`） | 无 | 保存到 `uploads/YYYY/MM/`；返回 `{success: true, url: <绝对 URL>}`；要求 `user_attribute >= 2` |
| `/api/v1/submissions/`（POST） | `submitted_image` | `questionId`、`selectedAnswer`、`submitted_text`、`from`（必填，`question` 或 `assignment`）；`from=assignment` 时还需 `assignment_id`；`userId` 被忽略 | 写入 `Submission.submitted_image`（`upload_to='submissions/'`）；返回 `{id, message}` |
| `/question/problems/import/` | `json_file` | `default_subject_id`、`default_problem_type_id` | 解析 JSON 数组后写入 Session 的 `import_review_data`，重定向到审核页 |

### 4.3 响应格式

本仓库**没有统一响应信封**。不同视图混用 DRF `Response`、`JsonResponse`、裸数组、纯文本与 HTML/重定向；旧文档 `api_structure.md` 的“通用响应格式 `{success, message, data}`”与现状不符。主要形态如下：

| 响应形态 | 代表接口 | 实际结构要点 |
| --- | --- | --- |
| DRF token 响应 | `/api/v1/auth/token/`、`/api/v1/auth/token/refresh/` | 获取成功 `{refresh, access}`；刷新成功 `{access}`；失败 `{detail: ...}`，刷新失败可能附 `code` |
| DRF `UpdateAPIView` 响应 | `/api/v1/users/me/` | 成功 `{message: "个人信息更新成功", data: {...}}`；字段校验失败为 DRF 字段错误字典，状态 400 |
| DRF `Response`（BKT） | `/api/v1/students/<int:student_id>/knowledge-profile/`、`/bkt/students/<int:student_id>/` 等 | 多为 `{success: true, data: ...}` 或 `{success: true, data, refreshed, time_left}`；错误为 `{success: false, error: ...}`；429 额外带 `time_left` 与 `can_refresh_at` |
| `{success: true, ...}` JSON | `/api/v1/assignments/`、`/api/v1/questions/search/`、`/api/v1/questions/<int:question_id>/`、`/api/v1/submissions/redo/` 等 | 成功元素各异，如 `{success: true, assignment_id, problem_id, message}`、`{success: true, data, total, page, total_pages}`、`{success: true, question: {...}}`；错误有时带 `code`，有时只有 `error` |
| 仅 `{data: ...}` | `/api/v1/users/<int:user_id>/`、`/api/v1/assignments/<int:assignment_id>/`、`/api/v1/classes/<int:class_id>/members/`、`/api/v1/classes/<int:class_id>/assignments/` 等 | 没有 `success` 标志；数据放在 `data` 字段，或为对象/数组 |
| 裸对象与裸数组 | `/api/v1/submissions/<int:submission_id>/`、`/api/v1/assignments/<int:assignment_id>/submissions/`、`/api/v1/students/<int:student_id>/mastery/` | 直接返回对象或数组；`/api/v1/assignments/<int:assignment_id>/submissions/` 返回 JSON 数组（`safe=False`）；DKT 掌握度为扁平对象，无 `success`；`gradingModule/views/api.py::submissionprocess` 的 GET 分支也返回裸数组，但当前路由聚合 `submission_collection` 的 GET 分派到 `showMySubmissions`，不会走到该分支 |
| `{results: [...]}` | `/api/v1/students/search/`、`/user/classes/mine/`（`Accept: application/json`） | 仅返回结果数组，无分页元数据 |
| 操作型 `{code, success, ...}` | `/api/v1/submissions/redo/`、`/api/v1/assignments/<int:assignment_id>/delete/`、`/api/v1/users/me/avatar/`、`/api/v1/uploads/images/`、`/api/v1/classes/<int:class_id>/members/<int:user_id>/` 等 | 常带 `code: 200` 与 `success: true`；错误常带 `code: 4xx` 与 `error` |
| 仅 `{error: ...}` | 多数 `@jwt_login_required` 视图、`problem_meta_data`、`get_class_members` 等 | 失败时只返回 `error`（部分为中文描述，部分为英文），没有统一错误码 |
| 纯文本错误 | `submissionprocess` 的 `HttpResponseBadRequest`、`showMySubmissions` 的非 GET 分支 | 使用 `HttpResponseBadRequest` 返回纯文本（状态 400），不是 JSON |
| 文件与附件 | `/api/v1/submissions/<int:submission_id>/image/`、`/question/problems/import-template/` | 前者返回图片字节流（`Content-Type: image/jpeg`、`Content-Disposition: inline`）；后者返回 JSON 数组并设置 `Content-Disposition: attachment; filename="import_template.json"` |
| HTML / 302 | 页面路由 | 渲染模板或 `redirect`；模板页面可能读取 `django.contrib.messages` 显示提示 |

其它现状：

- `showMySubmissions` 的实际响应是 `{data, total_count, page, has_more}`，代码未返回其 docstring 中提到的 `limit` 字段；`/api/v1/submissions/` POST 成功只返回 `{id, message}`，没有 `success` 字段。
- `get_student_homework_detail`、`teacher_get_assignments*`、`teacher_get_students_assignments_list`、`wx_user_list` 返回 `{data: ...}`；`wx_user_edit` GET 返回 `{user, classNameList}`，POST 返回 `{user}`；`student_assignments` 返回 `{success, data}`，无班级时还带 `message`。
- `problem_meta_data` 返回 `{success: true, data: {problemTypes, subjects, tags, knowledgePoints}}`；`ajax_create_subject` / `ajax_create_problem_type` 成功状态码为 201，返回 `{id, name}`。
- `student_homework` 页面在用户已登录时会把新签发的 `initial_access_token`、`initial_refresh_token`、`initial_user_id`、`initial_username` 放入模板上下文，响应 HTML 中可见这些值。
- 字段命名风格混用 snake_case 与 camelCase：如 `wx_nickName`、`user_attribute`、`classNameList`、`studentCount`、`totalCount`、`submittedCount`、`questionId`、`selectedAnswer`、`problemTypes`、`knowledgePoints` 等，调用方必须按具体接口读取。

### 4.4 错误响应与状态码

| 状态码 | 典型场景（以代码为准） | 实际响应形态 |
| --- | --- | --- |
| 200 | 大多数成功请求；部分“权限不足”的页面也返回 200 错误模板（如 `bkt_class_dashboard`、DKT 页面） | HTML 或 JSON；需结合内容判断 |
| 201 | `ajax_create_subject`、`ajax_create_problem_type` 创建成功 | `{id, name}` |
| 400 | 缺少参数、JSON 解析失败、参数越界、业务校验失败、DRF 序列化校验失败；`showMySubmissions` 非 GET 返回 `HttpResponseBadRequest("Method Not Allowed")`；`submissionprocess` 的 `HttpResponseBadRequest` | 混合：`{error}`、`{success: false, error}`、`{code: 400, error}`、DRF 字段错误字典、纯文本 |
| 401 | `jwt_login_required` 认证失败；DRF SimpleJWT/IsAuthenticated 失败；微信登录换取 `openid` 失败 | 自定义 `{code, error, message}`（`code` 见 §4.1）；DRF `{detail}`；`{error}` |
| 403 | 角色/归属/科目授权不足；CSRF 校验失败；`getASubmission` 访问他人提交；`getSubmissionsByAssignmentId` 学生（<2）；`wx_upload_image` 低于教师；`wx_redo_problem` 无科目授权；`wx_remove_class_member` 无权管理班级成员；`delete_assignment` 非本人/非管理员 | 多为 `{error}`、`{success: false, error}` 或 `{code: 403, error}`；CSRF 为 Django 403 HTML |
| 404 | 对象不存在、题目下架、无作业/提交、BKT 无记录/无分析；`serve_submission_image` 与 `get_object_or_404`/`Http404` | 多为 JSON `{error}` 或 `{success: false, error}`；`Http404` 为 Django 404 HTML（`DEBUG=True` 时为调试页） |
| 405 | `@api_view` 方法不允许；`@require_http_methods(["POST"])`；视图手工判断方法 | DRF `{detail}`；Django `HttpResponseNotAllowed`；自定义 `{error}`/`{code: 405, error}` |
| 429 | BKT 学生知识画像强制刷新冷却（`refresh=true` 且 30 分钟内已刷新，仅学生受限制） | DRF `{success: false, error, time_left, can_refresh_at}` |
| 500 | 未捕获异常或视图捕获后返回；部分视图把 `str(e)` 写入响应 | `{error: "Internal Server Error"}`、`{success: false, error: "..."}`、`{code: 500, error: "..."}`；`DEBUG=True` 时可能是 Django 调试页 |
| 302 | 页面登录跳转、权限不足跳转、表单提交成功后的 `redirect`、登出 | 浏览器跳转；`login_view` 会优先跳转 `next` 查询参数指向的地址 |

说明：

- 401 形态随入口不同而不同：自定义 `jwt_login_required` 返回 `{code, error, message}`；DRF 认证失败返回 `{detail}` 或带 `code` 的 DRF 错误体。
- 不少函数视图只写了 `if request.method == 'GET'` 或 `if request.method == 'POST'` 而没有 `else` 分支，非预期方法会因返回 `None` 触发 Django 500，而不是 405；方法约束完整的主要是 `@api_view`、`@require_http_methods` 与显式 `request.method` 校验的视图。
- 404 既有 JSON 也有 `raise Http404`/`get_object_or_404` 导致的 HTML 404（例如图片接口、DKT 页面内部调用）。
- 错误处理普遍较宽（`except Exception` 后返回 500 并带 `str(e)`），可能泄露内部异常信息；详见 §8。

### 4.5 分页、过滤与查询参数

项目没有全局分页或过滤后端：未配置 DRF 分页类，也没有统一的 filter backend。分页与过滤由各视图手工实现，规则不统一。

页面路由的分页与筛选（使用 Django `Paginator`，参数为查询串）：

| 路径 | 分页参数 | 默认每页 | 过滤/查询参数 |
| --- | --- | --- | --- |
| `/user/users/` | 无 | 不分页 | `q`、`attribute`、`gender`、`status`（`active`/`pending`） |
| `/user/classes/` | `page` | 10 | `q`、`grade` |
| `/user/classes/mine/` | `page`（仅 HTML 模式） | 10 | `q`；`Accept: application/json` 时返回不分页的 `{results: [{id, name}]}` |
| `/question/problems/` | `page`、`per_page` | 10，最大 200 | `q`、`subject`、`type`、`difficulty` |
| `/question/knowledge-points/` | `page` | 20 | `q` |
| `/grading/submissions/` | `page` | 25 | `status`、`problem`、`student`（由 `SubmissionFilterForm` 解析） |
| `/assignment/assignments/` | `page` | 20 | `search_query` 或 `q`、`class_filter`、`teacher_filter`、`status` 或 `status_filter` |
| `/user/teachers/pending/`、`/user/classes/<int:class_id>/` 等其余页面 | 无 | 不分页 | 无或仅路径参数 |

API 路由的分页与过滤：

- `GET /api/v1/questions/search/`：支持 `keyword`、`kp_id`、`subject_id`、`problem_type_id`、`page`；每页固定 21 条；响应 `{success, data, total, page, total_pages}`。学生账号会被 `authorized_subjects` 过滤；`page` 由 `int()` 直接转换，非法值可能触发 500。
- `GET /api/v1/submissions/`（`showMySubmissions`）：支持 `page`（默认 1）、`limit`（默认 20，范围 1–100）、`offset`（存在时覆盖 `page` 计算）、`querycounts`（正整数，截断结果总数）、`sort_by`（`submitted_time`、`score`、`created_at` 加 `:asc`/`:desc`，默认 `submitted_time:desc`）、`filter_by`（可重复，支持 `status:...`、`question_type:...`、`problem_id:...`；`status` 兼容历史别名）与 `user_id`（仅 `user_attribute >= 3` 可查询他人，否则 403；用户不存在 404）。响应 `{data, total_count, page, has_more}`，不返回 `limit`。
- `GET /api/v1/students/search/`：`q` 为空时返回全部学生（不分页），非空时最多返回 `[:20]` 条；响应 `{results: [{id, text}]}`；学生账号只返回自己。
- `GET /api/v1/questions/random/`：支持 `subject_id`、`problem_type_id`、`kp_id`；学生同样受授权科目限制；未找到返回 404 `{error: 'No questions available'}`。
- `GET /api/v1/classes/<int:class_id>/assignments/`、`GET /api/v1/assignments/<int:assignment_id>/submissions/`、`GET /api/v1/students/me/assignments/`、`GET /api/v1/classes/<int:class_id>/members/`、BKT 轨迹/画像接口等均不分页，返回完整列表。
- 题目搜索接口 `GET /api/v1/questions/meta/` 与 `GET /api/v1/questions/<int:question_id>/` 无分页；后者带缓存（缓存键 `question:detail:{id}`，基础 TTL 300s，详见 [DOC-04](./04-question-bank.md)），命中后仍会对学生复查 `authorized_subjects`。
- BKT 画像接口（`GET /bkt/students/<int:student_id>/` 与 `GET /api/v1/students/<int:student_id>/knowledge-profile/`）支持 `refresh=true` 强制刷新；学生 30 分钟冷却，冷却中返回 429。

### 4.6 CSRF 与 APPEND_SLASH

- CSRF：`MIDDLEWARE` 包含 `django.middleware.csrf.CsrfViewMiddleware`。网页端 Session 认证的写操作必须携带 CSRF token（模板表单普遍使用 `{% csrf_token %}`）；DRF 的 `SessionAuthentication` 对已通过 Session 认证的 API 请求同样执行 CSRF 校验；SimpleJWT Bearer 请求不依赖 CSRF。
- 显式 `@csrf_exempt` 的视图（按当前 URL 可达的路由）：
  - 用户/认证：`/api/v1/auth/wechat/`（`wx_login`）、`/api/v1/users/<int:user_id>/edit/`（`wx_user_edit`）、`/api/v1/classes/join/`（`userAddClass`）、`/api/v1/classes/<int:class_id>/leave/`（`quit_class`）、`/api/v1/users/me/avatar/`（`wx_upload_avatar`）、`/api/v1/classes/<int:class_id>/members/<int:user_id>/`（`wx_remove_class_member`）。
  - 题库：`/api/v1/questions/random/`（GET 视图也加了 `@csrf_exempt`，实际无影响）、`/api/v1/uploads/images/`（`wx_upload_image`）。
  - 作业：`/api/v1/assignments/`（`push_assignment`）、`/api/v1/assignments/batch/`（`batch_push_assignments`）、`/api/v1/assignments/<int:assignment_id>/update/`（`update_assignment`）、`/api/v1/assignments/<int:assignment_id>/delete/`（`delete_assignment`）。
  - 批改：`/api/v1/submissions/`（`submission_collection`，内部调用的 `submissionprocess` 也标记了 `@csrf_exempt`）、`/api/v1/submissions/redo/`（`wx_redo_problem`）、`/api/v1/assignments/<int:assignment_id>/submissions/`（`getSubmissionsByAssignmentId`）。
  - 基线未挂载视图 `userManageModule/views.py::create_class` 也带 `@csrf_exempt`，但当前无路由；该函数重构后已删除。
- 部分 Web 写操作通过 `GET` 链接触发且视图不校验方法（`user_delete`、`approve_teacher`、`reject_teacher`），因此不受 CSRF 保护（GET 不属于 CSRF 校验范围）；详见 §8。
- `APPEND_SLASH`：`settings.py` 没有覆盖该配置，Django 默认 `True`，且 `MIDDLEWARE` 包含 `CommonMiddleware`。当前所有业务路由都带结尾斜杠，正常请求不会触发补斜杠；请求缺少结尾斜杠（如 `/api/v1`）会先 301 重定向。Django 4.2 在 `DEBUG=True` 时对需要补斜杠的 `POST`/`PUT`/`PATCH` 会抛出 `RuntimeError`，生产环境则可能因 301 导致客户端丢失请求体或改变方法。测试 `tests/test_url_convention.py` 强制所有非 `media` 路由以 `/` 结尾。
- 媒体路由由 `django.conf.urls.static.static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)` 仅在 `DEBUG=True` 时追加，其正则路径不以斜杠结尾，测试中通过 `ALLOW_PATTERN_PREFIXES = ('^media/',)` 豁免。

### 4.7 URL 命名与命名空间现状

所有 12 个路由模块均声明了 `app_name`；页面 include 显式传 `namespace`，API 聚合入口对每个 `api_urls` 使用空前缀 include 且没有再传 `namespace` 参数，Django 会使用各模块的 `app_name` 作为实例命名空间，因此 API 路由的全限定名形如 `user_api:token`、`bkt_api:class_analytics`。

| 路由文件 | `app_name` | 挂载前缀 / 方式 | 条数 | 有效命名空间 |
| --- | --- | --- | --- | --- |
| `userManageModule/urls.py` | `user` | `/user/`，`include(..., namespace='user')` | 22 | `user` |
| `questionManageModule/urls.py` | `question` | `/question/`，`include(..., namespace='question')` | 13 | `question` |
| `gradingModule/urls.py` | `grading` | `/grading/`，`include(..., namespace='grading')` | 4 | `grading` |
| `assignmentAndClassModule/urls.py` | `assignment` | `/assignment/`，`include(..., namespace='assignment')` | 2 | `assignment` |
| `bktModule/urls.py` | `bkt` | `/bkt/`，`include(..., namespace='bkt')` | 8 | `bkt` |
| `dktModule/urls.py` | `dkt` | `/dkt/`，`include(..., namespace='dkt')`（旧 namespace `dkt_app`，路径不变，见 [DOC-10](./10-modularization.md)） | 3 | `dkt` |
| `userManageModule/api_urls.py` | `user_api` | `/api/v1/` 下空字符串 include | 13 | `user_api` |
| `questionManageModule/api_urls.py` | `question_api` | `/api/v1/` 下空字符串 include | 8 | `question_api` |
| `gradingModule/api_urls.py` | `grading_api` | `/api/v1/` 下空字符串 include | 5 | `grading_api` |
| `assignmentAndClassModule/api_urls.py` | `assignment_api` | `/api/v1/` 下空字符串 include | 9 | `assignment_api` |
| `bktModule/api_urls.py` | `bkt_api` | `/api/v1/` 下空字符串 include | 6 | `bkt_api` |
| `dktModule/api_urls.py` | `dkt_api` | `/api/v1/` 下空字符串 include | 1 | `dkt_api` |

现状判断：

- 所有业务路径以 `/` 结尾；`key=value` 形式路径参数为 0 处；路由名均为 snake_case；静态核对未发现重复全限定名或完全相同的路径（`tests/test_url_convention.py` 亦断言这些约束）。
- 根路由的 `dashboard`、`student_assignments` 没有命名空间前缀；`assignment` 命名空间下的路由名只有 `list`、`detail`，没有遵循 `<app>_<resource>_<action>` 的完整格式。
- 页面命名空间与 API 命名空间存在同名局部路由名（例如 `submission_detail`、`class_analytics`、`learning_event`、`student_prediction`、`student_mastery`、`user_create`），全限定名不冲突，但检索和引用时需要带命名空间。
- 路径参数大多数使用 `<int:...>`；例外是 BKT 的 `/bkt/classes/<str:class_id>/analytics/` 与 `/api/v1/classes/<str:class_id>/analytics/`，这两个视图实际执行 `className.objects.get(id=class_id)`，语义上是整型主键。
- 类教师移除路径 `/user/classes/<int:class_id>/teachers/<int:teacher_id>/remove/` 中的 `teacher_id` 实际是 `ClassTeacher.id`（关联表主键），不是 `User.id`。
- 页面与接口的边界存在两处反向渗漏：`/api/v1/` 下有 4 条 Session 认证的非纯 JWT 接口（`/api/v1/users/` 实际是管理员 HTML 表单视图，`/api/v1/students/search/` 是 Session JSON，`/api/v1/subjects/` 与 `/api/v1/problem-types/` 是管理员 AJAX JSON）；`/bkt/` 下有 6 条返回 JSON 的 DRF 视图（`student_knowledge_profile`、`predict_student_performance`、`class_knowledge_analytics`、`knowledge_point_parameters`、`process_learning_event`、`migrate_bkt_data`），它们不在 `bkt_api` 命名空间内。
- 没有 `me` 路径参数解析：`/api/v1/students/me/stats/`、`/api/v1/students/me/assignments/`、`/api/v1/users/me/` 均为静态路径段，题目/学生相关接口使用 `<int:student_id>`。

## 5. 数据模型

无（接口字段引用各卷 TBL，数据字典见 [DOC-02](./02-data-model.md)）。

## 6. 接口

### 6.1 编号与阅读说明

- 编号规则：`API-<域>-<三位序号>`；域代码与归属见 [DOC-00](./00-document-standard.md) 第 4 节。本卷分配的编号覆盖全部实际注册路由：业务路由 96 条，另登记 2 条基础设施路由（`API-SYS-002` Django Admin、`API-SYS-003` DEBUG 媒体静态路由），表中共 98 行。
- 路径均从根 URLConf 展开，包含前缀，逐字对应代码中的 `path()` 拼接结果；根 `path('', core_views.dashboard)` 在表中写为 `/`。
- 方法列：`GET / POST` 表示两种方法均可用；`POST（GET 仅重定向）` 表示视图只在 POST 执行业务逻辑，GET 也返回 302 而不执行业务；标注 `（未限制方法）` 表示函数视图未检查 `request.method`（任何方法都会进入函数；按视图逻辑可能产生副作用或返回异常结果）。DRF `@api_view` 的方法集合受 `@api_view([...])` 限制。
- 认证与权限列：`公开` = 无认证装饰器；`Session` = 登录态；`管理员` = `user_attribute >= 3`；`教师` = `user_attribute >= 2`；`学生` = `user_attribute == 1`；`JWT` = 通过 `Authorization: Bearer` 且由 `jwt_login_required` 校验；`仅本人`/`仅本班`/`仅作业拥有者` 等按视图内实际校验标注；没有校验的地方明确写“未校验”。
- 视图列：函数写 `path/to/file.py::func`；基线 `X/views.py::func` 在重构后对应 `X/views/` 包内同名函数（见卷首同步说明）；类写 `path/to/file.py::ClassName` 或标明 DRF 类；不写行号。
- “对应设计卷”按业务归属列 DOC；页面与接口的细节以对应卷为准，本卷只负责路由与通用约定。

### 6.2 系统与根路由（SYS）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-SYS-001 | GET | `/` | `IntelligentHomeworkGradingSystem/views.py::dashboard` | Session 登录（`login_required`）；学生 302 到 `/student/assignments/`；教师/管理员按各自数据范围渲染工作台 | `IntelligentHomeworkGradingSystem` | DOC-01、DOC-03 |
| API-SYS-002 | GET / POST（Django Admin 内置，内部子路由不逐条展开） | `/admin/` | `django.contrib.admin.site.urls`（Django 内置） | Session + Django Admin 的 staff/superuser 校验；不纳入业务路由统计 | `IntelligentHomeworkGradingSystem`（Django Admin） | DOC-01 |
| API-SYS-003 | GET（仅在 `DEBUG=True` 时注册） | `/media/<path>` | `django.conf.urls.static.static` 注入的媒体服务 | 无认证（开发模式静态文件服务）；不纳入业务路由统计 | `IntelligentHomeworkGradingSystem` | DOC-01 |

### 6.3 认证（AUTH）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-AUTH-001 | GET / POST | `/user/login/` | `userManageModule/views.py::login_view` | 公开；POST 表单 `username`、`password`；成功建立 Session 并跳转 `next` 或 `user:user_list`；停用账号提示待审核 | `userManageModule` | DOC-03 |
| API-AUTH-002 | GET / POST（未限制方法） | `/user/logout/` | `userManageModule/views.py::logout_view` | 公开；调用 `logout` 后 302 到 `user:login`；GET 即可触发登出 | `userManageModule` | DOC-03 |
| API-AUTH-003 | GET / POST | `/user/register/` | `userManageModule/views.py::user_register` | 公开；教师注册（`user_attribute=2`）创建后 `is_active=False` 待审核，其它角色直接激活；成功后跳转登录页 | `userManageModule` | DOC-03 |
| API-AUTH-004 | POST | `/api/v1/auth/token/` | `TokenObtainPairView`（DRF 类） | 公开；DRF 解析 JSON/form/multipart；请求 `username`、`password`；成功 `{refresh, access}`；失败 DRF 401 `{detail}` | `userManageModule` | DOC-03 |
| API-AUTH-005 | POST | `/api/v1/auth/token/refresh/` | `TokenRefreshView`（DRF 类） | 公开；请求 `refresh`；成功 `{access}`（`ROTATE_REFRESH_TOKENS=False`）；失败 DRF 401 | `userManageModule` | DOC-03 |
| API-AUTH-006 | POST | `/api/v1/auth/wechat/` | `userManageModule/views.py::wx_login` | 公开；JSON `{code}`；调用微信换取 `openid`，按 `openid` 查找或创建 `User`，签发 `{refresh, access, user_id}`；`@csrf_exempt`；异常 400/401/500 `{error}` | `userManageModule` | DOC-03 |

### 6.4 用户（USR）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-USR-001 | GET / POST | `/user/profile/` | `userManageModule/views.py::user_profile` | Session 登录；仅当前用户；POST `nickName`、`phone` 更新 | `userManageModule` | DOC-03 |
| API-USR-002 | GET | `/user/users/` | `userManageModule/views.py::user_list` | Session，管理员（>=3）；支持 `q`、`attribute`、`gender`、`status` 筛选，无分页 | `userManageModule` | DOC-03 |
| API-USR-003 | GET / POST | `/user/users/new/` | `userManageModule/views.py::user_add` | Session，管理员（>=3）；渲染表单或 `UserAddForm` 保存后跳转 `/user/users/` | `userManageModule` | DOC-03 |
| API-USR-004 | GET / POST | `/user/users/<int:user_id>/edit/` | `userManageModule/views.py::user_edit` | Session，管理员（>=3）；可改资料/班级/授权科目；仅超级管理员可设置 `user_attribute=4`（否则回列表页） | `userManageModule` | DOC-03 |
| API-USR-005 | GET / POST（未限制方法） | `/user/users/<int:user_id>/delete/` | `userManageModule/views.py::user_delete` | Session，管理员（>=3）；任何方法立即删除用户；模板用 GET 链接触发 | `userManageModule` | DOC-03 |
| API-USR-006 | GET | `/user/teachers/pending/` | `userManageModule/views.py::pending_teachers` | Session，管理员（>=3）；列出 `is_active=False` 且 `user_attribute=2` 的账号 | `userManageModule` | DOC-03 |
| API-USR-007 | GET / POST（未限制方法） | `/user/teachers/<int:user_id>/approve/` | `userManageModule/views.py::approve_teacher` | Session，管理员（>=3）；任何方法执行审核通过（`is_active=True`）；模板用 GET 链接触发 | `userManageModule` | DOC-03 |
| API-USR-008 | GET / POST（未限制方法） | `/user/teachers/<int:user_id>/reject/` | `userManageModule/views.py::reject_teacher` | Session，管理员（>=3）；任何方法直接删除该教师账号；模板用 GET 链接触发 | `userManageModule` | DOC-03 |
| API-USR-009 | PATCH / PUT | `/api/v1/users/me/` | `userManageModule/views.py::UserProfileUpdateView`（DRF 类） | DRF `IsAuthenticated`（JWT 或 Session）；仅 `request.user`；成功 `{message, data}`；修改密码需 `current_password`、`new_password`、`confirm_password` | `userManageModule` | DOC-03 |
| API-USR-010 | POST | `/api/v1/users/me/avatar/` | `userManageModule/views.py::wx_upload_avatar` | JWT；仅当前用户；multipart `avatar` 或 `file`；`@csrf_exempt`；成功 `{success, url}` | `userManageModule` | DOC-03 |
| API-USR-011 | GET / POST | `/api/v1/users/` | `userManageModule/views.py::user_add` | Session，管理员（>=3）；实际落到 HTML 表单/重定向视图（非 JSON），与 `/user/users/new/` 复用同一视图 | `userManageModule` | DOC-03 |
| API-USR-012 | GET / POST（未限制方法） | `/api/v1/users/<int:user_id>/` | `userManageModule/views.py::wx_user_list` | JWT；任意登录用户可查任意 `user_id`，未校验归属；返回 `{data}` | `userManageModule` | DOC-03 |
| API-USR-013 | GET / POST | `/api/v1/users/<int:user_id>/edit/` | `userManageModule/views.py::wx_user_edit` | JWT；任意登录用户可改任意 `user_id`（未校验归属，可更新 `attribute`、`gender`、`phone`、`nickName`、`avatarUrl`、`class_in_id`）；`@csrf_exempt`；GET 返回 `{user, classNameList}`，POST 返回 `{user}` | `userManageModule` | DOC-03 |
| API-USR-014 | GET | `/api/v1/students/search/` | `userManageModule/class_views.py::search_students_api` | Session 登录（`login_required`，非 JWT）；`q` 检索学生，学生账号仅返回本人；无 `q` 返回全部学生；返回 `{results}` | `userManageModule` | DOC-03 |

### 6.5 班级（CLS）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-CLS-001 | GET | `/user/classes/` | `userManageModule/class_views.py::class_list_view` | Session，管理员（>=3）；`q`、`grade`、`page`（10/页） | `userManageModule` | DOC-03 |
| API-CLS-002 | GET | `/user/classes/mine/` | `userManageModule/class_views.py::my_class_list_view` | Session 登录；`Accept: application/json` 时返回 `{results: [{id, name}]}`（教师只列所在班级，管理员/超管列全部），否则 HTML 分页（10/页） | `userManageModule` | DOC-03 |
| API-CLS-003 | GET / POST | `/user/classes/new/` | `userManageModule/class_views.py::class_create_view` | Session，教师（>=2）；成功后跳转班级列表 | `userManageModule` | DOC-03 |
| API-CLS-004 | GET / POST | `/user/classes/join/` | `userManageModule/class_views.py::class_join_by_code_view` | Session，学生（`user_attribute == 1`）；表单 `class_code`；成功跳转我的班级 | `userManageModule` | DOC-03 |
| API-CLS-005 | GET | `/user/classes/<int:class_id>/` | `userManageModule/class_views.py::class_detail_view` | Session，管理员（>=3）；展示成员与任课教师 | `userManageModule` | DOC-03 |
| API-CLS-006 | GET / POST | `/user/classes/<int:class_id>/edit/` | `userManageModule/class_views.py::class_edit_view` | Session，管理员（>=3）；使用 `ClassForm` 更新 | `userManageModule` | DOC-03 |
| API-CLS-007 | GET / POST | `/user/classes/<int:class_id>/delete/` | `userManageModule/class_views.py::class_delete_view` | Session，管理员（>=3）；GET 显示确认页；POST `action=delete`，有成员时需 `confirm_unlink=yes` 才解除关联并删除 | `userManageModule` | DOC-03 |
| API-CLS-008 | POST（GET 仅重定向） | `/user/classes/<int:class_id>/students/add/` | `userManageModule/class_views.py::class_add_student_view` | Session，管理员（>=3）；使用 `AddStudentToClassForm`；完成后 302 到班级详情 | `userManageModule` | DOC-03 |
| API-CLS-009 | POST（GET 仅重定向） | `/user/classes/<int:class_id>/students/<int:student_id>/remove/` | `userManageModule/class_views.py::class_remove_student_view` | Session，管理员（>=3）；从 `className.members` 移除学生；完成后 302 | `userManageModule` | DOC-03 |
| API-CLS-010 | POST（GET 仅重定向） | `/user/classes/<int:class_id>/teachers/add/` | `userManageModule/class_views.py::class_add_teacher_view` | Session，管理员（>=3）；创建 `ClassTeacher`（班级、教师、科目）；重复任教给出提示；完成后 302 | `userManageModule` | DOC-03 |
| API-CLS-011 | POST（GET 仅重定向） | `/user/classes/<int:class_id>/teachers/<int:teacher_id>/remove/` | `userManageModule/class_views.py::class_remove_teacher_view` | Session，管理员（>=3）；`teacher_id` 实际是 `ClassTeacher.id`，按 `class_obj=class_id` 过滤后删除；完成后 302 | `userManageModule` | DOC-03 |
| API-CLS-012 | POST | `/api/v1/classes/join/` | `userManageModule/views.py::userAddClass` | JWT + `student_required`（`user_attribute == 1`）；JSON `class_code`；成功 `{success, message, class_info}`；已加入或空码 400；班码不存在 404；`@csrf_exempt` | `userManageModule` | DOC-03 |
| API-CLS-013 | GET | `/api/v1/classes/<int:class_id>/members/` | `userManageModule/views.py::get_class_members` | JWT；任意登录用户可查任意班级成员，未校验班级归属/角色；返回 `{data: [{id, name, avatar, uid}]}` | `userManageModule` | DOC-03 |
| API-CLS-014 | DELETE | `/api/v1/classes/<int:class_id>/members/<int:user_id>/` | `userManageModule/views.py::wx_remove_class_member` | JWT；管理员（>=3）或该班创建者/班主任；移除成功 `{success, message}`；`@csrf_exempt` | `userManageModule` | DOC-03 |
| API-CLS-015 | POST | `/api/v1/classes/<int:class_id>/leave/` | `userManageModule/views.py::quit_class` | JWT；当前用户需在班级中；成功 `{success, message}`；不在班级 400，班级不存在 404；`@csrf_exempt` | `userManageModule` | DOC-03 |

### 6.6 题库（QST）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-QST-001 | GET | `/question/problems/` | `questionManageModule/views.py::question_list` | Session，管理员（>=3）；`q`、`subject`、`type`、`difficulty`、`page`、`per_page`（默认 10，最大 200） | `questionManageModule` | DOC-04 |
| API-QST-002 | GET / POST | `/question/problems/new/` | `questionManageModule/views.py::question_create` | Session，管理员（>=3）；POST 创建 `ProblemContent`、`Problem`、可选 `Answer` 与知识点/标签；成功后重建布隆索引 | `questionManageModule` | DOC-04 |
| API-QST-003 | GET / POST | `/question/problems/import/` | `questionManageModule/views.py::question_batch_import_json` | Session，管理员（>=3）；GET 渲染上传页；POST multipart `json_file`、`default_subject_id`、`default_problem_type_id`；解析后写入 Session 并重定向审核页 | `questionManageModule` | DOC-04 |
| API-QST-004 | GET | `/question/problems/import-template/` | `questionManageModule/views.py::download_import_template` | Session，管理员（>=3）；返回带 `Content-Disposition: attachment` 的 JSON 模板 | `questionManageModule` | DOC-04 |
| API-QST-005 | GET / POST | `/question/problems/import/review/` | `questionManageModule/views.py::question_import_review` | Session，管理员（>=3）；读取 Session `import_review_data`，POST 批量创建题目并清理 Session；无数据时重定向上传页 | `questionManageModule` | DOC-04 |
| API-QST-006 | POST（GET 仅重定向） | `/question/problems/batch/` | `questionManageModule/views.py::question_batch_action` | Session，管理员（>=3）；POST `action` 取 `delete`、`disable` 或 `enable`，配合 `selected_ids`；清理相关缓存并重建布隆 | `questionManageModule` | DOC-04 |
| API-QST-007 | GET | `/question/problems/<int:question_id>/` | `questionManageModule/views.py::question_detail` | Session，管理员（>=3）；渲染 HTML 详情页 | `questionManageModule` | DOC-04 |
| API-QST-008 | GET / POST | `/question/problems/<int:question_id>/edit/` | `questionManageModule/views.py::question_update` | Session，管理员（>=3）；事务内更新题目/内容/答案/知识点/标签等；更新后删除 `question:detail:{id}` 缓存 | `questionManageModule` | DOC-04 |
| API-QST-009 | GET / POST | `/question/problems/<int:question_id>/delete/` | `questionManageModule/views.py::question_delete` | Session，管理员（>=3）；GET 显示确认页，POST 物理删除题目并清缓存、重建布隆 | `questionManageModule` | DOC-04 |
| API-QST-010 | GET | `/question/knowledge-points/` | `questionManageModule/views.py::knowledge_point_list` | Session，管理员（>=3）；`q`、`page`（20/页） | `questionManageModule` | DOC-04 |
| API-QST-011 | GET / POST | `/question/knowledge-points/new/` | `questionManageModule/views.py::knowledge_point_create` | Session，管理员（>=3）；POST `name`、`subject`、`description` | `questionManageModule` | DOC-04 |
| API-QST-012 | GET / POST | `/question/knowledge-points/<int:kp_id>/edit/` | `questionManageModule/views.py::knowledge_point_update` | Session，管理员（>=3）；更新名称、所属科目与描述 | `questionManageModule` | DOC-04 |
| API-QST-013 | GET / POST | `/question/knowledge-points/<int:kp_id>/delete/` | `questionManageModule/views.py::knowledge_point_delete` | Session，管理员（>=3）；仅 POST 执行删除，GET 重定向回列表 | `questionManageModule` | DOC-04 |
| API-QST-014 | GET | `/api/v1/questions/meta/` | `questionManageModule/views/meta_views.py::problem_meta_data`（在 `questionManageModule/api_urls.py` 注册；基线在 `assignmentAndClassModule/views.py`，重构后已迁入本模块） | JWT；任意登录用户；返回启用题型、全部科目、标签、全部知识点；异常返回 `{success: false, error}` 500 | `questionManageModule` | DOC-04 |
| API-QST-015 | GET | `/api/v1/questions/random/` | `questionManageModule/views.py::wx_question_detail_random` | JWT；学生受 `authorized_subjects` 过滤；支持 `subject_id`、`problem_type_id`、`kp_id`；按 DKT/薄弱知识点随机；成功 `{question: {id, content, problem_type}}`；无题 404 `{error}` | `questionManageModule` | DOC-04、DOC-07 |
| API-QST-016 | GET | `/api/v1/questions/search/` | `questionManageModule/views.py::wx_search_questions` | JWT；学生受授权科目过滤；`keyword`、`kp_id`、`subject_id`、`problem_type_id`、`page`（固定 21/页）；返回 `{success, data, total, page, total_pages}` | `questionManageModule` | DOC-04 |
| API-QST-017 | GET | `/api/v1/questions/<int:question_id>/` | `questionManageModule/views.py::wx_get_question_by_id` | JWT；仅返回 `is_active=True` 题目；命中 Redis 缓存后学生仍校验科目授权；成功 `{success: true, question}`；不存在/下架 404，无权限 403 | `questionManageModule` | DOC-04 |
| API-QST-018 | GET | `/api/v1/students/me/stats/` | `questionManageModule/views.py::wx_get_student_stats` | JWT；返回当前登录用户的已批改提交数与 `StudentMastery` 列表；成功 `{success: true, data: {total_questions, avg_mastery, stats_list}}` | `questionManageModule` | DOC-04 |
| API-QST-019 | POST | `/api/v1/subjects/` | `questionManageModule/views.py::ajax_create_subject` | Session，管理员（>=3）；`@require_http_methods(["POST"])`；JSON `{name, code?}`；成功 201 `{id, name}`；非 JWT | `questionManageModule` | DOC-04 |
| API-QST-020 | POST | `/api/v1/problem-types/` | `questionManageModule/views.py::ajax_create_problem_type` | Session，管理员（>=3）；`@require_http_methods(["POST"])`；JSON `{name, code?}`；成功 201 `{id, name}`；非 JWT | `questionManageModule` | DOC-04 |
| API-QST-021 | POST | `/api/v1/uploads/images/` | `questionManageModule/views.py::wx_upload_image` | JWT，教师及以上（`user_attribute >= 2`）；multipart `file` 或 `image`；`@csrf_exempt`；成功 `{success, url}`，校验失败 400 `{code, error}` | `questionManageModule` | DOC-04 |

### 6.7 作业（ASN）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-ASN-001 | GET | `/student/assignments/` | `assignmentAndClassModule/views.py::student_homework` | 公开（HTML）；用户已登录时渲染上下文包含新签发的 `initial_access_token`、`initial_refresh_token`、`initial_user_id`、`initial_username` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-002 | GET | `/assignment/assignments/` | `assignmentAndClassModule/views.py::assignment_list_web` | Session，管理员（>=3）；`search_query`/`q`、`class_filter`、`teacher_filter`、`status`/`status_filter`、`page`（20/页） | `assignmentAndClassModule` | DOC-05 |
| API-ASN-003 | GET | `/assignment/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views.py::assignment_detail_web` | Session，管理员（>=3）；展示学生状态、提交率、平均分 | `assignmentAndClassModule` | DOC-05 |
| API-ASN-004 | POST | `/api/v1/assignments/` | `assignmentAndClassModule/views.py::push_assignment` | JWT；未校验角色（任意登录用户）；DRF `@api_view(['POST'])`；`@csrf_exempt`；`@transaction.atomic`；同时创建题目、作业与学生 `AssignmentStatus` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-005 | POST | `/api/v1/assignments/batch/` | `assignmentAndClassModule/views.py::batch_push_assignments` | JWT；未校验角色；按 `problems` 列表批量发布已有题目；`@csrf_exempt`；`@transaction.atomic` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-006 | GET | `/api/v1/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views.py::get_student_homework_detail` | JWT；当前用户须属于 `assignment.target_class`，否则 403；DRF GET；返回 `{data}`，包含作业、题目、提交与评分信息 | `assignmentAndClassModule` | DOC-05 |
| API-ASN-007 | POST | `/api/v1/assignments/<int:assignment_id>/update/` | `assignmentAndClassModule/views.py::update_assignment` | JWT；仅 `assignment.teacher` 本人可改（管理员非本人也 403）；DRF POST；`@csrf_exempt`；`@transaction.atomic`；同时更新作业与关联题目 | `assignmentAndClassModule` | DOC-05 |
| API-ASN-008 | DELETE / POST | `/api/v1/assignments/<int:assignment_id>/delete/` | `assignmentAndClassModule/views.py::delete_assignment` | JWT；教师（>=2）且仅本人布置的作业，或管理员（>=3）；DELETE 与 POST 均可；级联删除 `AssignmentStatus`，保留 `Submission`；`@csrf_exempt` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-009 | GET | `/api/v1/students/me/assignments/` | `assignmentAndClassModule/views.py::student_assignments` | JWT；按当前用户所在班级查询作业；支持请求头 `ClassId` 过滤；返回 `{success, data}`；未加入班级返回空列表与 `message` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-010 | GET | `/api/v1/classes/<int:class_id>/assignments/` | `assignmentAndClassModule/views.py::teacher_get_assignments` | JWT；按 `teacher=request.user` 过滤（任意角色只能看到自己发布的作业）；返回 `{data}` | `assignmentAndClassModule` | DOC-05 |
| API-ASN-011 | GET | `/api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views.py::teacher_get_assignments_detail` | JWT；`teacher=request.user` 且 `target_class__id=class_id`，否则 404；返回 `{data}`（含编辑所需题目信息与 `custom_prompt`） | `assignmentAndClassModule` | DOC-05 |
| API-ASN-012 | GET | `/api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/students/` | `assignmentAndClassModule/views.py::teacher_get_students_assignments_list` | JWT；`teacher=request.user` 且 `target_class__id=class_id`，否则 404；返回全班学生 `{data}`，未提交用 `AssignmentStatus.NOT_SUBMITTED` | `assignmentAndClassModule` | DOC-05 |

### 6.8 批改（GRD）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-GRD-001 | GET | `/grading/submissions/` | `gradingModule/views.py::submission_list` | Session，管理员（>=3）；`SubmissionFilterForm` 过滤 `status`、`problem`、`student`；`page`（25/页） | `gradingModule` | DOC-05 |
| API-GRD-002 | POST（GET 仅重定向） | `/grading/submissions/batch/` | `gradingModule/views.py::submission_batch_action` | Session，管理员（>=3）；POST `action` 取 `regrade` 或 `delete`，配合 `selected_ids`；`regrade` 重置状态为 `STATUS_PENDING`、清空分数并投递 Celery 任务 | `gradingModule` | DOC-05 |
| API-GRD-003 | GET | `/grading/submissions/<int:submission_id>/` | `gradingModule/views.py::submission_detail` | Session，管理员（>=3）；渲染 HTML 详情 | `gradingModule` | DOC-05 |
| API-GRD-004 | POST（GET 仅重定向） | `/grading/submissions/<int:submission_id>/regrade/` | `gradingModule/views.py::regrade_submission_view` | Session，管理员（>=3）；POST 将提交重置为 `STATUS_PENDING`、清空分数、写入提示并投递 `process_and_grade_submission`；GET 302 回列表 | `gradingModule` | DOC-05 |
| API-GRD-005 | GET / POST | `/api/v1/submissions/` | `gradingModule/views.py::submission_collection`（GET 调 `showMySubmissions`，POST 调 `submissionprocess`） | 路由本身未加装饰器，内部分派到两个均带 `@jwt_login_required` 的视图，等效 JWT；`@csrf_exempt`；POST 以 JWT 用户为准并忽略客户端 `userId`；GET 支持分页与过滤（见 §4.5） | `gradingModule` | DOC-05 |
| API-GRD-006 | POST | `/api/v1/submissions/redo/` | `gradingModule/views.py::wx_redo_problem` | JWT；学生需具备题目所属科目授权，否则 403；JSON 或表单 `problem_id`/`questionId`；只校验资格、不修改历史；成功 `{code: 200, success: true, can_redo: true, problem_id, previous_submission_id, message}`；`@csrf_exempt` | `gradingModule` | DOC-05 |
| API-GRD-007 | GET | `/api/v1/submissions/<int:submission_id>/` | `gradingModule/views.py::getASubmission` | JWT；`user_attribute < 2` 时只能查看自己的提交，否则 403；教师/管理员（>=2）可查看任意提交；返回扁平对象，不含 `success` | `gradingModule` | DOC-05 |
| API-GRD-008 | GET（未限制方法） | `/api/v1/submissions/<int:submission_id>/image/` | `gradingModule/views.py::serve_submission_image` | 无认证、无权限校验（公开）；返回 `image/jpeg` 字节流，`Content-Disposition: inline`；提交无图片或不存在时 `raise Http404` | `gradingModule` | DOC-05 |
| API-GRD-009 | GET | `/api/v1/assignments/<int:assignment_id>/submissions/` | `gradingModule/views.py::getSubmissionsByAssignmentId` | JWT + `user_attribute >= 2`（教师/管理员），学生 403；返回该作业下全部提交的 JSON 数组（`safe=False`）；`@csrf_exempt` | `gradingModule` | DOC-05 |

### 6.9 贝叶斯知识追踪（BKT）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-BKT-001 | GET | `/bkt/students/dashboard/` | `bktModule/views.py::bkt_student_dashboard` | Session 登录；渲染 `bkt_student_dashboard.html` | `bktModule` | DOC-06 |
| API-BKT-002 | GET | `/bkt/classes/dashboard/` | `bktModule/views.py::bkt_class_dashboard` | Session 登录；`user_attribute < 2` 时渲染 `backend_sys_base_page.html` 错误提示（HTTP 200），否则渲染班级看板 | `bktModule` | DOC-06 |
| API-BKT-003 | GET | `/bkt/students/<int:student_id>/` | `bktModule/views.py::student_knowledge_profile` | DRF `@api_view(['GET'])` + Session `login_required`；学生仅可查看本人（否则 403），教师/管理员可查看任意学生；`refresh=true` 受 30 分钟冷却（学生 429）；返回 DRF JSON `{success, data, refreshed, time_left}` | `bktModule` | DOC-06 |
| API-BKT-004 | POST | `/bkt/students/<int:student_id>/prediction/` | `bktModule/views.py::predict_student_performance` | DRF `@api_view(['POST'])` + Session `login_required`；未校验角色与 `student_id` 归属；请求 `knowledge_point_ids`；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-005 | GET | `/bkt/classes/<str:class_id>/analytics/` | `bktModule/views.py::class_knowledge_analytics` | DRF GET + Session 登录 + `user_attribute >= 2`；`<str:class_id>` 实际按 `className.id` 查询；无分析数据时 404 `{success: false, error}`；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-006 | GET | `/bkt/knowledge-points/<int:kp_id>/parameters/` | `bktModule/views.py::knowledge_point_parameters` | DRF GET + Session 登录 + `user_attribute >= 3`；`get_or_create` 对应 `BKTKnowledgeModel`；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-007 | POST | `/bkt/learning-events/` | `bktModule/views.py::process_learning_event` | **无认证**（DRF `@api_view(['POST'])`，无 `login_required`/`jwt_login_required`，默认 `AllowAny`）；请求 `student_id`、`knowledge_point_id`、`is_correct`、`submission_id`；返回 `{success, data: {mastery_probability, probability_change, improvement}}` | `bktModule` | DOC-06 |
| API-BKT-008 | POST | `/bkt/maintenance/migrate/` | `bktModule/views.py::migrate_bkt_data` | DRF POST + Session 登录 + `user_attribute >= 3`；`type` 取 `full`、`knowledge_points`、`submissions`、`states`、`parameters`；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-009 | GET | `/api/v1/students/<int:student_id>/knowledge-profile/` | `bktModule/views.py::wx_student_knowledge_profile` | DRF GET + JWT；学生仅可查看本人（否则 403）；`refresh=true` 受 30 分钟冷却（学生 429）；返回 `{success, data, refreshed, time_left}` | `bktModule` | DOC-06 |
| API-BKT-010 | POST | `/api/v1/students/<int:student_id>/prediction/` | `bktModule/views.py::wx_predict_student_performance` | DRF POST + JWT；未校验角色与 `student_id` 归属；请求 `knowledge_point_ids`；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-011 | GET | `/api/v1/students/<int:student_id>/knowledge-points/<int:kp_id>/state/` | `bktModule/views.py::wx_student_kp_state` | DRF GET + JWT；学生仅可查看本人（否则 403）；无学习记录返回 404 `{success: false, error}`；返回扁平状态字段与 `success: true` | `bktModule` | DOC-06 |
| API-BKT-012 | GET | `/api/v1/students/<int:student_id>/knowledge-points/<int:kp_id>/traces/` | `bktModule/views.py::wx_student_kp_traces` | DRF GET + JWT；学生仅可查看本人（否则 403）；返回 `{success: true, count, data}`，按 `attempt_time` 正序 | `bktModule` | DOC-06 |
| API-BKT-013 | GET | `/api/v1/classes/<str:class_id>/analytics/` | `bktModule/views.py::wx_class_knowledge_analytics` | DRF GET + JWT + `user_attribute >= 2`；`<str:class_id>` 实际按 `className.id` 查询；返回 `{success, data}` | `bktModule` | DOC-06 |
| API-BKT-014 | POST | `/api/v1/learning-events/` | `bktModule/views.py::wx_process_learning_event` | **无认证**（DRF `@api_view(['POST'])`，无认证装饰器，默认 `AllowAny`）；与 API-BKT-007 逻辑基本重复；返回 `{success, data}` | `bktModule` | DOC-06 |

### 6.10 深度知识追踪（DKT）

| API 编号 | 方法 | 路径 | 视图 | 认证与权限 | 所属模块 | 对应设计卷 |
| --- | --- | --- | --- | --- | --- | --- |
| API-DKT-001 | GET | `/dkt/students/` | `dktModule/views.py::student_list_view` | Session 登录；仅 `user_attribute in [2, 3, 4]` 显示学生列表，其他角色渲染 `student_list.html` 错误提示（HTTP 200） | `dktModule` | DOC-07 |
| API-DKT-002 | GET | `/dkt/students/<int:student_id>/mastery/` | `dktModule/views.py::view_student_mastery` | Session 登录；仅教师/管理员/超管（`in [2, 3, 4]`），其他角色渲染 `my_mastery.html` 错误提示（HTTP 200）；内部调用 `get_student_mastery_view` | `dktModule` | DOC-07 |
| API-DKT-003 | GET | `/dkt/my-mastery/` | `dktModule/views.py::my_mastery_view` | Session 登录；学生查看本人预测；教师/管理员渲染 `student_list_view` 的学生列表（直接调用函数并返回渲染结果，不是 HTTP 重定向） | `dktModule` | DOC-07 |
| API-DKT-004 | GET | `/api/v1/students/<int:student_id>/mastery/` | `dktModule/views.py::get_student_mastery_view` | **无认证、无权限校验**（普通 Django 视图，未加装饰器）；返回扁平 JSON（`student_id`、`student_name`、`knowledge_dim`、`mastery_predictions`、`exercise_sequence`、`concept_labels`、`avg_mastery_history`、`last_concept_mastery`、`current_avg_mastery`、`exercise_times`、`concept_mastery_history`）；无数据返回 `message` 与空数组；异常 500 `{error}` | `dktModule` | DOC-07 |

## 7. 权限、事务与异常

### 7.1 权限

- 角色仍以 `User.user_attribute` 整型编码为准：管理员类页面要求 `>= 3`，教师类功能要求 `>= 2`，学生操作要求 `== 1`；没有使用 Django `Group`/`Permission` 判权。
- 网页端页面路由主要通过 `login_required`、`admin_required`、`teacher_required`、`student_required` 判权，未通过时返回 302 跳转；`bktModule` 的班级看板与 `dktModule` 的两个页面以“渲染错误模板 + HTTP 200”表示无权限，而不是 403。
- 小程序 JWT 路由主要依靠 `jwt_login_required`，再在视图内部按角色/归属补充校验；当前多处缺口直接影响权限模型：
  - 无认证：`API-GRD-008`（提交图片）、`API-BKT-007` 与 `API-BKT-014`（学习事件，可修改 BKT 状态）、`API-DKT-004`（任意学生 DKT 掌握度）。
  - 任意登录用户可越权：`API-USR-012`（读任意用户）、`API-USR-013`（改任意用户，且可改 `attribute`）、`API-ASN-004`/`API-ASN-005`（发布作业未校验教师角色）、`API-CLS-013`（读任意班级成员）、`API-BKT-010`（预测任意学生）、`API-QST-014`（任意 JWT 用户获取题库元数据）。
  - `/api/v1/` 下存在 4 条 Session-only 路由：`API-USR-011`（HTML 管理员表单）、`API-USR-014`、`API-QST-019`、`API-QST-020`；JWT 小程序若只带 Bearer token 调用会得到登录跳转而非 JSON。
- 作业批改 API 的所有权规则不一致：`update_assignment` 只允许 `assignment.teacher` 本人（管理员也会 403），`delete_assignment` 允许教师本人或管理员，`teacher_get_assignments*` 只按 `teacher=request.user` 过滤，`get_student_homework_detail` 按班级成员判断。
- `submission_collection` 虽然路由本身没有装饰器，但 GET/POST 分别转发到 `showMySubmissions`/`submissionprocess`，两者都有 `@jwt_login_required`，因此整体等效 JWT；POST 以 JWT 的 `request.user` 为准，忽略客户端提交的 `userId`。
- 使用 DRF `@api_view` 的 Session 视图（如 BKT 的 `predict_student_performance`、`migrate_bkt_data`）在 Session POST 时受 CSRF 校验；使用 JWT Bearer 的 `@api_view` 请求不触发 SessionAuthentication 的 CSRF 校验。

### 7.2 事务边界

| 场景 | 代码位置/入口 | 事务与副作用边界 |
| --- | --- | --- |
| 发布作业 | `assignmentAndClassModule/views.py::push_assignment` | 使用 `@transaction.atomic` 包住创建 `Answer`、`ProblemContent`、`Problem`、`Assignment`、批量 `AssignmentStatus`；但函数内 `try/except` 捕获异常后直接 `return Response`，没有重新抛出，事务可能提交部分已写入的数据 |
| 批量发布作业 | `assignmentAndClassModule/views.py::batch_push_assignments` | 同样使用 `@transaction.atomic`；循环创建多个作业，遇到不存在的题目直接 `return Response(status=400)`，已创建的作业不会因该返回而回滚 |
| 更新作业 | `assignmentAndClassModule/views.py::update_assignment` | 使用 `@transaction.atomic`，更新作业与关联 `Problem`；`except Exception` 捕获后返回 500，同样可能保留部分写入 |
| 删除作业 | `assignmentAndClassModule/views.py::delete_assignment` | 调用 `assignment.delete()`；依赖 ORM 级联删除 `AssignmentStatus`，不删除历史 `Submission`；未显式包裹事务 |
| 提交作答 | `gradingModule/views.py::submissionprocess` | 使用 `with transaction.atomic()` 包住 `Submission.objects.create` 与 `AssignmentStatus` 的 `get_or_create`/更新；提交记录与作业状态要么同时落库要么都不落库；事务块结束后才调用 `process_and_grade_submission.delay` 投递 Celery；`status=PENDING`、`score=None` |
| 重新批改 | `gradingModule/views.py::regrade_submission_view`、`submission_batch_action` | 逐条保存状态/分数/提示后投递 `process_and_grade_submission`；没有显式事务；多条批量重批中途失败可能只重置部分记录 |
| 题目创建/更新/删除/批量操作 | `questionManageModule/views.py::handle_problem_creation`、`question_update`、`question_delete`、`question_batch_action` | `handle_problem_creation` 与 `question_update` 内部各自使用 `transaction.atomic`（`question_update` 的缓存删除也在 `with` 块内）；数据库写入后调用 `delete_question_detail_cache` 与 `rebuild_question_index()`；缓存与布隆属于进程内/Redis 外部状态，不随数据库事务回滚，两者也不是原子操作 |
| 题目导入审核 | `questionManageModule/views.py::question_import_review` | 逐个题目调用 `handle_problem_creation`，每个题目各自事务；单个失败记录到 `error_items` 继续处理下一条，最后清理 Session 数据 |
| 学习事件/画像刷新 | `bktModule/views.py::process_learning_event`、`wx_process_learning_event`、画像 `refresh` 分支 | 视图层没有显式事务或幂等键；直接调用 `BKTService` 并返回结果；异常时返回 500 JSON；重复调用会再次进入服务层处理 |
| 文件上传 | `coreModule/uploads.py::save_image`（根 `file_uploads.py` 为兼容 shim）与各上传视图 | `default_storage.save` 先落盘，再由视图更新数据库字段（如 `User.wx_avatar`）；数据库保存失败时不会自动删除已保存文件 |

### 7.3 异常与降级

- 认证失败：JWT 路由按 §4.1 返回 401 JSON；DRF 认证失败返回 `{detail}`；网页路由 302 到登录页；CSRF 失败由 Django 中间件返回 403。
- 批改链路：提交接口立即返回 `{id, message}`，不等待 VLM；后续状态通过 `Submission.status`（`PENDING` → `GRADING` → `GRADED`，异常落到 `COMPILE_ERROR` / `RUNTIME_ERROR`）体现，小程序轮询 `GET /api/v1/submissions/<int:submission_id>/`；Celery、幂等与掌握度/BKT 更新细节见 [DOC-05](./05-assignment-and-grading.md)。
- 图片参数降级：`gradingModule/tasks.py::build_image_payload` 在 `SERVER_BASE_URL` 为公网可达地址时把 `{SERVER_BASE_URL}/api/v1/submissions/{id}/image/` 交给 VLM；本地/内网地址时读取 `submission.submitted_image` 转成 `data:` URL；文件缺失时返回 `None`，调用方据此跳过批改并记录错误（`tests/test_p1_hardening.py` 锁定该行为）。
- 外部微信登录：`wx_login` 通过 `requests.get` 调微信接口，缺少 `openid` 返回 401 `{error}`，网络或内部异常返回 500 `{error}`；不等待本地数据库事务之外的重试。
- 上传校验：`save_image` 对缺失文件、超过 5MB、扩展名不在白名单抛 `ValueError`，`wx_upload_avatar` / `wx_upload_image` 捕获后返回 400 `{code: 400, error}`；批量导入文件错误通过 Django messages 提示并重定向，而不是 JSON。
- BKT 刷新限制：学生 30 分钟内重复 `refresh=true` 返回 429，带 `time_left` 与 `can_refresh_at`；教师/管理员不受此限。
- 404/500 混合：缺对象时有的视图返回 JSON `{error}`/`{success: false, error}`，有的 `raise Http404` 或 `get_object_or_404` 返回 HTML 404；`DEBUG=True` 时 Django 调试页可能暴露异常栈；多个视图捕获异常后直接返回 `str(e)`，存在信息泄露风险。
- 缓存影响：`wx_get_question_by_id` 先经 `question_may_exist` 做穿透防护，缓存命中后仍复查学生科目权限；缓存与激活题目索引的细节见 [DOC-04](./04-question-bank.md)。

## 8. 约束与已知问题

### 8.1 路由统计

按业务路由口径（不含 Django Admin 与 `DEBUG` 媒体静态路由）：

| 统计维度 | 数量 | 说明 |
| --- | --- | --- |
| 业务路由总数 | 96 | 页面路由 54 条 + `/api/v1/` 接口路由 42 条 |
| 页面路由 | 54 | 含根 `dashboard` 与根挂载的 `/student/assignments/` |
| `/api/v1/` 接口路由 | 42 | 6 个 `api_urls.py` 合计；其中 4 条为 Session 认证（含 1 条 HTML 表单） |
| 基础设施路由（不计入 96） | 2 | Django Admin（API-SYS-002）与 `DEBUG` 媒体（API-SYS-003） |
| 本卷 API 表总行数 | 98 | 96 条业务路由 + 2 条基础设施路由 |

按 USR/CLS 等业务域统计（含基础设施 SYS）：

| 域代码 | 条数 | 所属设计卷 | 说明 |
| --- | --- | --- | --- |
| `AUTH` | 6 | DOC-03 | 登录/登出/注册、JWT 获取/刷新、微信登录 |
| `USR` | 14 | DOC-03 | 个人中心、用户管理、教师审核、用户小程序接口、学生检索 |
| `CLS` | 15 | DOC-03 | 班级管理页面与班级成员小程序接口 |
| `QST` | 21 | DOC-04 | 题库/知识点页面、题目读取、元数据创建、图片上传 |
| `ASN` | 12 | DOC-05 | 作业页面、作业发布/修改/删除/查询接口 |
| `GRD` | 9 | DOC-05 | 批改页面、提交/重做/图片/作业提交列表接口 |
| `BKT` | 14 | DOC-06 | 看板、画像、预测、分析、学习事件、迁移接口 |
| `DKT` | 4 | DOC-07 | DKT 页面与掌握度接口 |
| `SYS` | 3 | DOC-01、DOC-03 | `/` 首页 + Admin + 媒体；其中 1 条计入业务路由 |

按 URLConf 所属模块统计：

| 模块目录 | 页面路由 | `/api/v1/` 接口路由 | 合计 | 备注 |
| --- | --- | --- | --- | --- |
| `userManageModule` | 22 | 13 | 35 | 含 token/refresh 视图注册与 Session 的 `/api/v1/students/search/` |
| `questionManageModule` | 13 | 8 | 21 | 含 `questions/meta`（基线视图实现位于 `assignmentAndClassModule`，重构后由本模块提供，见 [DOC-10](./10-modularization.md)）与 `students/me/stats` |
| `gradingModule` | 4 | 5 | 9 | 含公开的提交图片接口 |
| `assignmentAndClassModule` | 3 | 9 | 12 | 页面含根挂载的 `/student/assignments/` |
| `bktModule` | 8 | 6 | 14 | `/bkt/` 下 6 条页面前缀路由实际返回 JSON |
| `dktModule` | 3 | 1 | 4 | `/api/v1/students/<int:student_id>/mastery/` 无认证 |
| `IntelligentHomeworkGradingSystem` | 1 | 0 | 1 | 仅首页 `dashboard` |
| 合计 | 54 | 42 | 96 | 另有 Admin 与 DEBUG 媒体路由 2 条 |

按认证方式粗分：匿名/公开入口 11 条（见 §4.1）；其余路由由 Session 与 JWT 承担；`/api/v1/` 中明确为 Session-only 的有 4 条（`/api/v1/users/`、`/api/v1/students/search/`、`/api/v1/subjects/`、`/api/v1/problem-types/`）；`/api/v1/` 中可匿名访问的有 6 条（`/api/v1/auth/token/`、`/api/v1/auth/token/refresh/`、`/api/v1/auth/wechat/`、`/api/v1/submissions/<int:submission_id>/image/`、`/api/v1/learning-events/`、`/api/v1/students/<int:student_id>/mastery/`）。

### 8.2 与 URL_SPEC 的差异核查摘要

当前代码核查结果与 `docs/URL_SPEC.md` 的记载存在以下关键差异（详细逐项对照见附录 A）：

- URL_SPEC §1 记载的“101 条路由、2 处 `key=value`、2 处缺尾斜杠、四套命名体系、仅 bkt/dkt 有 `app_name`”是规范化前的审计结论，已被当前代码超越：当前业务路由 96 条，`key=value` 0 处，缺尾斜杠 0 处（业务路由），12 个 URLConf 均有 `app_name`，页面与 API 已分离到 `/api/v1/` 聚合入口。
- URL_SPEC §9 记载 2026-10-31 在 `refactor/url-normalization` 分支落地改造、实际 89 条业务路由；当前基线为 96 条，多出的 7 条在本卷中已逐条列出：`API-USR-010`（头像上传）、`API-GRD-006`（重做申请）、`API-QST-021`（通用图片上传）、`API-ASN-008`（删除作业）、`API-CLS-014`（移除班级成员）、`API-BKT-011`（知识点 BKT 状态）、`API-BKT-012`（知识点学习轨迹）。
- URL_SPEC §4 中仍写旧路径与旧行为（例如 `submission-image` 被描述为 `/grading/submission-image/<id>/`，由 `tasks.py` 拼接），而当前 `gradingModule/tasks.py::build_image_payload` 已改为拼接 `{SERVER_BASE_URL}/api/v1/submissions/{id}/image/`，并实现了本地/内网地址的 base64 回退（`tests/test_p1_hardening.py` 覆盖）。
- URL_SPEC §4.9 的 `me` 别名未实现；§4.2/§4.5 规划的同一路径合并（用户详情/编辑、作业详情/更新）未合并，采用 §9 记录的拆分实现；`my_mastery` 未迁入 API；学习事件仍为 `/bkt/learning-events/` 与 `/api/v1/learning-events/` 两条路径；`legacy_urls.py` 未保留。
- URL_SPEC §5/§8 提及的 `legacy_urls.py`、`ENABLE_LEGACY_URLS` 在仓库中不存在；旧路径不提供兼容入口。
- 本卷无法把 URL_SPEC 当作“未落地规划”整体引用：它自身 §9 已记录大部分改造已实施，且与当前代码基本吻合，但统计数字与少量实现细节已过期；后续若重跑规范化，需要先更新 URL_SPEC 的现状基线。

### 8.3 路由命名与路径问题

| 检查项 | 当前代码事实 | 影响 / 说明 | 与 URL_SPEC 对照 |
| --- | --- | --- | --- |
| 完全重复的路径或路由名 | 静态核对未发现完全相同的完整路径或全限定名；`tests/test_url_convention.py` 有重复名称/重复路径断言 | 无完全重复注册 | URL_SPEC §1 的重复路由问题已不存在；§9 声称 0 重复与代码一致 |
| `key=value` 路径参数 | 0 处；全部使用 `<int:...>` 或 `<str:class_id>` | 无历史 `assignment_id=`、`class_id=` 风格 | URL_SPEC §1 审计的 2 处已修复 |
| 缺尾斜杠 | 业务路由 0 处；`media` 正则豁免 | 正常调用不受 301 丢失 body 影响 | URL_SPEC §1 审计的 2 处已修复 |
| 同一操作多条路径（语义重复） | `user_add` 同时映射 `/user/users/new/` 与 `/api/v1/users/`；`userAddClass` 与 `class_join_by_code_view` 分别处理 `/api/v1/classes/join/` 与 `/user/classes/join/`；学习事件有 `/bkt/learning-events/` 与 `/api/v1/learning-events/`；BKT 画像/预测/班级分析各有 `/bkt/...` 与 `/api/v1/...` 两套实现；DKT 掌握度有页面内部调用与 API 路由 | 调用方可能走错入口；认证/返回格式不一致；维护时需同步多处 | URL_SPEC 目标曾要求收敛删除部分重复路由；当前仍有上述语义别名，且 `/api/v1/users/` 落回 HTML 表单尤为特殊 |
| 命名不一致 | `assignment` 命名空间仅 `list`、`detail`；页面与 API 局部路由名重复（`submission_detail`、`class_analytics`、`learning_event`、`student_prediction`、`student_mastery` 等）；请求/响应字段 snake_case 与 camelCase 混用；`teacher_id` 是 `ClassTeacher.id` | 反查路由名时必须加命名空间；字段名易错；`teacher_id` 语义误用风险 | URL_SPEC 的命名统一只完成了一部分，未完全达到 `<app>_<resource>_<action>` |
| 路径参数转换器 | 除 BKT 的两条 `classes/<str:class_id>/analytics/` 外均为 `<int:...>`；BKT 视图实际用 `className.objects.get(id=class_id)` | `<str:class_id>` 可接收任意字符串，非数字或不存在时在视图内触发异常（多被捕获为 500），与整型主键语义不符 | URL_SPEC 原则 2 要求路径参数一律 `<int:xxx>`；此处未完全符合 |
| 页面/接口边界 | `/api/v1/` 存在 4 条 Session 路由：`/api/v1/users/`（HTML 表单 `user_add`）、`/api/v1/students/search/`、`/api/v1/subjects/`、`/api/v1/problem-types/`；`/bkt/` 下 6 条页面前缀路由返回 JSON（BKT-003~BKT-008） | 小程序按 `/api/v1/` 约定调用时可能拿到 302/HTML；页面前缀下的 JSON 接口无法通过 `bkt_api` 命名空间统一管理 | URL_SPEC 原则 1 的“页面与接口彻底分离”未完全实现 |
| 未挂载视图 | 基线 `IntelligentHomeworkGradingSystem/views.py::helloWorld`、`userManageModule/views.py::class_add`、`create_class`、`class_detail` 定义了函数但不在任何 `urls.py` 中（重构后：上述函数与 `generate_class_code` 均已删除） | 原为死代码/旧接口残留；重构后已清理 | 不属于 URL_SPEC 已列项；重构已完成清理 |
| 路由测试与 CI 注释 | `tests/test_url_convention.py` 实际包含 8 个测试方法（无 `key=value`、尾斜杠、snake_case、无重复名、无重复路径、API 命名空间、LOGIN_URL 可解析、登录落地页存在）；基线 `.github/workflows/url-ci.yml` 注释写“6 条路由规范断言” | 测试本身覆盖完整；注释过期易误导评审 | 重构后统一 CI（`.github/workflows/ci.yml`，旧 `.github/workflows/url-ci.yml` 已删除）已取消 paths 过滤、先 `compileall` 再全量 `python manage.py test --noinput -v 2`，旧“6 条”注释已移除 |

### 8.4 认证、权限与安全相关已知问题

- **提交图片公开可读**：`API-GRD-008` 的 `serve_submission_image` 没有 `login_required` 或 `jwt_login_required`；`gradingModule/api_urls.py` 的注释声称“需要登录态与权限校验，不能放静态目录”，与实现不一致。任何知道 `submission_id` 的请求方可读取任意学生作答图片。
- **学习事件写入接口无认证**：`API-BKT-007` 与 `API-BKT-014` 均无认证装饰器，匿名请求可提交 `student_id`、`knowledge_point_id`、`is_correct`，直接改变 `BKTStudentState`/`LearningTrace`；两视图逻辑重复，且注释分别声称 Session/JWT 认证。
- **DKT 掌握度接口无认证**：`API-DKT-004` 直接暴露 `get_student_mastery_view`，匿名请求可按 `student_id` 读取学生姓名、知识点掌握度预测和作答序列。
- **用户接口越权与提权风险**：`API-USR-012` 任意 JWT 用户可读任意 `user_id` 的用户信息；`API-USR-013` 任意 JWT 用户可改任意 `user_id` 的 `attribute`（`User.user_attribute`）、`gender`、`phone` 等字段，且没有校验 `request.user.id == user_id`，可将用户（含自己）的 `user_attribute` 改为 4，绕过业务层的角色判权。
- **角色校验缺失**：`API-ASN-004`、`API-ASN-005` 只要求 JWT 登录，未校验 `user_attribute >= 2`，学生账号可创建题目与作业；`API-CLS-013` 任意 JWT 用户可读取任意班级成员；`API-BKT-010` 任意 JWT 用户可预测任意学生；`API-QST-014` 任意 JWT 用户可获取启用题型、科目、标签、知识点。
- **管理员规则不一致**：`update_assignment` 仅允许 `assignment.teacher` 本人（管理员非本人 403）；`delete_assignment` 允许教师本人或管理员；`get_student_homework_detail` 仅按班级成员判断，管理员不自动具备权限；`teacher_get_assignments*` 只返回 `teacher=request.user` 的作业。
- **Session 与 JWT 边界混用**：`/api/v1/users/`（USR-011）实际上是管理员 HTML 表单视图 `user_add`，`/api/v1/students/search/`（USR-014）、`/api/v1/subjects/`（QST-019）、`/api/v1/problem-types/`（QST-020）只接受 Session；小程序按 `/api/v1/` 前缀携带 Bearer token 访问会得到 302 或 HTML。反过来，`/bkt/` 下的 BKT 画像/预测/分析/参数/学习事件/迁移接口（BKT-003~BKT-008）返回 JSON 且使用 Session。
- **GET 触发写操作**：`user_delete`（USR-005）、`approve_teacher`（USR-007）、`reject_teacher`（USR-008）没有方法校验，模板用 `<a href>` GET 链接调用，绕过 CSRF 保护且可被预取/爬虫误触发；`logout_view`（AUTH-002）同样接受 GET。多个只写 `if request.method == 'GET'` 或 `if request.method == 'POST'` 的函数视图在其它方法下会因缺少返回值而变成 500，而不是 405。
- **开放重定向风险**：`login_view` 登录成功后执行 `redirect(next_url or 'user:user_list')`，`next_url` 直接取 `request.GET.get('next')`，未校验是否站内地址。
- **页面泄露 token**：`student_homework`（ASN-001）在用户已登录时把新签发的 `access` 与 `refresh` token 放入模板上下文（`initial_access_token`、`initial_refresh_token`），任何可访问该页面的已登录用户（包括通过浏览器访问的教师/管理员）的 token 会出现在 HTML 中。
- **异常信息回显**：多个视图捕获 `Exception` 后把 `str(e)` 放进 JSON 响应（例如 `problem_meta_data`、BKT 多个接口、`update_assignment`、`wx_user_edit`、`wx_upload_*` 等）；`DEBUG=True` 时 Django 调试页还会返回堆栈。
- **项目记忆风险对照**：`docs/PROJECT_MEMORY.md` 的 R10（URL 命名四套体系）在当前代码中**已过期**（规范化改造已落地，仅剩 §8.3 的残余问题）；R7（AI 批改依赖图片公网可达、`tasks.py` 拼旧路径）**已修复**（PROJECT_MEMORY 中的旧路径描述已过期）：当前 `build_image_payload` 已改用新路由 `/api/v1/submissions/<int:submission_id>/image/` 并实现本地 base64 回退（测试覆盖），但若改动该路由仍需同步 `gradingModule/tasks.py` 与 `tests/test_p1_hardening.py`。

### 8.5 图片/文件访问接口的权限要点

- `API-GRD-008`（`GET /api/v1/submissions/<int:submission_id>/image/`，视图 `gradingModule/views.py::serve_submission_image`）：
  - 当前实现无任何认证/权限装饰器，也没有在函数体内检查 `request.user` 与 `submission.student` 的关系；只要 `submission_id` 存在且 `submitted_image` 非空，就返回 `HttpResponse(submission.submitted_image, content_type='image/jpeg')`，`Content-Disposition: inline`。提交不存在或没有图片时 `raise Http404`（返回 Django 404 页面）。
  - 返回的 `Content-Type` 固定写死为 `image/jpeg`，与上传文件的真实扩展名（png/gif/webp/bmp）不一定一致。
  - 该 URL 被 `gradingModule/tasks.py::build_image_payload` 用 `settings.SERVER_BASE_URL` 拼接为 `{SERVER_BASE_URL}/api/v1/submissions/{submission.id}/image/` 交给 VLM；当 `SERVER_BASE_URL` 的主机不是公网可达地址（`localhost`、`0.0.0.0`、私有地址、`.local` 等）时，任务改为读取本地文件并编码成 `data:{mime};base64,...`。`tests/test_p1_hardening.py::ImagePayloadTest` 锁定了公网 URL 的精确路径与本地 base64 回退行为。
  - 改动约束：任何路径调整、权限加入或 Content-Type 修正必须同步修改 `gradingModule/tasks.py::build_image_payload` 与 `tests/test_p1_hardening.py`；如果直接给图片接口加登录/JWT 校验，VLM 通过公网 URL 拉图将失败，必须改为 base64 内联、签名 URL 或专门的内部代理方案。该接口是 `docs/URL_SPEC.md` §4.4 和 PROJECT_MEMORY R7 重点提醒的高影响点。
  - `gradingModule/api_urls.py` 的注释与实现不一致，应在后续重构中明确“公开可读”还是“鉴权读取”的产品决策，并补齐测试。
- 其它文件访问：
  - `/media/<path>` 仅在 `DEBUG=True` 时由 Django `static()` 直接暴露，无权限校验；`coreModule/uploads.py::save_image`（根 `file_uploads.py` 为兼容 shim）的保存目录为 `media/avatars/...` 与 `media/uploads/YYYY/MM/...`，`Submission.submitted_image` 保存于 `media/submissions/...`；生产环境必须由 Web 服务器配置访问策略，不能假设 Django 会做鉴权。
  - `API-USR-010`（头像上传）与 `API-QST-021`（通用图片上传）校验文件大小上限与扩展名后返回绝对 URL，不校验上传者与业务对象关系（头像只能改本人，通用图片要求教师及以上）；上传文件一旦写入 MEDIA 目录可被任何拿到 URL 的用户访问。
  - 批改/作业详情接口也会返回图片地址（例如 `getASubmission` 使用 `request.build_absolute_uri(submission.submitted_image.url)`，`get_student_homework_detail` 直接返回 `submitted_image.url`），头像与通用图片上传接口同样返回指向 MEDIA 的 URL；需与上述 MEDIA 暴露策略一起评估。
  - `API-QST-004`（下载导入模板）返回带 `Content-Disposition: attachment` 的 JSON 模板，需要 Session 管理员，不是敏感文件接口。

### 8.6 响应、配置与测试约束

- 响应格式不统一已在 §4.3 列出；其中三个典型差异容易导致客户端解析失败：`gradingModule/views/api.py::submissionprocess` 的 GET 分支返回裸数组（当前 `submission_collection` 的 GET 分派到 `showMySubmissions`，不会走到该分支），而 `showMySubmissions` 返回 `{data, total_count, page, has_more}`；`/api/v1/assignments/<int:assignment_id>/submissions/` 返回裸数组而同类接口返回 `{data}`；错误体在 `{error}`、`{success: false, error}`、`{code, error, message}`、DRF `{detail}` 与纯文本之间切换。
- 429 仅出现在 BKT 画像强制刷新冷却；项目未配置 DRF throttling，其它接口没有速率限制；也未配置全局分页与权限类。
- `settings.py` 中 `DEFAULT_PARSER_CLASSES`、`DEFAULT_AUTHENTICATION_CLASSES`、`SIMPLE_JWT`、`LOGIN_URL='/user/login/'`、`CSRF_TRUSTED_ORIGINS`、`ALLOWED_HOSTS`、`SERVER_BASE_URL` 是接口行为的关键配置项；`CSRF_TRUSTED_ORIGINS`/`ALLOWED_HOSTS` 包含需要部署前收敛的手工维护条目（不在此重复具体值），`DEBUG` 必须通过环境变量在生产关闭。
- `APPEND_SLASH` 未显式配置，依赖 Django 默认 `True`；若未来关闭该类中间件或改变默认行为，需要同步检查所有 miss-slash 路径。测试 `tests/test_url_convention.py` 只检查配置后的路由表，不会在运行时模拟缺失斜杠请求。
- 测试现状：重构后 `tests/` 共 8 个测试模块（共 68 个测试方法）——`tests/test_url_convention.py` 8 个方法守护路由约定；`tests/test_authorization.py` 8 个方法覆盖提交越权、提交详情越权、作业提交列表越权等；`tests/test_p1_hardening.py` 10 个方法覆盖图片 URL/base64 与题目缓存索引回退；`tests/test_migrations.py` 3 个方法守护迁移；`tests/test_module_naming.py`（6）、`tests/test_architecture.py`（7）、`tests/test_decorators.py`（15）守护命名/旧目录清理、分层依赖与装饰器契约；新增 `tests/test_ci_guard.py`（11）守护 CI 配置与各模块 `tests.py` 入口；`userManageModule/tests.py` 保留 16 个既有 `TestCase` 方法并补充模块级 `SimpleTestCase`，其余 5 个业务模块的 `tests.py` 均为模块级 `SimpleTestCase`（路由反向解析、公开导出/兼容 shim 与模块级 import 边界）；批改状态机、BKT 状态更新、掌握度计算等行为回归测试仍待补齐。
- CI 工作流已统一为 `.github/workflows/ci.yml`（旧 `.github/workflows/url-ci.yml` 已删除，见 [docs/CI.md](../CI.md)）：无 paths 过滤，包含 secret-scan、static-checks、no-torch-smoke、django-tests（Python 3.10/3.11 + MySQL 8 + Redis 7）与 windows-smoke；其中 static-checks 先 `python -m compileall` 并校验模块目录命名，django-tests 依次执行 `python manage.py check`、`python manage.py makemigrations --check --dry-run` 与全量 `python manage.py test --noinput -v 2`（覆盖 `tests/` 与各 App `tests.py`），并在 Job Summary 导出不含 Admin 的路由清单；旧注释中“6 条路由规范断言”已移除。

## 9. 关联文档

- 规范与索引：[DOC-00 设计文档规范](./00-document-standard.md)、[设计文档索引](./README.md)
- 设计卷：
  - [DOC-01 系统架构](./01-architecture.md)
  - [DOC-02 数据模型](./02-data-model.md)
  - [DOC-03 用户与认证](./03-user-and-auth.md)
  - [DOC-04 题库](./04-question-bank.md)
  - [DOC-05 作业与批改](./05-assignment-and-grading.md)
  - [DOC-06 BKT](./06-bkt.md)
  - [DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)
  - [DOC-08 接口规格与全量路由清单（本卷）](./08-api-spec.md)
- 数据表（完整字典见 [DOC-02](./02-data-model.md)）：[TBL-001 User](./02-data-model.md#tbl-001-user)、[TBL-002 className](./02-data-model.md#tbl-002-classname)、[TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)；其余 TBL-003 ~ TBL-021 见 [DOC-02](./02-data-model.md)。
- 背景文档：[URL 规范化规划](../URL_SPEC.md)、[项目记忆与风险台账](../PROJECT_MEMORY.md)、[仓库根 README](./README.md)、旧接口文档 api_structure.md（已过时，已在本次整理中移除，见 DOC-00 第 10 节）
- 代码目录与关键文件：
  - 项目配置：[IntelligentHomeworkGradingSystem/urls.py](../../IntelligentHomeworkGradingSystem/urls.py)、[IntelligentHomeworkGradingSystem/settings.py](../../IntelligentHomeworkGradingSystem/settings.py)
  - API 聚合：[apiModule/v1/urls.py](../../apiModule/v1/urls.py)
  - 用户与班级：[userManageModule/urls.py](../../userManageModule/urls.py)、[userManageModule/api_urls.py](../../userManageModule/api_urls.py)、[userManageModule/views/](../../userManageModule/views/)、[userManageModule/class_views.py](../../userManageModule/class_views.py)（顶层 shim）、[userManageModule/decorators.py](../../userManageModule/decorators.py)
  - 题库：[questionManageModule/urls.py](../../questionManageModule/urls.py)、[questionManageModule/api_urls.py](../../questionManageModule/api_urls.py)、[questionManageModule/views/](../../questionManageModule/views/)
  - 作业：[assignmentAndClassModule/urls.py](../../assignmentAndClassModule/urls.py)、[assignmentAndClassModule/api_urls.py](../../assignmentAndClassModule/api_urls.py)、[assignmentAndClassModule/views/](../../assignmentAndClassModule/views/)
  - 批改：[gradingModule/urls.py](../../gradingModule/urls.py)、[gradingModule/api_urls.py](../../gradingModule/api_urls.py)、[gradingModule/views/](../../gradingModule/views/)、[gradingModule/tasks.py](../../gradingModule/tasks.py)
  - BKT：[bktModule/urls.py](../../bktModule/urls.py)、[bktModule/api_urls.py](../../bktModule/api_urls.py)、[bktModule/views/](../../bktModule/views/)
  - DKT：[dktModule/urls.py](../../dktModule/urls.py)、[dktModule/api_urls.py](../../dktModule/api_urls.py)、[dktModule/views/](../../dktModule/views/)
  - 上传公共逻辑：[coreModule/uploads.py](../../coreModule/uploads.py)（根 `file_uploads.py` 为兼容 shim）
- 测试与 CI：
  - [tests/test_url_convention.py](../../tests/test_url_convention.py)
  - [tests/test_authorization.py](../../tests/test_authorization.py)
  - [tests/test_p1_hardening.py](../../tests/test_p1_hardening.py)
  - [tests/test_migrations.py](../../tests/test_migrations.py)
  - [tests/test_module_naming.py](../../tests/test_module_naming.py)
  - [tests/test_architecture.py](../../tests/test_architecture.py)
  - [tests/test_decorators.py](../../tests/test_decorators.py)
  - [tests/test_ci_guard.py](../../tests/test_ci_guard.py)
  - [.github/workflows/ci.yml](../../.github/workflows/ci.yml)
  - [.github/workflows/release.yml](../../.github/workflows/release.yml)
  - [CI/CD 与发布流程](../CI.md)

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
| v1.1 | 2026-12-25 | 项目组 | 同步统一 CI 工作流 `.github/workflows/ci.yml` 与 `tests/test_ci_guard.py`，旧 `.github/workflows/url-ci.yml` 已删除；补充 [docs/CI.md](../CI.md) 链接；测试现状同步 8 个测试模块与各业务模块 `tests.py` 状态 |

## 附录 A 与 docs/URL_SPEC.md 的关系

### A.1 定位

本卷是当前基线代码的**现状（as-built）接口规格与全量路由清单**，一切结论以 `urls.py`、`api_urls.py`、`apiModule/v1/urls.py` 与视图代码为准。`docs/URL_SPEC.md` 是一份 URL 规范化改造规格：其 §1–§8 记录改造前的审计结论与目标态，§9 则记录了 2026-10-31 在 `refactor/url-normalization` 分支上的实施结果。因此不能把 URL_SPEC 整体当作“尚未落地的规划”；它的 §1–§8 审计数字已过期，§9 的改造结果与当前基线代码基本一致，但仍有若干未实现项、实现差异和后续新增路由未登记。

### A.2 已实现 / 未实现差异核查

| 核查项 | URL_SPEC 的记载 | 当前代码核查（本卷结论） | 结论 |
| --- | --- | --- | --- |
| 路由总数 | §1：101 条；§4.8：目标约 95 条；§9：实际 89 条 | 96 条业务路由（54 页面 + 42 API，不含 Admin/media）；另 2 条基础设施路由 | 规范化已落地；比 §9 多 7 条后续新增路由（见 §8.2），需更新 URL_SPEC 或差异台账 |
| `key=value` 路径参数 | §1：2 处 | 0 处 | 已实现（旧审计过期） |
| 缺尾斜杠 | §1：2 处 | 业务路由 0 处；`media` 正则按测试豁免 | 已实现（旧审计过期） |
| 页面与接口分离 | §2 原则 1、§5 Step 1：页面 `/<app>/`、接口 `/api/v1/` | 已建立 `apiModule/v1/urls.py` + 6 个 `api_urls.py`；页面 6 个 include 均带 namespace（DKT 页面 namespace 由 `dkt_app` 改为 `dkt`，路径不变，见 [DOC-10](./10-modularization.md)） | 主干已实现；但 `/api/v1/` 仍有 4 条 Session 认证路由（其中 1 条为 HTML 表单），`/bkt/` 下 6 条 JSON 路由未归入 `bkt_api`（§8.3） |
| `app_name` 与命名空间 | §1：仅 bkt、dkt 有 `app_name`；§2 原则 6：每个 app 必加 | 12 个 URLConf 模块全部声明 `app_name`；API include 未显式传 `namespace`，由 `app_name` 提供实例命名空间 | 已实现；旧审计“无 namespace”已过期 |
| 路由名规范与无重复 | §2 原则 6、§5 Step 4 | 路由名 snake_case；未发现重复全限定名或重复路径；局部名在 page/API 命名空间间复用；`tests/test_url_convention.py` 有 8 个测试方法 | 规范测试已落地；命名仍有小瑕疵（`assignment:list`/`detail` 等），CI 注释“6 条”过期 |
| 删除重复路由 | §4.1、§4.3、§4.5：删除 `class_name/add`、`class/create`、`/assignment/wx/get_problem_meta_data/` | 当前无上述路径；`questions/meta` 仅 `/api/v1/questions/meta/` 一条；`/user/users/new/` 与 `/api/v1/users/` 共用 `user_add` 视图 | 旧重复已删除；仍有语义别名（§8.3） |
| 用户详情/编辑合并 | §4.2 目标：合并为同一路径按 method 分派 | §9 记录拆为两条；实际为 `/api/v1/users/<int:user_id>/` 与 `/api/v1/users/<int:user_id>/edit/`（USR-012/013） | 未按原目标合并，采用 §9 实现取舍 |
| 作业详情/更新合并 | §4.5 目标：合并为 `/api/v1/assignments/<int:id>/` | §9 记录拆为两条；实际为 `/api/v1/assignments/<int:assignment_id>/`（ASN-006）、`.../update/`（ASN-007），另有 `.../delete/`（ASN-008） | 未按原目标合并，采用 §9 实现取舍并新增 delete |
| `my_mastery` 归入 API | §4.7 目标：`/api/v1/students/me/mastery/` | §9 记录保留页面 `/dkt/my-mastery/`；实际只有 DKT-003，没有 `students/me/mastery/` 路由 | 未实现目标 API；按 §9 保留页面 |
| 学习事件合并 | §4.6 目标：合并到 `/api/v1/learning-events/` | §9 记录拆为 `/bkt/learning-events/` 与 `/api/v1/learning-events/`；实际对应 BKT-007/014，两个视图都**没有**认证装饰器，与注释“Session/JWT”不符 | 路径按 §9 分开；认证未按注释/规划落实，构成 §8.4 风险 |
| `me` 别名 | §4.9：要求 `<str:student_id>` 支持 `me` 关键字 | 无任何 `<str:student_id>` 路由；`/api/v1/students/me/stats/`、`/api/v1/students/me/assignments/`、`/api/v1/users/me/` 都是静态段；学生/用户资源路由用 `<int:...>` | 未实现 |
| `legacy_urls.py` / `ENABLE_LEGACY_URLS` | §5 Step 6、§8 风险对策：过渡期保留 legacy 路由 | 仓库无 `legacy_urls.py`、无 `ENABLE_LEGACY_URLS`；旧路径未保留（URL_SPEC §9 已注明旧路径直接 404） | 未保留兼容层，符合 §9 取舍 |
| `submission-image` 路径与拼 URL | §4.4 警告旧路径 `/grading/submission-image/<id>/` 由 `tasks.py` 拼接；R7 亦按旧路径描述 | 实际已迁至 `/api/v1/submissions/<int:submission_id>/image/`（GRD-008）；`gradingModule/tasks.py::build_image_payload` 拼接 `{SERVER_BASE_URL}/api/v1/submissions/{id}/image/`；公网用 URL、本地/内网用 base64；`tests/test_p1_hardening.py` 锁定 | 已迁移路径并实现 base64 回退；URL_SPEC §4.4 与 PROJECT_MEMORY R7 的旧路径描述已过期；路径变更必须同步 tasks 与测试 |
| 路径参数一律 `<int:xxx>` | §2 原则 2 | 除 BKT-005/BKT-013 的 `<str:class_id>`（视图实际按 `className.id` 查询）外均为 `<int:...>` | 未完全符合，见 §8.3 |
| 清理旧文档与 PROJECT_MEMORY | §5 Step 6 要求更新 `PROJECT_MEMORY.md`、`api_structure.md`、`BKTModule/README.md` | 本次整理已移除旧文档，并在 `docs/PROJECT_MEMORY.md` 顶部补充现状指引、更新附录索引；`docs/URL_SPEC.md` 顶部状态已同步；过时描述汇总见 `99-doc-code-diff.md` | 已由设计文档整理处理 |
| 路由规范测试与 CI | §5 Step 4 要求新增 `tests/test_url_convention.py` | 测试文件存在，共 8 个测试方法（实际断言多于旧工作流注释的“6 条”）；重构后统一 CI（`.github/workflows/ci.yml`，旧 `url-ci.yml` 已删除）的 django-tests 执行 `manage.py check`、`makemigrations --check --dry-run` 与全量 `manage.py test --noinput -v 2` | 已实现；旧工作流“6 条”注释已随旧 workflow 删除 |

### A.3 使用建议

- 引用现状请使用本卷 §6 的 `API-*` 编号与路径；URL_SPEC §1–§8 只作为改造前审计背景，不得把其中的 101 条、旧路径或“四套命名体系”当作当前事实。
- 若后续按 URL_SPEC 继续重构，必须先修正其过期统计与旧路径描述，并把本卷 §8.3/§8.4 的残余问题纳入验收范围（至少包括 `<str:class_id>` 转换器、`/api/v1/` 的 Session 混入、学习事件与图片接口认证、`me` 别名、拆分路径的取舍更新）。
- 本卷与实际运行测试的差异不属于文档范围；文档与代码不一致时以代码为准，并应把新发现同步到差异清单 `99-doc-code-diff.md`（本卷未修改该文件）。
