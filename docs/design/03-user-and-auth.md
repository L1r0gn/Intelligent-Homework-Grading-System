# DOC-03 用户、班级与认证鉴权

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-03 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构同步（DOC-10）**：`userManageModule/views.py` 与顶层 `class_views.py` 已拆分为 `views/` 包（`auth_views.py`、`user_views.py`、`class_views.py`），`views/__init__.py` 与顶层 `class_views.py` 继续 re-export 全部既有名；`admin_required` / `student_required` / `teacher_required` 统一到 `userManageModule/decorators.py` 单一定义（原各模块本地副本已删除），各模块按 `on_denied` / `preserve_next` / `log_denial` 保持既有跳转行为；`create_class`、`class_add`、`class_detail`、`generate_class_code` 等未路由旧函数已删除；`settings.py` 的 `distutils` 导入已移除。本卷中形如 `views.py::func` 的引用均指 `views/` 包内同名函数（`X.views.func` 导入路径不变）。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

本卷描述 `userManageModule` 在基线提交处的 as-built 设计：以 `User.user_attribute` 整数编码为核心的角色体系与权限判定方式、网页端 Session 与小程序端 JWT 双认证通道、微信登录、用户管理（公开注册、个人中心、管理员 CRUD、教师注册审核）、班级管理（班级码、班主任、任课教师与成员），以及科目授权（`Subject.authorized_students`，`User` 侧反向名 `authorized_subjects`）在本模块落地并被其它模块校验的权限边界。

**包含：**

- `userManageModule/` 的模型（TBL-001 ~ TBL-003）、表单、序列化器、装饰器、页面视图（`views/` 包与顶层 `class_views.py` shim）、URL 配置（`urls.py`、`api_urls.py`）。
- 认证相关配置：`IntelligentHomeworkGradingSystem/settings.py` 中的 `AUTH_USER_MODEL`、`LOGIN_URL`、`MIDDLEWARE`、`REST_FRAMEWORK`、`SIMPLE_JWT`、`WECHAT_APPID`/`WECHAT_SECRET` 引用，以及根 `urls.py`、`apiModule/v1/urls.py` 的路由挂载。
- 科目授权在题库小程序接口与批改重做接口中的校验点（权限语义归本卷，字段字典归 DOC-04）。

**不包含（Out of Scope）：**

- `Subject`（TBL-004）字段级字典、题目详情缓存三件套与题库业务规则 → DOC-04。
- 作业发布、学生作业状态、提交与批改状态机、Celery 批改链路 → DOC-05。
- 贝叶斯知识追踪、GRU 深度知识追踪与推荐 → DOC-06 / DOC-07。
- 全量路由清单与 `API-*` 编号 → DOC-08。
- 未落地的规划（如 `docs/URL_SPEC.md` 中的历史映射与状态标注）只作为背景引用，不写入正文现状结论。

## 2. 术语与缩写

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| 用户角色 | `User.user_attribute` | 小整数编码：`0` 未定义 / `1` 学生 / `2` 老师 / `3` 管理员 / `4` 超级管理员 |
| 用户可见 ID | `User.uid` | 6 位字符串：年份后 2 位 + 4 位随机数，`unique`、可空 |
| 班级 | `className` | 班级主表，含唯一班级码 `code`（2 字母 + 2 数字 + 2 字母，剔除 I、O） |
| 班级码 | `className.code` | 6 位邀请码，学生凭码加入班级 |
| 班主任 | `className.homeroom_teacher` | 指向 `user_attribute=2` 的用户，`SET_NULL`，数据范围与成员移除校验使用 |
| 任课教师 | `ClassTeacher` | 班级 × 教师 × 科目字符串的关联表，`unique_together` 约束 |
| 科目授权 | `Subject.authorized_students` / `authorized_subjects` | M2M（M2M-06）；字段在 `Subject`，`User` 侧反向名为 `authorized_subjects` |
| 认证通道 | Session / JWT | 网页端 Django Session；小程序端 `Authorization: Bearer <token>` |
| 双通道边界 | Session / JWT boundary | 页面路由走 Session，`/api/v1/` JSON 路由走 JWT（存在若干例外，见 §4.2） |
| 待审核教师 | `is_active=False` 且 `user_attribute=2` | 教师注册后不可登录，需管理员审核通过 |

## 3. 概述

`userManageModule` 承担三类职责：账号与角色（`User`、登录注册、教师审核、个人中心）、班级组织（`className`、`ClassTeacher`、班级码与成员关系）、以及两套认证入口的边界控制（Session 页面与 JWT 接口）。模块**不注册任何 Django Admin 模型**（`userManageModule/admin.py` 为空），不使用 Django 的 `groups` / `user_permissions` 做业务鉴权，也不存在自定义认证中间件；`MIDDLEWARE` 为 Django 标准的 7 项（`SessionMiddleware`、`CsrfViewMiddleware`、`AuthenticationMiddleware`、`MessageMiddleware` 等）。匿名访问页面时的跳转由视图装饰器（`@login_required` 与模块自定义装饰器）配合 `LOGIN_URL = '/user/login/'` 完成。

模块视图现位于 `views/` 包（`auth_views.py`：认证、微信登录、个人中心；`user_views.py`：用户 CRUD、教师审核、小程序用户接口；`class_views.py`：网页端班级管理、学生检索 JSON 与班级接口），顶层 `class_views.py` 仅作 re-export shim；权限装饰器统一来自 `userManageModule/decorators.py`。基线曾在 `views.py` 与 `class_views.py` 各自保留重复的 `admin_required` / `teacher_required` / `student_required` 实现，重构后已删除（见 §4.1 与 §8.2）。

下图给出模块在双通道上的上下文关系：网页端经 `/user/` 页面路由与 Session 装饰器进入视图，小程序端经 `/api/v1/` 接口路由与 JWT 装饰器进入视图，最终落到三张业务表与科目授权 M2M。

```mermaid
flowchart LR
  Web["网页端浏览器 (Session Cookie)"] --> Page["/user/ 页面路由 (urls.py)"]
  Mini["微信小程序 (Bearer JWT)"] --> Api["/api/v1/ 接口路由 (api_urls.py)"]
  Page --> SessionDec["@login_required 与自定义装饰器"]
  Api --> JwtDec["jwt_login_required 或 DRF IsAuthenticated"]
  SessionDec --> Views["userManageModule 视图"]
  JwtDec --> Views
  Views --> Models["TBL-001 User / TBL-002 className / TBL-003 ClassTeacher"]
  Views --> SubjectAuth["TBL-004 Subject.authorized_students (M2M-06)"]
```

## 4. 详细设计

### 4.1 角色模型与权限判定

**角色编码。** `User.user_attribute` 是 `SmallIntegerField`，`choices` 为 `(0, '未定义')`、`(1, '学生')`、`(2, '老师')`、`(3, '管理员')`、`(4, '超级管理员')`，`default=0`。编码含义是项目级约定：新增角色只能追加编码，不能改变已有取值的含义（见 §8.1）。

**判定方式（全部以代码核实）：**

1. **比较大小。** `user_attribute >= 3` 视为管理员（`admin_required`、`wx_remove_class_member`、`gradingModule` 查看他人提交、dashboard 数据范围、模板菜单）；`>= 2` 视为教师及以上（`teacher_required`、`wx_upload_image`、`delete_assignment`、`dktModule` 页面；旧未挂载视图 `create_class` 已删除）；`< 2` 视为非教师；`== 1` 用于精确判断“学生”（`student_required`、题库科目过滤、`wx_redo_problem`、BKT 学生视图）。`user_attribute in [2, 3, 4]` 出现在 `dktModule/views/api.py` 与 `views/pages.py`，语义等价于 `>= 2`。
2. **装饰器。**
   - `userManageModule/decorators.py::jwt_login_required`：小程序端认证装饰器，校验 Bearer 令牌、用户存在性与 `is_active`（详见 §4.2）。
   - `userManageModule/decorators.py::student_required`：Session 版，要求 `user_attribute == 1`，否则 `messages.error` 并 `redirect('dashboard')`。
   - `userManageModule/decorators.py::admin_required`：未登录 `redirect('user:login')`，`< 3` 时 `messages.error` 并 `redirect('question:problem_list')`。
   - 重复实现（基线，已收敛）：基线 `userManageModule/views.py` 又定义了一份与 `decorators.py` 相同的 `admin_required`；`userManageModule/class_views.py` 定义 `teacher_required`（`< 2` → `dashboard`）、`admin_required`（`< 3` → `dashboard`）与 `student_required`（覆盖文件顶部 `from .decorators import student_required` 的导入）；`questionManageModule/views.py` 的 `admin_required` 未登录时带 `?next=` 跳转、权限不足转 `dashboard`；`gradingModule/views.py` 的 `admin_required` 权限不足转 `question:problem_list`。重构后全部删除，仅保留 `userManageModule/decorators.py` 单一实现：`admin_required(view_func=None, *, on_denied='question:problem_list', preserve_next=False, log_denial=False)`，question 管理视图用 `@admin_required(preserve_next=True, on_denied='dashboard')`、grading 管理视图用 `@admin_required(log_denial=True)`、`userManageModule/class_views` 用 `@admin_required(on_denied='dashboard')`、其他默认；`teacher_required`/`student_required` 也只在 `decorators.py` 定义。
