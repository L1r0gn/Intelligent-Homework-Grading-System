# DOC-00 设计文档规范

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-00 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

## 1. 目的与适用范围

本规范是 `docs/design/` 下所有设计文档的统一格式与写作约束，用于支撑项目重构、代码评审与人员交接。

- 本套文档描述的是基线提交处的 **as-built 现状设计**（代码实际行为），不是目标态规划。模块化重构后的目标结构、命名规范与兼容约定另见 [DOC-10](./10-modularization.md)。
- URL 规范化规划与实施记录见 `docs/URL_SPEC.md`（当前路由以代码为准，已基本按该规划落地）；未落地的规划只作为“演进方向”引用，不写入正文的现状结论。
- 代码与文档不一致时，**以代码为准**，并将差异登记到 `docs/design/99-doc-code-diff.md`。
- 旧文档（根目录 `database_models.md`、`api_structure.md`、`project_structure.md`，以及 `questionManageModule/info.md`、`BKTModule/README.md`、`dkt_app/BUGFIX_REPORT.md`、`dkt_app/templates/dkt_app/README.md`、`todo.md`）已过时或与本套文档重复，本次整理中移除，本套文档为唯一权威来源。
- `docs/PROJECT_MEMORY.md` 与 `docs/URL_SPEC.md` 保留：前者是项目记忆与风险台账，后者是 URL 规范化规划与实施记录，继续作为背景引用。

## 2. 文档清单

| 编号 | 文件 | 主题 | 产出分支 |
| --- | --- | --- | --- |
| DOC-00 | `00-document-standard.md` | 文档规范、编号规则、数据表注册表、术语表（本文件） | `docs/design`（基准） |
| DOC-01 | `01-architecture.md` | 系统架构、模块划分、技术栈、部署拓扑、横切约定 | `docs/vol-01-architecture` |
| DOC-02 | `02-data-model.md` | 数据表字典、ER 图、索引约束、枚举、迁移说明 | `docs/vol-02-data-model` |
| DOC-03 | `03-user-and-auth.md` | 用户、班级、角色权限、Session 与 JWT 认证、微信登录 | `docs/vol-03-user-and-auth` |
| DOC-04 | `04-question-bank.md` | 题库、题目元数据、知识点树、批量导入、题目详情缓存 | `docs/vol-04-question-bank` |
| DOC-05 | `05-assignment-and-grading.md` | 作业发布、学生作业状态、提交、Celery + VLM 批改链路 | `docs/vol-05-assignment-and-grading` |
| DOC-06 | `06-bkt.md` | 贝叶斯知识追踪：参数、状态更新、学习轨迹、班级分析 | `docs/vol-06-bkt` |
| DOC-07 | `07-dkt-and-recommendation.md` | GRU 深度知识追踪：网络结构、训练、推理、题目推荐 | `docs/vol-07-dkt-and-recommendation` |
| DOC-08 | `08-api-spec.md` | 接口约定、认证、响应与错误、全量路由清单（含 `API-*` 编号） | `docs/vol-08-api-spec` |
| DOC-10 | `10-modularization.md` | 模块化重构：目标结构、命名规范、目录改名映射、共享内核与兼容 shim（重构新增，非 v1.0 基线卷） | 重构分支 |
| 附录 | `99-doc-code-diff.md` | 文档与代码差异清单（交叉校对记录） | `docs/design` |

## 3. 每篇文档的统一骨架

DOC-01 ~ DOC-08 必须按以下顺序组织（章节标题保持一致，无内容的章节写“无”，不要删除章节号）：

