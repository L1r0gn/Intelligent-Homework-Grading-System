# 附录 · 文档与代码差异清单（99-doc-code-diff）

| 项 | 内容 |
| --- | --- |
| 文档编号 | 附录 · 99-doc-code-diff（非正式卷） |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

---

> **模块化重构状态（2026-12-25）**：业务模块目录已按 [DOC-10](./10-modularization.md) 更名并分层（`BKTModule/` → `bktModule/`、`dkt_app/` → `dktModule/`、`api/` → `apiModule/`，新增共享内核 `coreModule/`；`bktModule` 的 AppConfig `label` 保留历史值 `BKTModule`，DKT 页面命名空间改为 `dkt`）。本清单中涉及旧路径的历史记录**原样保留**（用于对照当时的文档与代码差异），现状以代码与 [DOC-10](./10-modularization.md) 为准。
> 读法：下表「现状」列与第 3 节均为基线（`d315997`）静态核对结论；直接受本次重构影响的条目已就地附加「重构后：…」短注，未加注的历史条目仅作当时差异记录。

## 1. 说明

本文件是 `docs/design/` 八卷设计文档交叉校对时形成的差异记录，供重构时查阅。

- **口径**：以基线提交处的源码为准。本套文档描述的是 as-built 现状，不是目标态。
- **范围**：分为三部分——旧文档 / `docs/PROJECT_MEMORY.md` / `docs/URL_SPEC.md` 中已过时的结论；写文档过程中发现的代码问题与风险；需要负责人决策的存疑点。
- **验证方式**：8 卷分别静态阅读对应源码、迁移与配置后成文，再由主校对统一检查文档头、章节骨架、TBL 锚点与相对链接；**未运行** Django / MySQL / PyTorch 运行时测试，MySQL 类型为按 Django MySQL 后端规则的推导值。文中结论如需用于线上判断，请以实际运行为准。
- 本清单不修改任何代码；代码问题按“记录不修复”处理，留待重构决策。

## 2. 旧文档与项目记忆中的过时结论