3. **DRF 权限类与 mixin。** 模块内只有一处 DRF 权限配置：`UserProfileUpdateView` 的 `permission_classes = [IsAuthenticated]`。没有基于角色的 DRF permission 类或 mixin；`REST_FRAMEWORK.DEFAULT_AUTHENTICATION_CLASSES` 为 `JWTAuthentication` 与 `SessionAuthentication`，仅对 DRF 视图生效（普通 Django 函数视图不经过 DRF 认证）。
4. **视图内联校验。** 例如 `wx_remove_class_member`（`user_attribute >= 3` 或班级创建者或班主任）、`create_class`（`< 2` 返回 403，该视图未挂载且重构后已删除）、`ClassForm`/`ClassTeacherForm`/`AddStudentToClassForm` 的候选集限制（分别筛选 `user_attribute=2` 或 `=1`）、`model.Meta.limit_choices_to`（`homeroom_teacher`、`ClassTeacher.teacher` 指向 `user_attribute=2`，只约束表单与 Admin 候选，不约束数据库写入）、`search_students_api`（学生只能查到本人；其余已登录角色可查学生）、`my_class_list_view` 按角色返回不同班级集合、`user_edit` 对 `new_attribute == 4` 要求操作者 `user_attribute == 4`。
5. **模板内校验。** `IntelligentHomeworkGradingSystem/templates/backend_sys_base_page.html` 依据 `request.user.user_attribute >= 2` / `>= 3` 展示菜单（教师菜单、管理员菜单、教师审核入口）；`user_edit.html` 在 `request.user.user_attribute >= 3` 时显示“超级管理员”选项（与后端 `== 4` 守卫不一致）。
6. **状态位。** `is_active` 表示账号是否可用，被登录、JWT 签证与 `jwt_login_required` 检查，同时被复用为教师审核状态；`is_staff` 仅在 `user_edit` 中随 `new_attribute in (3, 4)` 同步，权限判定不依赖它。`groups` / `user_permissions`（M2M-02、M2M-03）由 `AbstractUser` 继承存在但业务代码未使用。

**角色 × 操作权限矩阵**（“允许”指当前代码实际放行；`*` 表示存在已知缺陷或前提条件）：

| 操作 | 匿名 | 0 未定义 | 1 学生 | 2 老师 | 3 管理员 | 4 超管 |
| --- | --- | --- | --- | --- | --- | --- |
| 用户名密码登录（Session） | 允许（登录页） | 允许 | 允许 | 允许（需 `is_active`） | 允许 | 允许 |
| 获取 JWT（`/api/v1/auth/token/`） | 拒绝 | 允许 | 允许 | 允许（需 `is_active`） | 允许 | 允许 |
| 微信登录（`/api/v1/auth/wechat/`） | 允许 | 允许 | 允许 | 允许 | 允许 | 允许 |
| 修改/查看本人资料（`/api/v1/users/me/`） | 拒绝 | 允许（JWT 或 Session） | 允许 | 允许 | 允许 | 允许 |
| 读取/编辑任意用户（`/api/v1/users/<id>/...`） | 拒绝 | 允许 `*`（无归属校验） | 允许 `*` | 允许 `*` | 允许 `*` | 允许 `*` |
| 凭班级码加入班级 | 拒绝 | 拒绝 | 允许 | 拒绝 | 拒绝 | 拒绝 |
| 网页创建班级（`/user/classes/new/`） | 拒绝 | 拒绝 | 拒绝 | 允许 | 允许 | 允许 |
| 我的班级（`/user/classes/mine/` HTML） | 拒绝 | 允许（空） | 允许 | 允许 | 允许 | 允许 |
| 管理员用户/班级管理页面 | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 允许 | 允许 |
| 教师注册审核（approve/reject） | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 允许 | 允许 |
| 设置 `user_attribute = 4` | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 部分允许（`user_add` 可，`user_edit` 拒绝） | 允许 |
| 移除班级成员（API DELETE） | 拒绝 | 拒绝（正常流程不可达） | 拒绝（正常流程不可达） | 仅班级创建者/班主任 | 允许 | 允许 |
| 上传头像（`/api/v1/users/me/avatar/`） | 拒绝 | 允许（有效 JWT） | 允许 | 允许 | 允许 | 允许 |
| 读取小程序题目 | 拒绝 | 无科目过滤 `*` | 按 `authorized_subjects` 过滤 | 无科目过滤 | 无科目过滤 | 无科目过滤 |

业务规则：

- **BR-03-01**：角色判定必须以 `User.user_attribute` 整数比较为准；不得引入依赖 Django `groups` / `user_permissions` 的业务鉴权，也不得复用 `is_staff` 作为角色来源。
- **BR-03-02**：管理员操作必须满足 `user_attribute >= 3`；教师操作必须满足 `user_attribute >= 2`；学生专属操作必须满足 `user_attribute == 1`。
- **BR-03-03**：设置 `user_attribute = 4` 必须由 `user_attribute == 4` 的操作者执行（当前仅 `user_edit` 落实，`user_add` 未落实）。
- **BR-03-04**：`is_active=False` 的账号必须被 Session 登录、JWT 获取与 `jwt_login_required` 三处一致拒绝。

### 4.2 认证通道：网页端 Session 与小程序端 JWT

**Session 配置与登录跳转。**

- `settings.py` 的 `MIDDLEWARE` 为标准 7 项，无自定义认证/权限中间件；`SessionMiddleware` 维护 `django_session` 会话，`AuthenticationMiddleware` 将会话用户注入 `request.user`，`CsrfViewMiddleware` 对页面表单做 CSRF 校验。
- `LOGIN_URL = '/user/login/'`。裸 `@login_required`（`class_views.search_students_api`、`class_views.my_class_list_view`、`bktModule` 页面视图、`dktModule` 页面视图等）按 `LOGIN_URL` 拼接 `?next=`；显式 `@login_required(login_url='user:login')` 用于 `user_profile` 与 `dashboard`；自定义装饰器 `admin_required` / `teacher_required` / `student_required` 未登录时直接 `redirect('user:login')`（不携带 `next`）。
- 登录视图 `views.login_view`：GET 渲染 `login.html`（包含 CSRF token 与 hidden `next` 字段）；POST 先以 `AuthenticationForm` 校验，再 `authenticate(request, username, password)`，成功后 `login(request, user)` 写入会话并 `redirect(request.GET.get('next') or 'user:user_list')`。失败分支会识别“账号未激活”（检查表单错误中的 `inactive` 文案，或按用户名查 `is_active`）并提示“该账号尚未通过审核”，其余提示用户名或密码错误。
- 登录成功后的默认落地页 `user:user_list` 受 `admin_required` 保护：非管理员会继续被重定向（`question:problem_list` → `dashboard`，学生再被 `dashboard` 转到 `student_assignments`）。`tests/test_url_convention.py` 只保证 `reverse('user:user_list')` 存在。
- 注销视图 `views.logout_view`：无登录校验、无 HTTP 方法限制，调用 `logout(request)` 后重定向 `user:login`；基础模板用链接 `{% url 'user:logout' %}` 触发（GET）。
- 页面表单的 `next` 参数现状：`login.html` 的表单 `action="{% url 'user:login' %}"` 丢弃了查询串，而 `next` 放在 POST body 中；`login_view` 读取的是 `request.GET.get('next')`，因此浏览器流程中 `next` 实际丢失，默认落到 `user:user_list`。此外 `redirect(next_url)` 未做 host 白名单校验，存在开放重定向风险。
- 学生网页 `/student/assignments/` 由 `assignmentAndClassModule.views.student_homework` 渲染，无认证装饰器：匿名也可渲染（模板不含令牌），Session 已登录时用 `RefreshToken.for_user(request.user)` 现场签发 access/refresh 并注入模板，供学生页脚本以 Bearer 调用 `/api/v1/` 接口。这是 Session 向 JWT 的转换点。

**JWT 配置（`settings.SIMPLE_JWT`）。**

| 配置项 | 值 | 说明 |
| --- | --- | --- |
| `ACCESS_TOKEN_LIFETIME` | `timedelta(days=7)` | Access 令牌 7 天 |
| `REFRESH_TOKEN_LIFETIME` | `timedelta(days=15)` | Refresh 令牌 15 天 |
| `ROTATE_REFRESH_TOKENS` | `False` | 刷新时不轮换 refresh |
| `BLACKLIST_AFTER_ROTATION` | `True` | 未安装 `token_blacklist` 应用，黑名单未生效 |
| `ALGORITHM` | `HS256` | 对称签名 |
| `SIGNING_KEY` | `SECRET_KEY` | 复用 Django `SECRET_KEY`（来源：`DJANGO_SECRET_KEY` 环境变量 → `config.SECRET_KEY` → 开发兜底值） |
| `AUTH_HEADER_TYPES` | `('Bearer',)` | 请求头 `Authorization: Bearer <token>` |
| `USER_ID_FIELD` / `USER_ID_CLAIM` | `id` / `user_id` | 令牌载荷写入 `user_id` |
| `AUTH_TOKEN_CLASSES` | `('rest_framework_simplejwt.tokens.AccessToken',)` | 仅接受 access 类型 |
| `TOKEN_TYPE_CLAIM` | `token_type` | 令牌类型声明 |

**领取与刷新。**

- `POST /api/v1/auth/token/`（`TokenObtainPairView`）：用户名 + 密码换 `{refresh, access}`；底层使用 Django `authenticate`，`is_active=False` 的账号被拒绝。
- `POST /api/v1/auth/token/refresh/`（`TokenRefreshView`）：提交有效 refresh 换新的 access；因 `ROTATE_REFRESH_TOKENS=False`，refresh 不变；未启用黑名单，refresh 15 天内不可吊销。
- `POST /api/v1/auth/wechat/`（`wx_login`）：微信 `code` 换 `openid` 后签发 `{refresh, access, user_id}`（见 §4.3）。

**`jwt_login_required` 行为（`userManageModule/decorators.py`）。**

1. 读取 `request.headers.get('Authorization')`：缺失返回 401 `code=401`；不以 `Bearer ` 开头返回 401 `code=401`；`Bearer` 后为空返回 401 `code=401`。
2. 以 `rest_framework_simplejwt.tokens.AccessToken(token)` 解析令牌并取 `user_id` 声明；过期返回 401 `code=40101`；其他 `TokenError` 返回 401 `code=40102`。
3. `User.objects.get(id=user_id)`：不存在返回 401 `code=40103`。
4. 将用户对象直接赋给 `request.user`（不经过 DRF 认证链），随后检查 `is_active`：为假返回 401 `code=40104`，提示账号尚未通过审核。
5. 其他未知异常返回 500 `code=500`。所有错误响应均为 JSON `{code, error, message}`，不是其它接口常用的 `{success: false}` 结构。