1. **文档头**：通栏表格，字段固定为 `文档编号`、`版本`、`状态`、`最后更新`、`维护人`、`基线`。
2. `## 1. 目的与范围`：本篇解决什么问题；包含 / 不包含（Out of Scope）。
3. `## 2. 术语与缩写`：仅列本篇专有或需强调的术语；通用术语见本规范第 6 节。
4. `## 3. 概述`：职责、边界、上下文（可用图）。
5. `## 4. 详细设计`：按主题拆子节（4.1、4.2 …），覆盖核心流程、规则、状态机、配置。
6. `## 5. 数据模型`：只引用形如 `[TBL-016](./02-data-model.md#tbl-016-submission)` 的锚点链接，不复制字段级字典；需要强调的字段用列表说明。
7. `## 6. 接口`：用 `METHOD /path/` 引用，注明视图函数与权限；完整接口目录见 DOC-08；不要自行编号 `API-*`。
8. `## 7. 权限、事务与异常`：谁能调用、事务边界、失败与降级行为。
9. `## 8. 约束与已知问题`：经代码 / 迁移 / `docs/PROJECT_MEMORY.md` 核实过的约束、技术债、已知缺陷；引用风险编号 R1–R10 时必须标注“仍成立 / 已修复 / 已过期”。
10. `## 9. 关联文档`：相对链接清单（DOC / TBL / 代码目录）。
11. `## 10. 修订记录`：表格，列为 `版本 | 日期 | 修改人 | 说明`；初稿写一行 `v1.0 | 2026-12-25 | 项目组 | 初稿`。

## 4. 编号规则

- **文档**：`DOC-00` ~ `DOC-08`，固定，不得改号；模块化重构记录新增 `DOC-10`（`10-modularization.md`），不属于 v1.0 基线八卷。
- **数据表**：`TBL-001` ~ `TBL-021`，冻结，见第 5 节；重构期不新增编号。
- **中间表**：`M2M-01` ~ `M2M-06`，见 5.2 节。
- **接口**：由 DOC-08 统一分配 `API-<域>-<三位序号>`；域代码：`AUTH` / `USR` / `CLS` / `QST` / `ASN` / `GRD` / `BKT` / `DKT` / `SYS`。其它卷引用接口只写 `METHOD /path/`，不自行编 `API-*` 编号。
- **业务规则**：`BR-<卷号>-<两位序号>`（如 `BR-05-03`），篇内唯一，可在篇内引用。
- **图表**：不强制编号，用“见 §x.y 的图”引用。

## 5. 数据表注册表（冻结）

### 5.1 业务表

| 编号 | 模型类 | App | 实际表名 | 中文名 | 归属文档 |
| --- | --- | --- | --- | --- | --- |
| TBL-001 | `User` | `userManageModule` | `userManageModule_user` | 用户（`AUTH_USER_MODEL`） | DOC-03 |
| TBL-002 | `className` | `userManageModule` | `userManageModule_classname` | 班级 | DOC-03 |
| TBL-003 | `ClassTeacher` | `userManageModule` | `userManageModule_classteacher` | 班级任课教师 | DOC-03 |
| TBL-004 | `Subject` | `questionManageModule` | `questionManageModule_subject` | 科目 | DOC-04 |
| TBL-005 | `KnowledgePoint` | `questionManageModule` | `questionManageModule_knowledgepoint` | 知识点 | DOC-04 |
| TBL-006 | `ProblemType` | `questionManageModule` | `questionManageModule_problemtype` | 题目类型 | DOC-04 |
| TBL-007 | `ProblemTag` | `questionManageModule` | `questionManageModule_problemtag` | 题目标签 | DOC-04 |
| TBL-008 | `ProblemContent` | `questionManageModule` | `questionManageModule_problemcontent` | 题目内容 | DOC-04 |
| TBL-009 | `Answer` | `questionManageModule` | `questionManageModule_answer` | 题目答案 | DOC-04 |
| TBL-010 | `ScoringPoint` | `questionManageModule` | `questionManageModule_scoringpoint` | 得分点 | DOC-04 |
| TBL-011 | `ProblemAttachment` | `questionManageModule` | `questionManageModule_problemattachment` | 题目附件 | DOC-04 |
| TBL-012 | `Problem` | `questionManageModule` | `questionManageModule_problem` | 题目 | DOC-04 |
| TBL-013 | `StudentMastery` | `questionManageModule` | `questionManageModule_studentmastery` | 学生掌握度 | DOC-04 |
| TBL-014 | `Assignment` | `assignmentAndClassModule` | `assignmentAndClassModule_assignment` | 作业 | DOC-05 |
| TBL-015 | `AssignmentStatus` | `assignmentAndClassModule` | `assignmentAndClassModule_assignmentstatus` | 学生作业状态 | DOC-05 |
| TBL-016 | `Submission` | `gradingModule` | `gradingModule_submission` | 做题提交 | DOC-05 |
| TBL-017 | `BKTKnowledgeModel` | `BKTModule` | `bkt_knowledge_model` | BKT 知识点参数 | DOC-06 |
| TBL-018 | `LearningTrace` | `BKTModule` | `bkt_learning_trace` | 学习轨迹记录 | DOC-06 |
| TBL-019 | `BKTStudentState` | `BKTModule` | `bkt_student_state` | 学生 BKT 状态 | DOC-06 |
| TBL-020 | `BKTClassAnalytics` | `BKTModule` | `bkt_class_analytics` | 班级 BKT 分析 | DOC-06 |
| TBL-021 | `MigrationHistory` | `BKTModule` | `bkt_migration_history` | BKT 迁移历史 | DOC-06 |