| 来源 | 旧说法 | 现状（以代码为准） | 对应文档 |
| --- | --- | --- | --- |
| `database_models.md` | 共 18 个 Django ORM 模型 | 共 21 个业务 ORM 模型（userManageModule 3、questionManageModule 10、assignmentAndClassModule 2、gradingModule 1、BKTModule 5）；`dkt_app/models.py` 中 2 个类为 PyTorch `nn.Module`，不是数据表（重构后：`bktModule` 路径，`dktModule/ml/network.py`；模型数与表名不变） | DOC-00、DOC-02 |
| `database_models.md` | `User` 表名为 `auth_user` | 实际表名 `userManageModule_user`（`AUTH_USER_MODEL = 'userManageModule.User'`，无自定义 `db_table`） | DOC-02 |
| `database_models.md` | `ScoringPoint` 有 `problem` 外键、`ordering = ['problem', 'order']` | 当前无 `problem` 字段，`ordering = ['order']`（迁移 0004 / 0014） | DOC-02 |
| `database_models.md` | `BKTClassAnalytics` 唯一约束为 `(class_identifier, knowledge_point)` | 迁移 0002 起为 `(class_identifier, class_type, knowledge_point)` | DOC-02 |
| `database_models.md` | 未收录 `Assignment.problem`、`Assignment.custom_prompt`、`Submission.choose_answer` 等后续字段 | 这些字段已在模型与迁移中存在 | DOC-02 |
| `database_models.md` | 按旧结构描述 `DKTModel` | 当前为 GRU + `interaction_emb` 结构，且不属于数据表；详见 DOC-07 | DOC-07 |
| `api_structure.md` | 旧路径与旧响应格式（`/user/api/token/`、`/question/wx/...`、`/grading/wx/...` 等） | URL 已规范化：页面路由在 `/<app>/`，JSON 接口统一在 `/api/v1/`；全量现状见 DOC-08 | DOC-08 |
| `project_structure.md` | 旧目录结构与模块说明 | 模块边界、入口与部署脚本以 DOC-01 为准 | DOC-01 |
| `questionManageModule/info.md` | 声称具备“软删除与版本控制” | 题目删除为物理删除（`question_delete` / 批量 delete）；`Problem.is_active` 仅用于上下架，无版本控制 | DOC-04 |
| `BKTModule/README.md` | `/api/bkt/...` 路由、缓存策略、批量异步处理、“替代原有掌握度计算” | 路由现为 `/bkt/` 页面与 `/api/v1/` 接口；所述缓存/批量异步/测试体系不存在；`StudentMastery` 与 BKT 状态并存，不是替代关系 | DOC-06 |
| `dkt_app/BUGFIX_REPORT.md` | 旧 URL 名称 `/dkt/my_mastery/`、`/dkt/student/<id>/mastery/` 等 | 当前为 `/dkt/my-mastery/`、`/dkt/students/<int:student_id>/mastery/`、`/api/v1/students/<int:student_id>/mastery/` | DOC-07 |
| `dkt_app/templates/dkt_app/README.md` | 使用 Chart.js 3.9.1，含平均线、双雷达图、学习建议填充 | 实际模板使用 ECharts 5.4.3，无上述图表元素，`#advice-list` 为空；`student_list` 还使用未传入的 `students` 计数 | DOC-07 |
| `todo.md` | 缓存验收的临时清单 | 已过时（对应事项已完成），本次整理移除 | DOC-00 |
| `docs/PROJECT_MEMORY.md` §2.4 | `User.authorized_subjects`（M2M） | M2M 定义在 `Subject.authorized_students`，用户侧为反向名 `authorized_subjects`（中间表 M2M-06） | DOC-03、DOC-04 |
| `docs/PROJECT_MEMORY.md` §2.2 | “小程序接口统一 `wx_` 前缀” | URL 已规范化为 `/api/v1/` REST 风格，仅部分视图函数名保留 `wx_` | DOC-03、DOC-08 |
| `docs/PROJECT_MEMORY.md` §2.2 | “网页端匿名访问会被 Session 中间件拦到登录页” | 实际没有该自定义中间件，匿名跳转来自 `@login_required` + `LOGIN_URL` 及自定义装饰器 | DOC-03 |
| `docs/PROJECT_MEMORY.md` §2.3 | 批改把图片 URL 拼为 `/grading/submission-image/<id>/`；教师 `custom_prompt` 拼入 prompt | 实际图片 URL 为 `{SERVER_BASE_URL}/api/v1/submissions/<id>/image/`，非公网时自动改用 Base64 回退；`custom_prompt_section` 已构造但未进入最终提示词，实际未生效 | DOC-05 |
| `docs/PROJECT_MEMORY.md` §2.5、R5、R6 | 进程内 `pybloom_live` 布隆过滤器；`data.pop('subject_id')` 污染缓存 | 提交 `5963e1e` 已改为 Redis SET `question:active_ids`（`rebuild_question_index`，无 `rebuild_question_bloom`）；`pop` 已改为字典推导剔除（R6 已修复，有回归测试） | DOC-04 |
| `docs/PROJECT_MEMORY.md` §2.x（题目推荐归属） | 题目推荐归 `recommendation_utils` | 实际选题算法在 `questionManageModule/views.py::wx_question_detail_random`；`recommendation_utils` 只提供掌握度概率推理（重构后：选题在 `questionManageModule/services/random_question_service.py`，推理在 `dktModule/services/recommendation.py`，旧路径保留 shim） | DOC-07 |
| `docs/PROJECT_MEMORY.md` R1 | `requirements.txt` UTF-16 损坏、末行拼接 | 已修复为 UTF-8，且末尾包含 `numpy==2.2.6`、`torch==2.14.1`；但两个历史快照 `requirements_py3.10.txt` / `requirements_py3.8.txt` 仍缺这两项，`README.md` 的“缺 torch / numpy”说明也已过期 | DOC-01 |
| `docs/PROJECT_MEMORY.md` R2 | `settings.py` distutils 与 `gradingModule/views.py` audioop 无用导入 | 部分修复：`gradingModule/views.py` 的 `audioop` 已移除，`settings.py` 的 `distutils.cygwinccompiler` 导入仍在（重构后：`settings.py` 已移除该 `distutils` 导入，R2 已修复） | DOC-01、DOC-03 |
| `docs/PROJECT_MEMORY.md` R3 | `config.py` 明文、`SECRET_KEY` 硬编码、`DEBUG=True` | 部分缓解：已有 `config.example.py`，`SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` 可经环境变量配置；`config.py` 仍是明文，`ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` 仍含公网地址与通配子域 | DOC-01 |
| `docs/PROJECT_MEMORY.md` R4 | 三个 requirements 都没有 torch / numpy | 部分过期：仅 `requirements.txt` 已声明 `numpy==2.2.6`、`torch==2.14.1`；两个历史快照仍缺；`torch.load` 的 `weights_only` 兼容问题代码未显式处理 | DOC-01、DOC-07 |
| `docs/PROJECT_MEMORY.md` R7 | Base64 回退已实现但未启用 | 现已自动启用：`gradingModule/tasks.py::build_image_payload` 根据服务端可达性选择 URL 或 Base64 | DOC-05 |
| `docs/PROJECT_MEMORY.md` R8 | `questionManageModule`、`BKTModule` 零测试 | 部分缓解：根 `tests/` 已有 4 个测试模块（28 个测试）覆盖缓存退化、详情契约、越权、迁移等；`questionManageModule`、`BKTModule` 包内仍无测试，批改状态机与 BKT 更新无回归测试（重构后：`tests/` 共 7 个模块 57 个方法，新增命名/架构/装饰器守护；`userManageModule/tests.py` 16 个；上述业务模块仍无行为回归测试） | DOC-01 |
| `docs/PROJECT_MEMORY.md` R9 | 日志仅 console handler | 已增加 `RotatingFileHandler`；Windows Celery `--pool=solo` 等其余约束仍成立 | DOC-01 |
| `docs/PROJECT_MEMORY.md` R10 | URL 四套命名体系待规范化 | 已落地：当前业务路由 96 条（页面 54 + `/api/v1/` 42），0 处 `key=value` 路径参数、0 处缺尾斜杠、每个 App 有 `app_name`；由 `tests/test_url_convention.py` 守护 | DOC-01、DOC-08 |
| `docs/PROJECT_MEMORY.md` 附：文档索引 | 指向根目录三份旧文档与模块 README | 本次整理中旧文档已移除，索引改为 `docs/design/` | DOC-00、README |
| `docs/URL_SPEC.md` 顶部状态 | “状态：待执行” | 已实施（2026-10-31 分支 `refactor/url-normalization`，见该文档第 9 节）；其审计的 101 条与现状 96 条存在差异，且第 9 节记录的 89 条也少于现状（新增 7 条），以 DOC-08 为准 | DOC-08 |
| `docs/URL_SPEC.md` / `README.md` 依赖说明 | `pybloom-live`、`gunicorn` 未声明等描述混杂 | `requirements.txt` 已不含 `pybloom-live`，未声明 `gunicorn`；`deploy.py::REQUIRED_MODULES` 仍检查 `pybloom_live`，新环境自检会误报（重构后：`deploy.py` 已移除 `pybloom_live` 检查并改查 `numpy`/`torch`；README 已同步） | DOC-01、DOC-04 |