**双通道边界。** 下表列出本模块路由实际接受的认证方式（“Session”指请求携带 `django_session` Cookie 且经装饰器校验；“JWT”指必须携带有效 Bearer 头）：

| 路径 / 路由 | 认证方式 | 说明 |
| --- | --- | --- |
| `/user/login/`、`/user/register/`、`/user/logout/` | 匿名 | 公开入口；登录/注册表单受 CSRF 校验 |
| 其余 `/user/...` 页面路由 | Session | `@login_required` 或模块自定义装饰器 |
| `/api/v1/auth/token/`、`/api/v1/auth/token/refresh/` | 匿名（凭据） | SimpleJWT 视图 |
| `/api/v1/auth/wechat/` | 匿名 | `@csrf_exempt`，微信 `code` 换令牌 |
| `/api/v1/users/me/` | Session 或 JWT | DRF `IsAuthenticated`；页面 `user_profile.html` 以 Session + `X-CSRFToken` 发 PATCH |
| `/api/v1/users/me/avatar/`、`/api/v1/users/<user_id>/`、`/api/v1/users/<user_id>/edit/`、`/api/v1/classes/...` | 仅 JWT | `jwt_login_required`；Session 调用因缺 Authorization 头返回 401 |
| `/api/v1/users/`（`user_add`） | 仅 Session | 套用 `admin_required`，但挂在 `/api/v1/` 下；JWT 调用会被 302 到登录页 |
| `/api/v1/students/search/` | 仅 Session | `@login_required`，返回 JSON；JWT 调用同样 302 |
| `/student/assignments/` | 匿名或 Session | 页面渲染；Session 时注入现场签发的 JWT |

下图给出网页端 Session 登录流程（从访问受保护页面到登录成功后的落地链路）。

```mermaid
flowchart TD
  A["访问受保护页面 (/user/... 或 /)"] --> B{"request.user.is_authenticated"}
  B -->|"否"| C["@login_required 302 到 /user/login/?next=..."]
  C --> D["login_view 渲染 login.html (CSRF token)"]
  D --> E["POST username + password"]
  E --> F["AuthenticationForm.is_valid()"]
  F -->|"否 (含 inactive 错误)"| G["messages.error 提示并重新渲染"]
  G --> D
  F -->|"是"| H["authenticate(request, username, password)"]
  H -->|"失败"| G
  H -->|"成功"| I["login(request, user) 写 django_session"]
  I --> J["redirect(request.GET.next 或 user:user_list)"]
  J --> K{"admin_required 判定 user_attribute"}
  K -->|">= 3"| L["进入 /user/users/ 用户列表"]
  K -->|"< 3"| M["302 question:problem_list 再转 dashboard"]
```

下图给出小程序端 `jwt_login_required` 的校验分支与失败返回码。

```mermaid
flowchart TD
  A["小程序请求 /api/v1/..."] --> B{"Authorization 请求头"}
  B -->|"缺失"| E1["401 code=401 请提供认证令牌"]
  B -->|"非 Bearer 前缀"| E2["401 code=401 认证格式错误"]
  B -->|"Bearer 后为空"| E3["401 code=401 令牌不能为空"]
  B -->|"Bearer token"| C["AccessToken(token) 解析"]
  C -->|"过期"| E4["401 code=40101 登录已过期"]
  C -->|"无效"| E5["401 code=40102 令牌无效"]
  C -->|"解析成功"| D["User.objects.get(id=user_id)"]
  D -->|"不存在"| E6["401 code=40103 用户不存在"]
  D -->|"存在但 is_active=False"| E7["401 code=40104 账号尚未通过审核"]
  D -->|"存在且激活"| E8["request.user = user 后进入视图"]
  C -->|"其他异常"| E9["500 code=500 认证失败"]
```

**BR-03-05**：页面路由只接受 Session，`/api/v1/` 接口优先接受 JWT；在本模块接口中，`/api/v1/users/me/` 是唯一同时接受两套认证的接口。
**BR-03-06**：`jwt_login_required` 必须检查 `is_active`，未激活账号一律返回 401 `code=40104`。
**BR-03-07**：小程序的 Bearer 令牌必须从 `Authorization` 请求头读取，不得回退到 Session 或查询参数。
**BR-03-08**：JWT 签名必须随 `SECRET_KEY` 轮换；轮换 `SECRET_KEY` 会使全部未过期令牌失效。

### 4.3 微信登录

入口为 `POST /api/v1/auth/wechat/`（`userManageModule/views/auth_views.py::wx_login`，`@csrf_exempt`），流程如下：

1. 仅接受 POST，其他方法返回 405；解析 `request.body` 的 JSON 取 `code`，JSON 非法或缺 `code` 返回 400。
2. 使用 `settings.WECHAT_APPID` 与 `settings.WECHAT_SECRET`（均来自 `config.py`）拼接 `https://api.weixin.qq.com/sns/jscode2session` 请求，`requests.get(url)` 同步调用，未设置超时与重试。
3. 微信返回中无 `openid` 时记录日志并返回 401（响应带微信 `errmsg`）；请求抛异常时返回 500 `Internal server error`。
4. 账号处理：`User.objects.get_or_create(openid=openid, defaults={'username': openid})`。仅按 `openid` 匹配：命中则登录既有用户；未命中新建用户，`username` 取 `openid`，`user_attribute` 为默认值 `0`，`is_active` 为默认值 `True`，`uid` 由 `User.save()` 自动生成。若命中用户的 `username` 为空，则补写为 `openid` 并保存。
5. 签发令牌：`refresh = RefreshToken.for_user(user)`，返回 `{refresh, access, user_id}`（无 `success` 字段，无角色字段）。

代码实际路径中**不存在账号绑定流程**：不写入 `unionid`、`session_key`、`wx_nickName`、`wx_avatar`（模型上存在对应字段），不调用微信用户信息接口，也没有把 `openid` 绑定到既有网页账号的接口。同一自然人若先用用户名注册网页账号、再用微信登录，会得到两个独立的 `User` 记录。`wx_login` 本身不检查 `is_active`（若管理员事后禁用该用户，令牌仍会签发，但使用时会由 `jwt_login_required` 返回 401 `code=40104`）。

新用户的 `user_attribute=0` 对小程序功能的影响：`student_required`（`== 1`）不通过，无法加入班级；`wx_upload_image` 要求 `>= 2` 会返回 403（旧未挂载 `create_class` 也有同样判断，已删除）；题库读取类接口只在 `user_attribute == 1` 时应用科目授权过滤，因此角色 0 会看到全部激活题目（见 §4.6 与 §8.2）。

**头像上传**：`POST /api/v1/users/me/avatar/`（`views.wx_upload_avatar`，`jwt_login_required` + `@csrf_exempt`），multipart 字段 `avatar`（兼容 `file`），经 `coreModule.uploads.save_image`（根 `file_uploads.py` 为兼容 shim）校验（单文件不超过 5MB，扩展名限 jpg/jpeg/png/gif/webp/bmp），保存到 `avatars/{user_id}/`，以绝对 URL 写入 `User.wx_avatar`，使用 `save(update_fields=['wx_avatar'])`。校验失败由 `ValueError` 转 400。

**BR-03-09**：微信登录必须仅按 `openid` 查找或创建账号，不得信任客户端传入的 `user_id` 或角色字段。
**BR-03-10**：微信接口返回的 `openid` 是唯一登录凭据；`unionid`、`session_key` 当前不落库，重构如需绑定账号必须新增显式绑定流程与审计。
**BR-03-11**：头像与图片上传统一使用 `coreModule.uploads.save_image`（根 `file_uploads.py` 为兼容 shim）的大小与扩展名校验，不得在视图中另行放宽。

### 4.4 用户管理

**公开注册（`GET/POST /user/register/`，`views.user_register`）。** 使用 `UserRegistrationForm`（继承 `UserAddForm`），把 `user_attribute` 限定为 `(1, 学生)` 与 `(2, 老师)`；表单字段为 `username`、`password`、`password_confirm`、`wx_nickName`（必填）、`phone`、`gender`、`user_attribute`。`clean()` 校验两次密码一致；`save()` 调用 `User.objects.create_user(...)` 写入哈希密码。学生注册后直接可用；教师（`user_attribute == 2`）在 `form.save()` 之后再执行 `user.is_active = False; user.save()`，处于待审核状态，随后统一重定向 `user:login`。注册无验证码、无手机/邮箱验证；密码强度校验（`AUTH_PASSWORD_VALIDATORS`）只在 DRF 改密序列化器中显式调用，注册与 `UserAddForm` 不调用。教师注册的两步保存未包裹事务。

**个人中心与资料更新。**

- 页面 `GET /user/profile/`（`views.user_profile`，`@login_required(login_url='user:login')`）渲染 `user_profile.html`；模板表单通过 JS `fetch` 以 `PATCH` 提交到 `/api/v1/users/me/`，携带 Session Cookie 与 `X-CSRFToken`。`user_profile` 视图仍保留表单 POST 分支（读取 `nickName`、`phone`，`int(phone)` 失败时 `messages.error`），但模板已不再以表单方式提交。
- `PATCH/PUT /api/v1/users/me/`：`views.UserProfileUpdateView`（`generics.UpdateAPIView`，`permission_classes = [IsAuthenticated]`，`get_object` 始终返回 `request.user`），序列化器 `UserProfileUpdateSerializer`。可更新字段：`wx_nickName`、`phone`（`validate_phone` 要求 11 位且以 1 开头）、`email`、`gender`（`genders_choices` 1/2）。改密字段 `current_password`、`new_password`、`confirm_password` 均为 `write_only`：要求提供当前密码并通过 `check_password`，两次新密码一致，并调用 Django `validate_password`；`update` 中 `set_password` 后 `save()`。响应 `{message, data}`。该接口不暴露 `username` 与 `user_attribute`，无法用于提权。
- 小程序侧 `GET/POST /api/v1/users/<user_id>/edit/`（`views.wx_user_edit`，`jwt_login_required` + `@csrf_exempt`）：GET 返回 `user` 字段（`username`、`wx_nickName`、`wx_avatar`、`gender`、`user_attribute`、`class_in`、`phone`、`last_login_time`）与 `classNameList`（全部班级的 id/name）；POST JSON 可写 `gender`、`attribute`（直接写入 `user_attribute`，无取值校验）、`phone`、`nickName`、`avatarUrl`、`class_in_id`（`user.class_in.set([cls])`）。视图不校验 `user_id == request.user.id`，任意有效 JWT 用户可编辑任意用户（见 §8.2）。
- 小程序侧 `GET /api/v1/users/<user_id>/`（`views.wx_user_list`，`jwt_login_required`）返回 `{'data': serializeUserInfo(user_id)}`。`serializeUserInfo` 输出 `id`、`uid`、`username`、`wx_nickName`、`wx_avatar`、`phone`、`gender`、`user_attribute`、`class_in`（含班级 `id/name/code/created_by_id/created_by_name/created_at/studentCount/grade/description/homeroom_teacher_name`）、`wx_country`、`wx_province`、`wx_city`、`last_login_time`、`date_joined`；该函数每次调用都会把 `last_login_time` 置为当前时间并 `save()`（读接口带写副作用）。

