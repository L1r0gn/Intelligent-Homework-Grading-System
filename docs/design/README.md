# 智能作业批改系统 · 设计文档（重构基线 v1.0）

| 项 | 内容 |
| --- | --- |
| 基线分支 | `fix/grading-status-consistency` |
| 基线提交 | `d315997` |
| 文档规范 | [DOC-00 设计文档规范](./00-document-standard.md) |
| 状态 | 定稿（v1.0 重构基线） |

## 1. 这是什么

本目录是智能作业批改系统（Intelligent Homework Grading System，IHGS）的**现状设计基线（as-built）**，覆盖系统架构、数据表字典、各业务模块、知识追踪算法与全量接口清单，作为接下来重构的唯一权威参考。

- 文档描述以当前分支代码为准；代码与文档不一致时以代码为准，并记录在 `99-doc-code-diff.md`。
- URL 规范化规划与实施记录见 `docs/URL_SPEC.md`（当前路由以代码为准，已基本按该规划落地）；未落地规划不混入现状正文。
- 旧文档清理清单见 [DOC-00 第 10 节](./00-document-standard.md)。
- 模块化重构后的目标结构、命名规范、目录改名映射与兼容 shim 见 [DOC-10](./10-modularization.md)。

## 2. 文档地图

| 编号 | 文档 | 主题 | 产出分支 |
| --- | --- | --- | --- |
| DOC-00 | [00-document-standard.md](./00-document-standard.md) | 文档规范、编号规则、数据表注册表、术语表 | `docs/design`（基准） |
| DOC-01 | [01-architecture.md](./01-architecture.md) | 系统架构、模块划分、技术栈、部署拓扑、横切约定 | `docs/vol-01-architecture` |
| DOC-02 | [02-data-model.md](./02-data-model.md) | 21 张业务表数据字典、ER 图、索引约束、枚举、迁移说明 | `docs/vol-02-data-model` |
| DOC-03 | [03-user-and-auth.md](./03-user-and-auth.md) | 用户、班级、角色权限、Session 与 JWT 认证、微信登录 | `docs/vol-03-user-and-auth` |
| DOC-04 | [04-question-bank.md](./04-question-bank.md) | 题库、知识点树、批量导入、题目详情缓存 | `docs/vol-04-question-bank` |
| DOC-05 | [05-assignment-and-grading.md](./05-assignment-and-grading.md) | 作业发布、学生作业状态、提交与 Celery + VLM 批改链路 | `docs/vol-05-assignment-and-grading` |
| DOC-06 | [06-bkt.md](./06-bkt.md) | 贝叶斯知识追踪：参数、状态更新、学习轨迹、班级分析 | `docs/vol-06-bkt` |
| DOC-07 | [07-dkt-and-recommendation.md](./07-dkt-and-recommendation.md) | GRU 深度知识追踪：网络结构、训练、推理、题目推荐 | `docs/vol-07-dkt-and-recommendation` |
| DOC-08 | [08-api-spec.md](./08-api-spec.md) | 接口约定、认证、响应与错误、全量路由清单 | `docs/vol-08-api-spec` |
| DOC-10 | [10-modularization.md](./10-modularization.md) | 模块化重构：目标结构、命名规范、目录改名映射、共享内核与兼容 shim | 重构分支 |
| 附录 | `99-doc-code-diff.md` | 文档与代码差异清单（交叉校对记录） | `docs/design` |
| CI/CD | [CI.md](../CI.md) | CI 工作流结构、本地等价命令、模块 tests.py 约定、守护测试与发布流程 | 维护文档 |

## 3. 建议阅读顺序

- 新人 / 接手维护：本 README → DOC-00 → DOC-01 → DOC-02 → DOC-03 ~ DOC-07 → DOC-08。
- 重构 / 改表：DOC-00 第 5 节数据表注册表 → DOC-02 数据字典 → 对应模块卷。
- 查接口看 DOC-08；查缓存看 DOC-04；查批改链路看 DOC-05；查算法看 DOC-06、DOC-07。

## 4. 数据表速查

| 范围 | 表 | 归属文档 |
| --- | --- | --- |
| TBL-001 ~ TBL-003 | 用户、班级、任课教师（`userManageModule`） | DOC-03 |
| TBL-004 ~ TBL-013 | 题库与掌握度（`questionManageModule`） | DOC-04 |
| TBL-014 ~ TBL-016 | 作业、学生作业状态、提交（`assignmentAndClassModule`、`gradingModule`） | DOC-05 |
| TBL-017 ~ TBL-021 | BKT 参数、学习轨迹、状态、班级分析、迁移历史（`bktModule`，AppConfig `label` 保留 `BKTModule`） | DOC-06 |
| 附录 | Django 内置表与 M2M 中间表 | DOC-02 附录、DOC-00 5.2 节 |

完整注册表（模型类、实际表名、中文名）见 [DOC-00 第 5 节](./00-document-standard.md)。

## 5. 目录约定

- `docs/design/`：本套设计文档，规范见 DOC-00。
- `docs/PROJECT_MEMORY.md`：项目负责人备忘（背景、风险 R1–R10、待办），保留并继续维护。
- `docs/URL_SPEC.md`：URL 规范化规划与实施记录，保留作为重构参考。
- `docs/CI.md`：CI/CD 工作流结构、本地等价命令、各模块 `tests.py` 约定与发布流程。

## 6. 维护规则

- 改代码必须同步更新对应文档卷；字段、表、路由、状态机、缓存键、阈值变更视为文档变更的一部分。
- 数据表以 DOC-00 第 5 节注册表为准，DOC-02 为字段级权威文档。
- 交叉校对中发现的不一致与待核实项统一记入 `99-doc-code-diff.md`。