## 3. 代码中新发现的问题与风险

> 以下条目均为静态核查结论，已分别写入对应卷的“约束与已知问题”小节；此处汇总便于重构排期。严重程度为文档整理时的建议标注，并非正式缺陷评级。

### 3.1 架构与配置（DOC-01）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | `deploy.py` 的 `REQUIRED_MODULES` 仍要求 `pybloom_live`，而代码与 `requirements.txt` 已弃用该包 | `deploy.py::REQUIRED_MODULES`；新环境 `deploy.py check` 会误报缺依赖（重构后：已移除 `pybloom_live` 检查，改为包含 `numpy`/`torch`，该问题已修复） |
| 中 | `gunicorn` 未在 `requirements.txt` 声明 | `deploy.py prod` 运行时才检查，新环境可能失败 |
| 中 | `requirements_py3.10.txt` / `requirements_py3.8.txt` 与 `requirements.txt` 不一致 | 历史快照缺 `numpy` / `torch`；README 与启动脚本说明仍未同步 |
| 中 | 无鉴权端点较多 | `/api/v1/submissions/<id>/image/`、`/api/v1/learning-events/`、`/bkt/learning-events/`、`/api/v1/students/<id>/mastery/`、`dkt_app` 的 `get_student_mastery_view` 均无认证装饰器（详见 DOC-03、DOC-05、DOC-07、DOC-08）（重构后：路径改为 `dktModule/views/api.py`、`bktModule/views/{pages,api}.py`、`gradingModule/views/media.py`，无鉴权行为未变） |
| 中 | 批改任务幂等保护缺失 | 重批 / 批次重批 / Celery 重投会重复写 `LearningTrace`、重复更新 BKT 状态（DOC-05、DOC-06） |
| 中 | `admin_required` 在 5 个文件中重复定义，跳转行为不一致 | 建议收敛为公共装饰器（重构后：已收敛至 `userManageModule/decorators.py`，参数 `on_denied`/`preserve_next`/`log_denial` 保持各模块既有行为，`tests/test_decorators.py`/`test_architecture.py` 守护） |
| 低 | Celery app 在 `IntelligentHomeworkGradingSystem/celery.py` 与 `__init__.py` 重复创建 | 可能产生双实例告警（重构后：`__init__.py` 仅 `from .celery import app as celery_app`，不再重复创建） |
| 低 | 项目 `views.py` 导入时调用 `logging.basicConfig`，与 `settings.py` 的轮转日志配置双写 | 日志输出重复（重构后：`basicConfig` 已删除） |
| 低 | `gradingModule/skill.py` 与 `skills.py` 内容重复；`BKTModule/migration_models.py` 为未导入的死代码 | 清理重复与死代码（重构后：`skill.py`、`migration_models.py`（现 `bktModule/migration_models.py`）均已删除，`skills.py` 保留为 `services/ai/prompts.py` 的 shim） |
| 低 | `BKTModule` 迁移 0002 头注由 Django 6.0.6 生成，项目锁定 4.2.21 | 仅注记不一致，迁移已入库需保留 |
| 待定 | 时间契约：部分 JSON 直接把 aware UTC 时间 `strftime`，`LANGUAGE_CODE = 'en-us'` | 是否统一转为 `Asia/Shanghai` 需在重构时定口径 |