**管理员用户 CRUD（网页）。**

- `GET /user/users/`（`views.user_list`，`@admin_required`）：列出全部用户，支持 `q`（`username` / `wx_nickName` / `phone` 模糊匹配）、`attribute`、`status`（`active` → `is_active=True`，`pending` → `is_active=False`）、`gender` 筛选；无分页。筛选下拉把 0 标为“访客”、2 标为“教师”，与模型 `choices` 的“未定义 / 老师”不一致；模板对 `is_active=False` 且 `user_attribute=2` 的行显示“审核”快捷链接。
- `GET/POST /user/users/new/`（`views.user_add`，`@admin_required`）：`UserAddForm`（`username`、`wx_nickName` 必填、`phone`、`gender`、`user_attribute` 0–4、`password`、`password_confirm`），`save()` 使用 `create_user`。未对 `user_attribute == 4` 做超管守卫。
- `GET/POST /user/users/<int:user_id>/edit/`（`views.user_edit`，`@admin_required`）：GET 渲染 `user_edit.html` 并附带 `class_list`、`subjects`、`user_subject_ids`；POST 更新 `wx_nickName`（`nickName`）、`username`、密码（非空才 `set_password`）、`phone`、`gender`、`user_attribute`（`userAttribute`）、主班级（`classInfo` 单值 → `class_in.set([cls])`，留空则 `clear()`）、科目授权（`subjects` 多选 → `authorized_subjects.set(ids)`）。当 `new_attribute == 4` 且操作者 `user_attribute != 4` 时拒绝；同步 `is_staff = new_attribute in (3, 4)`。异常分支分别捕获 `ValueError`、`className.DoesNotExist` 与通用异常，用 `messages.error` 报错后重新渲染（该错误渲染上下文缺少 `subjects` 与 `user_subject_ids`，科目复选框会为空）。
- `GET /user/users/<int:user_id>/delete/`（`views.user_delete`，`@admin_required`）：无方法限制、无自我保护，`get_object_or_404(User, id=...)` 后直接 `delete()`。`className.created_by` 为 `CASCADE`，删除创建者会级联删除其创建的班级；`ClassTeacher` 随班级级联删除；`homeroom_teacher` 被置空。

**教师注册与审核。**

- `GET /user/teachers/pending/`（`views.pending_teachers`，`@admin_required`）：`User.objects.filter(is_active=False, user_attribute=2)`。
- `GET /user/teachers/<int:user_id>/approve/`（`views.approve_teacher`，`@admin_required`）：`get_object_or_404(User, id=..., user_attribute=2)`；已激活则提示无需重复，否则置 `is_active=True` 并保存。
- `GET /user/teachers/<int:user_id>/reject/`（`views.reject_teacher`，`@admin_required`）：同条件取用户后 `user.delete()`。
- 审核接口均未限制 HTTP 方法，模板用 `<a href>` 发起 GET；依赖于管理员权限与前端 `confirm()` 确认。审核结果与登录的联动：`AuthenticationForm` 与 `ModelBackend` 拒绝 `is_active=False` 的账号，`login_view` 转成“该账号尚未通过审核”的提示；`TokenObtainPairView` 同样拒绝；已签发令牌的禁用用户由 `jwt_login_required` 返回 401 `code=40104`。

下图给出教师注册与审核的完整流程。

```mermaid
flowchart TD
  A["GET/POST /user/register/"] --> B["UserRegistrationForm 仅允许 1 学生 / 2 老师"]
  B -->|"学生 1"| C["form.save() 调 create_user, is_active=True"]
  B -->|"老师 2"| D["form.save() 调 create_user"]
  D --> E["user.is_active=False 再 save (非原子)"]
  C --> F["重定向 user:login"]
  E --> G["/user/teachers/pending/ 列出 is_active=False 且 user_attribute=2"]
  G --> H{"管理员审核操作 (GET)"}
  H -->|"approve"| I["is_active=True 保存"]
  H -->|"reject"| J["user.delete()"]
  I --> K["教师可登录并获取 JWT"]
  J --> L["申请记录被删除"]
```

**`uid` 生成规则与唯一性。** `User.uid` 为 `CharField(max_length=6, unique=True, null=True, blank=True)`，是用户可见 ID。`User.save()` 在 `self.uid` 为空时调用 `generate_unique_uid()`：取当前年份后 2 位，加上 `random.randint(1000, 9999)` 的 4 位随机数，拼成 6 位字符串，循环查库直到不存在为止。约束与风险：并发创建时可能生成相同 `uid`，数据库唯一约束会抛 `IntegrityError`，模块未做重试；迁移 `0016_user_uid` 之前的历史用户 `uid` 为 `NULL`；带 `update_fields` 的保存（例如 `wx_upload_avatar` 的 `save(update_fields=['wx_avatar'])`）不会把 `save()` 中新生成的 `uid` 写回数据库。

**BR-03-12**：公开注册只允许创建学生或教师（`user_attribute` 为 1 或 2），教师注册必须进入待审核状态（`is_active=False`）且不得直接登录。
**BR-03-13**：用户可见 ID `uid` 必须唯一且只由服务端生成，不得由客户端提交；生成失败时应重试而非降级为重复值。
**BR-03-14**：管理员创建/编辑用户时，任何对 `user_attribute` 的修改必须记录操作者并保留“仅超管可设置超管”的守卫（当前 `user_add` 缺口见 §8.2）。
**BR-03-15**：个人资料接口不得允许用户修改 `username`、`user_attribute` 或 `class_in`；这些字段只允许管理员在 `user_edit` 中修改。

### 4.5 班级管理

**模型概要（字段字典见 DOC-02 的 TBL-002、TBL-003）。** `className` 的 `name`、`code`（唯一、可空）、`created_by`（`FK User`，`CASCADE`，`related_name='created_classes'`）、`created_at`（`auto_now_add`）、`grade`、`description`、`homeroom_teacher`（`FK User`，`SET_NULL`，`related_name='homeroom_classes'`，`limit_choices_to={'user_attribute': 2}`）；学生成员关系走 `User.class_in`（M2M，M2M-01，反向名 `members`）；任课教师走 `ClassTeacher`（反向名 `teachers`）。`ClassTeacher` 的 `class_obj`（`CASCADE`）、`teacher`（`CASCADE`，`limit_choices_to={'user_attribute': 2}`）、`subject`（`CharField(max_length=50)`，**是字符串不是 `Subject` 外键**）、`created_at`，并带 `unique_together = ('class_obj', 'teacher', 'subject')`。

**班级码生成规则。** `className.save()` 在 `not self.pk and not self.code` 时调用 `generate_unique_code()`：2 位大写字母（从 `A–Z` 剔除 `I`、`O`，减少与数字混淆）+ 2 位数字 + 2 位大写字母，共 6 位，循环查库直到唯一。`ClassForm` 允许管理员/教师手工填写 `code`（`max_length=6`，`clean_code` 校验唯一性但不校验格式），留空则由模型自动生成。`views.py` 另有 `generate_class_code()`（递归实现同样规则），供未挂载视图使用；重构后 `generate_class_code` 与调用它的 `create_class` 等未路由旧函数已删除，班级码生成仅保留 `className.generate_unique_code()`。用户输入班级码在网页与接口两端都做 `strip().upper()`，模板输入框也自动转大写。班级码在班级生命周期内保持不变，可被任意数量的学生反复使用，直到班级被删除。

**创建。**

- 网页 `GET/POST /user/classes/new/`（`class_views.class_create_view`，`@teacher_required`，要求 `user_attribute >= 2`）：`ClassForm` 字段为 `name`、`code`、`grade`（动态选项：当前年份前 5 年至后 1 年，形如 `2026级`）、`homeroom_teacher`（仅 `user_attribute=2` 的教师）、`description`。`form.save(commit=False)` 后设置 `created_by = request.user` 再保存（空 `code` 由 `className.save()` 生成）。成功重定向 `user:class_list`，而该列表页仅管理员可访问，教师会被继续重定向到 `dashboard`。
- 小程序风格视图 `views.create_class`（要求 `user_attribute >= 2`，按 `name` `get_or_create`，同名班级已存在时直接加入并复用原班级）在基线即**未挂载到任何 urlconf**，属于残留代码，重构后已删除。

**编辑。** `GET/POST /user/classes/<int:class_id>/edit/`（`class_views.class_edit_view`，`@admin_required`）复用 `ClassForm`。`class_edit_view` 对已有对象调用 `form.save()`，`className.save()` 只在 `not pk` 时生成班级码，因此把 `code` 清空提交会把空字符串写入该字段（既不自动补码也不报错），后续按班级码加入将无法命中；若第二个班级也被清空，`unique=True` 会触发完整性错误。

**删除。** `GET/POST /user/classes/<int:class_id>/delete/`（`class_views.class_delete_view`，`@admin_required`）：页面展示 `members.count()` 与 `teachers.count()`；POST 提交 `action=delete` 时，若仍有学生或任课教师，必须同时提交 `confirm_unlink=yes`，此时先 `class_obj.members.clear()` 再 `class_obj.delete()`（`ClassTeacher` 随班级级联删除）；否则提示错误或直接删除。清空成员与删除班级是两步操作，未包裹事务。

