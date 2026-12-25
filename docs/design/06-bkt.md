# DOC-06 贝叶斯知识追踪（BKT）

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-06 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构同步（DOC-10）**：`bktModule/services.py` 已拆为 `services/` 包（`__init__.py` 的 `BKTService` 门面组合 `state.py`、`profile.py`、`analytics.py`），`bktModule/views.py` 已拆为 `views/` 包（`pages.py`、`api.py`，`views/__init__.py` re-export 全部 14 个视图函数）；`bktModule/migration_models.py` 已删除（`MigrationHistory` 现仅定义于 `models.py`）；AppConfig 为 `BktModuleConfig`（`name='bktModule'`，保留 `label='BKTModule'`）；批改链路的 BKT 调用位于 `gradingModule/services/grading_pipeline.py` 函数内惰性导入。本卷中 `bktModule/services.py::X` / `bktModule/views.py::X` 均对应现 `services/`、`views/` 包内同名方法/函数（`bktModule.services.BKTService`、`bktModule.views.<func>` 导入路径不变）。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

### 1.1 目的

本篇描述 `bktModule`（AppConfig `label` 保留历史值 `BKTModule`，见 [DOC-10](./10-modularization.md)）在基线提交处的现状设计（as-built），回答以下问题：

- BKT 四个核心参数与遗忘衰减因子的默认值、含义、参数校验与概率更新公式是什么；
- 一次批改结果如何通过 `BKTService.process_learning_event` 写入 `LearningTrace`、更新 `BKTStudentState`，是否会重复写入；
- 班级分析 `BKTClassAnalytics` 的入口、`class_identifier` 生成方式与唯一约束是什么；
- 参数训练/初始化服务与 `MigrationHistory` 如何工作，`MigrationHistory` 重复定义的影响是什么；
- BKT 模块与批改链路、`StudentMastery`、DKT 及首页工作台的关系；
- 已有接口、页面、权限与已核实的缺陷和技术债。

### 1.2 包含

- `bktModule/` 下全部 Python 代码：`models.py`、`bkt_engine.py`、`services/` 包（`__init__.py`、`state.py`、`profile.py`、`analytics.py`）、`data_migration.py`、`views/` 包（`pages.py`、`api.py`）、`urls.py`、`api_urls.py`、`admin.py`、`apps.py`（`migration_models.py` 已删除）。
- `bktModule/migrations/` 中的两个迁移与 `bktModule/templates/` 目录的模板概览。
- `gradingModule/services/grading_pipeline.py`（`tasks.py` 为薄 Celery 入口）对 `BKTService` 的调用与降级，`gradingModule/models.py` 的 `Submission.is_correct` 判定口径。
- `IntelligentHomeworkGradingSystem/views.py` 首页工作台对 `BKTStudentState` 的只读聚合。

### 1.3 不包含

- 数据表字段级字典与索引细节，见 [DOC-02](./02-data-model.md) 的 TBL-017 ~ TBL-021。
- 全量路由清单与接口编号，见 [DOC-08](./08-api-spec.md)；本篇只列 BKT 相关路由，不自行编号 `API-*`。
- 批改链路整体设计见 [DOC-05](./05-assignment-and-grading.md)；知识点树与 `StudentMastery` 见 [DOC-04](./04-question-bank.md)。
- GRU 深度知识追踪（DKT）见 [DOC-07](./07-dkt-and-recommendation.md)，与 BKT 是两套独立实现。
- `bktModule` 没有 `management/commands/` 目录，相关运维入口在 §4.6 说明。

---

## 2. 术语与缩写

| 术语 | 代码标识 | 说明 |
| --- | --- | --- |
| 贝叶斯知识追踪 | BKT（Bayesian Knowledge Tracing） | 用四参数隐马尔可夫模型维护学生知识掌握概率的算法 |
| 初始掌握概率 | `BKTKnowledgeModel.p_L0` | 学生初次接触该知识点时的先验掌握概率，默认 `0.1` |
| 学习转移概率 | `BKTKnowledgeModel.p_T` | 未掌握状态下通过学习达到掌握的概率，默认 `0.3` |
| 猜测概率 | `BKTKnowledgeModel.p_G` | 未掌握但答对的概率，默认 `0.1` |
| 失误概率 | `BKTKnowledgeModel.p_S` | 已掌握但答错的概率，默认 `0.1` |
| 遗忘衰减因子 | `BKTKnowledgeModel.decay_factor` | 每次更新前对当前掌握概率乘的系数，默认 `0.95`，取值 0–1 |
| 掌握概率 | `BKTStudentState.mastery_probability` | 0–1 概率值，区别于 1–5 分制的 `StudentMastery.mastery_level` |
| 预测表现 | `BKTStudentState.predicted_performance` | 预测下次答对的概率，取值 0–1 |
| 学习轨迹 | `LearningTrace` | 学生 × 知识点 × 一次答题结果（`CORRECT` / `INCORRECT`） |
| 班级标识符 | `BKTClassAnalytics.class_identifier` | 班级分析的分组键；当前实现写入 `className.code`（6 位班级码） |
| 班级类型 | `BKTClassAnalytics.class_type` | `CLASS`（班级，默认）/ `GRADE`（年级，预留） |
| 熟练率 | `BKTClassAnalytics.proficiency_rate` | 掌握概率严格大于 0.8 的学生占比 |
| 掌握分级 | `mastered` / `learning` / `struggling` | 画像分级：掌握概率 >= 0.8 / >= 0.5 / 其余 |

---

## 3. 概述

`bktModule` 负责知识追踪的“可解释概率诊断”部分：为知识点维护一组 BKT 参数（TBL-017），把学生的每次答题结果记录为学习轨迹（TBL-018），维护学生 × 知识点的实时掌握概率与统计（TBL-019），并按班级聚合知识点掌握情况（TBL-020），迁移与参数训练过程写入迁移历史（TBL-021）。模块内没有 Celery 任务：学习事件在批改 Worker 或 HTTP 请求线程内同步计算；只有“强制刷新画像”的频控使用 Django cache（Redis `db1`）。

模块与外部的关系见下图。批改链路是主要写入来源，页面与小程序接口是读取与维护入口；首页工作台只读聚合 `BKTStudentState` 作为“薄弱知识点”卡片。

```mermaid
flowchart LR
    T["gradingModule/services/grading_pipeline.py::run_grading<br/>批改完成 (STATUS_GRADED)"] -->|"process_learning_event"| S["BKTService"]
    V["bktModule/views/ 包<br/>Session 页面 / JWT 接口"] --> S
    V -->|"update_class_analytics"| A["BKTClassAnalytics (TBL-020)"]
    S --> K["BKTKnowledgeModel (TBL-017)"]
    S --> L["LearningTrace (TBL-018)"]
    S --> ST["BKTStudentState (TBL-019)"]
    DM["BKTDataMigrationService /<br/>BKTParameterInitializationService"] --> S
    DM --> K
    DM --> H["MigrationHistory (TBL-021)"]
    DASH["IntelligentHomeworkGradingSystem/views.py<br/>首页薄弱知识点卡片（只读）"] --> ST
```

模块文件职责如下：