约定：

- 表名必须与 Django 模型 / 迁移一致；未显式 `db_table` 的按 `<app_label>_<model_name 小写>` 生成。
- `User` 的实际表名是 `userManageModule_user`（`AUTH_USER_MODEL = 'userManageModule.User'`）；旧文档中的 `auth_user` 是错误写法，禁止沿用。
- `MigrationHistory` 基线在 `bktModule/models.py` 与 `bktModule/migration_models.py` 各定义了一次，映射同一张表 `bkt_migration_history`；以 `models.py` 中的注册模型为准（重构后 `migration_models.py` 已删除，现仅 `models.py` 一处定义），历史差异见 DOC-06 与差异清单。
- 表中「App」列填 Django App 标识：TBL-017 ~ TBL-021 的 `BKTModule` 是 `bktModule` App 保留的历史 `app_label`（目录与 `name` 为 `bktModule`，见 [DOC-10](./10-modularization.md)）；其余模块的目录名与 `app_label` 同名。
- DOC-02 中每张表的小节标题固定写成 `### TBL-xxx ModelName`（例如 `### TBL-016 Submission`），以便其它卷使用锚点链接，例如 `[TBL-016](./02-data-model.md#tbl-016-submission)`（占位写法 `#tbl-xxx-modelname` 仅为格式示例）。

### 5.2 自动生成的中间表（M2M）

| 编号 | 表名 | 来源字段 | 两端 | 归属文档 |
| --- | --- | --- | --- | --- |
| M2M-01 | `userManageModule_user_class_in` | `User.class_in` | `User` ↔ `className` | DOC-02 / DOC-03 |
| M2M-02 | `userManageModule_user_groups` | `AbstractUser.groups` | `User` ↔ `auth.Group` | DOC-02 附录 |
| M2M-03 | `userManageModule_user_user_permissions` | `AbstractUser.user_permissions` | `User` ↔ `auth.Permission` | DOC-02 附录 |
| M2M-04 | `questionManageModule_problem_tags` | `Problem.tags` | `Problem` ↔ `ProblemTag` | DOC-02 / DOC-04 |
| M2M-05 | `questionManageModule_problem_knowledge_points` | `Problem.knowledge_points` | `Problem` ↔ `KnowledgePoint` | DOC-02 / DOC-04 |
| M2M-06 | `questionManageModule_subject_authorized_students` | `Subject.authorized_students` | `Subject` ↔ `User` | DOC-02 / DOC-04 |

### 5.3 Django 内置表

`auth_group`、`auth_group_permissions`、`auth_permission`、`django_admin_log`、`django_content_type`、`django_migrations`、`django_session`。不占 TBL 编号，仅在 DOC-02 附录列出表名与一句话用途。