**详情。** `GET /user/classes/<int:class_id>/`（`class_views.class_detail_view`，`@admin_required`）展示 `class_obj.members.all()` 与 `class_obj.teachers.all().select_related('teacher')`，并渲染“添加学生”（`AddStudentToClassForm`）与“添加任课教师”（`ClassTeacherForm`）表单。

**我的班级。** `GET /user/classes/mine/`（`class_views.my_class_list_view`，仅 `@login_required`）：HTML 分支展示 `request.user.class_in.all()`，支持 `q`（name/code/grade 模糊）与分页（每页 10）；当请求头 `Accept: application/json` 时，`user_attribute == 2` 返回其 `class_in`、`3` 或 `4` 返回全部班级、`1` 与 `0` 返回空列表（`className.objects.none()`）。JSON 分支对学生返回空列表，与 HTML 分支不一致。

**加入班级（班级码）。**

- 网页 `GET/POST /user/classes/join/`（`class_views.class_join_by_code_view`，`@student_required` 精确 `== 1`）：POST 取 `class_code` 去空格转大写；空值回显错误；`className.objects.get(code=...)` 不存在则 `messages.error` 回显；已加入则 warning 并跳 `user:class_mine`；否则 `class_in.add(target_class)` 后跳 `user:class_mine`。
- 小程序 `POST /api/v1/classes/join/`（`views.userAddClass`，`@csrf_exempt` + `@jwt_login_required` + `@student_required`）：解析 JSON `class_code`（同样 `strip().upper()`），不存在返回 404，已加入返回 400，成功返回 `{success, message, class_info}`。注意：当 JWT 用户不是学生时，`student_required` 返回的是 HTML `redirect('dashboard')`（302），而不是 JSON 403。
- 加入班级没有人数上限、没有审批、没有频率限制。

**成员与任课教师增删。**

- 网页管理员操作（均 `@admin_required`，仅在 POST 时改写数据，其他方法直接重定向回详情）：
  - `POST /user/classes/<int:class_id>/students/add/`（`class_add_student_view`）：`AddStudentToClassForm` 仅提供 `user_attribute=1` 的学生；重复添加提示 warning。
  - `POST /user/classes/<int:class_id>/students/<int:student_id>/remove/`（`class_remove_student_view`）：`class_obj.members.remove(student)`，不限制目标用户角色。
  - `POST /user/classes/<int:class_id>/teachers/add/`（`class_add_teacher_view`）：`ClassTeacherForm` 仅提供 `user_attribute=2` 的教师与文本 `subject`；预检 `ClassTeacher.objects.filter(class_obj=class_obj, teacher=teacher).exists()`（未带 `subject`），命中则提示“已经在该班级任教”，否则 `ClassTeacher.objects.create(...)`。
  - `POST /user/classes/<int:class_id>/teachers/<int:teacher_id>/remove/`（`class_remove_teacher_view`）：路径参数 `teacher_id` 实际是 `ClassTeacher.id`，`get_object_or_404(ClassTeacher, id=..., class_obj=...)` 后删除。
- 小程序接口：
  - `GET /api/v1/classes/<int:class_id>/members/`（`views.get_class_members`，`jwt_login_required`）：返回班级成员的 `id`、`name`（`wx_nickName` 或 `username`）、`avatar`、`uid`；只校验班级存在（不存在 404），不校验调用者与班级的关系。
  - `POST /api/v1/classes/<int:class_id>/leave/`（`views.quit_class`，`jwt_login_required`）：只允许当前用户退出自己所在的班级；班级不存在 404，不在班级 400，成功 200。
  - `DELETE /api/v1/classes/<int:class_id>/members/<int:user_id>/`（`views.wx_remove_class_member`，`jwt_login_required`）：视图内权限判定为 `user_attribute >= 3` 或 `class_obj.created_by_id == operator.id` 或 `class_obj.homeroom_teacher_id == operator.id`，否则 403；目标必须在该班级（否则 404），随后 `member.class_in.remove(cls)`。

**班主任 `homeroom_teacher`。** 由 `ClassForm` 选择（候选限定 `user_attribute=2`），`on_delete=SET_NULL`；仅用于展示（班级详情、`serializeClassInfo`、`class_detail` 接口字段）、dashboard 数据范围（`_dashboard_scope` 中 `Q(homeroom_teacher=user)`）与 `wx_remove_class_member` 的权限判定。担任班主任不会自动写入 `ClassTeacher`，也不会把教师加入 `class_in`。

**`ClassTeacher` 的科目关系与约束。** `subject` 是自由文本，不引用 `Subject` 表（因此改名、删科不影响历史记录，也无法按 Subject 外键统计）；`unique_together = ('class_obj', 'teacher', 'subject')` 允许同一教师在同一个班级登记多门科目，但 `class_add_teacher_view` 的预检只按 `(class_obj, teacher)` 判重，导致第二门科目无法通过网页添加（与数据库约束语义冲突）；并发写入未捕获 `IntegrityError`。

**权限边界小结。** 网页端班级写操作全部要求 `user_attribute >= 3`（管理员），仅“创建班级”开放到 `>= 2`、“凭班级码加入班级”开放到 `== 1`；小程序端班级写操作分散在 `jwt_login_required` 与视图内校验：加入限学生，退出限本人，移除成员限管理员/创建者/班主任，成员列表与班级详情接口无归属校验；`wx_user_edit` 可把任意用户（含自己）的 `class_in` 设为任意班级。

下图给出学生凭班级码加入班级的两条入口与判定。

```mermaid
flowchart TD
  A["学生输入 6 位班级码"] --> B{"入口"}
  B -->|"网页 /user/classes/join/ (Session)"| C["class_join_by_code_view"]
  B -->|"POST /api/v1/classes/join/ (JWT)"| D["userAddClass"]
  C --> E["student_required 要求 user_attribute == 1"]
  D --> E
  E --> F["class_code strip 后转大写"]
  F --> G{"className.objects.get(code=...)"}
  G -->|"不存在"| H["网页 messages 回显 / API 404"]
  G -->|"存在"| I{"已在 class_in 中"}
  I -->|"是"| J["网页 warning / API 400"]
  I -->|"否"| K["class_in.add(target_class)"]
  K --> L["网页跳 user:class_mine / API 返回 200"]
```

**BR-03-16**：班级码必须为 6 位（2 字母 + 2 数字 + 2 字母，字母集剔除 `I`、`O`）、全大写且全局唯一；手工填写班级码时仅校验唯一性，不校验格式。
**BR-03-17**：创建班级必须记录 `created_by`；删除班级必须处理学生成员（显式清空）与任课教师（级联删除）的关联，且在仍有成员时必须二次确认。
**BR-03-18**：加入班级只能通过班级码，且仅 `user_attribute == 1` 的学生可执行；重复加入必须被拒绝或提示。
**BR-03-19**：`ClassTeacher` 的唯一性以数据库 `unique_together('class_obj', 'teacher', 'subject')` 为准；视图预检应与之一致。
**BR-03-20**：移除班级成员的权限限于管理员（`>= 3`）、班级创建者与班主任；其他角色不得移除他人。
**BR-03-21**：班主任必须始终是 `user_attribute == 2` 的用户（表单候选限制）；班主任与任课教师是两种独立关系，不自动互转。

### 4.6 科目授权 `authorized_subjects` 的归属与校验约定

