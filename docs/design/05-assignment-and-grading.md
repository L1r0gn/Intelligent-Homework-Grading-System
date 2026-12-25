# DOC-05 作业与批改

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-05 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构同步（DOC-10）**：`assignmentAndClassModule` 已拆分为 `views/` 包（`api_student.py`、`api_teacher.py`、`pages.py`）、`services/assignment_service.py` 与 `selectors.py`；`serializers.py` 已删除，原 `problem_meta_data` 亦已迁出（现由 `questionManageModule/views/meta_views.py` 提供并由该模块 `api_urls.py` 路由）。`gradingModule` 已拆分为 `views/` 包（`pages.py`、`api.py`、`media.py`）、`services/`（`grading_pipeline.py`、`ai/`、`mastery_service.py`、`regrade_service.py`、`submission_service.py`）；`tasks.py` 变薄（Celery 入口 `process_and_grade_submission`，并 re-export `_run_grading`、`build_image_payload`、`is_publicly_reachable`、`encode_image_to_base64`、`grade_submission_with_ai`）；`skill.py`、`serializers.py` 已删除，`skills.py` 与 `analysis_logic.py` 保留为兼容 shim（实现分别在 `services/ai/prompts.py` 与 `services/mastery_service.py`）；对 BKT/MasteryService 的降级改为 `services/grading_pipeline.py` 函数内惰性导入（语义不变）。`admin_required` 统一来自 `userManageModule/decorators.py`，grading 管理视图使用 `@admin_required(log_denial=True)`。本卷中 `X/views.py::func` 均指 `X/views/` 包内同名函数；`settings.py` 的 `distutils` 导入已移除。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

本篇描述 `assignmentAndClassModule` 与 `gradingModule` 的 as-built 设计：作业发布、学生作业状态、做题提交、Celery 异步批改（阿里云百炼视觉大模型）以及批改结果向掌握度与知识追踪的联动，为重构、评审与交接提供唯一权威说明。

包含范围：