## 6. 统一术语表

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| 用户角色 | `User.user_attribute` | `0` 未定义 / `1` 学生 / `2` 老师 / `3` 管理员 / `4` 超级管理员 |
| 用户可见 ID | `User.uid` | 6 位字符串：年份后 2 位 + 4 位随机数 |
| 班级 | `className` | 含唯一班级码 `code`（2 字母 + 2 数字 + 2 字母） |
| 任课教师 | `ClassTeacher` | 班级与教师、科目的关联，`unique_together` 约束 |
| 科目 | `Subject` | 学生可见题目由 `Subject.authorized_students` 的 M2M 授权控制 |
| 知识点 | `KnowledgePoint` | 教学大纲层面的知识点，支持 `parent` 自引用树 |
| 题目 | `Problem` | 题库主表，软删除字段 `is_active` |
| 题目内容 / 答案 / 得分点 / 附件 / 标签 | `ProblemContent` / `Answer` / `ScoringPoint` / `ProblemAttachment` / `ProblemTag` | 题目的关联元数据 |
| 学生掌握度 | `StudentMastery` | 1.0–5.0 分制，每个学生每个知识点唯一一条 |
| 作业 | `Assignment` | 面向班级的作业，可关联题目（`problem` 可空）或仅附件 |
| 学生作业状态 | `AssignmentStatus` | 无 `status` 字段；“未提交”用常量 `AssignmentStatus.NOT_SUBMITTED` |
| 做题提交 | `Submission` | 一次作答记录，批改状态与分数的载体 |
| 批改状态 | `Submission.status` | `PENDING` / `GRADING` / `GRADED` / `COMPILE_ERROR` / `RUNTIME_ERROR`，**只表示批改进度** |
| 答对判定 | `Submission.is_correct` | 由 `score / problem.points >= 0.6` 派生（`CORRECT_RATIO_THRESHOLD`） |
| 得分率 | `Submission.score_ratio` | `score / problem.points`，结果裁剪到 0–1 |
| 评分理由 | `Submission.justification` | 视觉大模型返回的评分理由；`feedback` 为批改反馈 |
| 贝叶斯知识追踪 | BKT（Bayesian Knowledge Tracing） | 四参数：`p_L0` 初始掌握概率、`p_T` 学习转移概率、`p_G` 猜测概率、`p_S` 失误概率；含遗忘衰减 `decay_factor` |
| 学习轨迹 | `LearningTrace` | 学生 × 知识点的每次答题结果记录 |
| BKT 状态 | `BKTStudentState` | 学生 × 知识点的实时掌握概率与统计 |
| 班级 BKT 分析 | `BKTClassAnalytics` | 按 `class_identifier` + `class_type` 聚合的班级统计 |
| 深度知识追踪 | DKT（Deep Knowledge Tracing） | `dktModule` 中基于 GRU 的序列模型 |
| 视觉大模型 | VLM | 阿里云百炼（DashScope 兼容模式）的视觉模型，经 OpenAI SDK 调用 |
| 认证通道 | Session / JWT | 网页端 Session；小程序端 JWT（`Authorization: Bearer <token>`） |
| 异步任务 | Celery | broker 与结果/调度使用 Redis（端口 6380，`db0`），缓存使用 Redis `db1` |
| 题目详情缓存 | `question:detail:{id}` | Redis 缓存键，基础 TTL 300s，±20% 随机抖动 |
| 缓存三件套 | 穿透 / 击穿 / 雪崩 | 分别由激活题目索引（Redis SET `question:active_ids`，早期进程内布隆已移除）、单飞锁、TTL 抖动防护 |
| 软删除 | `is_active` | `Problem.is_active=False` 表示下架，不物理删除 |
| 迁移历史 | `MigrationHistory` | BKT 数据迁移记录（`bkt_migration_history`） |

## 7. 图表规范