**归属。** 字段定义在 `questionManageModule/models.py::Subject.authorized_students`：`ManyToManyField('userManageModule.User', blank=True, related_name='authorized_subjects', verbose_name='授权学生')`，中间表为 `questionManageModule_subject_authorized_students`（M2M-06，由 `questionManageModule/migrations/0013_subject_authorized_students.py` 创建）。因此字段字典归 DOC-04 的 [TBL-004 Subject](./02-data-model.md#tbl-004-subject)，权限语义与校验边界归本卷。业务代码只能通过 `user.authorized_subjects` 读取/写入授权科目集合。

**写入入口。** 唯一业务写入点是网页管理员用户编辑 `views.user_edit`：`user.authorized_subjects.set(subject_ids)`，对应 `user_edit.html` 的 `subjects` 多选（文案说明“勾选的科目该学生可在题单中查看和练习”）。没有面向教师或学生的自助授权接口；`UserProfileUpdateSerializer` 与 `wx_user_edit` 都不包含该字段（`wx_user_edit` 只改 `class_in_id`）。Django Admin 未注册模型，无法从后台维护。

**读取与校验点（均以 `user_attribute == 1` 为前提，其他角色不过滤）：**

1. `questionManageModule/views.py::wx_get_question_by_id`：先用 `question_may_exist(question_id)`（Redis SET `question:active_ids`）做穿透防护，再通过 `get_cached('question:detail:{id}', 300, load)` 读缓存；**缓存命中后仍执行** `request.user.authorized_subjects.filter(id=data['subject_id']).exists()`，不通过返回 403。缓存值保留内部字段 `subject_id`，响应前再用字典推导剔除（不得对缓存对象原地 `pop`）。
2. `questionManageModule/views.py::wx_question_detail_random`：所有分支（按 `kp_id` 指定知识点、掌握度不足时的随机推荐、按薄弱知识点加权推荐、最终 fallback）都在 `user_attribute == 1` 时追加 `subject__in=authorized_subjects`；学生没有任何授权科目时返回 404。
3. `questionManageModule/views.py::wx_search_questions`：学生按 `authorized_subjects` 过滤，未授权任何科目时返回空集。
4. `gradingModule/views.py::wx_redo_problem`：重做前复查 `user.authorized_subjects.filter(id=problem.subject_id).exists()`，不通过返回 403。`gradingModule` 的提交入口未见同样的科目授权复查（仅依赖提交前是否取到题目）。

**“缓存命中后仍复查科目权限”的约定。** 该行为在基线代码中仍然存在，且是刻意设计：题目详情缓存键 `question:detail:{id}` 全局共享、不含用户维度，而每个学生的授权科目不同，缓存只解决“题目内容是否重复查库”，不能代替授权判定；因此 `wx_get_question_by_id` 必须在取到缓存数据（或回源数据）之后，按当前请求用户复查 `subject_id` 是否在其 `authorized_subjects` 中。重构时不得以“缓存里已有数据”为由移除此检查，也不得把授权结果并入题目缓存。

**缺口（与角色 0 相关）。** 上述过滤仅在 `user_attribute == 1` 时生效；通过微信登录自动创建的角色 0 用户可以不经科目过滤读取全部激活题目，属于权限边界缺口（见 §8.2 第 2 条）。

**BR-03-22**：学生可见的题目集合必须由 `authorized_subjects` 决定，不得以 `class_in`（班级）替代科目授权。
**BR-03-23**：题目详情接口在缓存命中后必须复查当前用户的科目授权；缓存中保留的 `subject_id` 不得直接返回给前端。
**BR-03-24**：未定义角色（`user_attribute == 0`）必须被拒绝或降级为“无任何科目授权”，不得因其不是学生而跳过过滤。

## 5. 数据模型

本卷涉及的三张业务表如下（字段级字典与索引约束见 DOC-02）：

| 编号 | 模型类 | 实际表名 | 归属文档 |
| --- | --- | --- | --- |
| TBL-001 | [User](./02-data-model.md#tbl-001-user) | `userManageModule_user` | DOC-03 |
| TBL-002 | [className](./02-data-model.md#tbl-002-classname) | `userManageModule_classname` | DOC-03 |
| TBL-003 | [ClassTeacher](./02-data-model.md#tbl-003-classteacher) | `userManageModule_classteacher` | DOC-03 |

同时引用：

- TBL-004：[Subject](./02-data-model.md#tbl-004-subject)（`authorized_students` 字段，字段字典归 DOC-04，权限语义见 §4.6）。
- 中间表：M2M-01 `userManageModule_user_class_in`（`User.class_in`）、M2M-06 `questionManageModule_subject_authorized_students`（`Subject.authorized_students`，即 `User.authorized_subjects` 的底层表）、M2M-02 `userManageModule_user_groups`、M2M-03 `userManageModule_user_user_permissions`（由 `AbstractUser` 继承，业务未使用；表名见 DOC-00 5.2 节与 DOC-02 附录）。
- Django 内置表：`django_session`（Session 认证）、`auth_permission` 等。

需要强调的字段（不复制完整字段表）：

- `User`：继承 `AbstractUser`（`username` 长度 150 且唯一、`password`、`email`、`is_active`、`is_staff`、`date_joined` 等）；`uid`（6 位唯一、可空，`save()` 自动生成）；`phone`（`BigIntegerField`，可空，带占位默认值）；`gender`（1 男 / 2 女）；`user_attribute`（0–4，默认 0）；微信字段 `openid`（唯一、可空）、`unionid`、`wx_nickName`、`wx_avatar`、`session_key`、`wx_country`、`wx_province`、`wx_city`；`last_login_time`（`auto_now`，与 `AbstractUser.last_login` 并存）；`class_in`（M2M 到 `className`，`related_name='members'`）。模型未显式声明 `db_table`。
- `className`：`name`（100）、`code`（6，唯一，可空）、`created_by`（FK `User`，`CASCADE`）、`created_at`（`auto_now_add`）、`grade`（20）、`description`（Text）、`homeroom_teacher`（FK `User`，`SET_NULL`，`limit_choices_to={'user_attribute': 2}`）；`Meta.db_table = 'userManageModule_classname'`。
- `ClassTeacher`：`class_obj`（FK `className`，`CASCADE`，`related_name='teachers'`）、`teacher`（FK `User`，`CASCADE`，`limit_choices_to={'user_attribute': 2}`）、`subject`（`CharField(50)`，非外键）、`created_at`；`unique_together = ('class_obj', 'teacher', 'subject')`；默认表名 `userManageModule_classteacher`。

迁移现状：`userManageModule/migrations/` 含 `0001_initial` 至 `0016_user_uid`，另有一个 squash 文件 `0001_initial_squashed_0014_...`；`0013` 引入 `classname.code` 并显式设置表名，`0015` 调整 `classname.created_at` 与 `user.password`、`user.username`，`0016` 新增 `user.uid`；`authorized_students` 由 `questionManageModule` 的 `0013_subject_authorized_students` 添加（依赖 `userManageModule.0001_initial`）。`tests/test_migrations.py` 保证本地模型改动均有对应迁移文件。

## 6. 接口

约定：页面路由统一挂在 `/user/`（Session），JSON 接口统一挂在 `/api/v1/`（JWT 或例外列出的 Session）；路由名 snake_case，页面命名空间 `user`，接口命名空间 `user_api`（`apiModule/v1/urls.py` 聚合）。下表为本模块主要接口，完整的请求/响应契约与 `API-*` 编号见 [DOC-08](./08-api-spec.md)，本卷不自行编号。

**页面路由（`/user/`，`userManageModule/urls.py`）：**

| 方法与路径 | 视图 | 认证 / 权限 | 说明 |
| --- | --- | --- | --- |
| `GET/POST /user/login/` | `views.login_view` | 匿名 | 登录（`AuthenticationForm`），成功跳 `user:user_list` |
| `GET /user/logout/` | `views.logout_view` | 匿名（无方法限制） | 注销并跳登录页 |
| `GET/POST /user/register/` | `views.user_register` | 匿名 | 公开注册，教师需审核 |
| `GET/POST /user/profile/` | `views.user_profile` | Session（`login_required`） | 个人中心页面；实际改资料走 `PATCH /api/v1/users/me/` |
| `GET /user/users/` | `views.user_list` | `admin_required`（`>= 3`） | 用户列表与筛选（搜索、属性、状态、性别） |
| `GET/POST /user/users/new/` | `views.user_add` | `admin_required` | 管理员新增用户 |
| `GET/POST /user/users/<int:user_id>/edit/` | `views.user_edit` | `admin_required` | 编辑用户（属性、班级、科目授权） |
| `GET /user/users/<int:user_id>/delete/` | `views.user_delete` | `admin_required` | 删除用户（无方法限制） |
| `GET /user/teachers/pending/` | `views.pending_teachers` | `admin_required` | 待审核教师列表 |
| `GET /user/teachers/<int:user_id>/approve/` | `views.approve_teacher` | `admin_required` | 审核通过（置 `is_active=True`） |
| `GET /user/teachers/<int:user_id>/reject/` | `views.reject_teacher` | `admin_required` | 拒绝并删除用户 |
| `GET /user/classes/` | `class_views.class_list_view` | `admin_required` | 全部班级列表（搜索、年级筛选、分页 10） |
| `GET /user/classes/mine/` | `class_views.my_class_list_view` | `login_required` | 我的班级；`Accept: application/json` 时返回 JSON |
| `GET/POST /user/classes/new/` | `class_views.class_create_view` | `teacher_required`（`>= 2`） | 创建班级 |
| `GET/POST /user/classes/join/` | `class_views.class_join_by_code_view` | `student_required`（`== 1`） | 凭班级码加入班级 |
| `GET /user/classes/<int:class_id>/` | `class_views.class_detail_view` | `admin_required` | 班级详情（学生、任课教师、添加表单） |
| `GET/POST /user/classes/<int:class_id>/edit/` | `class_views.class_edit_view` | `admin_required` | 编辑班级 |
| `GET/POST /user/classes/<int:class_id>/delete/` | `class_views.class_delete_view` | `admin_required` | 删除班级（有成员需 `confirm_unlink=yes`） |
| `POST /user/classes/<int:class_id>/students/add/` | `class_views.class_add_student_view` | `admin_required` | 添加学生到班级 |
| `POST /user/classes/<int:class_id>/students/<int:student_id>/remove/` | `class_views.class_remove_student_view` | `admin_required` | 从班级移除学生 |
| `POST /user/classes/<int:class_id>/teachers/add/` | `class_views.class_add_teacher_view` | `admin_required` | 添加任课教师（教师 + 科目文本） |
| `POST /user/classes/<int:class_id>/teachers/<int:teacher_id>/remove/` | `class_views.class_remove_teacher_view` | `admin_required` | 移除任课教师（参数为 `ClassTeacher.id`） |

**JSON 接口（`/api/v1/`，`userManageModule/api_urls.py`）：**

| 方法与路径 | 视图 | 认证 / 权限 | 说明 |
| --- | --- | --- | --- |
| `POST /api/v1/auth/token/` | `TokenObtainPairView` | 匿名（凭据） | 用户名密码换 access/refresh |
| `POST /api/v1/auth/token/refresh/` | `TokenRefreshView` | 匿名（有效 refresh） | 用 refresh 换新 access |
| `POST /api/v1/auth/wechat/` | `views.wx_login` | 匿名，`csrf_exempt` | 微信 `code` 换 openid 并签发 JWT |
| `PATCH/PUT /api/v1/users/me/` | `views.UserProfileUpdateView` | DRF `IsAuthenticated`（JWT 或 Session） | 更新本人资料与密码 |
| `POST /api/v1/users/me/avatar/` | `views.wx_upload_avatar` | `jwt_login_required` | 上传并更新头像 |
| `POST /api/v1/users/` | `views.user_add` | `admin_required`（Session） | 复用网页管理员新增用户视图（边界例外） |
| `GET /api/v1/users/<int:user_id>/` | `views.wx_user_list` | `jwt_login_required` | 用户详情（`serializeUserInfo`） |
| `GET/POST /api/v1/users/<int:user_id>/edit/` | `views.wx_user_edit` | `jwt_login_required` + `csrf_exempt` | 小程序编辑用户（含 `attribute`、`class_in_id`） |
| `GET /api/v1/students/search/` | `class_views.search_students_api` | `login_required`（Session） | 学生检索 JSON（边界例外）；学生只返回本人 |
| `POST /api/v1/classes/join/` | `views.userAddClass` | `jwt_login_required` + `student_required` | 凭班级码加入班级 |
| `GET /api/v1/classes/<int:class_id>/members/` | `views.get_class_members` | `jwt_login_required` | 班级成员列表 |
| `DELETE /api/v1/classes/<int:class_id>/members/<int:user_id>/` | `views.wx_remove_class_member` | `jwt_login_required` + 视图内校验 | 移除班级成员 |
| `POST /api/v1/classes/<int:class_id>/leave/` | `views.quit_class` | `jwt_login_required` | 退出班级 |

**未挂载视图（残留代码，无路由）：** `views.create_class`、`views.class_detail`、`views.class_add` 未出现在 `urls.py`、`api_urls.py` 或任何其它 urlconf 中；其中 `class_add` 写入 `className(name=...)` 时未提供必填的 `created_by`，若启用会因非空外键失败；`class_detail`（视图函数版本）未捕获 `className.DoesNotExist`。

## 7. 权限、事务与异常

### 7.1 调用者与权限

- 页面入口：公开入口仅 `login`、`logout`、`register`；其余页面至少要求已登录（`login_required`），管理类页面要求 `user_attribute >= 3`（`admin_required`），创建班级要求 `>= 2`（`teacher_required`），加入班级要求 `== 1`（`student_required`）。
- 接口入口：`/api/v1/auth/` 下三个接口匿名可调（token/refresh 需凭据）；`/api/v1/users/me/` 要求 DRF `IsAuthenticated`；其余 `/api/v1/` 用户与班级接口要求 `jwt_login_required`，并在视图内追加角色/归属校验（`wx_remove_class_member`、`userAddClass` 等）；`/api/v1/users/` 与 `/api/v1/students/search/` 实际要求 Session（边界例外）。
- `user_attribute` 是唯一业务角色来源；`is_active` 是否决位；`is_staff` 不参与判定。

### 7.2 事务边界

模块内没有任何显式 `django.db.transaction.atomic`（`userManageModule` 全域未导入 `transaction`）。依赖隐式事务的路径：单条 `save()` / `create_user()` 在自动提交下各自独立；`QuerySet.delete()` 内部由 Django `Collector` 包裹在事务中（本模块的 `user_delete`、`reject_teacher`、`class_delete_view` 走 `delete()`，`wx_remove_class_member` 走 M2M `remove()`）；`get_or_create` 内部有唯一冲突重试与事务。以下多步操作**不在同一事务**：

1. 教师注册：`create_user()` 之后单独 `is_active=False; save()`（`user_register`）。
2. 管理员编辑用户：`user.save()` → `class_in.set(...)` → `authorized_subjects.set(...)`（`user_edit`）。
3. 删除班级：`members.clear()` → `class_obj.delete()`（`class_delete_view` 的强制解绑分支）。
4. 微信登录：`get_or_create` 之后的用户名修补 `save()`（`wx_login`）。
5. 退出/加入班级：`class_in.add/remove` 之后的多余 `save()`（`userAddClass`、`quit_class`、`class_join_by_code_view`），无实际额外写入但会触发 `User.save()` 的 `uid` 检查。

建议：重构时在上述多步操作外包裹 `transaction.atomic()`，并为 `uid` / `code` 生成增加唯一冲突重试（`IntegrityError`）。

### 7.3 异常与降级

| 场景 | 现状行为 |
| --- | --- |
| 未登录访问页面 | 裸 `@login_required` 302 到 `/user/login/?next=...`；自定义装饰器 302 到 `user:login`（无 `next`） |
| 页面权限不足 | `messages.error` 后 302：`decorators.admin_required`/`views.admin_required` 去 `question:problem_list`，`class_views` 版与 `teacher_required`/`student_required` 去 `dashboard` |
| JWT 缺失 / 格式错 / 空令牌 | 401 JSON，`code=401` |
| JWT 过期 / 无效 / 用户不存在 / 未激活 | 401 JSON，`code` 分别为 `40101` / `40102` / `40103` / `40104` |
| JWT 解析中的其他异常 | 500 JSON，`code=500` |
| 登录失败 / 账号未激活 | 不抛异常，`messages.error` 提示并重新渲染登录页（未激活文案通过错误中的 `inactive` 或用户 `is_active` 判定） |
| 注册失败 | 捕获 `Exception`，`messages.error` 回显表单（仍留在注册页） |
| 教师审核目标不存在或非教师 | `get_object_or_404(User, id=..., user_attribute=2)` 返回 404 页面；重复通过给 info 消息 |
| 微信接口失败 | 微信返回无 `openid` → 401（含 `errmsg`）；网络/内部异常 → 500；无超时、无重试、无降级登录方式 |
| 图片/头像上传失败 | `coreModule.uploads.save_image` 抛 `ValueError` → 400（缺文件、超过 5MB、扩展名不支持） |
| 班级不存在 / 用户不存在 | 网页视图 `get_object_or_404` → 404；小程序视图手写 JSON 404（`userAddClass`、`quit_class`、`get_class_members`、`wx_remove_class_member`） |
| `wx_user_list` 目标用户不存在 | `serializeUserInfo` 返回 `JsonResponse` 后被当作数据调用 `.get`，触发异常并落入外层未捕获路径 → 500（应为 404） |
| 数据库唯一冲突 | `user_edit` 改重名 `username`、并发生成 `uid`/`code`、并发写入 `ClassTeacher` 均未专门捕获，落入通用 `Exception` → 500 或错误回显 |
| 缓存不可用 | 题目存在性判断退化为直查数据库（见 DOC-04）；`jwt_login_required` 与科目授权复查不依赖缓存，不受影响 |

**降级原则。** 认证链路无降级：JWT 校验失败一律 401，Session 失效一律跳登录页；微信登录失败不发令牌、不缓存。业务降级仅存在于“题目索引 → 数据库”的读取路径（DOC-04），且科目授权复查在任何情况下都必须执行。

## 8. 约束与已知问题

### 8.1 对 `docs/PROJECT_MEMORY.md` 相关条目的核实

| 项目记忆中的说法 | 核实结论 |
| --- | --- |
| 角色不用 Django 权限体系，统一用 `user_attribute`（0–4），判权限就是比大小 | **仍成立**：`models.py` 的 `choices` 与全项目判定均基于整数比较（`>=` / `==`）；未使用 `groups` / `user_permissions`。约束：新增角色只能追加编码，不能改已有含义 |
| “学生可见题目的边界由 `User.authorized_subjects`（M2M）控制” | **仍成立但表述不准确**：字段定义在 `Subject.authorized_students`，`authorized_subjects` 是 `User` 侧反向名，中间表为 `questionManageModule_subject_authorized_students`（M2M-06），字段字典归 DOC-04 |
| “详情接口在缓存命中后仍要复查科目权限，不要优化掉” | **仍成立**：`questionManageModule/views/wx_views.py::wx_get_question_by_id` 在取缓存后仍执行 `authorized_subjects.filter(id=data['subject_id']).exists()`，不通过返回 403 |
| JWT：Access 7 天 / Refresh 15 天，`AUTH_HEADER_TYPES = Bearer`，密钥复用 `SECRET_KEY` | **仍成立**：`SIMPLE_JWT` 四项配置与 `SIGNING_KEY = SECRET_KEY` 一致。补充：`ROTATE_REFRESH_TOKENS=False`，`BLACKLIST_AFTER_ROTATION=True` 因未安装 `token_blacklist` 应用而未生效，refresh 令牌 15 天内不可吊销 |
| “网页端匿名访问会被 Session 中间件拦到登录页” | **不准确**：`MIDDLEWARE` 为 Django 标准 7 项，无自定义认证中间件；跳转来自 `@login_required`（`LOGIN_URL = '/user/login/'`）与自定义装饰器 `redirect('user:login')` |
| “小程序接口统一 `wx_` 前缀” | **已过期**：URL 已改为 REST 风格 `/api/v1/...`（`apiModule/v1/urls.py`）；部分视图函数名仍保留 `wx_`（`wx_login`、`wx_user_list`、`wx_user_edit`、`wx_upload_avatar`、`wx_remove_class_member`），但 `userAddClass`、`quit_class`、`get_class_members`、`UserProfileUpdateView` 已无 `wx_` 前缀，不能再以函数名前缀区分入口 |
| R2：`settings.py` 顶部 `from distutils.cygwinccompiler import CONFIG_H_OK` 未使用且会随 Python 版本失效 | **已修复（重构后）**：`IntelligentHomeworkGradingSystem/settings.py` 已移除该 `distutils` 导入；`deploy.py` 按 3.10/3.11 口径校验 Python 版本 |
| R3：密钥与配置管理脆弱，`SECRET_KEY` 硬编码，`DEBUG=True` | **部分修复**：`SECRET_KEY` 改为 `DJANGO_SECRET_KEY` 环境变量 → `config.SECRET_KEY` → 开发兜底值；`DEBUG` 由 `DJANGO_DEBUG` 控制；`ALLOWED_HOSTS` 支持环境变量覆盖。但 `config.py` 仍承载数据库口令、`WECHAT_SECRET`、`OPENROUTER_API_KEY`，且 `CSRF_TRUSTED_ORIGINS`、`SERVER_BASE_URL` 仍硬编码公网地址 |
| R8：测试覆盖极低，仅四个 app 有 `tests.py` | **仍成立（部分缓解）**：本模块 `userManageModule/tests.py` 16 个测试方法，覆盖模型、表单、部分管理页与 `search_students_api`；重构后根目录 `tests/` 共 7 个测试模块（`test_url_convention`、`test_authorization`、`test_migrations`、`test_p1_hardening`、`test_module_naming`、`test_architecture`、`test_decorators`，共 57 个方法，前者新增越权/迁移/URL/缓存契约，后者新增命名/架构/装饰器守护）；但仍未覆盖 `jwt_login_required` 各错误码、`wx_login`、教师审核流程、`wx_user_edit` 归属校验与角色矩阵 |
| R10：URL 命名四套体系并存，规范化“待执行” | **已修复（本基线）**：页面在 `/user/`、接口在 `/api/v1/`，路由名 snake_case、尾斜杠齐全，`tests/test_url_convention.py` 强制守护；`docs/URL_SPEC.md` 顶部“待执行”标注与 `PROJECT_MEMORY.md` 的“待执行”描述均已过期 |
| R5：布隆过滤器是进程内状态（跨卷提示） | **已过期**：`questionManageModule/cache_utils.py` 已改用 Redis SET `question:active_ids`，不再使用 `pybloom_live` |

### 8.2 新发现的问题（按影响排序）

1. **`wx_user_edit` 越权与提权（高危）。** `/api/v1/users/<user_id>/edit/` 只校验 JWT，不校验 `user_id == request.user.id`，任意有效 JWT 用户可修改任意用户的 `gender`、`phone`、`nickName`、`avatarUrl`、`class_in_id`，并且可直接提交 `attribute` 覆盖 `user_attribute`（无取值与权限校验，可设为 4）。`wx_user_list` 同样向任意 JWT 用户返回任意用户资料（含 `uid`、手机号、班级）。
2. **角色 0 绕过科目授权（高危）。** 题库详情、随机题、搜索与 `wx_redo_problem` 的科目过滤都以 `user_attribute == 1` 为前提；微信登录新建用户默认 `user_attribute=0`，因此可读取全部激活题目（含答案与解析）。应以“非教师/管理员一律按授权过滤”或为角色 0 强制空授权。
3. **API 命名空间内的 Session 路由（中高）。** `/api/v1/users/` 指向 `views.user_add`（`admin_required`，Session），`/api/v1/students/search/` 为 `@login_required`（Session）；JWT 客户端调用会被 302 重定向到登录页而不是返回 JSON 401/403。小程序若要新增用户/搜索学生，需要新的 JWT 接口或显式改造。
4. **GET 有副作用（中高）。** `user_delete`、`approve_teacher`、`reject_teacher` 无 HTTP 方法限制，模板用 `<a href>` 触发（仅靠 `confirm()`），`logout_view` 同样接受 GET。删除用户与拒绝教师不可撤销，且删除创建者会级联删除其创建的班级。
5. **登录 `next` 丢失与开放重定向（中）。** `login.html` 表单 `action` 丢弃查询串且把 `next` 放在 POST body，`login_view` 只读 `request.GET.get('next')`，浏览器登录永远落到 `user:user_list`；随后学生/教师需经 `question:problem_list` → `dashboard` 多级重定向。另一方面 `redirect(next_url)` 未用 `url_has_allowed_host_and_scheme` 校验 host。
6. **超管设置守卫不一致（中）。** `user_edit` 要求操作者 `== 4` 才能设置 `user_attribute=4`，但 `user_add`（`UserAddForm` 暴露 0–4）无此守卫，`attribute=3` 的管理员可创建超管；`user_edit.html` 又对 `>= 3` 显示“超级管理员”选项，选择后会被后端拒绝，前后端不一致。
7. **`user_delete` 无自我保护与目标校验（中）。** 管理员可删除自己或超管，也可删除创建者导致班级级联消失；模板直接放行。
8. **`wx_user_list` 对不存在用户返回 500（中低）。** `serializeUserInfo` / `serializeClassInfo` 在用户不存在时返回 `JsonResponse` 而非数据，`wx_user_list` 随后对返回值调用 `.get` 抛 `AttributeError`，落入未捕获路径；同时 `serializeUserInfo` 每次读取都更新 `last_login_time` 并 `save()`，读接口带写副作用。
9. **教师审核与注册非原子（中低）。** `user_register` 先 `create_user()` 再单独 `is_active=False; save()`；若第二步失败教师会直接以激活状态落入系统。`reject_teacher` 直接物理删除，无审计记录。
10. **`ClassTeacher` 判重与 `unique_together` 不一致（中低）。** `class_add_teacher_view` 按 `(class_obj, teacher)` 判重，无法为同一教师添加第二门科目，而数据库约束允许 `(class_obj, teacher, subject)` 多条；`subject` 是自由文本，不关联 `Subject` 表；并发写入未捕获 `IntegrityError`。
11. **`my_class_list_view` JSON 分支与 HTML 分支不一致（低）。** `Accept: application/json` 时，学生（`user_attribute == 1`）与角色 0 得到空列表，而 HTML 页面展示 `class_in`；`class_create_view` 成功后重定向到仅管理员可访问的 `user:class_list`，教师会被继续重定向。
12. **班级删除非原子且成员清理不可逆（低）。** `members.clear()` 与 `class_obj.delete()` 分两步，`confirm_unlink=yes` 一旦提交即解除全部成员关系；`class_remove_student_view` 未校验目标用户角色。
13. **装饰器重复定义、行为不一致（重构后已收敛）**：基线 `admin_required` 共 5 处定义（`decorators.py`、`views.py`、`class_views.py`、`questionManageModule/views.py`、`gradingModule/views.py`），权限不足时的重定向目标在 `question:problem_list` 与 `dashboard` 之间摇摆；`student_required` 也有两份，`class_views.py` 在导入同名函数后又本地重定义覆盖。重构后统一到 `userManageModule/decorators.py`（通过 `on_denied`、`preserve_next`、`log_denial` 参数保持各模块既有行为，见 §4.1），`tests/test_decorators.py` 与 `tests/test_architecture.py` 守护；`jwt_login_required` 与其它接口的响应结构（`{code, error, message}` 对比 `{success: false, error}`）不统一仍成立。
14. **残留代码（重构后已清理）**：`views.create_class`、`views.class_detail`、`views.class_add` 未挂载且存在缺陷（缺少 `created_by`、未捕获 `DoesNotExist`），重构后已删除；`userManageModule/templates/class_add.html` 与部分旧表单分支仍保留。
15. **`uid` / `code` 生成并发风险与 `update_fields` 缺口（低）。** 生成逻辑是“查库-循环”而非数据库重试；`save(update_fields=[...])` 不会写回新生成的 `uid`（历史用户可能长期保持 `uid` 为空）。
16. **角色与显示文案不一致（低）。** 模型 `choices` 为“未定义 / 老师”，`user_list` 筛选为“访客 / 教师”，`user_profile.html` 对非 1/2/3/4 的角色显示为“学生”；`phone` 字段带占位默认值，`user_edit` 允许把 `username` 改为已存在值且未捕获唯一冲突。
17. **安全配置遗留（低）。** `WECHAT_SECRET` 等仍从 `config.py` 读取（克隆仓库缺文件即启动失败）；微信 `jscode2session` 调用无超时；接口层大量 `@csrf_exempt`（依赖 JWT 而非 CSRF）；`/api/v1/users/me/` 依赖 Session + CSRF 的页面调用方式与 Bearer 客户端约定混用。

**重构必须保持的约束：**

- `user_attribute` 编码含义只追加不改（DOC-00 术语表一致）。
- `Subject.authorized_students` 的授权语义不变；`wx_get_question_by_id` 的缓存命中后科目复查不得移除；缓存中保留的 `subject_id` 不得返回前端。
- Session 与 JWT 双通道并存；小程序端仅用 `Authorization: Bearer`；页面端仅用 Session + CSRF。
- 教师注册默认待审核（`is_active=False`），`AuthenticationForm` / `TokenObtainPairView` / `jwt_login_required` 三处一致拒绝未激活账号。
- 授权维护要求：`authorized_subjects` 仅由管理员在 `user_edit` 中维护，不得开放给学生或教师自助修改。

## 9. 关联文档

- 规范与背景：
  - [DOC-00 设计文档规范](./00-document-standard.md)（术语表、数据表注册表、图表与写作规则）
  - [DOC-01 系统架构](./01-architecture.md)（模块划分、认证与部署上下文）
  - [DOC-02 数据模型](./02-data-model.md)（TBL-001 ~ TBL-021 字段字典、M2M 附录）
  - [DOC-04 题库](./04-question-bank.md)（TBL-004 Subject 字段、题目详情缓存流程）
  - [DOC-05 作业与批改](./05-assignment-and-grading.md)（角色在提交与批改链路的校验）
  - [DOC-08 接口规范](./08-api-spec.md)（全量路由清单与 `API-*` 编号）
  - [99-doc-code-diff.md](./99-doc-code-diff.md)（文档与代码差异清单）
  - [PROJECT_MEMORY.md](../PROJECT_MEMORY.md)（风险台账 R1–R10）
  - [URL_SPEC.md](../URL_SPEC.md)（URL 规范化规格与历史映射）
- 数据表：
  - [TBL-001 User](./02-data-model.md#tbl-001-user)
  - [TBL-002 className](./02-data-model.md#tbl-002-classname)
  - [TBL-003 ClassTeacher](./02-data-model.md#tbl-003-classteacher)
  - [TBL-004 Subject](./02-data-model.md#tbl-004-subject)（`authorized_students`）
  - M2M-01 `userManageModule_user_class_in`、M2M-06 `questionManageModule_subject_authorized_students`（见 DOC-00 5.2 节与 DOC-02 附录）
- 代码目录与文件：
  - `userManageModule/models.py`、`forms.py`、`serializers.py`、`decorators.py`
  - `userManageModule/views/` 包（`auth_views.py`、`user_views.py`、`class_views.py`）与顶层 `class_views.py`（兼容 shim）
  - `userManageModule/urls.py`、`api_urls.py`、`admin.py`
  - `userManageModule/templates/`、`userManageModule/tests.py`
  - `userManageModule/migrations/`（含 `0016_user_uid.py`）
  - `IntelligentHomeworkGradingSystem/settings.py`、`urls.py`
  - `apiModule/v1/urls.py`
  - `questionManageModule/models.py`、`views/` 包、`cache_utils.py`、`api_urls.py`
  - `gradingModule/views/`、`assignmentAndClassModule/views/`、`bktModule/views/`、`dktModule/views/` 包
  - `coreModule/uploads.py`（`save_image`；根 `file_uploads.py` 为兼容 shim）
  - `tests/test_authorization.py`、`tests/test_migrations.py`、`tests/test_p1_hardening.py`、`tests/test_url_convention.py`、`tests/test_module_naming.py`、`tests/test_architecture.py`、`tests/test_decorators.py`

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