| 文件 | 职责 |
| --- | --- |
| `bktModule/apps.py` | `BktModuleConfig`，`name = 'bktModule'`，**保留 `label = 'BKTModule'`**（历史迁移与 `django_migrations` 兼容，见 [DOC-10](./10-modularization.md)）；可保留 `BktmoduleConfig` 别名；在 `INSTALLED_APPS` 中注册 |
| `bktModule/models.py` | 5 个 ORM 模型；`BKTStudentState.update_from_outcome` 封装状态更新 |
| ~~`bktModule/migration_models.py`~~（已删除） | 重构前重复定义的 `MigrationHistory` 死代码，已删除；现仅 `models.py` 定义（见 §4.5.4） |
| `bktModule/bkt_engine.py` | `BKTEngine` 与 `MultiSkillBKTEngine` |
| `bktModule/services/` 包 | `BKTService` 门面（`__init__.py` 组合 `state.py`、`profile.py`、`analytics.py`）：学习事件、画像、预测、重建、班级分析 |
| `bktModule/data_migration.py` | `BKTDataMigrationService`、`BKTParameterInitializationService` |
| `bktModule/views/` 包 | `pages.py`（页面视图、管理端接口、维护入口）与 `api.py`（JWT 接口），共 14 个视图 |
| `bktModule/urls.py` / `api_urls.py` | 页面/后台路由（`/bkt/`，`app_name = 'bkt'`）与 `/api/v1/` 路由（`app_name = 'bkt_api'`） |
| `bktModule/admin.py` | 5 个模型全部注册到 Django Admin |
| `bktModule/migrations/` | `0001_initial.py`、`0002_alter_bktclassanalytics_unique_together.py` |
| `bktModule/templates/` | 2 个看板 HTML 与 1 个空 JS 文件（见 §4.6） |

---

## 4. 详细设计

### 4.1 算法引擎与参数

#### 4.1.1 参数默认值与校验

`BKTKnowledgeModel` 与 `BKTKnowledgeModel.to_dict` 提供引擎所需的五个参数，`BKTEngine.__init__` 使用同名字典键读取，缺省时回退到相同默认值：

| 参数 | 模型字段默认值 | 引擎字典键 / 代码属性 | 含义 |
| --- | --- | --- | --- |
| 初始掌握概率 | `p_L0 = 0.1` | `params['p_L0']` → `self.p_L0` | 初次接触知识点的先验掌握概率 |
| 学习转移概率 | `p_T = 0.3` | `params['p_T']` → `self.p_T` | 未掌握到掌握的转移概率 |
| 猜测概率 | `p_G = 0.1` | `params['p_G']` → `self.p_G` | 未掌握但答对的概率 |
| 失误概率 | `p_S = 0.1` | `params['p_S']` → `self.p_S` | 已掌握但答错的概率 |
| 遗忘衰减因子 | `decay_factor = 0.95` | `params['decay_factor']` → `self.decay_factor` | 每次更新前的遗忘系数 |

参数获取与校验规则：

- 参数来源是 `BKTKnowledgeModel`（与 `KnowledgePoint` 一对一，`related_name='bkt_model'`）。知识点没有参数行时，`BKTService.initialize_student_state`、`BKTService.process_learning_event`、`knowledge_point_parameters` 视图以及 `BKTDataMigrationService.migrate_existing_knowledge_points` 都会通过 `get_or_create(knowledge_point=...)` 惰性创建默认参数行。
- 模型字段没有任何 Django validator 或 `CheckConstraint`，取值范围只在 `BKTEngine._validate_parameters` 中校验：五个参数必须满足 `0 <= value <= 1`（含端点），否则抛出 `ValueError`。
- 构造校验发生在 `BKTStudentState.update_from_outcome` 创建 `BKTEngine` 时，不在 `update_mastery_probability` 的 `try` 块内，因此非法参数会向上传播：批改链路记录日志并继续（每个知识点独立捕获），HTTP 学习事件接口返回 500。
- `update_mastery_probability` 内部的 `try/except` 捕获所有异常并返回当前的 `current_prob`（若异常发生在衰减之后，返回的是已衰减的值）。正常路径不会触发该兜底。

#### 4.1.2 掌握概率更新公式与状态更新流程

`BKTEngine.update_mastery_probability(current_prob, is_correct)` 的实际计算顺序如下（与经典 BKT 的差别在于学习转移在贝叶斯更新之后执行，且衰减按“事件次数”触发）：

```
1) 遗忘衰减（每次更新都会判断）
   若 current_prob > 0 且 decay_factor < 1.0：
       current_prob = current_prob * decay_factor

2) 贝叶斯后验
   答对：
       posterior = [p * (1 - p_S)] / [p * (1 - p_S) + (1 - p) * p_G]
       分母为 0（p = 0 且 p_G = 0）时：new_prob = p + p_T * (1 - p)
   答错：
       posterior = [p * p_S] / [p * p_S + (1 - p) * (1 - p_G)]
       分母为 0（p = 0 且 p_G = 1）时：new_prob = p

3) 学习转移（两种分支都会执行）
   new_prob = posterior + p_T * (1 - posterior)

4) 裁剪
   new_prob = max(0.0, min(1.0, new_prob))
```

下图是单次更新的事件级流程，对应上述步骤。

```mermaid
flowchart TD
    A["输入: current_prob, is_correct, 参数 (p_T, p_G, p_S, decay_factor)"] --> B{"current_prob > 0 且 decay_factor < 1.0"}
    B -- "是" --> C["current_prob = current_prob * decay_factor"]
    B -- "否" --> D{"is_correct"}
    C --> D
    D -- "答对" --> E["posterior = p*(1-p_S) / [p*(1-p_S)+(1-p)*p_G]"]
    D -- "答错" --> F["posterior = p*p_S / [p*p_S+(1-p)*(1-p_G)]"]
    E --> G["new_prob = posterior + p_T * (1 - posterior)"]
    F --> G
    G --> H["裁剪到 [0, 1]"]
    H --> I["返回 new_prob"]
```

需要注意的实现细节：

- 注释写“如果设置了衰减因子且不是第一次答题”，但代码没有“是否首次”的判断，只要 `current_prob > 0` 且 `decay_factor < 1.0` 就会乘以衰减因子；衰减基于答题事件次数，不基于时间间隔。
- 答对分支的分母为 0 时先得到 `new_prob = p + p_T * (1 - p)`，随后第 3 步会再执行一次学习转移，即该极端分支中 `p_T` 被应用两次；答错分支的 0 分母兜底只执行一次转移。
- `_validate_parameters` 允许 `decay_factor = 1.0`（表示不衰减）。

`predict_next_performance(mastery_prob)` 计算下次答对概率并裁剪到 `[0, 1]`：

```
P(correct) = mastery_prob * (1 - p_S) + (1 - mastery_prob) * p_G
```

其他引擎能力：

- `simulate_learning_path(initial_prob, outcomes)`：按顺序回放布尔结果序列，返回包含初始值的概率列表。
- `estimate_parameters(response_sequences)`：并非真正的 EM 算法，而是基于整体正确率 `r` 的启发式估计：`p_L0 = clamp(0.3r, 0.05, 0.3)`、`p_T = clamp(0.4r, 0.1, 0.5)`、`p_G = clamp(0.3(1-r), 0.05, 0.3)`、`p_S = clamp(0.2(1-r), 0.05, 0.3)`、`decay_factor` 固定 `0.95`；空输入返回引擎当前参数。
- `get_default_parameters()` 返回当前引擎的五个参数；`calculate_information_gain(current_prob, is_correct)` 用二元熵之差衡量本次答题的信息增益。
- `MultiSkillBKTEngine` 支持按 `skill_id` 同时更新多个知识点，但当前仓库内没有调用方。