- [TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)、[TBL-015 AssignmentStatus](./02-data-model.md#tbl-015-assignmentstatus)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission) 的模块内语义与约束。
- 教师发布 / 编辑 / 删除 / 查看作业，学生查看作业与提交作答。
- `Submission` 批改状态机、状态辅助方法与历史状态归一化。
- 提交 → Celery → VLM → 掌握度 / BKT 的完整链路与前端轮询。
- 教师复核、重批、批量操作与提交图片访问。
- 权限边界、事务边界、异常降级与本模块相关的已知问题。

不包含范围（Out of Scope）：

- 题目、答案、知识点、掌握度字段的字段级字典，见 [DOC-04](./04-question-bank.md) 与 [DOC-02](./02-data-model.md)；用户、班级与角色权限细节见 [DOC-03](./03-user-and-auth.md)。
- BKT 参数与更新公式的完整推导见 [DOC-06](./06-bkt.md)；DKT 训练与推荐见 [DOC-07](./07-dkt-and-recommendation.md)。
- 全量路由清单与 `API-*` 编号见 [DOC-08](./08-api-spec.md)；URL 规范化规划见 [URL_SPEC](../URL_SPEC.md)。

---

## 2. 术语与缩写

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| 作业 | `Assignment` | 面向班级的作业，可关联一道题目（`problem` 可空）或仅附件；创建即发布，无草稿/发布状态字段 |
| 学生作业状态 | `AssignmentStatus` | 学生 × 作业的一条关联记录，自迁移 0007 起无 `status` 字段；状态由关联的 `Submission` 派生 |
| 未提交常量 | `AssignmentStatus.NOT_SUBMITTED` | 字符串常量 `'NOT_SUBMITTED'`，只表达“学生尚未提交”，不属于 `Submission.status` 取值域 |
| 做题提交 | `Submission` | 一次作答记录，承载批改状态、分数、评分理由与作答内容 |
| 批改状态 | `Submission.status` | `PENDING` / `GRADING` / `GRADED` / `COMPILE_ERROR` / `RUNTIME_ERROR`，只表示批改进度 |
| 进度分组 | `STATUS_IN_PROGRESS`、`STATUS_FAILED`、`STATUS_TERMINAL` | 模型类属性，分别为 `frozenset`：进行中、失败、终态 |
| 历史状态别名 | `LEGACY_STATUS_ALIASES` | 旧值到现行状态值的映射，仅用于迁移与容错读取 |
| 得分率 | `Submission.score_ratio` | `score / problem.points`，裁剪到 0–1，无法计算返回 `None` |
| 答对阈值 | `CORRECT_RATIO_THRESHOLD` | 常量 `0.6`；`is_correct` 由此阈值派生，不占用状态位 |
| 评分理由 | `Submission.justification` | 视觉大模型或选择题逻辑写入的评分理由；`feedback` 为批改反馈 |
| 自定义评分提示词 | `Assignment.custom_prompt` | 教师按作业配置的评分提示词 |
| 视觉大模型 | VLM | 阿里云百炼（DashScope 兼容模式）视觉模型，经 OpenAI SDK 调用 |
| 图片入参 | `build_image_payload` | 决定把提交图片以 URL 还是 Base64 data URL 交给模型 |
| 掌握度 | `MasteryService` / `StudentMastery` | `gradingModule/services/mastery_service.py` 中的掌握度计算服务（`analysis_logic.py` 为兼容 shim）与 1–5 分制记录 |
| 学习轨迹 | `LearningTrace` | BKT 每次答题结果记录，由 `BKTService.process_learning_event` 写入 |
| BKT 状态 | `BKTStudentState` | 学生 × 知识点的实时掌握概率与统计 |
| 传统作业 | 仅附件作业 | `Assignment.problem` 为空的作业形态 |

---

## 3. 概述

`assignmentAndClassModule` 负责作业本身（发布、目标班级、截止时间、作业详情、学生作业状态），`gradingModule` 负责作答提交、批改任务、评分结果与复核。两个模块通过 `Submission` 与 `AssignmentStatus.submission` 关联：作业状态不再维护第二份进度，而是指向最新一次提交，批改进度与分数统一读取 `Submission`。

下图展示两个模块、相关数据表与异步链路的关系（模型编号见 DOC-02）：

```mermaid
flowchart LR
    FE["小程序 / 学生端页面"] --> ASG["assignmentAndClassModule.views"]
    FE --> GRD["gradingModule.views"]
    WEB["管理后台（Session）"] --> ASG
    WEB --> GRD
    ASG --> T14["Assignment（TBL-014）"]
    ASG --> T15["AssignmentStatus（TBL-015）"]
    GRD --> T16["Submission（TBL-016）"]
    GRD -->|".delay(submission_id)"| Q["Celery 任务 process_and_grade_submission"]
    Q --> W["Worker _run_grading"]
    W --> T16
    W --> VLM["阿里云百炼视觉模型 qwen-vl-plus"]
    W --> MS["MasteryService -> StudentMastery（TBL-013）"]
    W --> BKT["BKTService -> LearningTrace（TBL-018） / BKTStudentState（TBL-019）"]
```

核心设计约定：

- 作业创建即发布，没有独立的作业状态字段；列表中的“状态”列展示的是该作业下提交的批改进度汇总。
- 学生“还没交”用 `AssignmentStatus.NOT_SUBMITTED` 表达；“交了但待批改”是 `Submission.STATUS_PENDING`，两者不得混用。
- `Submission.status` 只表示批改进度，答案对错由 `is_correct` 从分数派生（业务规则见 §4.5）。
- AI 批改在 Celery Worker 中执行，请求线程只落库与投递任务；批改成功后再触发掌握度与 BKT 更新。

---

## 4. 详细设计

### 4.1 模块职责与代码结构

`assignmentAndClassModule`：

- `models.py`：`Assignment`、`AssignmentStatus`。
- `views/` 包（`api_student.py`、`api_teacher.py`、`pages.py`）：作业发布（单条 / 批量）、作业列表与详情（Web 与 JSON）、学生作业列表与详情、教师按班级查看作业 / 详情 / 学生列表、编辑与删除；业务逻辑在 `services/assignment_service.py`，只读组装在 `selectors.py`。原 `problem_meta_data` 已迁至 `questionManageModule/views/meta_views.py`。
- `urls.py`：页面路由，`app_name = 'assignment'`；`api_urls.py`：JSON 路由，`app_name = 'assignment_api'`。
- `templates/`：`assignment_list.html`、`assignment_detail.html`、`student_homework.html`（学生端练习页，含提交与轮询脚本）。
- `serializers.py`：`AssignmentSerializer`、`AssignmentStatusSerializer`，基线无任何视图引用；其中 `AssignmentStatusSerializer` 仍引用迁移 0007 已删除的 `status`、`answer_content`、`answer_data`、`score`、`feedback` 字段，属于过时代码；重构后已删除。
- `tests.py`、`admin.py`：空（未注册 Admin，无模块级测试）。

`gradingModule`：

- `models.py`：`Submission` 及状态常量、分组、别名、判定属性。
- `views/` 包（`api.py`、`pages.py`、`media.py`）：提交入口、提交列表与详情、图片服务、按作业的提交列表、重做资格校验、Web 端提交列表 / 详情 / 重批 / 批量操作；业务逻辑在 `services/submission_service.py`、`regrade_service.py`。
- `tasks.py`：薄 Celery 入口 `process_and_grade_submission`，并 re-export `_run_grading`、`build_image_payload`、`is_publicly_reachable`、`encode_image_to_base64`、`grade_submission_with_ai`（既有导入与 `tests/test_p1_hardening.py` 依赖）；批改主流程在 `services/grading_pipeline.py`，AI/图片在 `services/ai/image_payload.py`、`vlm_client.py`、`prompts.py`。
- `analysis_logic.py`：`MasteryService` 兼容 shim（实现迁至 `services/mastery_service.py`，见 §4.7）。
- `skills.py`：`get_vlm_skill_config` 兼容 shim（实现迁至 `services/ai/prompts.py`），构造 VLM 的 system / user 提示词；重复的 `skill.py` 已删除。
- `forms.py`：Web 提交列表筛选表单 `SubmissionFilterForm`，状态候选项直接来自 `Submission.STATUS_CHOICES`。
- `urls.py`（`app_name = 'grading'`）与 `api_urls.py`（`app_name = 'grading_api'`）；`serializers.py` 已删除（原 `SubmissionSerializer` 无视图引用且字段未覆盖 `choose_answer` 等新字段）；`tests.py`、`admin.py` 为空。

### 4.2 作业发布：单条与批量

单条发布：`POST /api/v1/assignments/`，视图 `assignmentAndClassModule/views/api_teacher.py::push_assignment`（服务实现 `services/assignment_service.py`）。一个请求同时完成“新建题目”和“发布作业”：

- 请求字段：`class_id`、`title`、`description`、`deadline`、`content`、`problem_type`、`subject`、`difficulty`、`tags`、`knowledge_points`、`estimated_time`、`points`、`answer`、`explanation`、`custom_prompt`。
- 处理顺序：解析字段 → 查 `className` / `ProblemType` / `Subject` → 创建 `Answer`、`ProblemContent`、`Problem`（标题复用作业标题）→ 设置标签与知识点 M2M → 创建 `Assignment`（`teacher` 为当前 JWT 用户、`target_class`、`title`、`description = description or content`、`deadline`、`problem = new_problem`、`custom_prompt`）→ 为 `target_class.members.all()` 批量 `bulk_create` 初始 `AssignmentStatus`（`submission` 为空）。
- 返回 `{success, assignment_id, problem_id, message}`；班级 / 题型 / 科目不存在返回 400，其余异常返回 500。
- 视图只使用 `@jwt_login_required`，**未校验 `user_attribute` 教师角色**（见 §7、§8）。

批量发布：`POST /api/v1/assignments/batch/`，视图 `batch_push_assignments`：

- 请求字段：`class_id`、`deadline`、`problems`（每项含 `id` 与可选 `description`）、`title_prefix`。
- 从题库读取已有 `Problem`，逐题创建 `Assignment`，标题为 `"{title_prefix} - {problem.title}"`，`description = 该项 description or problem.title`，随后为该班全部成员批量创建 `AssignmentStatus`。
- 不读取、不写入 `custom_prompt` 与 `attachment`；`title_prefix` 缺省时会拼出 `"None - ..."`。
- 若列表中某个 `problem_id` 不存在，立即返回 400，但之前循环中已创建的作业不会回滚（原因见 §7 事务说明）。

`problem` 可为空的语义（传统作业）：

- 模型层：`Assignment.problem` 为可空外键（`null=True, blank=True`，`on_delete=PROTECT`），语义上支持“仅附件作业”。
- 读取侧已兼容：`student_assignments` 与 `teacher_get_assignments` 在 `problem` 为空时返回 `problem_title = '传统作业'` / `'传统作业 (仅附件)'`；`get_student_homework_detail` 在无题目时把 `problem_content` 回退为 `assignment.description or "请查看附件完成作业。"`；后台 `assignment_detail.html` 以 `{% if assignment.problem %}` 条件渲染。
- **发布侧尚未提供**：`push_assignment` 必建题目（依赖 `problem_type`、`subject` 等），`batch_push_assignments` 只接收已有题目；两个接口都不处理 `request.FILES`，因此当前没有任何已注册接口能创建 `problem=None` 或写入 `attachment` 的作业。该能力目前只在模型与迁移层成立。

`deadline` 与 `attachment`：

- `deadline` 可空，发布与编辑时直接透传字符串，不做格式校验与“不可早于当前时间”校验；编辑时只有非空值才覆盖，因此无法通过接口清空已有截止时间。
- 截止时间仅在展示层出现（教师 / 学生列表与详情）；提交流程与批改链路都不检查截止时间（`gradingModule` 中不引用 `deadline`），即逾期仍可提交并正常批改。

`custom_prompt`：

- 存储在 `Assignment.custom_prompt`，由 `push_assignment` 接收、`update_assignment` 修改、`teacher_get_assignments_detail` 返回给编辑页。
- `_run_grading` 通过 `AssignmentStatus.objects.filter(submission=submission).first()` 找到作业并读取 `custom_prompt`，再传入 `grade_submission_with_ai(..., custom_prompt=...)`。
- 但 `grade_submission_with_ai` 中仅把 `custom_prompt` 拼成局部变量 `custom_prompt_section` 并打印日志，最终请求体使用的是 `gradingModule.skills.get_vlm_skill_config(total_score, standard_answer)` 生成的提示词，**并未包含 `custom_prompt_section`**（旧提示词已被整体注释）。因此当前版本教师自定义提示词对批改结果没有实际影响（见 §8）。

### 4.3 作业查看、编辑、删除与校验

学生侧（JSON）：

- `GET /api/v1/students/me/assignments/`（`student_assignments`）：范围是学生 `class_in` 所在班级的作业，支持请求头 `ClassId` 过滤；每条返回作业基本信息、`problem_id`、`problem_title`、`score`、`student_count`、`submit_count`、`submitted`、`status`、`grading_status`、`is_correct`、`status_text`、`submitted_at`。
  - `status` 为 `Submission.status` 或 `AssignmentStatus.NOT_SUBMITTED`；`grading_status` 仅在已提交时给出提交状态；`status_text` 取 `SUBMISSION_STATUS_TEXT`（`Submission.STATUS_CHOICES` 加 `NOT_SUBMITTED -> '待完成'`）。
  - 现状缺陷：循环内使用 `assignment.assignmentstatus_set.filter(assignment=assignment).first()` 取状态，**未按 `student=request.user` 过滤**，会取到该作业下任意一条学生状态，存在同班学生看到他人提交状态与分数的风险（见 §8）。
- `GET /api/v1/assignments/<int:assignment_id>/`（`get_student_homework_detail`）：校验学生属于 `target_class`，否则 403；随后执行 `AssignmentStatus.objects.get_or_create(assignment, student)`（GET 带写入副作用，用于补齐发布后入班学生的状态）。返回作业字段、状态、`grading_status`、`is_correct`、`submitted`、`score`、`submitted_at`；已提交时附带 `submission_id`、图片 URL、`submission_text`、`ai_justification`、`choose_answer`；有题目时附带 `problem_id`、`problem_title`、`problem_points`、`problem_type`、`problem_type_code`、`problem_content`、`content_data`、`standard_answer`（`Answer.content`）与 `explanation`。

教师侧（JSON，均以 `teacher=request.user` 过滤，杜绝查看他人作业）：

- `GET /api/v1/classes/<int:class_id>/assignments/`（`teacher_get_assignments`）：本人在该班发布的作业列表。
- `GET /api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/`（`teacher_get_assignments_detail`）：返回总人数（`target_class.members.count()`）、已提交人数（以 `AssignmentStatus.submission` 是否存在判断，而不是比较状态字符串）、`custom_prompt`，以及题目的 `content`、`answer`、`explanation`、`difficulty`、`points`、`problem_type`、`knowledge_points` 供编辑。
- `GET /api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/students/`（`teacher_get_students_assignments_list`）：遍历班级成员，返回每人的 `submitted`、`status`（未交为 `NOT_SUBMITTED`，否则为提交状态）、`status_text`、`is_correct`、`score`。

Web 管理端：

- `assignment_list_web`：搜索 `q` / `search_query`（标题、班级名、教师昵称或用户名）、`class_filter`、`teacher_filter`、`status`（按 `assignmentstatus__submission__status__in=Submission.status_filter_values(status)` 过滤，兼容旧状态别名）；注解 `member_count`、`submitted_count`、`graded_count`，分页 20 条。页面状态列用“已批改数 / 已提交数”表达进度。
- `assignment_detail_web`：列出 `AssignmentStatus`，统计 `total_students`（状态记录数，不等于班级成员数，发布后入班的学生不计入）、`submitted_count`、`graded_count`、`average_score`（`Avg('submission__score')`，保留 1 位小数，无数据为 0）、`submission_rate`。

编辑：`POST /api/v1/assignments/<int:assignment_id>/update/`（`update_assignment`）：

- 权限：`assignment.teacher != request.user` 时返回 403；管理员不属于“任意可改”，仍以布置教师为准。
- 可更新 `Assignment`：`title`（非空）、`description`（非 None）、`deadline`（非空）、`custom_prompt`（非 None）。
- 可更新关联 `Problem`（存在时）：`title`、`difficulty`、`points`、`subject`、`problem_type`、`knowledge_points`、`content`（仅当 `problem.content` 已存在时更新内容对象，不新建）、`answer.content`、`answer.explanation`；`Subject` / `ProblemType` 找不到时静默忽略。
- 校验特点：无必填校验、无截止时间格式校验、无目标班级变更；`assignment.save()` 先于题目更新执行，二者在同一原子装饰器内但异常被视图内部捕获（见 §7）。

删除：`DELETE` 或 `POST` `/api/v1/assignments/<int:assignment_id>/delete/`（`delete_assignment`）：

- 需 `user_attribute >= 2`；`user_attribute == 2` 时只能删除自己布置的作业，管理员（>= 3）可删任意作业。
- `assignment.delete()` 级联删除 `AssignmentStatus`；`Submission` 不依赖 `Assignment`，学生历史提交保留（但失去作业侧状态记录，且对应 `AssignmentStatus` 被清除）。

### 4.4 学生作业状态 AssignmentStatus

设计与迁移：

- 迁移 `assignmentAndClassModule/migrations/0007_remove_assignmentstatus_answer_content_and_more.py` 删除了 `AssignmentStatus` 的 `answer_content`、`answer_data`、`choose_answer`、`feedback`、`score`、`status` 六个字段，并新增可空外键 `submission`（指向 `Submission`，`on_delete=CASCADE`）。从此作业侧不再保存第二份批改进度、分数或作答内容。
- 当前字段只有 `assignment`、`student`、`submission`（可空）、`submitted_at`（可空）以及类常量 `NOT_SUBMITTED = 'NOT_SUBMITTED'`。
- 唯一约束：`assignmentAndClassModule/models.py::AssignmentStatus.Meta.constraints` 定义 `UniqueConstraint(fields=['assignment', 'student'], name='uniq_assignmentstatus_assignment_student')`，由迁移 0009 落库。0009 在加约束前先执行 `dedupe_assignment_status`：按 `(assignment_id, student_id)` 找出重复组，优先保留已关联 `submission` 的行，其次按 `-submitted_at, -id` 保留最新一行，其余删除。

语义与创建时机：

- 一条状态记录表示“某学生在该作业下的当前作业侧状态”：`submission` 为空表示未提交；`status` 字段不存在，批改进度一律读 `assignment_status.submission.status`。
- 作业发布时对班级当前成员 `bulk_create` 状态记录；之后才入班的学生不会自动补记录，首次打开作业详情（`get_student_homework_detail` 的 `get_or_create`）或提交时（`submissionprocess` 的 `get_or_create`）才补齐。
- 学生未提交（状态记录缺失或 `submission` 为空）时对外统一返回 `AssignmentStatus.NOT_SUBMITTED`，展示文案“待完成”；`Submission.STATUS_PENDING` 只表示“已提交待批改”。

提交时的 upsert（修复提交 `d315997`）：

- `submissionprocess` 在 `transaction.atomic()` 内创建新 `Submission`，然后执行
  `AssignmentStatus.objects.get_or_create(assignment=assignment, student=user, defaults={submission, submitted_at})`；
  若记录已存在（`created == False`），把 `submission` 与 `submitted_at` 更新为本次提交并 `save()`。
- 查找键必须与唯一约束一致：旧代码把 `submission` 放进查找键，学生第二次提交时 `get()` 落空后 `create()` 撞唯一约束返回 500，且此时提交记录与 Celery 任务已经产生（脏数据）。修复后同一作业允许多次提交，状态始终指向“最新一次”，历史 `Submission` 全部保留。
- `source == 'assignment'` 时才会写 `AssignmentStatus`；`source == 'question'` 的单独刷题只创建 `Submission`。

关联与级联：

- `AssignmentStatus.submission` 的 `on_delete=CASCADE`：删除某条 `Submission`（例如后台批量删除）会连带删除指向它的 `AssignmentStatus` 行，学生随之变为“未提交”；`AssignmentStatus.assignment` 同样 `CASCADE`。
- 旧提交被新提交替换后，旧提交记录本身与 `AssignmentStatus` 再无关联，但仍保留在 `Submission` 表中并参与掌握度统计（掌握度按该学生该知识点的全部 `GRADED` 提交计算）。

### 4.5 Submission 状态机

`Submission` 是批改状态的唯一权威定义（`gradingModule/models.py`）：

- 状态常量：`STATUS_PENDING='PENDING'`、`STATUS_GRADING='GRADING'`、`STATUS_GRADED='GRADED'`、`STATUS_COMPILE_ERROR='COMPILE_ERROR'`、`STATUS_RUNTIME_ERROR='RUNTIME_ERROR'`；`STATUS_CHOICES` 提供中文名（待批改 / 批改中 / 已批改 / 编译错误 / 运行错误）。
- 分组：`STATUS_IN_PROGRESS = {PENDING, GRADING}`；`STATUS_FAILED = {COMPILE_ERROR, RUNTIME_ERROR}`；`STATUS_TERMINAL = {GRADED} | STATUS_FAILED`。
- 判定规则：`CORRECT_RATIO_THRESHOLD = 0.6`；`LEGACY_STATUS_ALIASES = {'SUBMITTED': PENDING, 'ACCEPTED': GRADED, 'WRONG_ANSWER': GRADED}`。
- `normalize_status(raw)`：`None` 或空白返回 `PENDING`；否则 `strip().upper()` 后按别名表归一；未知值原样返回（大写），由调用方决定忽略或报错。
- `status_filter_values(raw)`：先归一，再并上所有映射到该值的旧别名，供筛选兼容迁移前数据。
- 属性：`is_graded`（`status == GRADED`）、`is_failed`（属于 `STATUS_FAILED`）、`score_ratio`（`score` 为空返回 `None`；`problem.points` 为空或 <= 0 返回 `None`；否则 `score / points` 裁剪到 `[0, 1]`）、`is_correct`（仅 `is_graded` 且 `score_ratio >= 0.6` 为真，其余情况一律 `False`）、`status_text`（等价 `get_status_display()`）。

业务规则：

- BR-05-01：`Submission.status` 只表示批改进度；新代码只能引用 `Submission.STATUS_*` 常量，禁止写 `SUBMITTED` / `ACCEPTED` / `WRONG_ANSWER` 等历史字面量，答案对错由 `is_correct` 派生。
- BR-05-02：`is_correct` 仅在 `GRADED` 且得分率 `>= CORRECT_RATIO_THRESHOLD` 时为真；待批改、批改中、失败均为 `False`，调用方需要区分“未判定”时应先判断 `is_graded`。
- BR-05-03：学生尚未提交作业用 `AssignmentStatus.NOT_SUBMITTED` 表达，不得复用 `PENDING`。
- BR-05-04：同一学生同一作业只允许一条 `AssignmentStatus`，upsert 键为 `(assignment, student)`，记录始终指向最新一次提交。
- BR-05-05：新建 `Submission` 必须为 `STATUS_PENDING` 且 `score=None`。
- BR-05-06：批改失败统一落到 `RUNTIME_ERROR`；当前没有判题沙箱，业务代码不会写入 `COMPILE_ERROR`；重新批改把状态重置为 `PENDING`。

状态流转见下图（实线为当前代码会发生的流转，`COMPILE_ERROR` 仅保留为兼容终态）：

```mermaid
stateDiagram-v2
    [*] --> PENDING: 创建提交
    PENDING --> GRADING: _run_grading 接手
    GRADING --> GRADED: 批改成功并写入 score
    GRADING --> RUNTIME_ERROR: 图片缺失或 AI 失败或解析失败
    PENDING --> RUNTIME_ERROR: 数据不完整
    GRADED --> PENDING: 教师重新批改
    RUNTIME_ERROR --> PENDING: 教师重新批改
    COMPILE_ERROR --> PENDING: 教师重新批改
    note right of COMPILE_ERROR
        保留的历史终态，当前无判题沙箱不会写入
    end note
    note right of GRADED
        终态；对错由 is_correct 派生
    end note
```

历史状态归一化：迁移 `gradingModule/migrations/0004_normalize_submission_status.py` 只做数据归一，不改字段类型：`SUBMITTED -> PENDING`；`ACCEPTED -> GRADED` 且 `score` 为空时补题目满分；`WRONG_ANSWER -> GRADED` 且 `score` 为空时补 0；`backwards` 为空实现（对错已折叠进分数，无法无损回滚）。迁移 0003 记录了归一前的八值枚举，迁移 0004 把 `choices` 收敛为现行五值并写入 `help_text` 说明。

前端展示：Web 模板按状态码决定徽章颜色（`GRADED` 成功、`GRADING` 进行中、`PENDING` 等待、`COMPILE_ERROR` / `RUNTIME_ERROR` 失败），`GRADED` 时再按 `is_correct` 追加“正确 / 错误”标记；学生端 `statusMap` 与之一致，并额外包含 `NOT_SUBMITTED -> 待完成`。

### 4.6 批改链路

链路总览：

1. 小程序 / 学生端以 `wx.uploadFile` 或普通请求调用 `POST /api/v1/submissions/`（`submission_collection` 转 `submissionprocess`）。
2. 视图校验参数后在事务内创建 `Submission(PENDING, score=None)` 并 upsert `AssignmentStatus`。
3. 事务提交后投递 Celery 任务 `process_and_grade_submission.delay(submission_id=...)`。
4. Worker 执行 `_run_grading`：先写 `GRADING`，按题型分支（选择题文本比对，主观题调用 VLM）。
5. 成功写回 `GRADED`、`score`、`justification` 后，调用 `MasteryService` 与 `BKTService`。
6. 前端以 2 秒间隔轮询 `GET /api/v1/submissions/<id>/` 直到终态。

下面的时序图给出完整调用顺序与失败分支：

```mermaid
sequenceDiagram
    autonumber
    participant FE as 小程序/学生端
    participant V as submissionprocess
    participant DB as MySQL
    participant Q as Redis 6380 db0
    participant W as Celery Worker
    participant AI as 百炼 VLM
    participant MS as MasteryService
    participant BKT as BKTService
    FE->>V: POST /api/v1/submissions/ 表单或 JSON
    V->>V: 校验 from、questionId，查 Problem，必要时查 Assignment
    V->>DB: transaction.atomic: 创建 Submission(PENDING, score=None)
    V->>DB: get_or_create AssignmentStatus(assignment, student) 并指向最新提交
    V-->>Q: process_and_grade_submission.delay(submission_id)
    V-->>FE: 200 {id, message}
    Q->>W: 取出任务
    W->>DB: 读取 Submission、Problem、Assignment.custom_prompt
    W->>DB: status = GRADING
    alt 选择题（problem_type.name == 选择）
        W->>DB: 比对 choose_answer 与 answer.content，写 GRADED + score + justification
    else 主观题
        W->>W: build_image_payload 生成 URL 或 Base64
        W->>AI: chat.completions.create(model=qwen-vl-plus, json_object)
        AI-->>W: {"score": ..., "justification": ...}
        W->>DB: 解析 JSON，写 GRADED + score + justification
    end
    W->>MS: update_mastery_after_grading(submission)
    MS->>DB: 重算并 upsert StudentMastery
    W->>BKT: process_learning_event(student, kp, is_correct, submission_id)
    BKT->>DB: 写入 LearningTrace 并更新 BKTStudentState
    loop 每 2 秒，最多 15 次
        FE->>V: GET /api/v1/submissions/<id>/
        V-->>FE: status / score / justification / is_correct
    end
```

提交接口细节（`submissionprocess`）：

- 解析：`Content-Type` 为 `application/json` 时解析 JSON，否则读取 `request.POST`（对应 multipart 表单）。
- 字段：`questionId`（必填，题目 ID）、`submitted_text`、`selectedAnswer`（写入 `choose_answer`）、`submitted_image`（`request.FILES`）、`from`（必填，`'assignment'` 或 `'question'`）、`assignment_id`（`from == 'assignment'` 时必填）、`userId`（客户端传入值仅用于比对告警，身份一律取 `request.user`，防止越权）。
- 校验：缺少 `from` 或 `questionId` 返回 400（纯文本）；题目不存在返回 404 JSON；`from == 'assignment'` 时作业不存在返回 404 JSON；参数校验与作业存在性检查都在写库之前完成（`d315997` 修复）。
- 写库：`transaction.atomic()` 内创建 `Submission`（`status=PENDING`、`score=None`、`feedback=''`、`justification=''`、`submitted_time=timezone.now()`）；`assignment` 非空时 upsert `AssignmentStatus`。`source` 不是 `'assignment'` 的任何值都按单独刷题处理（无额外白名单校验）。
- 不检查：学生是否属于目标班级、科目是否授权、题目是否 `is_active`、题目是否属于该作业、是否超过 `deadline`。
- 投递：事务块结束后调用 `process_and_grade_submission.delay(submission_id=submission.id)`，返回 `{id, message: '提交成功，正在判题中...'}`。若 `.delay` 抛错（Redis 不可用），提交已落库、接口返回 500 且无重试补偿。

Worker 执行体（`_run_grading`，`gradingModule/tasks.py`）：

- 读取 `Submission` 与 `problem`；通过 `AssignmentStatus.objects.filter(submission=submission).first()` 找到作业并取 `custom_prompt`；数据不完整时对存在提交写 `RUNTIME_ERROR` 后返回。
- 无条件把状态写为 `GRADING` 并 `save(update_fields=['status'])`（此前代码从不写 `GRADING`，前端轮询看不到中间态）。
- 选择题分支（判定依据是 `problem.problem_type.name == "选择"`，按名称字符串比较）：
  - 无 `choose_answer`：写 `GRADED`、`score=0`、`justification='错误：未选择答案'` 后直接返回（**不触发掌握度与 BKT**）。
  - 标准答案缺失（`problem.answer` 或 `answer.content` 为空）：写 `RUNTIME_ERROR`、`justification='错误：该题未设置标准答案'`。
  - 否则对比 `student_choose.upper() == problem.answer.content.upper()`：正确写 `score=problem.points`、`justification='答案正确'`；错误写 `score=0`、`justification=f'正确答案是 {answer.content}'`；统一 `status=GRADED` 并保存，随后执行掌握度与 BKT。
- 主观题分支：
  - `submission.submitted_image` 为空：`RUNTIME_ERROR`、`justification='错误：未找到提交的图片'`（迁移 0005 去掉占位默认值后判空才真正生效）。
  - 调用 `grade_submission_with_ai(standard_answer=problem.answer.explanation if problem.answer else "略", total_score=problem.points, submission_id=submission.id, custom_prompt=custom_prompt)`。
  - 返回 `None`（AI 不可用 / 图片无法构造）：`RUNTIME_ERROR`、`justification='AI 评分服务暂时不可用'`。
  - 返回字符串后 `json.loads` 取 `score` 与 `justification`，写 `GRADED` 并保存；`json.JSONDecodeError`（异常子句也包含 `KeyError`，但 `dict.get` 不会抛该异常）时写 `RUNTIME_ERROR`、`justification=f'解析 AI 结果失败: {e}'`。若 JSON 为对象但缺少 `score` / `justification` 键，`get` 返回 `None` 仍写 `GRADED`（分数为空）；也不校验分数是否为数值、是否落在 0–总分范围内。
- 成功路径（选择题比对完成、主观题解析成功）依次执行：`if MasteryService: MasteryService.update_mastery_after_grading(submission)`，然后 `if BKTService and problem.knowledge_points.exists():` 遍历知识点，每个知识点用 `try/except` 包住 `BKTService.process_learning_event(student_id=..., knowledge_point_id=kp.id, is_correct=submission.is_correct, submission_id=submission.id)`。
- 任务包装 `process_and_grade_submission`（`@shared_task`，未配置自动重试）：捕获 `_run_grading` 未预料的异常，记录日志后对 `submission_id` 执行 `Submission.objects.filter(id=submission_id).exclude(status__in=Submission.STATUS_TERMINAL).update(status=Submission.STATUS_RUNTIME_ERROR)`，再 `raise` 让 Celery 记为失败；已是终态的记录不会被覆盖。

VLM 调用细节（`grade_submission_with_ai`）：

- 入口参数：`standard_answer`、`total_score`、`submission_id`、`assignment_status_id`、`custom_prompt`；优先使用 `submission_id`，否则由 `assignment_status_id` 取 `status.submission`。
- 图片入参（`build_image_payload`）：
  - 先用 `settings.SERVER_BASE_URL.rstrip('/')` 拼出 `{base}/api/v1/submissions/{submission.id}/image/`。
  - `is_publicly_reachable(url)` 判断：主机为空、`localhost`、`0.0.0.0` 返回 `False`；IP 用 `ipaddress.ip_address(host).is_global`；域名默认 `True`，仅排除 `.local` 结尾。
  - 公网可达返回 URL；否则读取 `submission.submitted_image.path` 并 `base64` 编码成 `data:{mime};base64,...`（`jpg` / `jpeg` 映射 `image/jpeg`，其余按扩展名，缺省 `png`）。读取文件失败或非本地存储返回 `None`。
- 客户端：`OpenAI(base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", api_key=settings.OPENROUTER_API_KEY)`。
- 提示词：`gradingModule.skills.get_vlm_skill_config(total_score, standard_answer)` 返回 `role_definition`、`workflow_steps`（视觉转录 → 逻辑比对 → 思维分析 → 格式化输出）与 `core_prompt`（题目总分、标准答案、评分要求）。`system` 消息为角色定义 + 工作流步骤，`user` 消息为文本 `core_prompt + "\n\n请严格按照 JSON 格式返回评分结果。"` 加一条 `image_url`（`{"url": image_url}`）。
- 请求参数：`model="qwen-vl-plus"`、`response_format={"type": "json_object"}`、`temperature=0`、`timeout=120`。
- 异常：任何异常（网络、鉴权、超时等）记录日志后返回 `None`，由 `_run_grading` 落 `RUNTIME_ERROR`；无重试。
- `custom_prompt` 现状：如上文所述，`custom_prompt_section` 未进入最终请求，技能配置也不接收该参数。

前端轮询：

- 学生端页面（`assignmentAndClassModule/templates/student_homework.html` 与 `static/homework/index.html`）在提交成功后调用 `pollSubmissionResult(submissionId)`：每 2000 ms 请求一次详情，最多 15 次；终态集合为 `['GRADED', 'COMPILE_ERROR', 'RUNTIME_ERROR']`，到达终态后展示分数与理由，超过次数提示稍后刷新。
- 现状缺陷：两个页面的轮询地址仍写死为旧的 `/grading/wx/submissions/<id>/`（作业详情同样写成 `/assignment/wx/get_student_homework_detail/<id>/`、我的提交写成 `/grading/wx/submissions/`），当前路由已统一到 `/api/v1/...`，这些请求会 404，页面无法真正拿到批改结果（见 §8）。

### 4.7 掌握度与 BKT 联动

`gradingModule/analysis_logic.py` 的 `MasteryService`：

- `update_mastery_after_grading(submission_instance)`：在 `try/except Exception` 内执行；题目为空直接返回；取 `problem.knowledge_points.all()`，无知识点返回；对每个知识点调用 `calculate_mastery(student_id, knowledge_point_id)`；异常只记录日志，不向上抛（降级保留）。
- `calculate_mastery(student_id, knowledge_point_id)` 公式：
  1. 查询 `student_id` 对应该知识点且 `status=Submission.STATUS_GRADED` 的全部 `Submission`（`distinct()`）。
  2. 无记录返回 `0.0`（不写 `StudentMastery`）。
  3. 累加 `score` 与题目分值（`problem.points` 为假值按 10 计），`score is None` 或 `problem is None` 的提交跳过累加。
  4. `total_possible_score == 0` 返回 `0.0`。
  5. `ratio = total_gained_score / total_possible_score`，`score = round(ratio * 5, 1)`，映射到 1–5 分制。
  6. 若 `score < 1.0`（且 `total_possible_score > 0`）则抬到 `1.0`（做过即有最低分）。
  7. `StudentMastery.objects.get_or_create(student_id, knowledge_point_id)`，写入 `mastery_level = score`、`total_questions_attempted = submissions.count()` 并保存，返回 `score`。
- 性质：掌握度是**按全部已批改提交重算**而非增量累加，因此对同一份提交重复触发不会重复加分；但 `ratio` 未做上限裁剪（AI 给出超过题分时 `mastery_level` 可超过 5.0），`total_questions_attempted` 统计的是查询集行数（包含被跳过的 `score is None` 行）。

`bktModule/services/state.py` 的 `BKTService.process_learning_event`（经 `bktModule/services/__init__.py` 的 `BKTService` 门面暴露）：

- 调用时机：批改成功且题目存在知识点时，按知识点循环调用，入参 `is_correct = submission.is_correct`（与 `MasteryService` 共用 0.6 阈值）、`submission_id = submission.id`。
- 执行内容：在 `transaction.atomic()` 内先 `initialize_student_state(student_id, knowledge_point_id)`（`get_or_create` BKT 参数；读取历史 `LearningTrace`，统计 `total_attempts`、`correct_attempts`、`streak_length`，并按历史轨迹从 `p_L0` 重新推算 `mastery_probability`），再创建一条 `LearningTrace`（`outcome` 为 `CORRECT` / `INCORRECT`），最后调用 `BKTStudentState.update_from_outcome` 更新掌握概率、`total_attempts += 1`、`correct_attempts`、`streak_length` 与 `predicted_performance`；同步回填轨迹的 `predicted_mastery_before` / `predicted_mastery_after`。失败时记录日志并重新抛出，由 `tasks.py` 的逐知识点 `try/except` 吞掉。
- 降级保护（仍保留在代码中，必须保留）：基线 `tasks.py` 顶部对 `MasteryService` 与 `BKTService` 各有一层 `try/except ImportError`，导入失败时置 `None` 并记录 warning；重构后改为 `services/grading_pipeline.py` 函数内惰性获取（`_get_mastery_service` / `_get_bkt_service`，语义不变），批改主流程照常完成；运行时 `update_mastery_after_grading` 内部捕获所有异常，BKT 调用点逐知识点捕获异常并记录日志。
- 触发顺序：先掌握度、后 BKT；两者都在 `Submission` 已保存为 `GRADED` 之后执行。
- 幂等与重复累加风险：
  - `MasteryService`：重算型，重复触发不叠加分数。
  - `BKTService`：每次调用无条件新建 `LearningTrace`，且 `(student, knowledge_point, submission_id)` 没有唯一约束，`submission_id` 只是普通整数字段；教师重批或任务重投会让同一次提交产出多条轨迹，`initialize_student_state` 会把重复轨迹计入历史并重新推算掌握概率，`BKTStudentState` 统计与概率被重复更新（风险仍成立）。
  - 选择题“未选择答案”早退分支不触发两者的联动，与“答案错误”分支行为不一致。

### 4.8 教师复核、重批与图片访问

Web 复核页面（均经 `admin_required`，要求 `user_attribute >= 3`）：

- 提交列表 `GET /grading/submissions/`（`submission_list`）：筛选表单 `SubmissionFilterForm`（`status` 来自 `Submission.STATUS_CHOICES`，查询时用 `status_filter_values` 兼容旧值；`problem` 实际按题目名称过滤；`student` 匹配用户名或微信昵称），分页 25 条；模板展示状态徽章、分数与详情链接。
- 提交详情 `GET /grading/submissions/<int:submission_id>/`（`submission_detail`）：展示学生、题目、状态、`feedback`、`justification`、分数、提交时间、文本、选项、图片（`submitted_image.url`），并提供“重新批改”表单。模板还引用了模型中不存在的 `grading_result`、`error_message`、`submitted_file`、`file_name`、`file_size`，对应区块恒不渲染（模板未同步清理）。
- 单条重批 `POST /grading/submissions/<int:submission_id>/regrade/`（`regrade_submission_view`）：取提交后置 `status=PENDING`、`score=None`、`justification='正在重新加入批改队列...'`，`save(update_fields=['status','score','justification'])`，再 `process_and_grade_submission.delay(submission_id=...)`，最后重定向回列表；非 POST（含 GET）直接重定向。不检查当前状态、不清空 `feedback`、不删除历史 `LearningTrace`、不阻止重复点击。
- 批量操作 `POST /grading/submissions/batch/`（`submission_batch_action`）：`action` 为 `regrade` 或 `delete`，作用于 `selected_ids`；`regrade` 逐条执行与单条重批相同的重置与投递（整批无事务包裹）；`delete` 直接 `queryset.delete()`。删除 `Submission` 会级联删除关联 `AssignmentStatus`，而 `LearningTrace.submission_id` 仅存整数、不会同步清理。

JSON 接口：

- `GET /api/v1/assignments/<int:assignment_id>/submissions/`（`getSubmissionsByAssignmentId`）：要求 `user_attribute >= 2`，否则 403；以 `AssignmentStatus` 为准列出该作业下所有已提交记录，返回 `record_id`、`problem_title`、`submitted_time`、`submitted_image`（`request.build_absolute_uri(submitted_image.url)`）、`status`、`status_text`、`is_correct`、`score`、`feedback`、`justification`、`choose_answer`、`submitted_text`、`problem_type`、`student_name`。不校验调用教师是否属于该班级或作业。
- `GET /api/v1/submissions/<int:submission_id>/`（`getASubmission`）：`user_attribute < 2` 且非提交本人返回 403；返回题目内容、图片绝对 URL、批改状态与结果字段。

图片访问 `GET /api/v1/submissions/<int:submission_id>/image/`（`serve_submission_image`）：

- 按 `submission_id` 查 `Submission`，不存在或 `submitted_image` 为空返回 404；否则用 `HttpResponse(submission.submitted_image, content_type='image/jpeg')` 内联返回，`Content-Disposition: inline`。
- 该视图**没有任何认证或归属校验装饰器**（`api_urls.py` 注释称“需要登录态与权限校验”，实际未实现）；`content_type` 固定为 `image/jpeg`，与实际上传类型无关。
- 该 URL 同时是 `build_image_payload` 交给大模型的公网图片地址；`SERVER_BASE_URL` 指向公网时模型通过它拉图。

重批幂等性核实结论：重批/批量重批/重复投递任务均无幂等保护；掌握度因重算不会重复累加，BKT 会重复写 `LearningTrace` 并重复更新状态；VLM 会被重复调用（重复计费与结果漂移）；重批只重置状态与分数，不清理 `feedback` 与历史轨迹。

### 4.9 配置项

下表只列配置项名与默认行为，不包含任何密钥或真实地址：

| 配置项 | 位置 | 默认行为 |
| --- | --- | --- |
| `CELERY_BROKER_URL` | `IntelligentHomeworkGradingSystem/settings.py` | `redis://localhost:6380/0`，作为消息代理 |
| `CELERY_RESULT_BACKEND` | 同上 | `redis://localhost:6380/0`，作为结果后端 |
| `CELERY_ACCEPT_CONTENT` / `CELERY_TASK_SERIALIZER` / `CELERY_RESULT_SERIALIZER` | 同上 | 均为 `json` |
| `CELERY_TIMEZONE` | 同上 | `Asia/Shanghai` |
| `CACHES['default']` | 同上 | Redis `localhost:6380/1`（其它模块使用，与 Celery 的 db0 隔离） |
| `OPENROUTER_API_KEY` | 同上（值来自 `config.py`） | 历史命名，实际作为阿里云百炼兼容接口的 API Key |
| `SERVER_BASE_URL` | 同上 | 拼接提交图片 URL 的基地址，去掉尾斜杠后加 `/api/v1/submissions/<id>/image/` |
| `MEDIA_ROOT` / `MEDIA_URL` | 同上 | `BASE_DIR/media` 与 `/media/`；`DEBUG=True` 时由项目路由挂载媒体文件 |
| `DATA_UPLOAD_MAX_NUMBER_FIELDS` | 同上 | `10000`，影响 multipart 表单字段上限 |
| `TIME_ZONE` / `USE_TZ` | 同上 | `Asia/Shanghai`、`True`（库内存 UTC，展示层转本地） |
| `REST_FRAMEWORK.DEFAULT_PARSER_CLASSES` | 同上 | 含 `JSONParser`、`FormParser`、`MultiPartParser`，支持提交接口的 multipart |
| `IntelligentHomeworkGradingSystem/celery.py` | 同目录文件 | 以 `namespace='CELERY'` 读取 Django 配置并 `autodiscover_tasks()` |
| Worker 启动方式 | `runserver.bat` | Redis 端口 6380；`celery -A IntelligentHomeworkGradingSystem worker -l info --pool=solo`（Windows 必须 solo）；未配置任务自动重试 |

`gradingModule/tasks.py` 里的模型名 `qwen-vl-plus` 与 `base_url`（DashScope 兼容模式）为硬编码，未做成配置项。

---

## 5. 数据模型

本模块涉及三张业务表，字段级字典见 DOC-02：

- [TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)（`assignmentAndClassModule`，表 `assignmentAndClassModule_assignment`）。
- [TBL-015 AssignmentStatus](./02-data-model.md#tbl-015-assignmentstatus)（`assignmentAndClassModule`，表 `assignmentAndClassModule_assignmentstatus`）。
- [TBL-016 Submission](./02-data-model.md#tbl-016-submission)（`gradingModule`，表 `gradingModule_submission`）。

需要强调的字段与约束：

- `Assignment`：
  - `problem`：可空外键 → `Problem`（[TBL-012](./02-data-model.md#tbl-012-problem)），`on_delete=PROTECT`（已布置为作业的题目不允许物理删除），`null=True, blank=True`。
  - `teacher` → [TBL-001 User](./02-data-model.md#tbl-001-user)，`CASCADE`；`target_class` → [TBL-002 className](./02-data-model.md#tbl-002-classname)，`CASCADE`。
  - `title`（200 字符）、`description`（可空）、`created_at`（`auto_now_add`）、`deadline`（可空，默认 `None`）、`attachment`（`FileField(upload_to='assignments/')`，可空）、`custom_prompt`（可空 `TextField`）。
- `AssignmentStatus`：
  - 类常量 `NOT_SUBMITTED = 'NOT_SUBMITTED'`，仅用于未提交语义。
  - `assignment` → `Assignment`，`CASCADE`；`student` → `User`，`CASCADE`；`submission` → `Submission`，可空，`CASCADE`；`submitted_at` 可空。
  - 无 `status`、`answer_content`、`answer_data`、`choose_answer`、`score`、`feedback` 字段（迁移 0007 已移除）。
  - 唯一约束 `uniq_assignmentstatus_assignment_student`（`fields=['assignment', 'student']`，迁移 0009）。
  - `Meta.verbose_name` / `verbose_name_plural` 均为“学生作业状态”。
- `Submission`：
  - 关联：`problem` → `Problem`，`CASCADE`，`related_name='submissions'`；`student` → `User`，`CASCADE`，`related_name='submissions'`。
  - 作答：`submitted_text`（可空，默认 `''`）、`submitted_time`（`auto_now_add`）、`submitted_image`（`ImageField(upload_to='submissions/')`，可空，默认 `None`，迁移 0005 去掉占位字符串默认值并清理历史占位路径）、`choose_answer`（可空文本）。
  - 批改：`status`（`CharField(max_length=20)`，`choices=STATUS_CHOICES`，默认 `PENDING`）、`score`（可空浮点）、`feedback`（可空）、`justification`（可空）。
  - 状态常量、分组、别名与判定属性见 §4.5；无额外索引或排序 `Meta`。
- 与其它表的关联：`StudentMastery`（[TBL-013](./02-data-model.md#tbl-013-studentmastery)）由掌握度服务维护；`LearningTrace`（[TBL-018](./02-data-model.md#tbl-018-learningtrace)）与 `BKTStudentState`（[TBL-019](./02-data-model.md#tbl-019-bktstudentstate)）由 `BKTService` 维护；`LearningTrace.submission_id` 是普通整数而非外键，且无唯一约束。

迁移清单（与模型一致，已在仓库中）：

- `assignmentAndClassModule/migrations/`：`0005` 增加 `problem` 与 `AssignmentStatus`；`0007` 删除作业侧答题/批改字段并新增 `submission` 外键；`0008` 增加 `Assignment.custom_prompt`；`0009` 清理重复状态行并增加唯一约束。
- `gradingModule/migrations/`：`0002` 增加 `choose_answer` 等字段；`0003` 旧八值状态枚举；`0004` 状态归一化（含数据迁移）；`0005` `submitted_image` 默认值改 `None` 并清理历史占位值。
- 注意 `PROJECT_MEMORY` 5.3 的约定：仓库 `.gitignore` 曾忽略 `*/migrations/`，新增迁移文件必须确认已纳入版本控制，否则新环境 `migrate` 不会建表（该约束仍成立）。

---

## 6. 接口

说明：页面路由挂在 `/assignment/`、`/grading/`、`/student/` 下；JSON 接口统一挂在 `/api/v1/` 下（`apiModule/v1/urls.py` 聚合各 App 的 `api_urls.py`）。完整接口目录与 `API-*` 编号由 [DOC-08](./08-api-spec.md) 统一分配，本篇不自行编号。

页面与表单接口：

| 方法与路径 | 视图函数 | 权限 | 说明 |
| --- | --- | --- | --- |
| `GET /assignment/assignments/` | `assignmentAndClassModule/views/pages.py::assignment_list_web` | Session 登录且 `user_attribute >= 3`（`admin_required`） | 作业列表页，支持搜索、班级 / 教师 / 状态筛选与分页 |
| `GET /assignment/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views/pages.py::assignment_detail_web` | 同上 | 作业详情页，展示学生状态、提交率与平均分 |
| `GET /student/assignments/` | `assignmentAndClassModule/views/pages.py::student_homework` | 无装饰器（页面本身） | 渲染学生端练习页；已登录时注入初始 JWT 与用户信息 |
| `GET /grading/submissions/` | `gradingModule/views/pages.py::submission_list` | `userManageModule/decorators.py::admin_required(log_denial=True)`（`user_attribute >= 3`） | 提交记录列表页，按状态 / 题目 / 学生筛选，分页 25 |
| `GET /grading/submissions/<int:submission_id>/` | `gradingModule/views/pages.py::submission_detail` | 同上 | 提交详情页，含重新批改表单 |
| `POST /grading/submissions/<int:submission_id>/regrade/` | `gradingModule/views/pages.py::regrade_submission_view` | 同上 | 单条重新批改（重置为 `PENDING` 后投递任务，GET 直接重定向） |
| `POST /grading/submissions/batch/` | `gradingModule/views/pages.py::submission_batch_action` | 同上 | 批量重新批改（`regrade`）或批量删除（`delete`） |

JSON 接口（作业模块）：

| 方法与路径 | 视图函数 | 权限 | 说明 |
| --- | --- | --- | --- |
| `POST /api/v1/assignments/` | `assignmentAndClassModule/views/api_teacher.py::push_assignment` | JWT（仅登录，未校验教师角色） | 单条发布：建题目 + 建作业 + 批量建学生状态 |
| `POST /api/v1/assignments/batch/` | `assignmentAndClassModule/views/api_teacher.py::batch_push_assignments` | JWT（未校验教师角色） | 从题库选题批量发布，为班级成员建状态 |
| `GET /api/v1/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views/api_student.py::get_student_homework_detail` | JWT 且学生在 `target_class` 内 | 学生作业详情；缺失时 `get_or_create` 状态记录 |
| `POST /api/v1/assignments/<int:assignment_id>/update/` | `assignmentAndClassModule/views/api_teacher.py::update_assignment` | JWT 且为布置教师本人 | 编辑作业与关联题目 |
| `DELETE` / `POST` `/api/v1/assignments/<int:assignment_id>/delete/` | `assignmentAndClassModule/views/api_teacher.py::delete_assignment` | JWT；`user_attribute >= 2`，教师只能删自己的，管理员可删任意 | 删除作业（级联学生状态，保留提交） |
| `GET /api/v1/students/me/assignments/` | `assignmentAndClassModule/views/api_student.py::student_assignments` | JWT（学生本人所在班级） | 我的作业列表，支持请求头 `ClassId` 筛选 |
| `GET /api/v1/classes/<int:class_id>/assignments/` | `assignmentAndClassModule/views/api_teacher.py::teacher_get_assignments` | JWT（按 `teacher=request.user` 过滤） | 本人在该班发布的作业列表 |
| `GET /api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/` | `assignmentAndClassModule/views/api_teacher.py::teacher_get_assignments_detail` | 同上 | 作业统计详情 + 题目与 `custom_prompt` 编辑数据 |
| `GET /api/v1/classes/<int:class_id>/assignments/<int:assignment_id>/students/` | `assignmentAndClassModule/views/api_teacher.py::teacher_get_students_assignments_list` | 同上 | 该作业下全班学生的提交与成绩列表 |
| `GET /api/v1/questions/meta/` | `questionManageModule/views/meta_views.py::problem_meta_data`（路由注册在 `questionManageModule/api_urls.py`；基线在 `assignmentAndClassModule/views.py`） | JWT | 题目元数据（题型、科目、标签、知识点） |

JSON 接口（批改模块）：

| 方法与路径 | 视图函数 | 权限 | 说明 |
| --- | --- | --- | --- |
| `POST /api/v1/submissions/` | `gradingModule/views/api.py::submission_collection` → `submissionprocess` | JWT（`submissionprocess` 上校验） | 提交作答，支持 JSON 与 multipart；返回提交 ID |
| `GET /api/v1/submissions/` | `gradingModule/views/api.py::submission_collection` → `showMySubmissions` | JWT | 我的提交列表，支持分页、`filter_by`、`sort_by`；`user_id` 仅管理员（>= 3）可查他人 |
| `POST /api/v1/submissions/redo/` | `gradingModule/views/api.py::wx_redo_problem` | JWT | 申请重做资格校验，不修改历史数据；学生需科目已授权 |
| `GET /api/v1/submissions/<int:submission_id>/` | `gradingModule/views/api.py::getASubmission` | JWT，本人或 `user_attribute >= 2` | 提交详情（含状态、分数、评分理由、图片 URL） |
| `GET /api/v1/submissions/<int:submission_id>/image/` | `gradingModule/views/media.py::serve_submission_image` | **无认证装饰器** | 返回提交图片字节；空图片 404 |
| `GET /api/v1/assignments/<int:assignment_id>/submissions/` | `gradingModule/views/api.py::getSubmissionsByAssignmentId` | JWT 且 `user_attribute >= 2` | 某作业下全部提交（教师视角） |

补充说明：

- `submission_collection` 自身只做 `csrf_exempt` 与分发：`POST` 交给 `submissionprocess`，其余方法交给 `showMySubmissions`（非 GET 会返回 400）。
- `submissionprocess` 内部另有 GET 列表分支，但当前路由下 GET 请求由 `showMySubmissions` 处理，该分支为不可达遗留代码。
- 旧路径 `/grading/wx/submit/`、`/grading/wx/submissions/`、`/grading/wx/submissions/<id>/`、`/grading/submission-image/<id>/`、`/assignment/wx/...` 已不在路由表中（见 `docs/URL_SPEC.md` 的合并清单），但学生端两个页面脚本仍引用其中部分旧路径（见 §8）。

---

## 7. 权限、事务与异常

权限模型（细节见 [DOC-03](./03-user-and-auth.md)）：

- 角色判断统一使用整型 `User.user_attribute`：`0` 未定义、`1` 学生、`2` 老师、`3` 管理员、`4` 超级管理员；不存在 Django 权限点校验。
- Web 页面：统一使用 `userManageModule/decorators.py::admin_required`（基线在 `userManageModule/decorators.py` 与 `gradingModule/views.py` 各定义一份，逻辑一致），要求已登录且 `user_attribute >= 3`；grading 管理视图使用 `@admin_required(log_denial=True)`，未登录跳转 `user:login`，权限不足提示后跳转 `question:problem_list` 并记录 `logger.info`。
- JSON 接口：`jwt_login_required` 校验 `Authorization: Bearer <token>`，返回 401 及 `code`（401 缺少/格式错误、40101 过期、40102 无效、40103 用户不存在、40104 账号未激活）；`jwt_login_required` 成功后会覆盖 `request.user`。
- 权限现状与缺口：
  - 作业发布 `push_assignment`、批量发布 `batch_push_assignments` 只要求 JWT，不检查 `user_attribute`，学生账号也可调用并创建题目与作业（见 §8）。
  - 编辑 `update_assignment` 仅布置教师本人可改；删除 `delete_assignment` 允许 `user_attribute >= 2` 且教师仅限本人、管理员不限。
  - 教师侧三个班级查询接口以 `teacher=request.user` 作为过滤条件，从而隐式限定为本人作业；`getSubmissionsByAssignmentId` 只检查 `user_attribute >= 2`，任意教师可读取任意作业的提交列表。
  - 学生提交 `submissionprocess` 不校验班级归属、科目授权、题目归属该作业与 `is_active`；`wx_redo_problem` 则校验题目 `is_active` 与学生科目授权。
  - 提交详情 `getASubmission`：学生只能读自己的提交，教师及以上可读任意提交；图片接口 `serve_submission_image` 无任何认证与归属校验，可被匿名访问（模型拉图与潜在越权读取共用同一 URL）。

事务边界：

- 提交：`submissionprocess` 用 `with transaction.atomic()` 包裹 `Submission` 创建与 `AssignmentStatus` upsert，保证二者同时成功或同时失败；参数校验前置在事务外。`.delay()` 位于事务块之后：若 Redis / broker 不可用，提交已提交事务但任务未投递，接口抛异常返回 500，提交停留在 `PENDING`，没有补偿或自动重试。
- 发布 / 批量发布 / 编辑：视图上装饰了 `@transaction.atomic`，但视图内部用宽泛 `try/except Exception` 捕获异常并返回 `Response`，异常不向外传播，事务按正常返回提交——发生异常时**不会回滚**已完成的写操作（例如发布时题目已建但作业创建失败、批量发布中前面作业已建而后面题目不存在返回 400），存在部分写入风险。
- 重批：单条视图先 `save()` 重置状态再 `.delay()`，两步之间无事务；批量重批逐条重置与投递，整批无事务，部分失败不回滚。
- Worker：`_run_grading` 自身不包裹整体事务，状态写入、AI 调用、掌握度保存、BKT 事务相互独立；AI 调用期间不持有数据库事务。`BKTService.process_learning_event` 内部有独立 `transaction.atomic()`。调用方捕获异常后以 `update()` 兜底标记 `RUNTIME_ERROR`。
- 模型保存无并发锁与乐观锁：同一 `Submission` 被重复任务同时处理时，后写覆盖先写，且掌握度 / BKT 会被重复触发。

失败与降级行为：

- AI 服务不可用：`grade_submission_with_ai` 捕获异常返回 `None` → `RUNTIME_ERROR` + `justification='AI 评分服务暂时不可用'`；图片无法构造（文件缺失、非本地存储且 URL 不可公网访问）→ 同样走 `RUNTIME_ERROR`。
- 图片缺失（主观题）：提交时或历史数据缺图 → `RUNTIME_ERROR` + `'错误：未找到提交的图片'`。
- 选择题异常：未设置标准答案 → `RUNTIME_ERROR`；未作答 → `GRADED` 且 0 分、理由 `'错误：未选择答案'`。
- AI 返回内容不是合法 JSON：`RUNTIME_ERROR` + `'解析 AI 结果失败: ...'`；返回 JSON 对象但缺 `score` / `justification` 键时 `get` 得到 `None`，仍落 `GRADED` 且分数为空；`score` 值不合法（字符串、超范围、负数）不做校验直接落库。
- 未捕获异常：`process_and_grade_submission` 兜底将非终态记录标记为 `RUNTIME_ERROR` 后重新抛出；已是 `GRADED` 或失败终态的记录不被覆盖。
- 降级：`MasteryService` / `BKTService` 导入失败或运行时异常只记日志，不影响 `GRADED` 结果落库；`problem.knowledge_points.exists()` 的数据库查询不在 `try` 内。
- Celery：任务未配置 `autoretry`、重试次数、`acks_late` 或超时；Worker 未启动 / 任务丢失时提交会长期停留在 `PENDING`，前端轮询 15 次（约 30 秒）后提示稍后刷新，无自动补偿。

---

## 8. 约束与已知问题

### 8.1 与 `PROJECT_MEMORY` 风险台账核对

- R2（无用且会随 Python 版本失效的导入）：**已修复（重构后）**——`gradingModule/views.py` 的 `from audioop import reverse` 已移除；`IntelligentHomeworkGradingSystem/settings.py` 顶部的 `from distutils.cygwinccompiler import CONFIG_H_OK` 已删除；`deploy.py::check_python` 按 3.10/3.11 口径校验。
- R3（密钥与配置管理脆弱）：**仍成立**（与本模块相关的部分）——`OPENROUTER_API_KEY` 仍来自被 git 忽略的 `config.py`，新环境必须先复制 `config.example.py` 才能启动；`SERVER_BASE_URL` 仍是 `settings.py` 中的写死值。
- R7（AI 批改依赖服务端图片可公网访问）：**已修复（存在残余风险）**——`tasks.py` 已实现 `build_image_payload`：URL 主机的 `is_publicly_reachable` 为假（localhost / 私网 IP / `.local` 域名）时自动改读本地文件并转 Base64 data URL，且新增 `tests/test_p1_hardening.py` 覆盖。残余风险：域名默认一律视为公网可达，内网 DNS 域名仍会走 URL 导致模型拉不到；图片 URL 路径已从旧文档的 `/grading/submission-image/<id>/` 变为 `/api/v1/submissions/<id>/image/`，而该图片视图无鉴权。
- R8（测试覆盖极低）：**仍成立**——`assignmentAndClassModule/tests.py` 与 `gradingModule/tests.py` 仍为空；重构后根目录 `tests/` 共 7 个测试模块（含 `test_module_naming.py`/`test_architecture.py`/`test_decorators.py` 守卫，共 57 个测试方法），已覆盖提交越权、图片入参与迁移/路由/命名/架构守护，但批改状态机、重批幂等、掌握度与 BKT 联动仍无回归测试。
- R9（部署与运维现实约束）：**部分已过期 / 部分仍成立**——Windows 下 Celery `--pool=solo` 仍成立（`runserver.bat`）；`settings.py` 现已配置控制台加滚动文件日志（`logs/app.log`），旧台帐“仅 console handler”已过期；`DEBUG=True` 与手维隧道域名白名单等仍成立。
- R10（URL 命名四套体系并存）：**部分已过期**——作业与批改模块的后端路由已统一到 `/api/v1/<资源>/`（`api_urls.py`），`key=value` 路径参数已清除；但两个学生端页面脚本仍使用 `/grading/wx/...`、`/assignment/wx/...` 旧路径，客户端侧遗留**仍成立**。
- 旧文档 / 项目记忆中的其他不一致：
  - 项目记忆称图片 URL 为 `settings.SERVER_BASE_URL + /grading/submission-image/<id>/`，代码实际为 `{SERVER_BASE_URL}/api/v1/submissions/{id}/image/`。
  - 项目记忆称 Base64 回退“已实现但未启用”，代码已自动启用。
  - 项目记忆称 prompt 拼入“教师自定义提示词”，代码实际未把 `custom_prompt` 放入请求（见下）。
  - 项目记忆称“日志仅 console handler”，与 `settings.py` 现有 `RotatingFileHandler` 不符（已过期）。

### 8.2 本模块新发现的问题

1. `custom_prompt` 未生效：`grade_submission_with_ai` 构造了 `custom_prompt_section` 但最终请求只使用 `gradingModule.skills.get_vlm_skill_config(total_score, standard_answer)`（`skills.py` 现为 `services/ai/prompts.py` 的 shim），教师自定义评分提示词对模型无影响；重复的 `skill.py` 已删除。
2. `student_assignments` 取错学生状态：循环中用 `assignment.assignmentstatus_set.filter(assignment=assignment).first()` 未过滤 `student`，导致学生作业列表展示同班他人状态 / 分数；属数据正确性与隐私风险。
3. 图片接口无鉴权：`GET /api/v1/submissions/<int:submission_id>/image/` 没有 `jwt_login_required` 与归属校验，匿名可按自增 ID 遍历读取学生答卷图片；`content_type` 固定为 `image/jpeg`。
4. 学生端页面仍调用已移除的旧接口：`student_homework.html` 与 `static/homework/index.html` 使用 `/grading/wx/submissions/<id>/`、`/grading/wx/submissions/`、`/assignment/wx/get_student_homework_detail/<id>/`，当前路由只注册 `/api/v1/...`，轮询与详情加载返回 404。
5. 发布接口缺少角色校验且不支持传统作业 / 附件：`push_assignment`、`batch_push_assignments` 只要求 JWT；两接口都不处理 `request.FILES`，`Assignment.attachment` 从未被 API 写入或返回；`problem=None` 的传统作业没有可用创建入口（批量发布还会丢 `custom_prompt`）。
6. 提交缺少业务校验：未检查截止时间、班级归属、科目授权、题目是否属于该作业、题目是否 `is_active`；`from` 只要非空且不等于 `'assignment'` 就按单独刷题处理。
7. `@transaction.atomic` 与内部 `try/except` 组合失效：`push_assignment`、`batch_push_assignments`、`update_assignment` 捕获异常后正常返回，事务不会回滚；批量发布遇到不存在的题目会留下部分已创建作业却返回 400。
8. 重批无幂等保护：重批与重复任务会重复调用 VLM；`LearningTrace` 无 `(student, knowledge_point, submission_id)` 唯一约束，BKT 轨迹与状态被重复写入 / 重复更新；重批不清理 `feedback` 与历史轨迹（掌握度因重算不叠加）。
9. 选择题“未选择答案”分支早退，跳过掌握度与 BKT 联动，与“选错答案”分支不一致；标准答案比较按 `problem_type.name == "选择"` 字符串判断，题型改名会影响分支。
10. AI 分数未校验：`score` 可为字符串 / 负数 / 超过 `problem.points`；`MasteryService.calculate_mastery` 的 `ratio` 未裁剪上限，`mastery_level` 可能超过 5.0；`standard_answer` 传入的是 `Answer.explanation`（解析）而非 `Answer.content`，仅在完全没有 `Answer` 对象时回退为 `"略"`。
11. Web 模板与序列化器遗留失效字段：`submission_detail.html` 引用不存在的 `grading_result`、`error_message`、`submitted_file`、`file_name`、`file_size`；`AssignmentStatusSerializer` 与 `SubmissionSerializer` 字段与现行模型不一致且无任何引用。
12. 其它一致性缺陷：`assignment_detail_web` 的 `total_students` 取 `AssignmentStatus` 行数而非班级成员数（发布后入班学生不计入）；`get_student_homework_detail` 在学生提交前也会返回 `standard_answer` 与 `explanation`（存在答案泄露风险）；`serve_submission_image` 删除 `Submission` 时 `AssignmentStatus` 被级联删除而 `LearningTrace.submission_id` 悬空；`submissionprocess` 的 GET 分支为不可达代码且返回不可序列化的 `problem_type` 对象。

### 8.3 约束（改动时必须遵守）

- 批改状态只表达进度：新代码只能写 `Submission.STATUS_*` 常量，禁止恢复 `ACCEPTED` / `WRONG_ANSWER` / `SUBMITTED` 字面量；对错一律读 `is_correct`（阈值 `CORRECT_RATIO_THRESHOLD = 0.6`）。
- 不得在 `AssignmentStatus` 上重新引入 `status`、`score` 等第二份状态字段；唯一约束名 `uniq_assignmentstatus_assignment_student` 与 upsert 键 `(assignment, student)` 必须与迁移保持一致。
- `build_image_payload` 修改图片路径时必须同步 `serve_submission_image` 路由与 `settings.SERVER_BASE_URL` 约定；`URL_SPEC` 已提示原 `submission-image` 路径改动不同步会导致 AI 批改全量失败（本仓库运行期 URL 以 `{SERVER_BASE_URL}/api/v1/submissions/<id>/image/` 为准）。
- 批改链路的 `try/except` 降级保护（`MasteryService`、`BKTService` 的导入与调用）不得移除，否则算法模块故障会阻断批改结果落库。
- 掌握度与 BKT 共用同一 `is_correct` 口径，修改阈值只能改 `Submission.CORRECT_RATIO_THRESHOLD`，不得在 `tasks.py` 或 `analysis_logic.py` 另写常量。
- 新增迁移文件须确认纳入版本控制（历史 `.gitignore` 忽略 `*/migrations/` 的约定仍成立）。

---

## 9. 关联文档

文档：

- [DOC-00 设计文档规范](./00-document-standard.md)
- [DOC-01 系统架构](./01-architecture.md)
- [DOC-02 数据模型](./02-data-model.md)：[TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)、[TBL-015 AssignmentStatus](./02-data-model.md#tbl-015-assignmentstatus)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)
- [DOC-03 用户与认证](./03-user-and-auth.md)
- [DOC-04 题库与知识点](./04-question-bank.md)：[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)
- [DOC-06 贝叶斯知识追踪](./06-bkt.md)：[TBL-018 LearningTrace](./02-data-model.md#tbl-018-learningtrace)、[TBL-019 BKTStudentState](./02-data-model.md#tbl-019-bktstudentstate)
- [DOC-07 GRU 深度知识追踪与推荐](./07-dkt-and-recommendation.md)
- [DOC-08 接口规范](./08-api-spec.md)
- [99-doc-code-diff.md 文档与代码差异清单](./99-doc-code-diff.md)
- [PROJECT_MEMORY.md](../PROJECT_MEMORY.md)、[URL_SPEC.md](../URL_SPEC.md)

代码目录与关键文件：

- [assignmentAndClassModule/](../../assignmentAndClassModule/)：`models.py`、`views/` 包、`services/` 包、`selectors.py`、`urls.py`、`api_urls.py`、`templates/`（`serializers.py` 已删除）
- [gradingModule/](../../gradingModule/)：`models.py`、`views/` 包、`tasks.py`、`services/` 包、`analysis_logic.py`（shim）、`skills.py`（shim）、`forms.py`、`urls.py`、`api_urls.py`、`templates/`
- [bktModule/services/state.py](../../bktModule/services/state.py)：`BKTService.process_learning_event`（经 `services/__init__.py` 门面）
- [questionManageModule/models.py](../../questionManageModule/models.py)：`Problem`、`StudentMastery`
- [IntelligentHomeworkGradingSystem/settings.py](../../IntelligentHomeworkGradingSystem/settings.py)、[IntelligentHomeworkGradingSystem/celery.py](../../IntelligentHomeworkGradingSystem/celery.py)、[IntelligentHomeworkGradingSystem/urls.py](../../IntelligentHomeworkGradingSystem/urls.py)
- [tests/](../../tests/)：`test_authorization.py`、`test_p1_hardening.py`、`test_migrations.py`、`test_url_convention.py`、`test_module_naming.py`、`test_architecture.py`、`test_decorators.py`

---

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
