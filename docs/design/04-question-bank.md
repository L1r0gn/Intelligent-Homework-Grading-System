# DOC-04 题库与题目详情缓存

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-04 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

> **模块化重构同步（DOC-10）**：`questionManageModule/views.py` 已拆为 `views/` 包（`problem_views.py`、`import_views.py`、`wx_views.py`、`knowledge_point_views.py`、`meta_views.py`），`handle_problem_creation` 等业务逻辑下沉到 `services/`（`problem_service.py`、`import_service.py`、`random_question_service.py`、`stats_service.py`、`subject_service.py`），只读查询在 `selectors.py`；`views/__init__.py` re-export 全部既有视图名，`X.views.<func>` 导入路径不变。`questions/meta/` 的 `problem_meta_data` 现由本模块 `views/meta_views.py` 提供（`assignmentAndClassModule/views/meta.py` 已删除）。`numpy` 与 `dktModule.recommendation_utils.get_user_mastery_probabilities` 均移入 `services/random_question_service.py` 函数内惰性导入（顶层不再导入 torch/numpy/dktModule）。管理视图装饰器统一来自 `userManageModule/decorators.py`：`@admin_required(preserve_next=True, on_denied='dashboard')`。`deploy.py` 已移除 `pybloom_live` 检查。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

本篇描述 `questionManageModule`（题库模块）的 as-built 设计，以及题目详情接口使用的 Redis 缓存方案，是题目管理、知识点维护、批量导入、小程序题目读取与掌握度写入的权威说明。

**包含**：

- 题库 10 张业务表（`TBL-004` ~ `TBL-013`）的职责、关系与关键约束；字段级字典见 [DOC-02](./02-data-model.md)。
- 管理端题目创建、更新、删除、批量操作与上下架；JSON 批量导入（模板下载、上传审核）与 `import_questions` 管理命令。
- 科目、题型、标签、知识点、难度、预估时间、分值等元数据；`ProblemContent` / `Answer` 的 JSON 字段形态与现状；`ScoringPoint` 与附件现状。
- 知识点 `parent` 树的现状、相关接口与统计口径。
- 小程序侧题目详情、随机出题、搜索、元数据、学生统计接口的行为与权限；完整路由清单指向 [DOC-08](./08-api-spec.md)。
- 题目详情缓存 `question:detail:{id}`、激活题目索引 `question:active_ids`（原布隆过滤器）、单飞锁、TTL 抖动与缓存失效时机；[DOC-00](./00-document-standard.md) 要求的“题目详情缓存读取流程”图见 §4.5。
- `StudentMastery` 的计算入口、分制、刷新时机与重复触发风险。

**不包含**：

- 字段级数据字典、全局 ER 图、索引与迁移明细（见 [DOC-02](./02-data-model.md)）。
- 用户、班级、角色与 Session/JWT 认证细节（见 [DOC-03](./03-user-and-auth.md)）。
- 作业发布、提交与批改链路的完整规则（见 [DOC-05](./05-assignment-and-grading.md)）；本篇只引用其触发掌握度的位置。
- BKT / DKT 算法参数、状态更新与推荐模型（见 [DOC-06](./06-bkt.md)、[DOC-07](./07-dkt-and-recommendation.md)）。
- 全量路由与 `API-*` 编号（见 [DOC-08](./08-api-spec.md)）；URL 规范化规格已实施，见 [URL_SPEC](../URL_SPEC.md) 第 9 节（其第 1–8 节的历史审计不写入本篇现状结论）。

## 2. 术语与缩写

本篇专用术语如下；通用术语（用户角色、科目、知识点、题目、软删除等）见 [DOC-00 第 6 节](./00-document-standard.md)。

| 术语 | 代码标识 | 说明 |
| --- | --- | --- |
| 题目 | `Problem`（TBL-012） | 题库主表；`is_active` 是上下架标记，删除操作实际为物理删除 |
| 题目内容 | `ProblemContent`（TBL-008） | 题干文本 `content` 与结构化数据 `content_data`（JSON） |
| 题目答案 | `Answer`（TBL-009） | 简洁答案 `content`、详细解析 `explanation`、结构化数据 `content_data`（JSON） |
| 得分点 | `ScoringPoint`（TBL-010） | 模型保留；当前无创建/编辑入口，批改也不读取 |
| 题目附件 | `ProblemAttachment`（TBL-011） | 模型保留；`Problem.attachment` 可空外键，当前无题目附件上传入口 |
| 题目标签 | `ProblemTag`（TBL-007） | 与 `Problem.tags` 多对多（M2M-04） |
| 科目 | `Subject`（TBL-004） | 授权关系定义在 `Subject.authorized_students`，用户侧反向名为 `authorized_subjects` |
| 题型 | `ProblemType`（TBL-006） | `Problem.problem_type` 以 `PROTECT` 引用 |
| 知识点 | `KnowledgePoint`（TBL-005） | 与 `Problem.knowledge_points` 多对多（M2M-05）；支持 `parent` 自引用树 |
| 学生掌握度 | `StudentMastery`（TBL-013） | 1.0–5.0 目标分制，`unique_together = ('student', 'knowledge_point')` |
| 激活题目索引 | `ACTIVE_IDS_KEY = 'question:active_ids'` | Redis SET（db1），保存所有 `is_active=True` 的题目 id，用于防穿透 |
| 题目详情缓存 | `question:detail:{id}` | Redis 缓存键，基础 TTL 300s，±20% 随机抖动 |
| 单飞锁 | `_lock_key(key)` | `question:detail:{id}:lock`，通过 `cache.add` 原子占锁，超时 5s |
| 缓存三件套 | 穿透 / 击穿 / 雪崩 | 防穿透使用激活题目索引（原 pybloom 布隆已替换），防击穿使用单飞锁，防雪崩使用 TTL 抖动 |
| 掌握度入口 | `MasteryService` | 实现位于 `gradingModule/services/mastery_service.py`（`gradingModule/analysis_logic.py` 保留为兼容 shim），由批改 pipeline 触发 |

## 3. 概述

`questionManageModule` 是题库的唯一写入方和题目元数据的归属 App：管理端教师/管理员通过页面维护题目、知识点并批量导入；小程序端通过 `/api/v1/` 下的只读接口获取题目详情、随机题、搜索结果与个人掌握度统计。题目详情是读多写少的热点数据，由 `questionManageModule/cache_utils.py` 提供 Redis 缓存与三类缓存问题防护。

模块文件职责：

| 文件 | 职责 |
| --- | --- |
| `questionManageModule/models.py` | TBL-004 ~ TBL-013 共 10 个模型 |
| `questionManageModule/views/` 包 | 页面 CRUD（`problem_views`）、批量导入与审核（`import_views`）、小程序 JSON 视图（`wx_views`）、知识点视图（`knowledge_point_views`）、元数据/上传（`meta_views`）；仅参数解析与响应，附 `services/`（`problem_service` 的 `handle_problem_creation` 等）与 `selectors.py` |
| `questionManageModule/cache_utils.py` | 激活题目索引（Redis SET）、`get_cached`、TTL 抖动、`delete_question_detail_cache` |
| `questionManageModule/urls.py` | 管理端页面路由，`app_name = 'question'`，挂在 `/question/` |
| `questionManageModule/api_urls.py` | 题库 JSON 接口，`app_name = 'question_api'`，由 `apiModule/v1/urls.py` 汇总到 `/api/v1/`；`questions/meta/` 视图在基线定义于 `assignmentAndClassModule/views.py`，重构后由本模块 `views/meta_views.py::problem_meta_data` 提供（见 [DOC-10](./10-modularization.md)） |
| `questionManageModule/admin.py` | 空文件，未向 Django Admin 注册题库模型 |
| `questionManageModule/management/commands/import_questions.py` | 命令行 JSON 批量导入 |
| `questionManageModule/templates/` | 题目列表/创建/编辑/详情/删除确认、JSON 导入与审核、知识点列表/表单等模板 |
| `questionManageModule/migrations/` | `0001` ~ `0014` 迁移 |

模块上下文：

```mermaid
flowchart LR
    Web["Web 管理后台 (Session)"] --> QView["questionManageModule 视图"]
    Mini["微信小程序 (JWT)"] --> QApi["/api/v1/ 题库接口"]
    QApi --> QView
    QView --> ORM["MySQL (TBL-004 ~ TBL-013)"]
    QView --> Cache["Redis db1: question:detail:{id} / question:active_ids"]
    QApi --> DKT["dktModule.recommendation_utils (随机出题)"]
    Grade["gradingModule 批改任务"] --> Mastery["MasteryService"]
    Mastery --> ORM
    Assign["assignmentAndClassModule 作业接口"] --> ORM
```

## 4. 详细设计

### 4.1 题目生命周期

**业务规则 BR-04-01**：学生可见题目边界由 `Subject.authorized_students` 授权控制（用户侧以 `user.authorized_subjects` 反向访问）；所有面向学生的读取路径都必须按授权科目过滤，题目详情在缓存命中后仍必须复查科目权限（见 §4.5）。