### 4.2 一次批改结果进入 BKT 的流程

#### 4.2.1 触发点与降级

调用点在 `gradingModule/tasks.py::_run_grading`，选择题分支与主观题分支各有一处，位置在写完 `Submission` 分数/状态之后、`MasteryService.update_mastery_after_grading` 之后：

- 模块顶部用 `try: from bktModule.services import BKTService` 包裹，导入失败时置 `BKTService = None` 并记录 warning，批改链路继续（模块化重构后改为函数内惰性导入，降级语义不变，见 [DOC-10](./10-modularization.md)）。
- 两个分支都以 `if BKTService and problem.knowledge_points.exists():` 为前提，取 `is_correct = submission.is_correct`（由 `Submission.score_ratio >= Submission.CORRECT_RATIO_THRESHOLD` 且 `status == STATUS_GRADED` 派生，阈值为 `0.6`）。
- 对题目的每个知识点分别调用 `BKTService.process_learning_event(...)`，每个知识点外层有独立 `try/except`：异常只记录 `logger.error`，不中断其他知识点，也不影响批改结果与 `Submission` 状态。
- 重新批改（`gradingModule/views/pages.py::regrade_submission_view` 与 `submission_batch_action` 的 `regrade`）会把 `status` 重置为 `PENDING`、`score` 清空并重新投递 `process_and_grade_submission`，因此同一 `Submission` 会被再次送入 BKT。

一次批改结果的流转与判定逻辑见下图：

```mermaid
flowchart TD
    A["批改完成: Submission.status = GRADED"] --> B{"BKTService 已导入?"}
    B -- "否" --> Z["跳过 BKT（记录 warning）"]
    B -- "是" --> C{"problem.knowledge_points 存在?"}
    C -- "否" --> Z
    C -- "是" --> D["is_correct = Submission.is_correct"]
    D --> E["遍历 problem.knowledge_points"]
    E --> F["BKTService.process_learning_event(...)"]
    F --> G{"成功?"}
    G -- "是" --> H["记录成功日志，继续下一个知识点"]
    G -- "异常" --> I["记录 error 日志，继续下一个知识点"]
    H --> J["批改结果不受影响"]
    I --> J
```

#### 4.2.2 去重与幂等结论

经逐行核对 `bktModule/services/state.py::BKTService.process_learning_event` 与 `bktModule/models.py::LearningTrace`：

- 函数**不按 `submission_id` 去重**，也不查询“该学生 × 该知识点 × 该 submission 是否已有轨迹”；
- `LearningTrace` 没有 `(student, knowledge_point, submission_id)` 唯一约束，`submission_id` 只是可空的 `PositiveIntegerField`（不是外键）。
- 结论：同一 `submission_id` 每调用一次就新增一条 `LearningTrace`，并对 `BKTStudentState` 再执行一次概率更新与计数累加。重批、Celery 重投、手动调用 `/bkt/learning-events/` 或 `/api/v1/learning-events/` 都会产生重复轨迹与重复计数。唯一的清理路径是 `BKTService.refresh_student_profile_from_submissions`（先删除该学生全部轨迹与状态，再按已批改提交重建）。

#### 4.2.3 处理步骤与事务

`process_learning_event` 整体包在 `transaction.atomic()` 中，任一步骤抛出异常都会回滚并重新抛出。完整时序如下：

```mermaid
sequenceDiagram
    autonumber
    participant G as gradingModule/tasks.py
    participant S as BKTService
    participant K as BKTKnowledgeModel
    participant T as LearningTrace
    participant ST as BKTStudentState
    participant E as BKTEngine
    G->>S: process_learning_event(student_id, knowledge_point_id, is_correct, submission_id)
    S->>S: transaction.atomic()
    S->>ST: initialize_student_state(student_id, knowledge_point_id)
    S->>K: get_or_create(knowledge_point_id)（无则用默认参数）
    K-->>S: bkt_model
    S->>T: 按 attempt_time 升序读取历史轨迹
    T-->>S: 历史轨迹
    S->>ST: update_or_create(mastery_probability=p_L0, 统计字段)
    S->>E: 有历史时按 p_L0 重放全部历史轨迹
    E-->>ST: mastery_probability, predicted_performance（save）
    S->>K: get_or_create(knowledge_point_id)（重复获取）
    S->>T: create(outcome, submission_id)
    S->>ST: update_from_outcome(outcome, bkt_model.to_dict())
    ST->>E: update_mastery_probability(current_prob, is_correct)
    E-->>ST: new_prob
    ST->>E: predict_next_performance(new_prob)
    E-->>ST: predicted_performance
    ST->>ST: 更新计数与 streak，save()
    S->>T: 回写 predicted_mastery_before / predicted_mastery_after
    S-->>G: result 字典
```

各对象写入的字段如下：

- `LearningTrace`：`student`、`knowledge_point`、`outcome`（`CORRECT` / `INCORRECT`）、`submission_id`（可空，取入参）、`attempt_time`（`auto_now_add=True`，创建时写入当前时间）；创建后再回写 `predicted_mastery_before`（更新前掌握的 `mastery_probability`）与 `predicted_mastery_after`（更新后概率）。
- `BKTStudentState`：`mastery_probability`（新概率）、`total_attempts += 1`、`correct_attempts += 1`（答对时）、`streak_length += 1`（答对时）或重置为 `0`（答错时）、`predicted_performance = predict_next_performance(new_prob)`、`last_updated`（`auto_now=True`）。
- `BKTKnowledgeModel`：仅按需 `get_or_create`，学习事件路径不修改参数与训练统计字段。
- 返回值：`student_state`、`learning_trace`、`probability_change`（`new - old`）、`improvement`（`new > old` 布尔值）、`bkt_params`（`to_dict()` 结果）。HTTP 接口只暴露前三项中的 `mastery_probability`、`probability_change`、`improvement`。

### 4.3 状态初始化、重算与画像服务