### 3.2 用户、班级与认证（DOC-03）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | `wx_user_edit` / `wx_user_list` 无归属校验，且 `wx_user_edit` 可直接写 `attribute` | 小程序端可越权查看/修改他人资料，甚至提权到 `user_attribute=4` |
| 高 | `user_add` 可创建 `user_attribute=4` 的超级管理员 | 管理员可自建超管，缺少上限校验 |
| 中 | `role=0` 用户可绕过科目过滤 | 课程权限边界按 `user_attribute==1` 判断，未定义角色需补齐 |
| 中 | 微信登录仅按 `openid` `get_or_create`，未校验 `is_active`，无绑定既有账号流程 | 新用户默认 `user_attribute=0`，后续需人工赋角色 |
| 中 | 教师注册先 `create_user` 再单独置 `is_active=False`，非原子 | 中途失败会留下激活账号 |
| 中 | `approve_teacher` / `reject_teacher` / `user_delete` 允许 GET 触发 | 缺少方法限制与自我保护（`user_delete`） |
| 中 | `SIMPLE_JWT` 的 `BLACKLIST_AFTER_ROTATION=True` 但未安装 `token_blacklist` 应用 | 配置不生效，Refresh Token 轮换后旧 token 不会被拉黑 |
| 低 | `student_homework` 页面向已登录用户 HTML 注入现场签发的 JWT；登录 `next` 存在开放重定向风险 | 安全加固项 |
| 低 | `class_add_teacher` 按 `(class_obj, teacher)` 判重，与模型 `unique_together = (class_obj, teacher, subject)` 不一致 | 同一教师不同科目再次添加可能被误判 |

### 3.3 题库与缓存（DOC-04）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | 缓存失效 / 活跃题目索引重建存在遗漏 | 导入审核、`import_questions`、`push_assignment` 未调用 `rebuild_question_index()`；`update_assignment` 修改题目后未清题目详情缓存 |
| 高 | 题目删除为物理删除，`Submission.problem` 为 `CASCADE` | 删题会级联删除历史提交及 `AssignmentStatus`，破坏学情数据；`Assignment.problem` 为 `PROTECT`，未捕获 `ProtectedError` 会 500 |
| 中 | 单飞锁释放逻辑可能删掉他人锁 | 未抢到锁或超时后，`finally` 仍无条件删除锁键 |
| 中 | `content_data` 全链路未落库 | 创建/更新题目的 JSON 结构化内容未被保存 |
| 中 | `question_update` 忽略 `is_active` 与 `content_data`；JSON 解析失败在 `atomic` 内直接 `return` 导致部分提交 | 事务与字段处理均需修正 |
| 中 | `question_create` 模板缺 `points`、知识点、标签输入，导致创建后 `points=0` | 影响批改得分率与掌握度计算 |
| 中 | 两套导入 JSON 结构不一致（管理命令 vs Web 模板）；导入审核写死 `estimated_time=10` | 导入链路需统一模型 |
| 中 | `ProblemType` 自动生成 `code` 截断到 50 字符与字段 `max_length=20` 冲突 | 长名称会触发数据库错误 |
| 待定 | 题目详情接口向学生返回 `answer` / `analysis` 字段 | 是否属于泄题需确认预期 |
| 待定 | `StudentMastery` 无上限裁剪（可能超过 5.0）；未作答/缺答案分支提前返回，跳过掌握度与 BKT 更新；重复提交是否计入 | 口径待定 |
| 待定 | `ScoringPoint`、`ProblemAttachment`、`Problem.got_points`、知识点 `parent/children` 等是否有保留价值 | 重构清理候选 |