**业务规则 BR-04-02**：`Problem.is_active` 表示题目是否对学生可见（激活/上架），不是删除标记。题目删除为物理删除；`Assignment.problem` 为 `PROTECT`，`Submission.problem` 为 `CASCADE`，删除前必须评估两处引用（见 §7.3）。

#### 4.1.1 创建

- 核心函数 `questionManageModule/services/problem_service.py` 的 `handle_problem_creation`（原 `views.py`）在 `transaction.atomic()` 中依次创建 `ProblemContent`、可选 `Answer`、`Problem`，并写入标签与知识点 M2M。
  - `ProblemContent` 只写入 `content`；函数参数 `content_data` 被接收但**没有赋值给 `ProblemContent.content_data`**。
  - `Answer` 仅在 `answer_data['content']` 非空时创建；`content` 经 `strip_tags` 处理，`explanation` 原样保存，`answer_data` 中的 `content_data` 也未落库。
- Web 管理端 `question_create`（`GET/POST /question/problems/new/`）：
  - 读取 `title`、`difficulty`、`problem_type`、`subject`、`estimated_time`、`content`、`content_data`、`points`、`knowledge_points`、`answer_content`、`answer_explanation`、`answer_content_data`。
  - 对应模板 `question_create.html` 实际只提供 `title`、`content`、`difficulty`、`problem_type`、`subject`、`estimated_time`、`answer_content`、`answer_explanation`；未提供 `points`、知识点、标签、`content_data` 输入，因此页面新建题目默认 `points=0`、无知识点、无标签。
  - 成功后调用 `rebuild_question_index()` 重建激活题目索引；异常时记录日志、`messages.error` 并渲染 `question_update.html`。
- 作业联动创建 `assignmentAndClassModule/views/api_teacher.py::push_assignment`（服务实现 `services/assignment_service.py`，`POST /api/v1/assignments/`）会直接通过 ORM 创建 `Answer`、`ProblemContent`、`Problem` 并写入标签与知识点，**不经过 `handle_problem_creation`，也不调用 `rebuild_question_index()` 或清理题目详情缓存**；该接口的权限与作业字段规则属于 [DOC-05](./05-assignment-and-grading.md)。
- 批量导入路径见 §4.2。

#### 4.1.2 更新

`question_update`（`GET/POST /question/problems/<int:question_id>/edit/`）在 `transaction.atomic()` 内：

- 更新 `title`、`difficulty`、`points`、`estimated_time`（空值落为 `0`）、`subject_id`、`problem_type_id`；若 `problem_type_id` 为空则把 `question.problem_type` 置 `None`，会触发非空约束错误并回滚。
- 更新 `ProblemContent.content`；若题目尚无内容且提交了内容则新建 `ProblemContent`。模板中的 `content_data` 文本域**未被视图读取**，不会保存。
- 通过 `knowledge_points.set(kp_ids)` 更新知识点。
- 解析 `answer_content_data` 为 JSON：解析失败时 `messages.error` 并在 `with transaction.atomic()` 块内直接 `return render(...)`。由于是正常返回，事务会提交此前已执行的 `ProblemContent.content` 与知识点修改，形成部分更新（见 §8）。
- 答案处理：`answer_content` / `answer_explanation` / 解析后的 `answer_data` 任一为真时更新或新建 `Answer`；三者全空且已有答案时删除该 `Answer` 并把 `Problem.answer` 置空。
- `question.save()` 后调用 `delete_question_detail_cache(question.id)`，在事务提交前删除详情缓存。
- 模板 `question_update.html` 提供 `is_active` 下拉框，但视图**未读取 `is_active`**；同时未处理 `tags`、`attachment`、`scoringPoint`、`got_points`。

#### 4.1.3 删除与批量操作

- 单条删除 `question_delete`（`GET` 渲染确认页，`POST` 执行）：
  - 调用 `question.delete()`，为**物理删除**，不是软删除。
  - 删除成功后调用 `delete_question_detail_cache(question_id)` 与 `rebuild_question_index()`。
  - 若题目被 `Assignment.problem` 引用（`PROTECT`），`question.delete()` 抛出 `ProtectedError`，视图未捕获，返回 500，且随后的缓存清理与索引重建不会执行。
  - 若题目仅被 `Submission.problem` 引用（`CASCADE`），物理删除会级联删除该题的全部 `Submission`（以及指向这些提交的 `AssignmentStatus`）。
  - `ProblemContent`、`Answer`、`ProblemAttachment` 的外键在 `Problem` 侧且为 `SET_NULL`，删除 `Problem` 不会删除这些被引用对象，会留下无法从题目访问的孤儿行。
- 批量操作 `question_batch_action`（`POST /question/problems/batch/`）：
  - `action=delete`：`queryset.delete()` 物理删除；同上存在 `ProtectedError` 未捕获问题。
  - `action=disable` / `action=enable`：`queryset.update(is_active=False/True)` 软下架/重新上架，是当前唯一的上下架入口。
  - 三种分支执行后都会遍历 `selected_ids` 调用 `delete_question_detail_cache(pid)`，再调用 `rebuild_question_index()`；未知 `action` 不做数据修改但仍清理缓存并重建索引。
- 结论：软删除字段 `is_active` 仅服务于“下架/禁用”，没有单条下架按钮（编辑页的 `is_active` 字段未生效），也没有恢复/回收站机制。

### 4.2 批量导入

#### 4.2.1 Web JSON 导入与审核

- 模板下载 `download_import_template`（`GET /question/problems/import-template/`）：返回示例 JSON 数组，字段为 `title`、`question`、`answer`、`analysis`、`category`、`difficulty`、`estimated_time`、`score`。
- 上传解析 `question_batch_import_json`（`GET/POST /question/problems/import/`）：
  - 表单字段：`json_file`、`default_subject_id`、`default_problem_type_id`。
  - 要求 JSON 顶层为数组；逐条跳过缺少 `question` 的条目并记录 warning。
  - 字段映射：`title`（缺失时用 `"{year} {category} - 题 {index}"` 兜底）、`question` → 内容、`answer` 经 `strip_tags` → 答案内容、`analysis` → 答案解析、`category` → 标签、`difficulty`（默认 2）、`estimated_time`（默认 10）、`score` → `points`；每条审核项附带 `subject_id` / `problem_type_id` 默认值。
  - 解析结果写入 `request.session['import_review_data']`，随后重定向到审核页；格式错误时 `messages.error` 并回到导入页。
- 审核导入 `question_import_review`（`GET/POST /question/problems/import/review/`）：
  - GET 从 session 读取待审核条目并渲染审核表单；session 为空时提示并跳回导入页。
  - POST 按 `item_{i}_title`、`item_{i}_content`、`item_{i}_subject`、`item_{i}_problem_type`、`item_{i}_difficulty`、`item_{i}_points`、`item_{i}_tags`、`item_{i}_answer_content`、`item_{i}_answer_explanation` 逐条读取；标签通过 `ProblemTag.objects.get_or_create(name=tags_str.strip())` 创建并只关联一个标签。
  - 每条调用 `handle_problem_creation`；其中 `estimated_time=10` 写死、`content_data='{}'`；解析阶段得到的 `estimated_time` 在审核阶段没有被使用。每条题目的创建在各自事务中进行，单条失败只记录到 `error_items`，不阻断其它条目。
  - 完成后删除 session 键并重定向题目列表；**没有调用 `rebuild_question_index()`**。
  - 审核模板将难度标注为 “难度 (1-5)”，而模型 `DIF_CHOICES` 只有 1/2/3；直接把 POST 字符串写入 `PositiveSmallIntegerField`，数据库层不会按 choices 校验。

#### 4.2.2 管理命令 `import_questions`

`questionManageModule/management/commands/import_questions.py`（`python manage.py import_questions <json_file> [--creator <username>]`）：

- `--creator` 按 `username` 查找用户（不是用户 id）；未提供时取第一个超级用户，找不到超级用户则终止并提示。
- 读取 JSON 文件，要求顶层为数组，否则报错返回。
- 逐条调用 `handle_problem_creation`，字段：`title`、`content`、`difficulty`（默认 2）、`problem_type`（默认 1）、`subject`、`estimated_time`（默认 10）、`content_data`（未落库）、`points`（默认 0）、`answer`。其中 `answer` 直接作为 `answer_data` 传入，只有为含 `content` 键的字典才能成功；若为字符串会因调用 `.get` 抛异常并被计为导入失败。
- 每条独立事务（由 `handle_problem_creation` 提供），命令只统计并打印成功/失败条数；没有整批事务，也**没有调用 `rebuild_question_index()`**。
- 该命令接受的 JSON 结构（`content`、`answer` 为对象）与 Web 模板下载/上传解析的结构（`question`、`answer` 为字符串、`analysis`、`category`、`score`）不一致，两份数据不能直接互换。