- `BKTService.initialize_student_state(student_id, knowledge_point_id)`：先 `get_or_create` 参数行；读取该学生该知识点的全部轨迹（`order_by('attempt_time')`）。无历史时 `mastery_probability = p_L0`、三个计数为 0；有历史时计数取轨迹统计，`streak_length` 仅检查最近 5 条轨迹并累计开头连续答对的条数；随后 `update_or_create` 状态；若存在历史，再调用 `_recalculate_mastery_from_history`，以 `p_L0` 为起点按时间顺序回放全部轨迹，覆盖 `mastery_probability` 并写入 `predicted_performance`。因此每次学习事件都会全量重放一次历史，复杂度随该学生该知识点答题数线性增长。
- 历史重放使用当前 `BKTKnowledgeModel` 参数与当前 `p_L0`，参数一旦被修改（例如重新训练），下一次事件后的掌握概率按新参数重算，但历史轨迹里保存的 `predicted_mastery_before/after` 不会回写更新。
- `BKTService.get_student_knowledge_profile(student_id)`：读取该学生全部 `BKTStudentState`（`select_related` 知识点与科目），返回 `total_knowledge_points`、`knowledge_points` 列表（含 `mastery_probability`、`total_attempts`、`correct_attempts`、`predicted_performance`、`level`）与 `summary`；`level` 由 `_classify_mastery_level` 给出：`>= 0.8` 为 `mastered`，`>= 0.5` 为 `learning`，其余 `struggling`；`summary` 用相同阈值计数，`average_mastery` 为所有状态掌握概率的算术平均。
- `BKTService.predict_student_performance(student_id, knowledge_point_ids)`：对每个知识点读取状态与参数，计算 `predicted_accuracy` 并附带 `confidence_level`（`total_attempts >= 20` 为 `high`，`>= 10` 为 `medium`，否则 `low`）；状态或参数不存在时返回 `current_mastery = 0.0`、`predicted_accuracy = 0.0`、`confidence_level = 'low'`。
- `BKTService.refresh_student_profile_from_submissions(student_id)`（`refresh_student_profile` 直接转发）：在事务内删除该学生全部 `LearningTrace` 与 `BKTStudentState`，查询 `Submission.objects.filter(student_id=..., status=Submission.STATUS_GRADED).order_by('submitted_time')`，逐条对题目的每个知识点调用 `process_learning_event`（`is_correct` 取 `submission.is_correct`），单条提交异常记录日志后 `continue`，最后返回最新画像。它只处理 `STATUS_GRADED`，未批改/批改失败的提交不进入 BKT。

### 4.4 班级分析：计算入口、标识符与唯一约束

- 计算入口只有 `BKTService.update_class_analytics(class_identifier, class_type='CLASS')`，由两个视图调用：
  - `bktModule/views/api.py::wx_class_knowledge_analytics`（JWT，`user_attribute >= 2`）先按 `className.objects.get(id=class_id)` 取班级，再调用 `update_class_analytics(class_identifier=current_class.code)`，随后按 `class_identifier=str(current_class.code)` 查询返回；
  - `bktModule/views/pages.py::class_knowledge_analytics`（Session，`user_attribute >= 2`）同样以 `className.code` 调用与查询，若查询无结果返回 404。
  - 两处都没有传 `class_type`，因此线上只会产生 `class_type='CLASS'` 的记录；`class_type='GRADE'` 没有任何调用方。
- `class_identifier` 的取值是 `className.code`（班级码，`max_length=6`、唯一、由 `className.generate_unique_code` 生成：2 位字母 + 2 位数字 + 2 位字母，字母排除 `I`、`O`），不是班级主键、班级名或 `className.grade` 字段。`class_identifier` 字段本身是 `CharField(max_length=50)`。
- 计算逻辑：
  - `class_type == 'CLASS'`：按 `code=class_identifier` 查 `className`，学生集合为 `class_obj.members.filter(user_attribute=1)`；班级不存在时记录 warning 并直接返回。
  - `class_type != 'CLASS'`（即 `GRADE` 分支）：学生集合为 `User.objects.filter(user_attribute=1)`，即全系统所有学生；`class_identifier` 没有参与筛选，`className.grade` 也没有被使用，因此当前并没有实现“按年级分组”。
  - 遍历全部 `KnowledgePoint`，取这些学生在该知识点上的 `BKTStudentState`；若不存在状态则跳过该知识点；否则计算 `average_mastery`（算术平均）、`mastery_std`（样本标准差，分母 `n - 1`，`n <= 1` 时为 `0.0`）、`proficiency_rate`（`mastery_probability > 0.8` 的学生数 / `n`，注意是严格大于，与画像分类的 `>= 0.8` 不一致）。
  - `student_count` 写入的是班级学生总数 `total_student_count`（`students.count()`），不是在该知识点上有状态的学生数 `n`。
  - 使用 `BKTClassAnalytics.objects.update_or_create(class_identifier=..., class_type=..., knowledge_point=kp, defaults=...)` 落库，每知识点一条。
- 唯一约束：模型 `Meta.unique_together = ('class_identifier', 'class_type', 'knowledge_point')`。迁移 `0001_initial.py` 原先创建的是 `('class_identifier', 'knowledge_point')`；迁移 `0002_alter_bktclassanalytics_unique_together.py` 先按 `(class_identifier, class_type, knowledge_point_id)` 查重，保留 `calculated_at`、`id` 最大的一条，再 `AlterUniqueTogether` 加上 `class_type`。迁移注释给出的原因是 `class_identifier` 为自由文本，“年级 1”和“1 班”可能同值；该表没有任何外键指向它，删除重复行安全。
- 两个视图查询分析结果时只过滤 `class_identifier`，没有带 `class_type`；当前只写 `CLASS` 所以不会串数据，一旦引入 `GRADE` 且标识符同值，返回结果会混入两种类型的记录。

### 4.5 参数训练与数据迁移服务

#### 4.5.1 `BKTDataMigrationService`

三个类方法都以 `MigrationHistory.objects.create(migration_type='INITIAL', description=..., status='RUNNING')` 起头，成功后写 `status='SUCCESS'`、`records_processed`、`completed_at`；失败写 `status='FAILED'`、`error_message`、`completed_at` 并返回 `False`：

- `migrate_existing_knowledge_points()`：遍历全部 `KnowledgePoint`，`get_or_create` 参数行并显式写入默认值（`0.1 / 0.3 / 0.1 / 0.1 / 0.95`）；`records_processed` 为本次新建条数。
- `migrate_existing_submissions()`：筛选 `status=Submission.STATUS_GRADED` 且 `problem__knowledge_points__isnull=False` 的提交，按题目关联的每个知识点创建 `LearningTrace`（`outcome` 由 `submission.is_correct` 派生，`submission_id` 写入，`attempt_time=submission.submitted_time`）；批量在 `transaction.atomic()` 内执行。由于 `LearningTrace.attempt_time` 是 `auto_now_add=True`，创建时传入的 `submitted_time` 会被 Django 覆盖为当前时间；该函数也不做去重，重复执行会产生重复轨迹（并且 `processed_count` 累加）。
- `initialize_student_states()`：取 `LearningTrace` 中不重复的 `(student, knowledge_point)` 组合，逐个调用 `BKTService.initialize_student_state`，由历史轨迹重算状态。

#### 4.5.2 `BKTParameterInitializationService`

`train_parameters_from_history()` 创建 `migration_type='PARAMETER_UPDATE'` 的 `MigrationHistory`，按知识点遍历全部轨迹（按 `attempt_time` 排序）：

- 知识点轨迹数小于 10 时跳过；
- 每 10 条切一个序列，剩余不足 10 条的尾巴也作为一个序列；序列数小于 2 时跳过；
- 用固定默认参数构造 `BKTEngine`，调用 `estimate_parameters` 得到启发式估计值；
- 写回 `BKTKnowledgeModel` 的 `p_L0`、`p_T`、`p_G`、`p_S`、`decay_factor`（估计值中 `decay_factor` 始终为 `0.95`）、`training_samples = traces.count()`、`last_trained = timezone.now()`，`records_processed` 为成功训练的知识点数。
- 该函数没有包在事务里，单知识点异常会使整个方法进入失败分支并停止后续知识点；即便没有任何知识点满足条件，也会写入一条 `SUCCESS`、`records_processed=0` 的迁移记录。

#### 4.5.3 运维入口