### 3.4 作业与批改（DOC-05）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | `student_assignments` 取 `AssignmentStatus` 未按当前学生过滤 | 同班学生可看到其他学生的状态与分数 |
| 高 | `serve_submission_image` 无任何鉴权 | 与 URL 注释中的权限校验相反；图片 URL 又被拼给 VLM，需设计可公网访问且可鉴权的方案（如签名 URL / 临时令牌） |
| 高 | `push_assignment` / `batch_push_assignments` 未校验教师角色 | 任意登录用户可发布作业 |
| 中 | 发布/批量发布接口不处理 `attachment`，且没有创建 `problem=None` 传统作业的入口 | 模型支持但入口缺失 |
| 中 | 提交缺少 deadline、班级归属、科目、题目归属校验；`userId` 不可信（按登录态取值除外需核实） | 提交接口需补校验 |
| 中 | `@transaction.atomic` 被视图内部 `try/except` 捕获后返回 `Response`，导致部分提交 | 事务边界失效 |
| 中 | 重批 / 批量重批无幂等保护、不清 `feedback`；掌握度重算不叠加（正确），但 BKT 重复写轨迹并累加状态 | 见 DOC-05、DOC-06 |
| 中 | `submission_detail.html` 引用模型中不存在的字段；`serializers.py` 字段过期且未被引用 | 模板与序列化器清理（重构后：`gradingModule/serializers.py` 与 `assignmentAndClassModule/serializers.py` 已删除；模板字段问题未改） |
| 中 | AI 分数与掌握度 `ratio` 未做范围校验；`Submission.status` 从不写入 `COMPILE_ERROR` | 失败统一落 `RUNTIME_ERROR` |
| 待定 | `custom_prompt` 未进入最终 VLM 请求（`custom_prompt_section` 构造后被注释/未使用） | 是回归还是有意停用需确认 |
| 待定 | deadline 是否应由服务端强制；AI 分数是否裁剪到 `[0, points]`；选择题未作答早退是否预期 | 业务规则待定 |

### 3.5 BKT（DOC-06）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | `BKTService.process_learning_event` 不按 `submission_id` 去重，`LearningTrace` 无唯一约束 | 重批 / 批量重批 / Celery 重投会重复写轨迹并重复累加 `BKTStudentState` 计数 |
| 中 | 班级分析 `GRADE` 分支聚合全系统学生且忽略 `class_identifier`；两处视图查询只过滤 `class_identifier` 未带 `class_type` | 引入 `GRADE` 记录后会串数据，目前无调用方 |
| 中 | `student_count` 写班级总人数，而不是该知识点有状态的学生数 `n`；`proficiency_rate` 用 `> 0.8` 而画像分级用 `>= 0.8` | 口径不一致 |
| 中 | `initialize_student_state` 每次事件全量重放历史（O(n)）；`train_parameters_from_history` 无事务，单知识点异常即中断，且无满足条件时仍写 `SUCCESS` / 0 条记录 | 性能与事务问题 |
| 低 | 答对分支分母为 0 的兜底分支会把 `p_T` 应用两次；遗忘衰减按事件次数而非时间（注释与实现不符）；`estimate_parameters` 为正确率启发式而非 EM | 算法实现细节，重构时明确 |
| 低 | `LearningTrace.attempt_time` 为 `auto_now_add=True`，`migrate_existing_submissions` 传入的 `submitted_time` 会被覆盖；该函数重复执行会产生重复轨迹 | 数据迁移脚本问题 |
| 低 | `BKTModule/migration_models.py` 与 `models.py` 重复定义 `MigrationHistory`（同表 `bkt_migration_history`），前者未被注册 | 若被 import 会重复注册模型；建议删除或重导出（重构后：`bktModule/migration_models.py` 已删除，现仅 `models.py` 定义） |