### 4.3 元数据与 JSON 结构

#### 4.3.1 元数据维护现状

| 元数据 | 维护入口 | 现状要点 |
| --- | --- | --- |
| `Subject`（TBL-004） | `POST /api/v1/subjects/`（AJAX 创建）；学生授权在 `userManageModule` 的 `user_edit` 中通过 `subjects` 多选写入 `user.authorized_subjects.set(...)` | `name`、`code` 唯一；无 `is_active`；无更新/删除入口；有 `Problem` 引用时受 `PROTECT` 保护 |
| `ProblemType`（TBL-006） | `POST /api/v1/problem-types/`（AJAX 创建） | `name`、`code` 唯一；`is_active` 默认 True，`problem_meta_data` 只返回激活题型；无更新/删除入口 |
| `ProblemTag`（TBL-007） | 导入审核页 `get_or_create`；`push_assignment` 按 id 关联 | `name` 唯一；`color` 默认 `#666666`；无独立 CRUD 页面；管理端新建/编辑题目的模板均不提供标签选择 |
| `KnowledgePoint`（TBL-005） | 知识点列表/新建/编辑/删除页面（见 §4.4） | `subject` 必填（CASCADE），`parent` 选填；`name` 在科目内无唯一约束 |

AJAX 创建接口共用 `_ajax_create_model_instance`：校验 `name` 非空与重名（400），优先使用请求体 `code`，否则用 `slugify(name)` 生成并在冲突时追加 `-1`、`-2` 后缀；成功返回 `201 {id, name}`。`ProblemType.code` 的 `max_length=20`，但自动生成逻辑按 50 字符截断，长名称存在超长写入风险。

#### 4.3.2 `ProblemContent.content_data` 与 `Answer.content_data`

按代码与模板证据，两类 JSON 字段的现状形态如下：

- `ProblemContent.content_data`（`JSONField(default=dict)`）：
  - 读取侧：`wx_get_question_by_id` 返回为 `question.content_data`；`assignmentAndClassModule` 的 `get_student_homework_detail` 也返回 `content_data`；`student_homework.html` 的 `buildAnswerArea` 把 `content_data` 当作“选项键 → 选项文本”的扁平对象处理（如 `{"A": "...", "B": "..."}`），为空时对 choice/multiple_choice 回退为 A–D 选项。
  - 写入侧：当前所有创建/更新路径均未写入该字段——`handle_problem_creation` 忽略入参 `content_data`，`question_update` 未读取模板的 `content_data` 文本域，导入命令/审核也不写入。
  - 结论：字段被读取和前端消费，但“写入链路”缺失；重构前无法通过界面维护多选题选项数据。
- `Answer.content_data`（`JSONField(default=dict)`）：
  - 仅 `question_update` 读取 `answer_content_data` 文本域并 `json.loads` 后写入（新建 `Answer` 时同）；创建题目时 `answer_data['content_data']` 被忽略。
  - 当前没有接口返回 `Answer.content_data`（`wx_get_question_by_id` 只返回 `answer` 文本与 `analysis`），批改逻辑也不读取它。
- `ProblemContent.content` / `Answer.content` / `Answer.explanation` 的消费方式：
  - 题干 `content` 按 HTML/文本透出，模板使用 MathJax 渲染 `$...$` / `$$...$$`（`question_update.html`、`question_detail.html`），导入审核使用 CKEditor。
  - 选择题批改使用 `Submission.choose_answer.upper() == problem.answer.content.upper()`；若题目未设置答案内容，提交直接进入 `RUNTIME_ERROR`（“该题未设置标准答案”）。
  - 主观题调用视觉大模型时，标准答案取 `problem.answer.explanation if problem.answer else "略"`，总分取 `problem.points`。
  - 上述批改规则属于 [DOC-05](./05-assignment-and-grading.md)，此处只说明答案字段的引用方式。

#### 4.3.3 `ScoringPoint` 现状

- 模型存在（TBL-010），字段包含 `point`、`point_key`、`score`、`matching_rule`（JSON）、`order`；`Meta.ordering = ['order']`，并刻意不写 `['problem', 'order']`，避免反向关系强制 JOIN 导致重复行（迁移 `0014` 仅调整该选项）。
- `Problem.scoringPoint` 为可空外键（`SET_NULL`，字段名是驼峰 `scoringPoint`）。
- 全仓库没有 `ScoringPoint` 的创建、更新、删除视图或表单；`question_detail.html` 仅在 `question.scoringPoint` 存在时显示一条提示；批改链路（选择题/视觉大模型）均不读取得分点。
- 模型注释写明“暂时不太需要，现在用 ai 评分”。现状结论：模型与表保留但业务上处于休眠状态，是否保留需在重构时决定。

#### 4.3.4 附件与图片上传

- `ProblemAttachment`（TBL-011）：`file` 的 `upload_to='problem_attachments/%Y/%m/%d/'`，另有 `name`、`description`、`uploaded_at`；`Problem.attachment` 为 `SET_NULL` 可空外键。
- 当前没有题目附件上传接口或表单：`question_create.html` / `question_update.html` 均无附件字段；`question_detail.html` 只在 `question.attachment` 存在时提示“此题目包含附件信息”，不提供下载链接。
- `POST /api/v1/uploads/images/`（`wx_upload_image`）是通用图片上传接口，不创建 `ProblemAttachment`：
  - 仅接受 POST；`user_attribute < 2` 返回 403；文件字段取 `file` 或 `image`。
  - 调用 `coreModule.uploads.save_image(upload, 'uploads/YYYY/MM')`（根 `file_uploads.py` 为兼容 shim）：限制 5MB，扩展名白名单 `.jpg/.jpeg/.png/.gif/.webp/.bmp`，以 UUID 文件名保存，返回 `MEDIA_URL` 拼接的绝对地址。
  - 模板注释提到可用于题目附件预览，但不会写入题目表或附件表。

### 4.4 知识点树与统计

- 模型 `KnowledgePoint.parent` 为自引用外键（`SET_NULL`，`null=True`、`blank=True`，`related_name='children'`），由迁移 `0011` 引入，具备树形存储能力。
- 管理端接口 `knowledge_point_list` / `knowledge_point_create` / `knowledge_point_update` / `knowledge_point_delete` 仅处理 `name`、`subject`、`description`：
  - 新建视图只读取 `name`、`subject`、`description`，不读取 `parent`；编辑视图同样不处理 `parent`；`knowledge_point_form.html` 也没有父级字段。因此通过现有界面创建的知识点 `parent` 恒为空。
  - 列表页按 `subject`、`name` 排序并分页（每页 20），支持 `q` 搜索知识点名称或科目名称；展示为平铺表格，不按父子层级缩进或聚合。
  - 不存在返回 `children` / `parent` 的接口；`GET /api/v1/questions/meta/` 返回的 `knowledgePoints` 仅含 `id`、`name`、`subject_id`，也不含 `parent`。
  - 删除为 POST `kp.delete()`（物理删除），无服务端确认分支；级联影响包括 `Problem.knowledge_points` M2M 关系行、`StudentMastery`（`CASCADE`）、BKT 的 `BKTKnowledgeModel` / `LearningTrace` / `BKTStudentState` / `BKTClassAnalytics`（均为 `CASCADE`）。
- 统计现状：
  - 没有知识点维度的题量/掌握度聚合接口；管理端只在模板中展示科目维度的题量 `Subject.objects.annotate(question_count=Count('problem'))`，并以 `200+` 封顶显示。
  - 掌握度与学习轨迹按 `KnowledgePoint` 维度存储（无父子汇总）；DKT 的输入维度等于知识点总数（`dktModule/recommendation_utils.py` 动态计算），新增/删除知识点后需要重新训练模型，详见 [DOC-07](./07-dkt-and-recommendation.md)。
  - `KnowledgePoint` 没有 `(subject, name)` 唯一约束，允许同科目重名知识点。

### 4.5 题目详情缓存设计

缓存配置来自 `IntelligentHomeworkGradingSystem/settings.py`：`CACHES['default']` 使用 `django.core.cache.backends.redis.RedisCache`，`LOCATION = 'redis://localhost:6380/1'`（db1），默认 `TIMEOUT = 300`；Celery 使用同端口的 `db0`。`questionManageModule/cache_utils.py` 另外从 `CACHES['default']['LOCATION']` 构造一个 `redis.Redis` 客户端（`decode_responses=True`），用于访问同一个 db1 中的激活题目索引；`LOCATION` 不以 `redis` 开头或 `ping` 失败时 `_redis()` 返回 `None`，存在性判断退化为直查数据库。

缓存相关键：