上述四个服务只通过 `POST /bkt/maintenance/migrate/`（`bktModule/views/pages.py::migrate_bkt_data`，要求 `user_attribute >= 3`）触发，请求体 `type` 取值：`full`（默认，四步全跑）、`knowledge_points`、`submissions`、`states`、`parameters`。`bktModule` 没有 `management/commands/` 目录，也没有对应的自定义管理命令；手册里给出的 Django shell 调用方式仍然有效（见 §8 对 `docs/PROJECT_MEMORY.md` 的核对）。

#### 4.5.4 `MigrationHistory` 的使用与重复定义现状

`MigrationHistory`（TBL-021，表 `bkt_migration_history`）记录迁移类型（`INITIAL` / `PARAMETER_UPDATE` / `DATA_CLEANUP` / `MODEL_CHANGE`）、描述、状态（`PENDING` / `RUNNING` / `SUCCESS` / `FAILED`，默认 `PENDING`）、开始与完成时间、错误信息与处理记录数。实际代码只在 `data_migration.py` 中创建记录，创建时即写 `RUNNING`，`PENDING` 从未被写入。`admin.py` 将其注册到 Django Admin：`started_at`、`completed_at`、`records_processed`、`error_message` 只读，禁止手动新增，删除权限仅超级管理员。

重复定义的核实结论（重构后现状）：

- 基线 `bktModule/migration_models.py` 中另有一个 `MigrationHistory`，字段、`choices`、`db_table='bkt_migration_history'`、`Meta.ordering` 与 `models.py` 中的定义完全一致。
- 全仓库检索 `migration_models` 没有任何 import；`INSTALLED_APPS` 注册的是 `bktModule.apps.BktModuleConfig`（`name='bktModule'`，`label='BKTModule'`，可保留 `BktmoduleConfig` 别名），Django 只导入 `bktModule/models.py` 完成模型注册，`migration_models.py` 不会被加载。
- 迁移 `0001_initial.py` 只创建一次该表，`admin.py` 与 `data_migration.py` 均从 `.models` 导入 `MigrationHistory`。该文件在模块化重构中已**删除**，现仅 `models.py` 一处定义。
- 风险结论：原“若被 import 会重复注册模型”的风险已随文件删除消除；若后续重新引入同名模型副本需避免再次分叉。

### 4.6 模板、后台管理与命令清单

模板清单（`bktModule/templates/`）：

| 文件 | 用途 |
| --- | --- |
| `bkt_student_dashboard.html` | BKT 学生知识追踪看板，继承 `backend_sys_base_page.html`，含学生选择、雷达图、趋势图、刷新冷却倒计时；页面 JS 调用 `/bkt/student/<id>/profile/`、`/api/v1/students/search/`、`/user/current/` |
| `bkt_class_dashboard.html` | BKT 班级分析看板，继承 `backend_sys_base_page.html`，含班级选择、掌握度热力图/柱状图、学生明细与导出；页面 JS 调用 `/user/classes/mine/`、`/bkt/class/<id>/analytics/` |
| `js_files/message_notifier.js` | 空文件（0 行），模板中没有引用 |

- 模板中的上述路径与当前路由不一致（当前页面/接口路径见 §6），其中 `/user/current/` 在 `userManageModule/urls.py` 中不存在，前端会走 `catch` 分支把当前用户角色默认置为 `1`；班级看板拼接的 `/bkt/class/<id>/analytics/` 也少了复数 `classes`。这些属于前端遗留问题，已在 §8 登记。
- 主导航（`IntelligentHomeworkGradingSystem/templates/backend_sys_base_page.html`）在 `user_attribute >= 2` 时展示“知识追踪分析”菜单：`bkt:student_dashboard`、`dkt:my_mastery`、`bkt:class_dashboard`（`>= 2`）、`bkt:kp_parameters`（`>= 3`，模板中把 `kp_id` 硬编码为 `1`）。
- Django Admin（`bktModule/admin.py`）注册了全部 5 个模型，均无额外批量动作。
- 管理命令：`bktModule` 下不存在 `management/commands/` 目录，命令清单为空。项目中现有的管理命令集中在 `dktModule`（`train_dkt`、`test_dkt_prediction`、`create_test_data`）与 `questionManageModule`（`import_questions`），均不属于 BKT。

---

## 5. 数据模型

BKT 模块占用 5 张表，字段级字典以 DOC-02 为准：