- 只允许 Mermaid，代码块语言标记为 `mermaid`；不使用外链图片。
- 首选图型：`flowchart LR/TD`、`stateDiagram-v2`、`sequenceDiagram`、`erDiagram`。
- 节点文本含括号、冒号、斜杠等特殊字符时用双引号包裹，例如 `A["Submission (PENDING)"]`。
- 图中的模型名 / 字段名 / 状态值必须与代码一致，或使用 `TBL-xxx` 编号。
- 每张图前需有一段引出文字，图后不要重复罗列全部节点。
- 必须包含的图：DOC-01 系统上下文 + 部署拓扑；DOC-02 全局 ER 图；DOC-03 认证 / 登录流程；DOC-04 题目详情缓存读取流程；DOC-05 `Submission` 状态机 + 批改时序图；DOC-06 BKT 状态更新流程；DOC-07 DKT 训练与推理流程；DOC-08 路由总览或认证分支。

## 8. 写作与引用规则

- 正文用简体中文；专有名词首次出现给英文原文或代码名，如“贝叶斯知识追踪（BKT）”。
- 不使用 emoji；避免模糊措辞；规则用“必须 / 应该 / 可以”表达强制程度。
- 禁止写入任何密钥、口令、Token、真实手机号或姓名；配置只写配置项名（如 `config.py` 的 `DATABASES_PASSWORD`、`OPENROUTER_API_KEY`）。
- 模型名、字段名、表名、URL、状态常量必须与代码逐字一致（大小写敏感）；状态值使用 `Submission.STATUS_*` 常量名。
- 代码引用写成 `` `path/to/file.py` 的 `ClassName.method` `` 或 `path/to/file.py::symbol`，**不写死行号**（迁移文件可写文件名）。
- 时间统一 `Asia/Shanghai`（`USE_TZ=True`，库内存 UTC，展示层转本地）。
- 文档间链接用相对路径：`[DOC-05](./05-assignment-and-grading.md)`；表引用：`[TBL-016](./02-data-model.md#tbl-016-submission)`（示例，实际锚点见 DOC-02 的 TBL 标题）。
- 每篇结尾“关联文档”必须列出涉及的 DOC、TBL 与代码目录。
- 每篇正文控制在 200–600 行为宜（DOC-02 数据字典、DOC-08 接口清单不限）；重复内容用链接代替。

## 9. 维护与变更

- 改代码时同步改对应卷：状态机、字段、路由、缓存键、阈值变更必须同步更新文档。
- 数据表字段变更同时更新 DOC-02 与本规范 5.1 节的注册表（表名不变时不改编号）。
- 发现文档与代码不一致：先改文档，再评估代码是否需要改；并把发现记入 `docs/design/99-doc-code-diff.md`。
- 文档状态取值：`草案` → `评审中` → `定稿`。本套初始为 `定稿`（v1.0 重构基线）；后续修订版本号加 `0.1` 并在每篇的修订记录中补行。

## 10. 旧文档清理清单

> 下表路径为清理时的旧路径（当时尚未按 DOC-10 更名），保留作历史记录。

| 已移除文档 | 原因 | 替代文档 |
| --- | --- | --- |
| `database_models.md` | 数据模型过时（写“18 个模型”，实际 21 个；`User` 表名误写为 `auth_user`） | DOC-02 |
| `api_structure.md` | 接口清单过时，与当前路由不一致 | DOC-08 |
| `project_structure.md` | 目录与模块说明过时 | DOC-01 |
| `questionManageModule/info.md` | 20 行旧简介，内容失实 | DOC-04 |
| `BKTModule/README.md` | 旧接口路径与规划描述，已与实现不符 | DOC-06 |
| `dkt_app/BUGFIX_REPORT.md` | 一次性缺陷修复记录，非设计文档 | DOC-07 |
| `dkt_app/templates/dkt_app/README.md` | 模板说明与实现不符（Chart.js / ECharts、图表元素等） | DOC-07 |
| `todo.md` | 临时验证清单，对应事项已完成 | — |