| 键 | 类型 / 后端 | TTL | 用途 | 写入 / 删除 |
| --- | --- | --- | --- | --- |
| `question:detail:{id}` | 序列化 dict / Redis db1（Django `cache` API） | 基础 300s，经 `_rand_ttl` 后 240–360s | 题目详情 payload（含内部字段 `subject_id`） | `get_cached` 写入；`delete_question_detail_cache` 删除 |
| `question:detail:{id}:lock` | 字符串 `'1'` / Redis db1 | `mutex_timeout=5` 秒 | 单飞锁 | `get_cached` 用 `cache.add` 占锁，`finally` 删除 |
| `question:active_ids` | Redis SET / Redis db1（独立客户端） | 无 TTL | 激活题目 id 集合（防穿透索引） | `rebuild_question_index` 删除后批量 `SADD`；`question_may_exist` 检测缺失时自愈重建 |

> 现状核对：题目防穿透的实现**不是进程内布隆过滤器**。基线提交 `d315997` 之前的提交 `5963e1e` 已将 `pybloom_live` 布隆替换为 Redis SET `question:active_ids`，函数名为 `rebuild_question_index`（不存在 `rebuild_question_bloom`）。

**业务规则 BR-04-03**：题目新增、删除、上下架后必须调用 `rebuild_question_index()` 刷新激活题目索引；Redis 不可用或缓存后端非 Redis 时，`question_may_exist` 必须退化为 `Problem.objects.filter(id=pid, is_active=True).exists()`，宁可慢也不能误判不存在。

**业务规则 BR-04-04**：题目详情缓存键固定为 `question:detail:{id}`，基础 TTL 300s 并统一经 `_rand_ttl(base_ttl, jitter_ratio=0.2)` 抖动（`j = int(base_ttl * 0.2)`，随机范围 `[-j, j]`）；缓存值必须保留 `subject_id` 供权限复查，响应前必须剔除该内部字段。

**业务规则 BR-04-05**：修改题目、题目内容或答案后必须调用 `delete_question_detail_cache(id)` 使详情缓存失效；删除题目或上下架后还必须重建激活题目索引。

题目详情读取流程如下（`questionManageModule/views/wx_views.py::wx_get_question_by_id` 与 `questionManageModule/cache_utils.py` 的 `question_may_exist`、`get_cached`）：

```mermaid
flowchart TD
    A["GET /api/v1/questions/题目ID/ (jwt_login_required)"] --> B["question_may_exist(id)"]
    B --> C{"CACHES default 为 Redis 且连接可用?"}
    C -- "否" --> D["DB: Problem(id, is_active=True).exists()"]
    C -- "是" --> E{"question:active_ids 键存在?"}
    E -- "否" --> F["rebuild_question_index() 自愈"]
    E -- "是" --> G{"SISMEMBER active_ids id?"}
    F --> G
    G -- "否" --> H["404 题目不存在或已下架"]
    D -- "否" --> H
    D -- "是" --> I["get_cached('question:detail:{id}', 300, load)"]
    G -- "是" --> I
    I --> J{"cache.get 命中?"}
    J -- "是" --> P["得到缓存 data"]
    J -- "否" --> K{"cache.add('question:detail:{id}:lock', '1', timeout=5)"}
    K -- "占锁成功" --> L["loader: Problem.objects.get(id, is_active=True)"]
    K -- "占锁失败" --> M["sleep 0.05s 后重读 cache"]
    M --> N{"重读命中?"}
    N -- "是" --> P
    N -- "否" --> L
    L --> O{"loader 返回 None?"}
    O -- "否" --> Q["cache.set(key, val, _rand_ttl(300))"]
    Q --> R["finally: cache.delete(lock_key)"]
    R --> P
    O -- "是" --> R2["finally: cache.delete(lock_key)"]
    R2 --> H2["404 题目不存在或已下架"]
    P --> S{"user_attribute == 1?"}
    S -- "否" --> U["构造 payload 剔除 subject_id"]
    S -- "是" --> T{"authorized_subjects 含 subject_id?"}
    T -- "否" --> V["403 您没有权限查看该题目"]
    T -- "是" --> U
    U --> W["200 {success: true, question: {...}}"]
    X["未捕获异常"] --> Y["500 服务器内部错误"]
```

流程要点（对应代码核实结论）：

1. **防穿透**：请求先执行 `question_may_exist(question_id)`。Redis 可用时查询 `question:active_ids` 集合；索引键丢失时自愈调用 `rebuild_question_index()`；`SISMEMBER` 返回假立即 404，不查缓存也不打 DB。Redis 不可用或非 Redis 后端时退化为 DB `exists()`。
2. **防击穿（单飞锁）**：缓存未命中时 `cache.add('question:detail:{id}:lock', '1', timeout=5)` 占锁，占锁失败先 `sleep(0.05)` 再重读缓存；命中直接返回。`loader` 查 `Problem.objects.get(id=..., is_active=True)` 并组装 payload（含 `subject_id`），成功且非 `None` 时以抖动 TTL 回写；`finally` 删除锁键。
3. **防雪崩**：`cache.set` 的 TTL 统一走 `_rand_ttl(300)`，落在 240–360 秒，避免批量键同时过期。
4. **缓存命中后仍复查科目权限（核实存在）**：`wx_get_question_by_id` 在拿到 `data` 后、构造响应前，若 `request.user.user_attribute == 1`，执行 `request.user.authorized_subjects.filter(id=data['subject_id']).exists()`，不匹配返回 403。该检查使用缓存中的 `subject_id`，不额外查数据库；缓存按题目 id 共享而非按学生拆分，因此这是必要的每次请求复查，不应“优化”掉。
5. **R6 现状（已修复）**：响应不再使用 `data.pop('subject_id')`，改为 `payload = {k: v for k, v in data.items() if k != 'subject_id'}` 构造新字典；`tests/test_p1_hardening.py` 的 `QuestionDetailContractTest` 锁定了 `subject_id` 不外泄与缓存内容完整。
6. **R5 现状（已修复/实现已替换）**：进程内布隆已不存在，改为多进程共享的 Redis SET；但索引仍是全量快照，正确性取决于重建触发点（见 §4.5.1 与 §8）。
7. **单飞锁实现注意点**：若占锁失败且 50ms 后重读仍未命中，代码会继续执行 `loader`，并在 `finally` 无条件 `cache.delete(lock_key)`，可能删除仍由其它请求持有的锁；锁超时 5 秒与 `loader` 执行时长没有强关联；`loader` 返回 `None` 时不写负缓存（依赖激活索引拦截 404）。

#### 4.5.1 缓存失效与索引重建触发点

| 操作 | 清理 `question:detail:{id}` | 重建 `question:active_ids` | 说明 |
| --- | --- | --- | --- |
| `question_create`（Web 创建成功） | 不涉及（新 id 尚无缓存） | 是 | `rebuild_question_index()` |
| `question_update`（编辑保存） | 是（`atomic` 块内） | 否 | 视图未修改 `is_active`；在事务提交前删缓存 |
| `question_delete`（单条物理删除成功） | 是 | 是 | 先删缓存后重建；`ProtectedError` 时均不执行 |
| `question_batch_action`（delete/disable/enable） | 是（逐个 id） | 是 | 未知 action 也会执行清理与重建 |
| `question_import_review`（审核导入） | 不涉及（新 id） | **否（遗漏）** | 导入成功的新题在索引已存在时可能被判不存在 |
| `import_questions`（管理命令） | 不涉及（新 id） | **否（遗漏）** | 同上 |
| `assignmentAndClassModule.push_assignment`（创建题目+作业） | 不涉及（新 id） | **否（遗漏）** | 绕过题库视图创建 `Problem` |
| `assignmentAndClassModule.update_assignment`（修改关联题目） | **否（遗漏）** | 否（不改激活状态） | 修改 `Problem`/`ProblemContent`/`Answer` 后详情缓存最多陈旧约 6 分钟 |
| 直接改库（SQL / Admin / 脚本） | 否 | 否 | 模型未注册 Django Admin；`question_may_exist` 仅在 `question:active_ids` 键完全缺失时自愈 |

补充：`delete_question_detail_cache(question_id)` 只删除 `question:detail:{question_id}`，不删除锁键；缓存失效仅覆盖详情接口，`wx_question_detail_random`、`wx_search_questions`、`wx_get_student_stats`、`problem_meta_data` 都不使用 Redis 缓存（与 `docs/PROJECT_MEMORY.md` 的 P1 待办一致）。

#### 4.5.2 缓存降级与测试

- `_redis()` 结果为 `None` 时 `question_may_exist` 直接查库；`rebuild_question_index()` 返回 `False`。Redis 报错（`redis.RedisError` 等）在 `question_may_exist` 中捕获并记录 warning 后回退 DB `exists()`。
- 注意：详情缓存本身通过 Django `cache` API 读写，没有额外的异常兜底；若 Redis 整体不可用，`cache.get/set/delete` 会抛异常并落入 `wx_get_question_by_id` 的兜底 `except`，返回 500 JSON。
- 测试覆盖：`tests/test_p1_hardening.py` 的 `QuestionIndexFallbackTest` 覆盖非 Redis 后端退化直查 DB、下架题目判不存在；`QuestionDetailContractTest` 覆盖详情接口隐藏 `subject_id` 且不污染缓存。`questionManageModule` 自身没有 `tests.py`；重构后 `tests/test_architecture.py` 额外守护本模块所有 `.py` 顶层不得 import `torch`/`numpy`/`dktModule`。