| 编号 | 模型 | 表名 | 作用 | DOC-02 锚点 |
| --- | --- | --- | --- | --- |
| TBL-017 | `BKTKnowledgeModel` | `bkt_knowledge_model` | 每个知识点一组 BKT 参数与训练统计 | [TBL-017](./02-data-model.md#tbl-017-bktknowledgemodel) |
| TBL-018 | `LearningTrace` | `bkt_learning_trace` | 学生 × 知识点的逐次答题结果与前后掌握概率 | [TBL-018](./02-data-model.md#tbl-018-learningtrace) |
| TBL-019 | `BKTStudentState` | `bkt_student_state` | 学生 × 知识点的实时掌握概率与统计 | [TBL-019](./02-data-model.md#tbl-019-bktstudentstate) |
| TBL-020 | `BKTClassAnalytics` | `bkt_class_analytics` | 按标识符 + 类型 + 知识点聚合的班级统计 | [TBL-020](./02-data-model.md#tbl-020-bktclassanalytics) |
| TBL-021 | `MigrationHistory` | `bkt_migration_history` | BKT 数据迁移与参数训练历史 | [TBL-021](./02-data-model.md#tbl-021-migrationhistory) |

实体关系如下图所示（`student` 外键指向 `AUTH_USER_MODEL`，即 TBL-001 `User`；各外键均为 `on_delete=models.CASCADE`）：

```mermaid
erDiagram
    KnowledgePoint ||--o| BKTKnowledgeModel : "bkt_model (OneToOne)"
    User ||--o{ LearningTrace : "learning_traces"
    KnowledgePoint ||--o{ LearningTrace : "learning_traces"
    User ||--o{ BKTStudentState : "bkt_states"
    KnowledgePoint ||--o{ BKTStudentState : "bkt_states"
    KnowledgePoint ||--o{ BKTClassAnalytics : "knowledge_point"
```

需要强调的字段与约束：

- `BKTKnowledgeModel`：`knowledge_point` 为 `OneToOneField`（`related_name='bkt_model'`）；`p_L0 = 0.1`、`p_T = 0.3`、`p_G = 0.1`、`p_S = 0.1`、`decay_factor = 0.95`；`training_samples` 默认 0，`last_trained` 可空；`created_at`、`updated_at` 自动维护；索引在 `knowledge_point` 与 `-updated_at`。
- `LearningTrace`：`outcome` 取值 `CORRECT` / `INCORRECT`；`submission_id` 为可空 `PositiveIntegerField`，不是外键，Submission 删除后不会级联清理；`attempt_time` 为 `auto_now_add`；`predicted_mastery_before` / `predicted_mastery_after` 可空；索引在 `(student, knowledge_point)`、`-attempt_time`、`(knowledge_point, outcome)`；默认排序 `-attempt_time`。
- `BKTStudentState`：`unique_together = ('student', 'knowledge_point')`；`mastery_probability` 默认 `0.0`（但服务层初始化时写入 `p_L0`），`predicted_performance` 可空；`total_attempts`、`correct_attempts`、`streak_length` 默认 0；`last_updated` 为 `auto_now`；索引在 `(student, knowledge_point)`、`-mastery_probability`、`-last_updated`。
- `BKTClassAnalytics`：`class_identifier` 长 50；`class_type` 取值 `GRADE` / `CLASS`，默认 `CLASS`；`unique_together = ('class_identifier', 'class_type', 'knowledge_point')`；`student_count`、`average_mastery`、`mastery_std`、`proficiency_rate` 默认 0；`calculated_at` 为 `auto_now`；索引在 `(class_identifier, class_type)`、`knowledge_point`、`-calculated_at`。
- `MigrationHistory`：`migration_type` 取值 `INITIAL` / `PARAMETER_UPDATE` / `DATA_CLEANUP` / `MODEL_CHANGE`；`status` 默认 `PENDING`；`started_at` 为 `auto_now_add`，`completed_at` 可空；默认排序 `-started_at`。

迁移说明：

- `bktModule/migrations/0001_initial.py`：依赖 `questionManageModule.0013_subject_authorized_students` 与 `AUTH_USER_MODEL`，一次创建上述 5 张表；其中 `BKTClassAnalytics` 的 `unique_together` 为 `('class_identifier', 'knowledge_point')`。
- `bktModule/migrations/0002_alter_bktclassanalytics_unique_together.py`：依赖 `BKTModule.0001_initial`（`BKTModule` 为历史 `app_label`，下同）与 `questionManageModule.0014_alter_scoringpoint_options`；先清理重复行再修改唯一约束为 `('class_identifier', 'class_type', 'knowledge_point')`。该文件头部注释写的是 `Generated by Django 6.0.6`，与项目实际 Django 4.2.21 不一致，属于生成环境注记问题，不影响迁移内容。
- `tests/test_migrations.py` 守护“有模型的本地 App 必须有 `migrations` 包”与“模型改动必须已生成迁移”，BKT 的 5 张表已被覆盖。

---

## 6. 接口

完整路由清单与 `API-*` 编号见 [DOC-08](./08-api-spec.md)；本篇只列出 BKT 相关路由、视图与权限。页面路由挂载在 `/bkt/`（`bktModule/urls.py`，`app_name = 'bkt'`），JSON 接口挂载在 `/api/v1/`（`bktModule/api_urls.py`，`app_name = 'bkt_api'`，随 `apiModule/v1/urls.py` 聚合）。

### 6.1 页面与管理系统接口（Session）

| 方法 | 路径 | 视图函数 | 认证与权限 | 说明 |
| --- | --- | --- | --- | --- |
| `GET` | `/bkt/students/dashboard/` | `views.bkt_student_dashboard` | `login_required` | 渲染学生知识追踪看板 |
| `GET` | `/bkt/classes/dashboard/` | `views.bkt_class_dashboard` | `login_required`，且 `user_attribute >= 2`；否则渲染 `backend_sys_base_page.html` 并带 `error_message`（HTTP 200） | 渲染班级分析看板 |
| `GET` | `/bkt/students/<int:student_id>/` | `views.student_knowledge_profile` | `login_required`；学生只能查自己，教师/管理员可查任意学生 | 返回学生知识画像；`?refresh=true` 触发按提交重建，学生 30 分钟内限一次（429） |
| `POST` | `/bkt/students/<int:student_id>/prediction/` | `views.predict_student_performance` | `login_required`（未做角色/归属校验） | 请求体 `knowledge_point_ids` 列表，返回各知识点预测 |
| `GET` | `/bkt/classes/<str:class_id>/analytics/` | `views.class_knowledge_analytics` | `login_required`，且 `user_attribute >= 2` | 先按 `className.id = class_id` 查班级并刷新分析，再返回该班级分析列表；无数据返回 404 |
| `GET` | `/bkt/knowledge-points/<int:kp_id>/parameters/` | `views.knowledge_point_parameters` | `login_required`，且 `user_attribute >= 3` | 返回知识点信息、BKT 参数（不存在则创建默认参数行）、`training_samples`、`last_trained` |
| `POST` | `/bkt/learning-events/` | `views.process_learning_event` | **无认证装饰器**（DRF `@api_view(['POST'])` 默认 `AllowAny`） | 写入学习事件；参数 `student_id`、`knowledge_point_id`、`is_correct`、可选 `submission_id` |
| `POST` | `/bkt/maintenance/migrate/` | `views.migrate_bkt_data` | `login_required`，且 `user_attribute >= 3` | 请求体 `type`：`full` / `knowledge_points` / `submissions` / `states` / `parameters`，返回各步骤布尔结果 |

### 6.2 小程序 JSON 接口（JWT）

| 方法 | 路径 | 视图函数 | 认证与权限 | 说明 |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/students/<int:student_id>/knowledge-profile/` | `views.wx_student_knowledge_profile` | `jwt_login_required`；学生只能查自己，教师/管理员可查任意学生 | 返回画像；`?refresh=true` 触发重建，学生 30 分钟限一次（返回 429 与 `time_left`） |
| `POST` | `/api/v1/students/<int:student_id>/prediction/` | `views.wx_predict_student_performance` | `jwt_login_required`（未做角色/归属校验） | 请求体 `knowledge_point_ids` 列表，返回预测字典 |
| `GET` | `/api/v1/students/<int:student_id>/knowledge-points/<int:kp_id>/state/` | `views.wx_student_kp_state` | `jwt_login_required`；学生只能查自己 | 返回该知识点状态字段；无记录返回 404 |
| `GET` | `/api/v1/students/<int:student_id>/knowledge-points/<int:kp_id>/traces/` | `views.wx_student_kp_traces` | `jwt_login_required`；学生只能查自己 | 按 `attempt_time` 正序返回轨迹列表与 `count` |
| `GET` | `/api/v1/classes/<str:class_id>/analytics/` | `views.wx_class_knowledge_analytics` | `jwt_login_required`，且 `user_attribute >= 2` | 按 `className.id = class_id` 查班级并刷新分析，返回列表（无数据返回空列表） |
| `POST` | `/api/v1/learning-events/` | `views.wx_process_learning_event` | **无认证装饰器**（默认 `AllowAny`） | 写入学习事件，参数同 `/bkt/learning-events/` |

补充说明：

- 学习事件接口要求 `student_id`、`knowledge_point_id` 存在且 `is_correct is not None`，缺失返回 400；`is_correct` 按 JSON 原值传入 `process_learning_event` 的 `is_correct` 形参（不做类型转换）。
- 画像接口的刷新频控缓存键为 `bkt_refresh_limit_{当前用户ID}_{student_id}`，命中冷却期（30 分钟）时强制刷新返回 429/错误 JSON；仅对学生角色写入缓存，教师与管理员不受限制。
- 状态与轨迹接口的时间字段用 `strftime('%Y-%m-%d %H:%M:%S')` 直接格式化，未做 `timezone.localtime` 转换，返回的是库内 UTC 墙钟时间，与“展示层转 Asia/Shanghai”的约定不一致。
- 学习事件接口的响应只包含 `mastery_probability`、`probability_change`、`improvement`，不返回 `LearningTrace` 明细。
- 所有视图的失败响应统一为 `{"success": false, "error": "..."}`，状态码按场景为 400 / 403 / 404 / 429 / 500。

---

## 7. 权限、事务与异常

### 7.1 权限

- 角色判断统一使用整型 `User.user_attribute`（`1` 学生、`2` 教师、`3` 管理员、`4` 超管），比较规则为 `>=`。
- 学生数据边界：`student_knowledge_profile`、`wx_student_knowledge_profile`、`wx_student_kp_state`、`wx_student_kp_traces` 仅限制“学生只能看自己”；教师与管理员可以查询任意 `student_id`，没有校验该学生是否属于自己任教的班级。
- 班级分析：Session 与 JWT 两个分析接口要求 `user_attribute >= 2`，但不校验班级归属；两个班级看板页面中，班级看板要求 `user_attribute >= 2`，学生看板只要求登录。
- 参数与迁移：`/bkt/knowledge-points/<int:kp_id>/parameters/` 与 `/bkt/maintenance/migrate/` 要求 `user_attribute >= 3`；Django Admin 的 `MigrationHistoryAdmin` 禁止新增，删除仅限 `is_superuser`。
- 预测接口两个版本都只要求登录/JWT，没有校验学生归属或角色。
- 两个学习事件接口（`/bkt/learning-events/`、`/api/v1/learning-events/`）没有 `login_required` 或 `jwt_login_required`；`REST_FRAMEWORK` 未配置 `DEFAULT_PERMISSION_CLASSES`，因此 DRF 默认允许匿名访问。注意 `REST_FRAMEWORK.DEFAULT_AUTHENTICATION_CLASSES` 同时包含 `SessionAuthentication`，携带有效 Session Cookie 的请求仍会触发 CSRF 校验。这是一个待修复的鉴权缺口。
- 编码约定上（基线）`bktModule/views.py` 导入了 `admin_required`、`csrf_exempt`、`method_decorator`、`JsonResponse`、`json` 但未使用；重构后视图拆入 `views/pages.py` 与 `views/api.py`，未使用导入已清理，权限均通过手工比较 `request.user.user_attribute` 实现。

### 7.2 事务边界

- `BKTService.process_learning_event`：整体 `transaction.atomic()`，覆盖状态初始化、轨迹创建、状态更新与轨迹回写；异常时整体回滚并重新抛出。
- `BKTService.refresh_student_profile_from_submissions`：外层 `transaction.atomic()`；内部逐条提交调用 `process_learning_event`（其自身有原子块/保存点），单条异常被捕获后继续，已删除旧数据与已成功重建的数据在同一事务中提交。
- `BKTDataMigrationService.migrate_existing_submissions`：循环包在 `transaction.atomic()` 中，异常时整体回滚并写 `FAILED` 迁移记录（迁移记录本身在事务外创建与更新）。
- `BKTDataMigrationService.migrate_existing_knowledge_points`、`initialize_student_states`、`BKTParameterInitializationService.train_parameters_from_history`：无显式事务包裹，按循环逐条写入。
- `BKTService.update_class_analytics`：无显式事务，按知识点逐个 `update_or_create`；异常记录日志后重新抛出。
- `MigrationHistory` 的状态更新在 `try/except` 中完成：成功写 `SUCCESS` + `completed_at`，失败写 `FAILED` + `error_message` + `completed_at`，不会回滚已创建的成功记录。

### 7.3 异常与降级

- 批改链路对 BKT 的隔离有三层：函数内惰性导入的 `try/except ImportError`（`BKTService = None`，基线为模块级，现位于 `gradingModule/services/grading_pipeline.py`）、`problem.knowledge_points.exists()` 前置判断、每个知识点独立的 `try/except Exception`。任一层失败都不影响 `Submission` 状态与分数，也不影响 `MasteryService` 的执行。
- `BKTService.process_learning_event` 自身捕获异常后记录日志并重新抛出，事务回滚；对批改 Worker 而言由上层吞掉，对 HTTP 调用方由视图转成 500。
- `BKTEngine.update_mastery_probability` 内部捕获异常并返回当前概率，但由于参数校验在构造函数中执行，非法参数不会走到该兜底。
- `BKTService.predict_student_performance` 捕获 `BKTStudentState.DoesNotExist` 与 `BKTKnowledgeModel.DoesNotExist`，按“无记录”返回零值与 `low` 置信度。
- 首页工作台 `IntelligentHomeworkGradingSystem/views.py::_weak_knowledge_points` 聚合 `BKTStudentState` 平均掌握度最低的 5 个知识点，整体包在 `try/except Exception` 中，表缺失或查询失败时返回空列表并记录 warning。
- 视图层统一 `try/except Exception` 返回 500 JSON；`wx_class_knowledge_analytics` 中 `className.objects.get` 不存在时抛出 `DoesNotExist` 由外层捕获为 500；`class_knowledge_analytics` 把“更新班级分析失败”与“分析数据不存在”分别返回 500 与 404。
- 画像重建：`refresh_student_profile_from_submissions` 删除并重建学生 BKT 数据，属于破坏性操作，仅通过 `?refresh=true` 或手工调用触发，没有二次确认。

---

## 8. 约束与已知问题

以下条目均经基线代码、迁移与 `docs/PROJECT_MEMORY.md` 核实。

1. **学习事件无幂等/去重（仍成立）**：`process_learning_event` 不按 `submission_id` 判重，`LearningTrace` 无唯一约束；重批、批量重批、Celery 重投都会重复写轨迹并重复累加掌握概率与计数。`docs/PROJECT_MEMORY.md` 第 4.3 节 P1“重复执行不产生重复 `LearningTrace`、不重复累加掌握度”仍为待办，未修复。
2. **遗忘衰减按事件次数而非时间（仍成立）**：`decay_factor` 在每次更新时只要 `current_prob > 0` 就乘一次，缺少时间间隔输入；源码注释“不是第一次答题”与实现不符。
3. **参数校验与边界（仍成立）**：取值范围 `0 <= value <= 1`（含端点）只在 `BKTEngine._validate_parameters` 校验，模型字段无数据库约束；通过 Admin 写入越界参数会导致后续学习事件构造引擎失败（批改链路降级、接口 500）。`estimate_parameters` 是启发式估计而非 EM，`decay_factor` 恒为 `0.95`。
4. **`refresh_student_profile_from_submissions` 与 `initialize_student_state` 的性能与统计（仍成立）**：每次学习事件都会重放该学生该知识点的全部历史轨迹（随答题数线性增长）；`streak_length` 初始化只检查最近 5 条轨迹，连续答对很长时该值会在重算后被压回 6 左右；`total_attempts` / `correct_attempts` 每次从历史轨迹重算后再加 1。
5. **迁移服务不幂等且时间失真（仍成立）**：`migrate_existing_submissions` 重复执行会产生重复 `LearningTrace`；`LearningTrace.attempt_time` 为 `auto_now_add`，迁移时传入的 `submission.submitted_time` 会被覆盖为执行时间，历史时间顺序无法保留；`migrate_existing_submissions` 对重复提交也未去重。
6. **班级分析实现局限（仍成立）**：
   - `class_type='GRADE'` 分支没有按年级过滤，实际聚合全系统学生，`class_identifier` 未被使用；当前没有任何调用方传入 `GRADE`；
   - `class_identifier` 实际是 `className.code`，不是班级主键或年级字符串；
   - `proficiency_rate` 使用 `> 0.8`，画像分级使用 `>= 0.8`，两处口径不一致；
   - 记录中的 `student_count` 是班级学生总数而非在该知识点上有状态的学生数；
   - 两个分析视图查询 `BKTClassAnalytics` 时未带 `class_type`，未来同时存在同标识符的 `GRADE`/`CLASS` 记录时会混在一起返回。
7. **唯一约束演进已落地（已修复）**：迁移 `0002` 已把 `BKTClassAnalytics` 的 `unique_together` 改为 `(class_identifier, class_type, knowledge_point)`，并清理历史重复行；与模型 `Meta` 一致。迁移文件头部的 Django 版本注记（`6.0.6`）与项目 4.2.21 不符，仅属注记问题。
8. **`MigrationHistory` 重复定义（重构后已消除）**：基线 `bktModule/migration_models.py` 与 `models.py` 各定义一次；`migration_models.py` 已删除，现仅 `models.py` 定义（`db_table='bkt_migration_history'`），重复注册风险消除。
9. **前端模板与路由不一致（仍成立）**：`bkt_student_dashboard.html` 请求 `/bkt/student/<id>/profile/`（实际为 `/bkt/students/<int:student_id>/`）与不存在的 `/user/current/`；`bkt_class_dashboard.html` 请求 `/bkt/class/<id>/analytics/`（实际为 `/bkt/classes/<str:class_id>/analytics/`），跳转地址 `/bkt/student/?student_id=` 也不存在；主导航把 `bkt:kp_parameters` 的 `kp_id` 硬编码为 `1`；`templates/js_files/message_notifier.js` 为空文件且无模板引用。班级看板 JS 期望每条记录包含 `student_id`/`student_name` 等学生级字段，而后端接口返回的是知识点级聚合，字段不匹配。
10. **鉴权缺口（仍成立）**：`/bkt/learning-events/` 与 `/api/v1/learning-events/` 两个写接口无认证装饰器，DRF 默认允许匿名访问；预测接口不校验学生归属；画像接口允许教师/管理员查看任意学生而不限于任教班级。
11. **时间展示未转本地时区（仍成立）**：`wx_student_kp_state`、`wx_student_kp_traces` 直接 `strftime` 输出库内 UTC 时间，未调用 `timezone.localtime`，与全局“展示层转 Asia/Shanghai”约定不一致。
12. **与 `StudentMastery` 的关系（旧描述已过期）**：`BKTModule/README.md` 写“替代原有的掌握度计算”，与代码不符。实际是并存关系：`gradingModule` 在批改完成后（`services/grading_pipeline.py`，`tasks.py` 为薄入口）先调用 `MasteryService.update_mastery_after_grading` 更新 `StudentMastery`（1–5 分制，TBL-013），再调用 `BKTService.process_learning_event` 更新 BKT（0–1 概率，TBL-017 ~ TBL-019）；两套数据独立存储、互不写入，读取入口也相互独立：BKT 画像与预测只读 `BKTKnowledgeModel` / `BKTStudentState` / `LearningTrace`；`StudentMastery` 由 `gradingModule/services/mastery_service.py`（`analysis_logic.py` 为兼容 shim）写入，并被 `questionManageModule/services/stats_service.py` 读取。
13. **`BKTModule/README.md` 已过时（已登记移除）**：其列出的 `/api/bkt/...` 路径与当前 `/bkt/...`、`/api/v1/...` 路由不符，按 DOC-00 第 10 节应移除，以本篇与 DOC-08 为准。
14. **对 `docs/PROJECT_MEMORY.md` 相关内容的核对**：
    - “BKT 侧无需重训，但新增知识点后建议跑一次参数初始化”基本成立：BKT 没有 DKT 那种输入维度绑定，新增知识点不需要重训模型；参数行会在首次事件/参数查询时惰性创建默认值。但 `train_parameters_from_history` 只在知识点已有至少 10 条轨迹且至少 2 个序列时才会更新参数，否则会写入一条 `SUCCESS`、`records_processed=0` 的迁移记录，并不产生实际训练效果；该服务只能通过 shell 或管理员迁移接口调用，BKT 模块没有对应管理命令。
    - 第 6 节 R8 “`bktModule` 零测试”仍成立（`bktModule` 下无 `tests.py`，`tests/` 中也无 BKT 行为测试；重构后 `tests/` 增至 7 个模块（共 57 个测试方法），BKT 相关仍仅有 `tests/test_migrations.py` 的迁移健康检查与命名/架构守卫）。
    - 第 2.5 节“学情统计类数据一致性要求高，暂不缓存”仍成立：BKT 画像、班级分析均实时查库计算；只有画像强制刷新的 30 分钟频控写入 Django cache。
    - 第 2.3 节“改动这条链路时务必检查四处”中的“BKT 轨迹重复写入”依然是最需要防范的点（见第 1 条）。
15. **级联删除影响（已核实代码）**：`KnowledgePoint` 或 `User` 删除时，`BKTKnowledgeModel`、`LearningTrace`、`BKTStudentState`、`BKTClassAnalytics` 均按 `CASCADE` 一并删除；`LearningTrace.submission_id` 不是外键，删除 `Submission` 不会清理对应轨迹，会留下悬空的 `submission_id`。
16. **`bktModule` 零测试**：模块没有单元测试，BKT 更新算法、去重、班级分析回归依赖人工验证；`tests/` 仅保护迁移完整性与命名/架构守卫，无 BKT 行为测试。

---

## 9. 关联文档

- 规范与索引：[DOC-00 设计文档规范](./00-document-standard.md)、[设计文档索引](./README.md)、[DOC-01 系统架构](./01-architecture.md)。
- 数据表：[DOC-02 数据表字典](./02-data-model.md) 中的 [TBL-017 BKTKnowledgeModel](./02-data-model.md#tbl-017-bktknowledgemodel)、[TBL-018 LearningTrace](./02-data-model.md#tbl-018-learningtrace)、[TBL-019 BKTStudentState](./02-data-model.md#tbl-019-bktstudentstate)、[TBL-020 BKTClassAnalytics](./02-data-model.md#tbl-020-bktclassanalytics)、[TBL-021 MigrationHistory](./02-data-model.md#tbl-021-migrationhistory)。
- 关联卷：[DOC-04 题库与知识点](./04-question-bank.md)（`KnowledgePoint`、`StudentMastery`）、[DOC-05 作业与批改](./05-assignment-and-grading.md)（`Submission`、`is_correct`、批改链路）、[DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)（对比 DKT）、[DOC-08 接口规范](./08-api-spec.md)（全量路由）。
- 背景文档：[PROJECT_MEMORY](../PROJECT_MEMORY.md)、[URL_SPEC](../URL_SPEC.md)。
- 代码目录：[bktModule](../../bktModule/)、[bktModule/bkt_engine.py](../../bktModule/bkt_engine.py)、[bktModule/services/](../../bktModule/services/)（`__init__.py` 的 `BKTService` 门面与 `state.py`、`profile.py`、`analytics.py`）、[bktModule/data_migration.py](../../bktModule/data_migration.py)、[bktModule/views/](../../bktModule/views/)（`pages.py`、`api.py`）、[bktModule/models.py](../../bktModule/models.py)、[bktModule/migrations](../../bktModule/migrations/)、[bktModule/templates](../../bktModule/templates/)、[gradingModule/services/grading_pipeline.py](../../gradingModule/services/grading_pipeline.py)、[gradingModule/tasks.py](../../gradingModule/tasks.py)。

---

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