### 3.6 DKT 与题目推荐（DOC-07）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 高 | 推理侧 `knowledge_code` 按 0 起始下标 +1 构造，而训练与 `get_student_predictions` 按 0 起始消费 | 存在 1 位偏移且最后一个知识点被丢弃 |
| 高 | `get_student_mastery_view` 无认证 / 权限装饰器，JSON 接口匿名可达任意学生；异常统一 500 并回显异常文本 | 数据泄露与错误信息泄露 |
| 中 | `_load_dkt_model` 使用 `torch.load` 无 `map_location`、无 `weights_only` 参数；权重、映射缓存无失效机制；每次用 `Data_Loader` 取维度开销大 | 兼容性与性能问题 |
| 中 | `Data_Loader` 读取全部 `Submission`，不按 `status`、`Problem.is_active`、科目过滤；二值化阈值 0.6 为字面量 | 训练数据口径问题 |
| 中 | 模型缺失 / 维度不匹配时降级返回默认掌握度或随机推荐 | 需统一降级语义与监控 |
| 低 | `create_test_data` 未提供非空外键 `subject` / `problem_type` 且未设 `points`（静态核查推断） | 生成数据可能不完整 |
| 低 | `torch==2.14.1` 版本可用性、torch 2.6+ 默认 `weights_only=True` 对旧权重的影响未实际运行验证 | 存疑 |

### 3.7 接口与测试（DOC-08）

| 级别 | 问题 | 位置 / 说明 |
| --- | --- | --- |
| 中 | `/api/v1/users/` 实为 Session 管理员 HTML 表单 `user_add`；`/api/v1/students/search/`、`/api/v1/subjects/`、`/api/v1/problem-types/` 为 Session-only | 与 `/api/v1/` 全部为 JSON 接口的直觉不符，需在重构时统一 |
| 中 | `classes/<str:class_id>/analytics/` 使用 `str` 转换器但按整型主键查询 | 传入非数字字符串会 500 |
| 低 | `.github/workflows/url-ci.yml` 注释写“6 条路由规范断言”，`tests/test_url_convention.py` 实际 8 个测试方法 | 注释过期（重构后：旧 `.github/workflows/url-ci.yml` 已删除，统一 CI 为 `.github/workflows/ci.yml`，取消 paths 过滤并改为先 `compileall` 再全量 `python manage.py test --noinput -v 2`，旧“6 条”注释已移除） |
| 低 | 响应格式不统一（DRF token、`{success,...}`、`{data}`、裸对象/数组、`{results}`、`{error}`、纯文本、二进制、HTML/302 并存） | 重构时应确定统一响应信封 |

## 4. 待确认的决策点

以下问题无法仅凭代码判定“对/错”，需要项目负责人在重构前定口径：

1. 题目详情接口是否应继续向学生返回 `answer` / `analysis`。
2. 题目删除是保留物理删除 + `Submission` `CASCADE`，还是改为软删除 / 保留历史学情。
3. `ScoringPoint`、`ProblemAttachment`、`Problem.got_points`、知识点 `parent/children` 是否继续保留。
4. `StudentMastery` 是否裁剪到 5.0；重复提交、未作答是否计入掌握度与 BKT。
5. 管理命令与 Web 模板两套题目导入 JSON 结构是否统一。
6. `custom_prompt` 未生效是回归缺陷还是有意停用。
7. 图片接口如何在“VLM 可公网拉取”与“访问鉴权”之间取舍（签名 URL、临时令牌、Base64）。
8. deadline 是否由服务端强制；AI 分数是否强制裁剪到 `[0, problem.points]`；选择题未作答早退跳过掌握度/BKT 是否符合预期。
9. 对外 JSON 时间字段统一输出 UTC 还是 `Asia/Shanghai`。
10. 风险台账 `R4` / `R8` / `R9` 属“部分修复”，DOC-00 只定义了“仍成立 / 已修复 / 已过期”三态，是否允许补充“部分修复”标签。

## 5. 校对结论

- 八卷文档均按 DOC-00 的统一骨架完成，文档头、10 节标题、TBL 引用、Mermaid 图与相对链接已统一校验；表名注册表（DOC-00 第 5 节）与 DOC-02 的 21 个 `### TBL-xxx` 标题一一对应。
- 已修复 DOC-07、DOC-08 在并行写作阶段产生的相对路径层级偏差，以及 DOC-00 / README / DOC-04 中沿用旧缓存描述（布隆过滤器、`pybloom-live`）的表述。
- 旧文档已按 [DOC-00 第 10 节](./00-document-standard.md) 清理，`docs/PROJECT_MEMORY.md` 与 `docs/URL_SPEC.md` 保留为背景资料并补充了现状指引。