### 4.6 掌握度计算（`StudentMastery`）

- 入口文件：`gradingModule/services/mastery_service.py` 的 `MasteryService`（`gradingModule/analysis_logic.py` 保留为 re-export shim；模型定义在 `questionManageModule/models.py`，见 TBL-013）。
- 方法：
  - `MasteryService.update_mastery_after_grading(submission_instance)`：遍历 `submission.problem.knowledge_points.all()`，对每个知识点调用 `calculate_mastery(student_id, kp.id)`；题目未关联知识点时直接返回；整体用 `try/except` 捕获并只记录日志。
  - `MasteryService.calculate_mastery(student_id, knowledge_point_id)`：计算并写回 `StudentMastery`。
- 触发时机：仅在 `gradingModule/tasks.py` 的 `_run_grading` 中调用，共两处——选择题在存在学生答案且题目已配置标准答案、分数写入并保存后触发（未作答记 0 分与缺标准答案的分支会提前 `return`，不触发掌握度与 BKT 更新），以及主观题 AI 评分成功并解析入库后触发；两处均只在 `MasteryService` 导入成功时执行（导入被 `try/except ImportError` 降级包裹）。老师端 `regrade_submission_view`、`submission_batch_action` 的重新批改并不直接调用 `MasteryService`，而是把 `Submission` 重置为 `PENDING` 后重投 Celery 任务，待重新批改成功路径再次触发。
- 计算口径（业务规则 BR-04-06）：
  - 查询 `Submission.objects.filter(student_id=..., problem__knowledge_points__id=..., status=Submission.STATUS_GRADED).distinct()`；没有已批改记录时返回 `0.0`，**不创建也不更新** `StudentMastery`。
  - 累加 `sub.score` 与 `sub.problem.points or 10`（题目 `points` 为 0 或空时按 10 计分）；`ratio = total_gained / total_possible`；`score = round(ratio * 5, 1)`；若 `score < 1.0` 且总分值大于 0 则抬到 `1.0`（做过题最低 1.0 分）；没有对上限 5.0 做裁剪。
  - `get_or_create(student_id, knowledge_point_id)` 后写入 `mastery_level = score`、`total_questions_attempted = submissions.count()` 并 `save()`。
- 分制与阈值：`StudentMastery` 使用连续分制 1.0–5.0（字段默认 0.0，无记录时可由 `wx_get_student_stats` 体现为空）；`Submission.CORRECT_RATIO_THRESHOLD = 0.6` 的答对阈值只用于 `Submission.is_correct`（进而影响 BKT 学习事件与 DKT 二元输入），**不参与** `MasteryService` 的得分率折算。
- 重复累加风险：
  - `calculate_mastery` 是全量重算而非增量累加，同一知识点被多次触发不会把分数累加；但分母/分子统计会包含该生在关联同一知识点的题目上的**所有** `GRADED` 提交（同一题多次提交、重批后的提交各占一条），重复作答会被重复计入。
  - 同一 `Problem` 关联多个知识点时，每个知识点分别按该题得分率参与各自掌握度计算。
  - BKT 侧在每次批改完成时通过 `BKTService.process_learning_event` 追加 `LearningTrace`，重批可能产生重复轨迹（属于 [DOC-06](./06-bkt.md) 范围，需与掌握度刷新一起检查幂等性）。
  - 删除题目会级联删除 `Submission`，但已写入的 `StudentMastery` 不会自动重算；删除知识点会级联删除对应 `StudentMastery` 与 BKT 数据。
- 展示读取：`wx_get_student_stats` 按 `-mastery_level` 读取当前学生全部 `StudentMastery`（`select_related('knowledge_point')`），返回 `{id, name, score, score_percent, count}`；`score_percent = int(mastery_level / 5.0 * 100)` 未做 0–100 裁剪；`avg_mastery` 为这些分数的一位小数均值。该接口不缓存。

## 5. 数据模型

字段级字典、索引与迁移明细见 [DOC-02](./02-data-model.md)；此处只列题库表职责与需要强调的约束。

| 编号 | 模型 | 归属与关系要点 |
| --- | --- | --- |
| [TBL-004](./02-data-model.md#tbl-004-subject) | `Subject` | 科目；`name`、`code` 唯一；`authorized_students` 与 `User` 多对多（M2M-06），`related_name='authorized_subjects'`；无 `is_active`；`Problem.subject` 为 `PROTECT` |
| [TBL-005](./02-data-model.md#tbl-005-knowledgepoint) | `KnowledgePoint` | 知识点；`subject` 外键 `CASCADE`；`parent` 自引用 `SET_NULL`、`related_name='children'`；`name` 无唯一约束；删除会级联 `StudentMastery` 与 BKT 表 |
| [TBL-006](./02-data-model.md#tbl-006-problemtype) | `ProblemType` | 题型；`name`、`code` 唯一；`is_active` 默认 `True`；`Problem.problem_type` 为 `PROTECT` |
| [TBL-007](./02-data-model.md#tbl-007-problemtag) | `ProblemTag` | 标签；`name` 唯一；`color` 默认 `#666666`；经 M2M-04（`questionManageModule_problem_tags`）关联题目 |
| [TBL-008](./02-data-model.md#tbl-008-problemcontent) | `ProblemContent` | 内容；`content` 文本与 `content_data`（JSON，默认 `{}`）；`Problem.content` 以 `SET_NULL` 引用它（`related_name='problems'`）；迁移 `0007` 曾添加 `ProblemContent.problem`，`0008` 已移除，现为单向 `Problem → ProblemContent` |
| [TBL-009](./02-data-model.md#tbl-009-answer) | `Answer` | 答案；`content`、`explanation`、`content_data`（JSON）、`updated_at`；`Problem.answer` 以 `SET_NULL` 引用 |
| [TBL-010](./02-data-model.md#tbl-010-scoringpoint) | `ScoringPoint` | 得分点；`point`、`point_key`、`score`、`matching_rule`（JSON）、`order`；`Meta.ordering=['order']`；`Problem.scoringPoint`（驼峰字段名）以 `SET_NULL` 引用；当前无业务使用 |
| [TBL-011](./02-data-model.md#tbl-011-problemattachment) | `ProblemAttachment` | 附件；`file` 上传到 `problem_attachments/%Y/%m/%d/`，`name`、`description`、`uploaded_at`；`Problem.attachment` 以 `SET_NULL` 引用；当前无上传入口 |
| [TBL-012](./02-data-model.md#tbl-012-problem) | `Problem` | 题目主表；`problem_type`（`PROTECT`，非空）、`subject`（`PROTECT`，非空）、`creator`（`PROTECT`，可空）、`difficulty`（1 简单/2 中等/3 困难，默认 2）、`is_active`（默认 `True`）、`points`（默认 0，可空）、`estimated_time`（默认 5，可空）、`got_points`（当前未使用）、`title`（可空）；`tags` M2M-04、`knowledge_points` M2M-05；`Meta.ordering=['-create_time']`，对 `problem_type`、`subject`、`difficulty` 建索引；反向关系含 `submissions`（`Submission`，`CASCADE`）与 `Assignment`（`PROTECT`） |
| [TBL-013](./02-data-model.md#tbl-013-studentmastery) | `StudentMastery` | 学生掌握度；`student`（`CASCADE`，`related_name='mastery_stats'`）、`knowledge_point`（`CASCADE`，`related_name='student_stats'`）、`mastery_level`（`FloatField`，默认 0.0，目标 1.0–5.0）、`total_questions_attempted`（默认 0）、`last_updated`（`auto_now`）；`unique_together=('student', 'knowledge_point')` |

中间表：`M2M-04`（`questionManageModule_problem_tags`）、`M2M-05`（`questionManageModule_problem_knowledge_points`）、`M2M-06`（`questionManageModule_subject_authorized_students`）的注册信息见 [DOC-00 5.2 节](./00-document-standard.md)，表级说明见 DOC-02 附录。

## 6. 接口

完整接口清单与 `API-*` 编号见 [DOC-08](./08-api-spec.md)；本节列题库模块关键接口、视图与权限。

### 6.1 管理端页面路由（`questionManageModule/urls.py`，挂载 `/question/`）

所有视图均使用 `userManageModule/decorators.py` 的 `@admin_required(preserve_next=True, on_denied='dashboard')`（基线为 `questionManageModule/views.py` 本地副本，重构后已删除）：未登录重定向 `user:login?next=...`，`user_attribute < 3` 记录消息并重定向 `dashboard`。

| 方法 | 路径 | 视图 | 说明 |
| --- | --- | --- | --- |
| GET | `/question/problems/` | `question_list` | 题目列表；支持 `q`（标题、内容、标签名、知识点名）、`subject`、`type`、`difficulty`、`page`、`per_page`（默认 10，最大 200）；不过滤 `is_active` |
| GET, POST | `/question/problems/new/` | `question_create` | 创建题目；成功后重建激活题目索引 |
| GET | `/question/problems/<int:question_id>/` | `question_detail` | 题目详情页（含知识点、答案、附件/得分点提示） |
| GET, POST | `/question/problems/<int:question_id>/edit/` | `question_update` | 编辑题目；清详情缓存；`is_active`/`content_data` 等字段当前不生效 |
| GET, POST | `/question/problems/<int:question_id>/delete/` | `question_delete` | GET 确认页，POST 物理删除 |
| POST | `/question/problems/batch/` | `question_batch_action` | 批量 `delete` / `disable` / `enable` |
| GET, POST | `/question/problems/import/` | `question_batch_import_json` | JSON 导入上传与解析（写入 session 后跳审核页） |
| GET | `/question/problems/import-template/` | `download_import_template` | 下载 JSON 示例模板（附件响应） |
| GET, POST | `/question/problems/import/review/` | `question_import_review` | 审核并批量创建题目 |
| GET | `/question/knowledge-points/` | `knowledge_point_list` | 知识点平铺列表，`q` 搜索，每页 20 |
| GET, POST | `/question/knowledge-points/new/` | `knowledge_point_create` | 创建知识点（不处理 `parent`） |
| GET, POST | `/question/knowledge-points/<int:kp_id>/edit/` | `knowledge_point_update` | 编辑知识点 |
| POST | `/question/knowledge-points/<int:kp_id>/delete/` | `knowledge_point_delete` | 物理删除知识点 |

### 6.2 JSON 接口（`/api/v1/`，由 `apiModule/v1/urls.py` 汇总）

`questionManageModule/api_urls.py` 定义 `app_name = 'question_api'`，路由挂在 `/api/v1/` 下；`questions/meta/` 的视图在基线定义在 `assignmentAndClassModule/views.py`，重构后由 `questionManageModule/views/meta_views.py::problem_meta_data` 提供（见 [DOC-10](./10-modularization.md)）。

| 方法 | 路径 | 视图 | 认证 / 权限 | 行为要点 |
| --- | --- | --- | --- | --- |
| GET | `/api/v1/questions/meta/` | `problem_meta_data` | `jwt_login_required`（任意登录角色） | 返回 `{success:true, data:{problemTypes, subjects, tags, knowledgePoints}}`；题型仅取 `is_active=True`；知识点仅 `id/name/subject_id` |
| GET | `/api/v1/questions/random/` | `wx_question_detail_random` | `jwt_login_required`（GET 专用） | 参数 `subject_id`、`problem_type_id`、`kp_id`；学生仅限授权科目。指定 `kp_id` 时在该知识点下 `order_by('?')` 随机取一题；否则在 `services/random_question_service.py` 函数内延迟导入 `dktModule.recommendation_utils.get_user_mastery_probabilities`（见 DOC-10），筛出掌握概率 `< 0.7` 的知识点，以 `(1 - mastery) ** 0.7` 加权随机抽样，最多尝试 5 次，失败回退全量随机；无题返回 404；响应 `{question:{id, content, problem_type}}`（不含 `content_data`） |
| GET | `/api/v1/questions/search/` | `wx_search_questions` | `jwt_login_required` | 参数 `keyword`、`kp_id`、`subject_id`、`problem_type_id`、`page`；仅 `is_active=True`，学生按授权科目过滤（无授权时返回空结果）；每页 21 条，按 `-create_time` 排序；返回 `{success, data:[{id,title,problem_type,problem_type_code,difficulty,knowledge_points,content_preview}], total, page, total_pages}` |
| GET | `/api/v1/questions/<int:question_id>/` | `wx_get_question_by_id` | `jwt_login_required` | 先 `question_may_exist`（404），再读/回填 `question:detail:{id}` 缓存；学生按 `authorized_subjects` 复查科目权限（403）；响应 `{success:true, question:{id, content, content_data, problem_type, problem_type_code, points, difficulty, answer, analysis}}`；异常返回 500 |
| GET | `/api/v1/students/me/stats/` | `wx_get_student_stats` | `jwt_login_required`（任意登录角色，按 `request.user` 统计） | 已批改提交数 `total_questions`、当前学生 `StudentMastery` 列表（降序）、平均掌握度 `avg_mastery`；返回 `{success:true, data:{total_questions, avg_mastery, stats_list}}` |
| POST | `/api/v1/subjects/` | `ajax_create_subject` | `admin_required`（Session + CSRF，仅 POST） | 请求体 JSON `{name, code?}`；重名 400；成功 201 `{id, name}` |
| POST | `/api/v1/problem-types/` | `ajax_create_problem_type` | `admin_required`（Session + CSRF，仅 POST） | 同上；`code` 自动生成按 50 字符截断但字段上限 20 |
| POST | `/api/v1/uploads/images/` | `wx_upload_image` | `csrf_exempt` + `jwt_login_required`，`user_attribute >= 2` | `multipart/form-data`，字段 `file` 或 `image`；经 `coreModule.uploads.save_image` 校验保存；成功返回 `{success:true, url}`；方法非 POST 或校验失败返回 400/405 |

权限说明：`jwt_login_required`（`userManageModule/decorators.py`）解析 `Authorization: Bearer <token>`，缺失/格式错误/过期/用户不存在/账号停用分别返回 401（`code` 为 `401`、`40101`、`40102`、`40103`、`40104`），并通过 `request.user` 暴露当前用户。管理端页面与 AJAX 元数据接口使用 Session 认证，JWT 请求不会被视为已登录。

## 7. 权限、事务与异常

### 7.1 权限

- **管理端写操作**：题目 CRUD、批量操作、导入/审核、模板下载、知识点 CRUD 均要求 `admin_required`（`user_attribute >= 3`，Session 登录）。`questionManageModule` 使用共享装饰器 `userManageModule/decorators.py::admin_required(preserve_next=True, on_denied='dashboard')`：未登录跳 `user:login?next=...`，无权限跳 `dashboard`（基线为模块内本地副本，重构后已删除并统一到此参数组合）。
- **小程序读操作**：题目元数据、详情、随机、搜索、学生统计均只要求 `jwt_login_required`，不区分教师/管理员/学生角色；对 `user_attribute == 1`（学生）额外按 `user.authorized_subjects` 限制科目。
  - 详情接口：即使缓存命中，仍在返回前用 `subject_id` 复查授权（§4.5）。
  - 随机接口：三个分支（`kp_id`、掌握度推荐、随机回退）都对学生拼接 `subject__in=authorized_subjects`，学生无任何授权科目时直接返回 404。
  - 搜索接口：学生无授权科目时 `questions.none()`，返回空列表而非 403。
  - 详情接口返回的字段包含标准答案 `answer` 与解析 `analysis`（搜索与随机接口不返回）；是否应对学生隐藏见 §8 存疑点。
- **元数据 AJAX 创建**：`admin_required` + `require_http_methods(["POST"])`，需 Session 与 CSRF Token；小程序若仅携带 JWT 访问会因未通过 Session 认证而重定向，不能使用。
- **图片上传**：`wx_upload_image` 要求 `user_attribute >= 2`（教师及以上）；学生调用返回 403。
- **旁路写入口**：`assignmentAndClassModule` 的 `push_assignment` / `update_assignment` 会创建或修改题库数据，接口本身只做 `jwt_login_required`（`update_assignment` 额外校验 `assignment.teacher == teacher`），是否允许学生调用 `push_assignment` 属于 [DOC-05](./05-assignment-and-grading.md) 的权限范围；从题库视角看它们绕过了题库写入口与缓存失效逻辑。

### 7.2 事务边界

- `handle_problem_creation`：单个题目的 `ProblemContent`、`Answer`、`Problem` 及 M2M 写入在同一 `transaction.atomic()` 内，抛异常全部回滚。
- `question_update`：整个更新过程在 `transaction.atomic()` 内；但 `answer_content_data` JSON 解析失败时在原子块内 `return render(...)`，不会触发回滚，此前已保存的 `ProblemContent.content` 与知识点关联会提交（部分更新）。详情缓存删除也在原子块内、提交之前执行。
- `question_delete`：`Model.delete()` 由 Django Collector 在内部事务中执行；视图本身没有额外的 `try/except` 或 `atomic` 包裹。
- `question_batch_action`：`queryset.delete()` 与 `queryset.update(...)` 各自执行；没有把删除、清缓存、重建索引放在同一事务/`finally` 中，中途异常会遗留未清理的缓存或未重建的索引。
- `question_import_review`：逐条调用 `handle_problem_creation`，每条独立事务，整体不是原子的；失败条目记录后继续处理其余条目。
- `import_questions`：逐条独立事务，整体不是原子的；命令结束不重建激活题目索引。
- 旁路：`push_assignment`、`update_assignment` 在 `assignmentAndClassModule/views/api_teacher.py` 上使用 `@transaction.atomic` 包裹整个视图（服务实现 `services/assignment_service.py`），保证作业与题目的创建/修改原子性；但不涉及题目详情缓存清理与激活索引重建。

### 7.3 异常与降级

- **删除保护**：`Assignment.problem` 为 `PROTECT`，`question_delete` 与批量 `delete` 遇到被作业引用的题目会抛出 `ProtectedError`，视图未捕获 → 500，且没有用户友好提示与后续清理。`Submission.problem` 为 `CASCADE`，不会抛保护异常，但物理删题会级联删除该题全部提交记录（以及指向提交的 `AssignmentStatus`），破坏历史学情数据。
- **物理删除后的孤儿对象**：`Problem.content` / `Problem.answer` / `Problem.attachment` 均为 `SET_NULL`，删除 `Problem` 不会删除对应 `ProblemContent` / `Answer` / `ProblemAttachment`；若这些对象未被其它题目共享，将变成无引用行。`ProblemContent` 的 `related_name='problems'` 允许多个题目共享同一内容对象，删除其中一个题目不应误删内容。
- **缓存异常**：
  - Redis 连接/查询异常在 `question_may_exist` 中捕获并回退 DB `exists()`；`_redis()` 失败时同样回退。
  - 详情缓存读写没有单独兜底；Redis 不可用时 `cache.get/set/delete` 的异常由 `wx_get_question_by_id` 的最外层 `except Exception` 捕获并返回 500 JSON（`{success:false, error:'服务器内部错误'}`）。
  - `question_may_exist` 的 DB 回退中若 `pid` 无法转换类型（Redis 分支 `int(pid)` 失败）也会退化为 DB 查询；`question_may_exist` 每次检测到 `question:active_ids` 键不存在都会触发一次全量重建，激活题目为空时集合键仍不存在，后续每次查询都会重复重建。
  - `get_cached` 的 `loader` 抛异常时会先执行 `finally` 删除锁键再向外抛出，由视图返回 500；`loader` 返回 `None` 不写缓存。
- **视图异常处理**：
  - `question_create` 捕获所有异常，记录日志、提示 `messages.error` 并渲染 `question_update.html`（传入的 context 缺少 `question` 等对象，失败页显示不完整）。
  - `question_update` 捕获异常并提示 `更新过程中发生错误`，但 JSON 解析失败分支存在 §7.2 的部分提交问题。
  - `wx_search_questions` 的 `page` 参数直接 `int(...)`，非数字会抛异常未被捕获；`wx_question_detail_random` 对非 GET 请求没有显式分支，会返回 `None`（Django 将报错）；`wx_get_question_by_id` 的 `loader` 直接访问 `question.content.content`，若题目 `content` 为空会抛 `AttributeError` 并返回 500。
- **掌握度异常降级**：`gradingModule/tasks.py` 对 `MasteryService` 的导入使用 `try/except ImportError`，导入失败时置为 `None` 并跳过掌握度刷新；`MasteryService.update_mastery_after_grading` 内部捕获异常仅记录日志，不阻断批改主流程；BKT 每个知识点的更新也独立 `try/except`。这类降级保证了批改流程不被分析模块故障拖垮，不应移除。

## 8. 约束与已知问题

### 8.1 `docs/PROJECT_MEMORY.md` 相关条目复核

| 条目 | 项目记忆原描述 | 代码核实结论 |
| --- | --- | --- |
| R5 布隆过滤器是进程内状态 | 进程内 `pybloom_live` 布隆在多 Worker 下不一致；建议迁移 Redis Bitmap 或在 Admin `save_model`/`delete_model` 补重建 | **已修复（实现已替换）**：提交 `5963e1e` 已移除 `pybloom_live`，改为 Redis SET `question:active_ids`（多进程共享、索引丢失时自愈、Redis 不可用退化为 DB 查询）；`questionManageModule/admin.py` 为空，题库模型未注册 Django Admin，因此“Admin 钩子补重建”建议不再适用。残余约束：索引仍是全量快照，依赖调用方触发 `rebuild_question_index()`，导入/作业旁路等遗漏点会造成 404（见 §8.2） |
| R6 缓存值被原地修改 | `wx_get_question_by_id` 对缓存 `data` 执行 `data.pop('subject_id')`，切换非序列化缓存后端会污染缓存 | **已修复**：基线已改为构造新字典剔除 `subject_id`；`tests/test_p1_hardening.py` 的 `QuestionDetailContractTest` 验证缓存中仍保留 `subject_id` 且响应不泄露。该改动属于防御性修复（Django Redis/LocMem 后端读写均序列化返回副本，旧写法实际未污染缓存），保留新写法与测试契约即可 |
| R1 `requirements.txt` 损坏 | 文件 UTF-16、末行拼接，`pybloom-live` 未安装导致缓存模块导入失败 | **已修复**：当前 `requirements.txt` 为正常 UTF-8 行格式，且条目中已不再包含 `pybloom-live`；缓存模块也不再导入 `pybloom_live` |
| R4 依赖清单不完整 | `questionManageModule/views.py` 需要 `numpy`、`dktModule` 需要 `torch`，但 requirements 未声明 | **已修复（部分过期）**：`requirements.txt` 末尾已列出 `numpy==2.2.6`、`torch==2.14.1`；重构后 `numpy` 移入 `services/random_question_service.py` 函数内惰性导入，`deploy.py::REQUIRED_MODULES` 已移除 `pybloom_live` 并包含 `numpy`/`torch`；仍存在 `requirements_py3.10.txt`/`requirements_py3.8.txt` 快照缺 `numpy`/`torch` 的漂移 |
| R8 测试覆盖极低 | `questionManageModule`、`bktModule` 为零测试 | **部分变化**：`questionManageModule` 仍没有自己的 `tests.py`，但根目录 `tests/` 现有 7 个测试模块（共 57 个测试方法）：`test_p1_hardening.py` 覆盖缓存索引退化/下架拦截/详情契约，`test_authorization.py` 覆盖提交越权，`test_url_convention.py` 覆盖路由规范，`test_migrations.py` 覆盖迁移健康度，`test_module_naming.py`/`test_architecture.py`/`test_decorators.py` 守护命名、层次依赖（含本模块顶层禁 torch/numpy/dktModule）与装饰器契约；掌握度计算与题库管理视图仍无回归测试 |

### 8.2 代码核实发现的问题与技术债

1. **缓存失效与激活索引重建存在遗漏触发点**：
   - `question_import_review`（Web 审核导入）、`management/commands/import_questions.py`（管理命令）、`assignmentAndClassModule.push_assignment`（作业联动创建题目）均未调用 `rebuild_question_index()`；当 `question:active_ids` 键已存在时，新导入/新建的题目在 `wx_get_question_by_id` 中会被判为不存在而返回 404，直到下一次任意触发重建或 Redis 键丢失自愈。
   - `assignmentAndClassModule.update_assignment` 修改 `Problem`、`ProblemContent`、`Answer` 后未调用 `delete_question_detail_cache(problem.id)`，详情缓存最多陈旧一个抖动后的 TTL（约 240–360 秒）。
   - `question_update` 在 `atomic` 块内删除缓存（提交前），并发窗口内其它请求可能用旧数据回填缓存直至过期。
   - 直接修改数据库（SQL/脚本）不会触发索引重建；`question_may_exist` 只在 `question:active_ids` 整个键缺失时自愈，无法发现集合过期。
2. **单飞锁实现未严格保证互斥**：`get_cached` 在 `cache.add` 失败后只等待 50ms 并重读一次，若仍未命中会继续执行 `loader` 回源，并在 `finally` 无条件 `cache.delete(_lock_key(key))`，可能删掉其它请求持有的锁；`loader` 若耗时超过 `mutex_timeout=5s` 锁会自动过期；没有等待重试循环，也不写负缓存。建议重构为“未抢到锁则短暂轮询缓存后直接返回/或等待锁释放”，并只由持锁者删除锁。
3. **缓存只覆盖详情接口**：`wx_question_detail_random`（含 DKT 推理）、`wx_search_questions`、`wx_get_student_stats`、`problem_meta_data` 都不走缓存；`question:detail:{id}` 的缓存值不是按学生维度，依赖每次请求的科目权限复查（已存在）。
4. **删除语义与保护与项目目标不一致**：
   - `question_delete` 与批量 `delete` 是物理删除；`Problem.is_active` 只是上下架，不是软删除；与 `docs/PROJECT_MEMORY.md` “软删除优先（`Problem.is_active`）”以及旧文档 `questionManageModule/info.md` 的“软删除与版本控制”描述不符（无版本控制机制）。
   - `Assignment.problem` 为 `PROTECT`，删除被引用题目会抛 `ProtectedError` 且未捕获→500；`Submission.problem` 为 `CASCADE`，物理删题会级联删除全部历史提交（以及指向它们的 `AssignmentStatus`），与保护学情数据完整性的设计目标冲突。
   - 删除题目不会清理 `ProblemContent` / `Answer` / `ProblemAttachment`（外键 `SET_NULL` 在 `Problem` 侧），会留下孤儿记录；若多个题目共享同一内容对象，删除题目也不应误删。
5. **题目内容写入链路不完整**：
   - `ProblemContent.content_data` 在模型、接口、模板中均有位置（前端选择/多选按 `{选项: 文本}` 消费），但 `handle_problem_creation` 忽略 `content_data`，`question_update` 未读取 `content_data` 文本域，导入命令/审核也不写入；当前无法通过界面维护结构化题目数据。
   - `Answer.content_data` 仅能在编辑页通过 JSON 文本域写入；创建题目、导入、审核均忽略它；详情接口不返回它，批改也不读取。
   - `question_create.html` 缺 `points`、知识点、标签字段，页面新建题目默认 `points=0`、无知识点；`points=0` 时 `Submission.score_ratio` 返回 `None`、`is_correct` 为 `False`，掌握度计算分母回退为 10，学情数据会失真。
   - 导入审核写死 `estimated_time=10`（解析的 `estimated_time` 被忽略）；审核页难度写 “1-5” 而模型只有 1–3；`import_questions` 命令与 Web 模板下载的 JSON 结构不一致（`content`/`answer` 对象 vs `question`/`answer` 字符串/`analysis`/`category`/`score`），且命令传入字符串 `answer` 会因 `.get` 失败。
   - `question_update` 模板有 `is_active` 选择但视图不读取；无法在编辑页单条上下架，只能走批量操作；`problem_type` 传空会写 `None` 触发非空约束错误。
   - `ProblemType` AJAX 自动生成 `code` 时按 50 字符截断，但字段 `max_length=20`，名称较长时可能超长写入失败。
6. **接口健壮性与返回契约**：
   - `wx_get_question_by_id` 返回 `answer` 和 `analysis` 给所有登录用户（含学生）；`wx_search_questions` 的 `page` 非整数未捕获会 500；`wx_question_detail_random` 非 GET 无显式处理；`wx_get_question_by_id` 对 `Problem.content` 为空会在 `loader` 中抛 `AttributeError` → 500。
   - `wx_get_student_stats` 不限制 `user_attribute`（按 `request.user` 返回数据）；`score_percent` 直接 `int(mastery_level / 5 * 100)` 未裁剪到 100；`MasteryService.calculate_mastery` 无上限裁剪，分数可能超过 5.0。
   - `MasteryService.calculate_mastery` 在无已批改记录时返回 `0.0` 但不更新/删除已有 `StudentMastery` 记录；`total_questions_attempted` 按已批改提交数量统计，重复提交/重批会重复计数（分数本身是全量重算，不会累加）。
7. **休眠/缺失的业务能力**：
   - `KnowledgePoint.parent` / `children` 仅存在于模型与迁移；无父级编辑、树形列表、子树统计或父子聚合接口；知识点名称无科目内唯一约束；删除知识点会级联删除 `StudentMastery` 与 BKT 历史表数据。
   - `ScoringPoint` 无管理入口且批改不读取；`ProblemAttachment` 无题目附件上传入口（`wx_upload_image` 只保存通用图片，不创建附件记录）；`ProblemTag` 无独立管理页面；`Problem.got_points` 字段全仓库无业务引用。
   - `questionManageModule/admin.py` 为空，所有题库模型未注册 Django Admin。
8. **依赖与配置残余**：
   - `deploy.py` 的 `REQUIRED_MODULES` 在重构后已移除 `('pybloom_live', 'pybloom-live')`，改为检查 `numpy`、`torch` 等实际依赖，与 `requirements.txt` 一致（原误报缺依赖问题已修复）；
   - `docs/PROJECT_MEMORY.md` 的缓存段（§2.5）仍描述 `pybloom_live` 布隆，属过时描述；§2.4 写作“`User.authorized_subjects`（M2M）”，实际授权 M2M 定义在 `Subject.authorized_students`（用户侧反向名 `authorized_subjects`）。
9. **旧文档差异**：`questionManageModule/info.md` 声称“软删除与版本控制”“多题型支持（选择/填空/简答）”“事务处理与错误回滚”，与现状不完全一致——删除为物理删除、无版本控制；题型由 `ProblemType` 数据表定义而非固定三种；`question_update` 存在 JSON 解析失败时的部分提交；该旧文档已过时，应仅以本卷与 [DOC-02](./02-data-model.md) 为准。

### 8.3 存疑点（需负责人/产品确认）

- 题目详情接口（`wx_get_question_by_id`）向学生返回 `answer` 与 `analysis` 是否为预期（作业详情接口也返回标准答案）；如用于练习前隐藏，需按角色/场景裁剪。
- 题目删除策略：继续保留“物理删除 + `Submission.problem` CASCADE”，还是改回软删除/限制删除以保护历史提交与学情数据；当前与项目记忆的“软删除优先”表述冲突。
- `ScoringPoint`、`ProblemAttachment`、`Problem.got_points`、知识点 `parent`/`children` 是保留待用还是清理。
- `ProblemType` 自动生成 `code` 的截断长度与字段 `max_length=20` 的冲突处理方式。
- 掌握度满分是否应裁剪到 5.0，以及重复提交（同一题多次 `GRADED`）是否应计入掌握度统计。
- 导入 JSON 是否需要统一 Web 模板与 `import_questions` 管理命令的字段结构（`question`/`analysis`/`category`/`score` 与 `content`/`answer` 对象）。

## 9. 关联文档

- 规范与索引：[DOC-00 设计文档规范](./00-document-standard.md)（数据表注册表、M2M 编号、通用术语、图表规范）、[设计文档总览](./README.md)。
- 数据模型（字段级、ER、索引、迁移）：[DOC-02 数据模型](./02-data-model.md)
  - [TBL-004 Subject](./02-data-model.md#tbl-004-subject)、[TBL-005 KnowledgePoint](./02-data-model.md#tbl-005-knowledgepoint)、[TBL-006 ProblemType](./02-data-model.md#tbl-006-problemtype)、[TBL-007 ProblemTag](./02-data-model.md#tbl-007-problemtag)、[TBL-008 ProblemContent](./02-data-model.md#tbl-008-problemcontent)、[TBL-009 Answer](./02-data-model.md#tbl-009-answer)、[TBL-010 ScoringPoint](./02-data-model.md#tbl-010-scoringpoint)、[TBL-011 ProblemAttachment](./02-data-model.md#tbl-011-problemattachment)、[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)
- 相关卷：[DOC-01 架构](./01-architecture.md)、[DOC-03 用户与认证](./03-user-and-auth.md)、[DOC-05 作业与批改](./05-assignment-and-grading.md)（`Submission`、批改状态机、掌握度触发上下文）、[DOC-06 BKT](./06-bkt.md)（`LearningTrace`、知识点掌握概率）、[DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)（随机出题使用的 DKT 推理与知识点维度）、[DOC-08 接口规范](./08-api-spec.md)（全量路由与 `API-*` 编号）。
- 背景与差异记录：[PROJECT_MEMORY](../PROJECT_MEMORY.md)（项目记忆与风险 R1–R10，缓存相关描述以本卷 §8.1 核实结论为准）、`99-doc-code-diff.md`（文档与代码差异清单附录，由设计文档维护，见 [99-doc-code-diff.md](./99-doc-code-diff.md)）、[URL_SPEC](../URL_SPEC.md)（URL 规范化规格，已于 2026-10-31 实施，见其第 9 节）。
- 代码目录与文件：
  - `questionManageModule/`（`models.py`、`views/` 包、`services/` 包、`selectors.py`、`cache_utils.py`、`urls.py`、`api_urls.py`、`admin.py`、`management/commands/import_questions.py`、`templates/`、`migrations/`）
  - `gradingModule/services/mastery_service.py`（`MasteryService`，`analysis_logic.py` 为 shim）、`gradingModule/services/grading_pipeline.py`（触发点，`tasks.py` 为薄入口）、`gradingModule/models.py`（`Submission` 字段与 `is_correct` 阈值）
  - `questionManageModule/views/meta_views.py`（`problem_meta_data`）、`assignmentAndClassModule/views/api_teacher.py`（`push_assignment`、`update_assignment`；`services/assignment_service.py`）、`assignmentAndClassModule/models.py`（`Assignment.problem` `PROTECT`）
  - `dktModule/recommendation_utils.py`（`get_user_mastery_probabilities`）、`coreModule/uploads.py`（`save_image`；根 `file_uploads.py` 为兼容 shim）
  - `IntelligentHomeworkGradingSystem/settings.py`（`CACHES`、Redis db0/db1 配置）、`apiModule/v1/urls.py`（API 汇总）
  - `tests/test_p1_hardening.py`、`tests/test_authorization.py`、`tests/test_url_convention.py`、`tests/test_migrations.py`、`tests/test_module_naming.py`、`tests/test_architecture.py`、`tests/test_decorators.py`

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
