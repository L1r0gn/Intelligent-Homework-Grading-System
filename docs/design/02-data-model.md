# DOC-02 数据模型与数据字典

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-02 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

> 说明：本卷字段表中的 MySQL 类型按 Django MySQL 后端映射推导，权威以模型与迁移为准；「可空」表示数据库列是否允许 `NULL`，「默认值」表示 Django 模型层默认值（未显式设置时，可空字段视为 `NULL`，字符/文本字段在 Django 模型层为字符串）。

## 1. 目的与范围

本卷是智能作业批改系统（IHGS）数据层现状的权威数据字典，面向重构、评审、排障与交接，逐表描述字段、约束、索引、关系、枚举与迁移事实。代码与文档不一致时以代码为准，并记入差异清单。

包含：

- DOC-00 第 5.1 节注册表冻结的 21 张业务表（TBL-001 ~ TBL-021）的字段级字典与模型规则；
- 全局 ER 关系总览、各模块关系说明与迁移说明；
- 自动生成的 M2M 中间表（M2M-01 ~ M2M-06）、Django 内置表清单与差异注意点。

不包含：

- 接口清单与请求/响应格式（见 [DOC-08](./08-api-spec.md)）；
- 各模块业务流程与算法细节（见 DOC-01、DOC-03 ~ DOC-07）；
- 未落地的数据库演进规划；DKT 神经网络结构见 [DOC-07](./07-dkt-and-recommendation.md)。

## 2. 术语与缩写

通用术语见 [DOC-00](./00-document-standard.md) 第 6 节，本篇仅列数据字典相关术语。

| 术语 | 说明 |
| --- | --- |
| TBL-xxx | 业务表注册编号，TBL-001 ~ TBL-021，冻结 |
| M2M-xx | Django 自动生成的 ManyToMany 中间表编号，M2M-01 ~ M2M-06 |
| 实际表名 | 数据库中的物理表名；显式 `db_table` 优先，否则为 `<app_label>_<模型类名小写>` |
| Meta 选项 | Django 模型 `Meta` 中的 `db_table`、`ordering`、`verbose_name`、`constraints`、`unique_together`、`indexes` 等声明 |
| `auto_now_add` / `auto_now` | Django 时间字段行为：前者仅创建时写入，后者每次 `save()` 更新；两者都会覆盖调用方传入值 |
| `on_delete` | 外键删除策略：`CASCADE` 级联删除、`PROTECT` 阻止删除、`SET_NULL` 置空（要求列可空） |
| `related_name` | 反向查询名；未设置时 Django 使用 `<model>_set` |
| BigAutoField | `settings.DEFAULT_AUTO_FIELD` 指定的默认主键类型，映射 MySQL `bigint AUTO_INCREMENT` |
| 软删除 | `Problem.is_active=False` 表示下架，不物理删除 |
| 状态归一化 | 把历史 `Submission.status` 取值映射到现行 5 个批改流程状态的规则与迁移 |
| BKT | 贝叶斯知识追踪（Bayesian Knowledge Tracing），对应 TBL-017 ~ TBL-021 |

## 3. 概述

### 3.1 职责与边界

本卷负责回答「数据库里有哪些表、每列是什么、约束与关系如何、枚举与历史遗留是什么」。模块行为、接口鉴权与算法实现不在本卷展开，仅引用对应文档卷。

### 3.2 数据库与全局配置

- 数据库后端：`IntelligentHomeworkGradingSystem/settings.py` 的 `DATABASES['default']`，`ENGINE='django.db.backends.mysql'`，`NAME='ihgs'`，字符集 `utf8mb4`，驱动通过 PyMySQL `install_as_MySQLdb()` 伪装；密码来自被忽略的 `config.py`（配置项名 `DATABASES_PASSWORD`），本卷不记录任何凭据。
- `AUTH_USER_MODEL = 'userManageModule.User'`，用户表为 `userManageModule_user`。
- `DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'`，所有模型主键为 `BigAutoField`。
- `TIME_ZONE = 'Asia/Shanghai'`、`USE_TZ = True`：数据库内时间按 UTC 存储，展示层转换。
- `INSTALLED_APPS` 含 6 个业务 App：`userManageModule`、`questionManageModule`、`gradingModule`、`assignmentAndClassModule`、`bktModule`、`dktModule`，以及 Django 内置 `admin`、`auth`、`contenttypes`、`sessions`、`messages`、`staticfiles`。其中 `bktModule` 的 AppConfig `label` 保留历史值 `BKTModule`（历史迁移与 `django_migrations` 使用），见 [DOC-10](./10-modularization.md)。
- 6 个业务 App 中，`dktModule` 不含 Django ORM 模型（`dktModule/models.py` 的两个类均为 `torch.nn.Module`），因此不产生业务表与迁移。

### 3.3 表清单总览

| App | 业务表 | 数量 | 说明 |
| --- | --- | --- | --- |
| `userManageModule` | TBL-001 ~ TBL-003 | 3 | 用户（`AUTH_USER_MODEL`）、班级、班级任课教师；另有 3 张 M2M 中间表（M2M-01 ~ M2M-03） |
| `questionManageModule` | TBL-004 ~ TBL-013 | 10 | 科目、知识点、题型、标签、题目内容、答案、得分点、附件、题目、学生掌握度；另有 3 张 M2M 中间表（M2M-04 ~ M2M-06） |
| `assignmentAndClassModule` | TBL-014 ~ TBL-015 | 2 | 作业、学生作业状态 |
| `gradingModule` | TBL-016 | 1 | 做题提交 |
| `bktModule`（AppConfig `label` 保留 `BKTModule`） | TBL-017 ~ TBL-021 | 5 | BKT 参数、学习轨迹、学生状态、班级分析、迁移历史 |
| `dktModule` | 无 | 0 | PyTorch 神经网络模型，不是数据表，见 DOC-07 |
| 合计 | TBL-001 ~ TBL-021 | 21 | 不含 6 张 M2M 中间表与 7 张 Django 内置表 |

### 3.4 表名与字段类型推导约定

- 显式设置 `db_table` 的表：`className`（`userManageModule_classname`）、`BKTKnowledgeModel`（`bkt_knowledge_model`）、`LearningTrace`（`bkt_learning_trace`）、`BKTStudentState`（`bkt_student_state`）、`BKTClassAnalytics`（`bkt_class_analytics`）、`MigrationHistory`（`bkt_migration_history`）。
- 其余模型未设置 `db_table`，按 `<app_label>_<模型类名小写>` 生成：如 `User` → `userManageModule_user`，`Submission` → `gradingModule_submission`。
- 未显式指定 `primary_key` 的模型均使用默认 `BigAutoField` 主键 `id`（`bigint AUTO_INCREMENT`）。
- 外键列名为 `<字段名>_id`，列类型跟随目标主键类型（本项目均为 `bigint`）；Django 默认在外键列上建索引；`OneToOneField` 额外建唯一索引。
- M2M 字段不在物理表中生成列，而是单独生成中间表（见附录 A）。

字段表使用的 Django 字段类型与 MySQL 类型映射（Django MySQL 后端推导）：

| Django 字段类型 | MySQL 类型 | 说明 |
| --- | --- | --- |
| `BigAutoField` | `bigint AUTO_INCREMENT` | 自增主键 |
| `BigIntegerField` | `bigint` | |
| `SmallIntegerField` | `smallint` | |
| `PositiveSmallIntegerField` | `smallint unsigned` | |
| `PositiveIntegerField` | `int unsigned` | |
| `BooleanField` | `tinyint(1)` | Django MySQL 后端写作 `bool`，MySQL 中为 `tinyint(1)` |
| `CharField` / `URLField` / `EmailField` / `FileField` / `ImageField` | `varchar(max_length)` | `URLField` 默认 `max_length=200`，`EmailField` 默认 254，`FileField` / `ImageField` 默认 100 |
| `TextField` | `longtext` | |
| `JSONField` | `json` | MySQL 5.7+ 原生 JSON |
| `FloatField` | `double` | Django 映射为 `double precision`，MySQL 等价 `double` |
| `DateTimeField` | `datetime(6)` | 微秒精度 |
| `ForeignKey` / `OneToOneField` | `bigint` | 跟随目标主键类型；`OneToOneField` 带唯一约束 |

## 4. 详细设计

### 4.1 全局关系总览

下图给出 21 张业务表的全局 ER 关系与基数（`||` 一、`|o` 零或一、`o{` 零或多、`}o` 零或多）。关系标签为持有外键的字段名与 `on_delete` 策略；M2M 关系标注中间表编号。

```mermaid
erDiagram
    User ||--o{ className : "created_by (CASCADE)"
    User |o--o{ className : "homeroom_teacher (SET_NULL)"
    User }o--o{ className : "class_in (M2M-01)"
    className ||--o{ ClassTeacher : "class_obj (CASCADE)"
    User ||--o{ ClassTeacher : "teacher (CASCADE)"
    Subject ||--o{ KnowledgePoint : "subject (CASCADE)"
    KnowledgePoint |o--o{ KnowledgePoint : "parent (SET_NULL)"
    User }o--o{ Subject : "authorized_students (M2M-06)"
    ProblemType ||--o{ Problem : "problem_type (PROTECT)"
    Subject ||--o{ Problem : "subject (PROTECT)"
    User |o--o{ Problem : "creator (PROTECT, NULL)"
    ProblemContent |o--o{ Problem : "content (SET_NULL)"
    Answer |o--o{ Problem : "answer (SET_NULL)"
    ScoringPoint |o--o{ Problem : "scoringPoint (SET_NULL)"
    ProblemAttachment |o--o{ Problem : "attachment (SET_NULL)"
    Problem }o--o{ ProblemTag : "tags (M2M-04)"
    Problem }o--o{ KnowledgePoint : "knowledge_points (M2M-05)"
    User ||--o{ StudentMastery : "student (CASCADE)"
    KnowledgePoint ||--o{ StudentMastery : "knowledge_point (CASCADE)"
    User ||--o{ Assignment : "teacher (CASCADE)"
    className ||--o{ Assignment : "target_class (CASCADE)"
    Problem |o--o{ Assignment : "problem (PROTECT, NULL)"
    Assignment ||--o{ AssignmentStatus : "assignment (CASCADE)"
    User ||--o{ AssignmentStatus : "student (CASCADE)"
    Submission |o--o{ AssignmentStatus : "submission (CASCADE, NULL)"
    Problem ||--o{ Submission : "problem (CASCADE)"
    User ||--o{ Submission : "student (CASCADE)"
    KnowledgePoint ||--o| BKTKnowledgeModel : "knowledge_point (OneToOne, CASCADE)"
    User ||--o{ LearningTrace : "student (CASCADE)"
    KnowledgePoint ||--o{ LearningTrace : "knowledge_point (CASCADE)"
    User ||--o{ BKTStudentState : "student (CASCADE)"
    KnowledgePoint ||--o{ BKTStudentState : "knowledge_point (CASCADE)"
    KnowledgePoint ||--o{ BKTClassAnalytics : "knowledge_point (CASCADE)"
    ProblemType {
        bigint id PK
    }
    MigrationHistory {
        bigint id PK
    }
```

读图注意：

- `ProblemContent`、`Answer`、`ScoringPoint`、`ProblemAttachment` 与 `Problem` 的关系方向为 `Problem` 持有指向它们的可空外键（`SET_NULL`），因此同一条内容/答案/得分点/附件可以被多个 `Problem` 引用，删除 `Problem` 不会删除这些记录。
- `AssignmentStatus.submission` 与 `AssignmentStatus.student`、`BKT` 各表的 `student` 等外键均指向 `User`；`User` 还通过 M2M-02、M2M-03 连接 Django 内置 `auth_group`、`auth_permission`（见附录 B）。
- `LearningTrace.submission_id` 是普通整数列，不是外键，图中未画关系线；`BKTClassAnalytics.class_identifier` 是自由文本，不指向 `className`；`ClassTeacher.subject` 是文本字段，不指向 `Subject`。
- `ProblemType` 与 `MigrationHistory` 没有外键关联，作为独立实体列出。

### 4.2 模块关系说明

#### 4.2.1 用户与班级（TBL-001 ~ TBL-003，M2M-01 ~ M2M-03）

- `User` 继承 `AbstractUser`，除 Django 认证字段外扩展了 `uid`、`phone`、`gender`、`user_attribute` 与微信相关字段。`User.class_in` 与 `className` 为多对多（M2M-01），反向名为 `className.members`，只存放成员关系，不表示班主任或创建者。
- `className.created_by` 指向 `User`，`on_delete=CASCADE`，反向 `created_classes`：创建者被删除时班级一并删除。
- `className.homeroom_teacher` 指向 `User`，`on_delete=SET_NULL`，可空，反向 `homeroom_classes`；`limit_choices_to={'user_attribute': 2}` 仅用于表单/Admin 候选过滤，不是数据库约束。
- `ClassTeacher` 是班级与任课教师的关联表：`class_obj` → `className`（`CASCADE`，反向 `teachers`）、`teacher` → `User`（`CASCADE`，反向默认 `classteacher_set`），`subject` 为自由文本，`(class_obj, teacher, subject)` 唯一。
- `User` 的 `groups` / `user_permissions` 来自 `AbstractUser`（PermissionsMixin），对应中间表 M2M-02、M2M-03；项目角色判断不依赖这两张表，而依赖整型 `user_attribute`。

#### 4.2.2 题库（TBL-004 ~ TBL-013，M2M-04 ~ M2M-06）

- `Subject` 是科目根：`Subject.authorized_students` 与 `User` 多对多（M2M-06，反向 `authorized_subjects`），控制学生可见题目范围；`KnowledgePoint.subject` 与 `Problem.subject` 均指向 `Subject`。
- `KnowledgePoint` 通过 `parent` 自引用形成树，删除父节点时子节点的 `parent` 置空（`SET_NULL`）；同一科目下知识点名称没有唯一约束。
- `Problem` 是题库主表：`problem_type` → `ProblemType`（`PROTECT`）、`subject` → `Subject`（`PROTECT`）、`creator` → `User`（`PROTECT`，可空）。题目与 `ProblemContent`、`Answer`、`ScoringPoint`、`ProblemAttachment` 的关系由 `Problem` 持有可空外键（`SET_NULL`）；`Problem.tags` 与 `ProblemTag` 为 M2M-04，`Problem.knowledge_points` 与 `KnowledgePoint` 为 M2M-05（反向 `knowledge_point.problems`）。
- `StudentMastery` 以 `(student, knowledge_point)` 唯一描述一个学生对一个知识点的掌握度，`student` 反向 `mastery_stats`，`knowledge_point` 反向 `student_stats`。
- 关联元数据表 `ProblemContent`、`Answer`、`ScoringPoint`、`ProblemAttachment` 自身没有指向 `Problem` 的外键（迁移 0004 反转了关系方向，0008 移除了 `ProblemContent.problem`），由 `Problem` 侧引用它们。

#### 4.2.3 作业与批改（TBL-014 ~ TBL-016）

- `Assignment` 面向班级：`teacher` → `User`（`CASCADE`）、`target_class` → `className`（`CASCADE`）、`problem` → `Problem`（`PROTECT`，可空，支持仅附件作业）。
- `AssignmentStatus` 是「学生 × 作业」状态行：`assignment` → `Assignment`（`CASCADE`）、`student` → `User`（`CASCADE`）、`submission` → `Submission`（`CASCADE`，可空）。模型自迁移 0007 起没有 `status` 字段，作业批改进度由关联 `Submission.status` 表达；「未提交」使用类常量 `AssignmentStatus.NOT_SUBMITTED`。`(assignment, student)` 唯一约束名 `uniq_assignmentstatus_assignment_student`。
- `Submission` 是作答与批改结果载体：`problem` → `Problem`（`CASCADE`，反向 `submissions`）、`student` → `User`（`CASCADE`，反向 `submissions`）；`status` 只表示批改进度，答案对错由 `score_ratio` 与 `CORRECT_RATIO_THRESHOLD=0.6` 派生。

#### 4.2.4 BKT（TBL-017 ~ TBL-021）

- `BKTKnowledgeModel` 与 `KnowledgePoint` 为一对一（`related_name='bkt_model'`），每个知识点最多一条 BKT 参数记录。
- `LearningTrace` 记录学生 × 知识点的每次答题结果，`student`、`knowledge_point` 均 `CASCADE`，反向均为 `learning_traces`；`submission_id` 只是普通整数，无外键约束。
- `BKTStudentState` 记录学生 × 知识点的实时掌握概率，`(student, knowledge_point)` 唯一；`update_from_outcome` 负责按 BKT 参数更新概率与统计。
- `BKTClassAnalytics` 按 `(class_identifier, class_type, knowledge_point)` 唯一聚合班级/年级统计；`class_identifier` 不指向 `className`，服务层 `class_type='CLASS'` 时按 `className.code` 查找班级，`class_type='GRADE'` 时作为年级标识。
- `MigrationHistory` 独立记录 BKT 数据迁移历史，与任何业务表无外键关系；基线在 `bktModule/models.py` 与 `bktModule/migration_models.py` 各定义一次，映射同一表 `bkt_migration_history`（重构后 `migration_models.py` 已删除，见附录 C）。

#### 4.2.5 dktModule（非数据表）

`dktModule/models.py` 现为兼容 shim，实际 `DKTModel` 与 `DKT` 定义于 `dktModule/ml/network.py`（两个 `torch.nn.Module`，GRU 深度知识追踪网络），不是 Django 模型，不注册表、不产生迁移；模型结构与训练/推理见 [DOC-07](./07-dkt-and-recommendation.md)。

### 4.3 数据字典

以下按 DOC-00 注册表顺序列出 TBL-001 ~ TBL-021。每表包含基本信息、字段表、关系、枚举与业务规则；M2M 字段不在字段表中单列，统一在「关系」与附录 A 说明。字段名前缀/命名保持与代码逐字一致（含驼峰字段名）。

### TBL-001 User

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `User`（继承 `django.contrib.auth.models.AbstractUser`） |
| 所属 App | `userManageModule` |
| 源码 | `userManageModule/models.py` 的 `User` |
| 实际表名 | `userManageModule_user`（`AUTH_USER_MODEL = 'userManageModule.User'`） |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义 `Meta`；继承 `AbstractUser` 的 `verbose_name='user'`、`verbose_name_plural='users'`；`ordering` 未设置；`db_table` 未设置（默认 `userManageModule_user`）；`constraints` 无；`unique_together` 无；`indexes` 无；管理器为 `UserManager` |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `uid` | `CharField(max_length=6, unique=True, null=True, blank=True)` | `varchar(6)` | 是 | `NULL`（`save()` 时生成） | `UNIQUE` | 用户可见 ID；`save()` 中缺失时调用 `generate_unique_uid()`，格式为当前年份后 2 位 + 4 位随机数（1000–9999），循环查重 |
| `phone` | `BigIntegerField(null=True, blank=True, default=13500000000)` | `bigint` | 是 | `13500000000` | 无 | 手机号；默认值为代码占位值，无唯一约束 |
| `gender` | `SmallIntegerField(choices=[(1,'男'),(2,'女')], null=True, blank=True)` | `smallint` | 是 | `NULL` | 无 | 性别；1 男 / 2 女；choices 仅应用层校验 |
| `user_attribute` | `SmallIntegerField(choices=[(0,'未定义'),(1,'学生'),(2,'老师'),(3,'管理员'),(4,'超级管理员')], default=0)` | `smallint` | 否 | `0` | 无 | 用户角色；0 未定义 / 1 学生 / 2 老师 / 3 管理员 / 4 超级管理员；权限判断依据，见 DOC-03 |
| `openid` | `CharField(max_length=64, unique=True, null=True, blank=True)` | `varchar(64)` | 是 | `NULL` | `UNIQUE` | 微信 OpenID；未绑定微信时为空 |
| `unionid` | `CharField(max_length=64, null=True, blank=True)` | `varchar(64)` | 是 | `NULL` | 无 | 微信 UnionID |
| `wx_nickName` | `CharField(max_length=128, null=True, blank=True)` | `varchar(128)` | 是 | `NULL` | 无 | 微信昵称；字段名保留驼峰 |
| `wx_avatar` | `URLField(null=True, blank=True)` | `varchar(200)` | 是 | `NULL` | 无 | 微信头像 URL（`URLField` 默认 `max_length=200`） |
| `session_key` | `CharField(max_length=128, null=True, blank=True)` | `varchar(128)` | 是 | `NULL` | 无 | 微信会话密钥；本卷只描述字段，不记录具体值 |
| `wx_country` | `CharField(max_length=30, null=True, blank=True)` | `varchar(30)` | 是 | `NULL` | 无 | 微信国家 |
| `wx_province` | `CharField(max_length=30, null=True, blank=True)` | `varchar(30)` | 是 | `NULL` | 无 | 微信省份 |
| `wx_city` | `CharField(max_length=30, null=True, blank=True)` | `varchar(30)` | 是 | `NULL` | 无 | 微信城市 |
| `last_login_time` | `DateTimeField(auto_now=True)` | `datetime(6)` | 否 | `auto_now` | 无 | 最后登录时间；每次保存自动更新，与继承字段 `last_login` 并存（历史遗留） |
| `username` | `CharField(max_length=150, unique=True)`，带 `UnicodeUsernameValidator` | `varchar(150)` | 否 | 无（迁移 0015 移除临时默认值） | `UNIQUE` | 继承自 `AbstractUser`；默认 `USERNAME_FIELD` 登录名 |
| `password` | `CharField(max_length=128)` | `varchar(128)` | 否 | 无（迁移 0015 移除临时默认值） | 无 | 继承自 `AbstractUser`（字段定义于 `AbstractBaseUser`）；保存密码哈希而非明文 |
| `first_name` | `CharField(max_length=150, blank=True)` | `varchar(150)` | 否 | 无 | 无 | 继承自 `AbstractUser`；名 |
| `last_name` | `CharField(max_length=150, blank=True)` | `varchar(150)` | 否 | 无 | 无 | 继承自 `AbstractUser`；姓 |
| `email` | `EmailField(max_length=254, blank=True)` | `varchar(254)` | 否 | 无 | 无 | 继承自 `AbstractUser`；邮箱，无唯一约束 |
| `is_active` | `BooleanField(default=True)` | `tinyint(1)` | 否 | `True` | 无 | 继承自 `AbstractUser`；账户是否激活 |
| `is_staff` | `BooleanField(default=False)` | `tinyint(1)` | 否 | `False` | 无 | 继承自 `AbstractUser`；是否可登录 Django Admin |
| `is_superuser` | `BooleanField(default=False)` | `tinyint(1)` | 否 | `False` | 无 | 继承自 `AbstractUser`；Django 超级用户标志，与 `user_attribute=4` 是两套独立概念 |
| `date_joined` | `DateTimeField(default=timezone.now)` | `datetime(6)` | 否 | `timezone.now` | 无 | 继承自 `AbstractUser`；注册时间 |
| `last_login` | `DateTimeField(null=True, blank=True)` | `datetime(6)` | 是 | `NULL` | 无 | 继承自 `AbstractUser`；由 Django 认证框架维护的登录时间，与 `last_login_time` 区分 |

**关系**

- M2M `class_in` → `className`；`blank=True`；`related_name='members'`（反向 `className.members`）；中间表 M2M-01 `userManageModule_user_class_in`。
- M2M `groups`（继承自 `AbstractUser` / `PermissionsMixin`）→ `auth.Group`；`blank=True`；`related_name='user_set'`、`related_query_name='user'`；中间表 M2M-02 `userManageModule_user_groups`。
- M2M `user_permissions`（继承自 `AbstractUser` / `PermissionsMixin`）→ `auth.Permission`；`blank=True`；`related_name='user_set'`、`related_query_name='user'`；中间表 M2M-03 `userManageModule_user_user_permissions`。
- 被以下外键引用：
  - `className.created_by` → `User`，`on_delete=CASCADE`，不可空，`related_name='created_classes'`；
  - `className.homeroom_teacher` → `User`，`on_delete=SET_NULL`，可空，`related_name='homeroom_classes'`；
  - `ClassTeacher.teacher` → `User`，`on_delete=CASCADE`，不可空，反向默认 `classteacher_set`；
  - `Problem.creator` → `User`，`on_delete=PROTECT`，可空，反向默认 `problem_set`；
  - `Assignment.teacher` → `User`，`on_delete=CASCADE`，不可空，反向默认 `assignment_set`；
  - `AssignmentStatus.student` → `User`，`on_delete=CASCADE`，不可空，反向默认 `assignmentstatus_set`；
  - `Submission.student` → `User`，`on_delete=CASCADE`，不可空，`related_name='submissions'`；
  - `StudentMastery.student` → `User`，`on_delete=CASCADE`，不可空，`related_name='mastery_stats'`；
  - `LearningTrace.student` → `User`，`on_delete=CASCADE`，不可空，`related_name='learning_traces'`；
  - `BKTStudentState.student` → `User`，`on_delete=CASCADE`，不可空，`related_name='bkt_states'`；
  - M2M `Subject.authorized_students` → `User`，`related_name='authorized_subjects'`，中间表 M2M-06。

**枚举与业务规则**

- 枚举 `gender`：`1` 男、`2` 女（模型类属性 `genders_choices`）。
- 枚举 `user_attribute`：`0` 未定义、`1` 学生、`2` 老师、`3` 管理员、`4` 超级管理员；模型默认 `0`，非空。历史迁移曾把该字段改为可空/仅 1、2 两项，迁移 0010 恢复 `default=0` 且非空。
- `uid` 生成：`User.save()` 在 `uid` 为空时调用 `generate_unique_uid()`；规则为 `str(datetime.now().year)[-2:] + str(random.randint(1000, 9999))`，并循环查询 `uid` 唯一性后写入；列本身允许 `NULL` 且唯一。
- `password` 与 `username`：继承 `AbstractUser`，`password` 通过 `set_password()` 存哈希；迁移 0015 移除了历史上添加字段时的临时默认值（`temp_password`、`default`）。
- `last_login_time` 使用 `auto_now=True`，任何保存操作都会刷新，不等价于「仅登录时更新」。
- 管理器/权限：`UserManager`；模型本身不使用 `Meta.permissions` 自定义权限。

### TBL-002 className

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `className`（类名保留小写开头） |
| 所属 App | `userManageModule` |
| 源码 | `userManageModule/models.py` 的 `className` |
| 实际表名 | `userManageModule_classname` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='班级'`；`verbose_name_plural='班级'`；`db_table='userManageModule_classname'`；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `name` | `CharField(max_length=100)` | `varchar(100)` | 否 | 无 | 无 | 班级名称 |
| `code` | `CharField(max_length=6, unique=True, blank=True, null=True)` | `varchar(6)` | 是 | `NULL`（`save()` 时生成） | `UNIQUE` | 班级码；新对象保存时若无值自动生成，格式 2 字母 + 2 数字 + 2 字母（字母排除 `I`、`O`） |
| `created_by` | `ForeignKey(User, on_delete=CASCADE, related_name='created_classes')` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 创建者，列名 `created_by_id`；创建者删除时班级级联删除 |
| `created_at` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间 |
| `grade` | `CharField(max_length=20, null=True, blank=True)` | `varchar(20)` | 是 | `NULL` | 无 | 年级 |
| `description` | `TextField(null=True, blank=True)` | `longtext` | 是 | `NULL` | 无 | 班级描述 |
| `homeroom_teacher` | `ForeignKey(User, on_delete=SET_NULL, null=True, blank=True, related_name='homeroom_classes', limit_choices_to={'user_attribute': 2})` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 班主任，列名 `homeroom_teacher_id`；`limit_choices_to` 仅表单/Admin 过滤 |

**关系**

- `created_by` → `User`，`on_delete=CASCADE`，不可空，`related_name='created_classes'`。
- `homeroom_teacher` → `User`，`on_delete=SET_NULL`，可空，`related_name='homeroom_classes'`，`limit_choices_to={'user_attribute': 2}`。
- 被引用：`ClassTeacher.class_obj`（`CASCADE`，`related_name='teachers'`）、`Assignment.target_class`（`CASCADE`，反向默认 `assignment_set`）；`User.class_in` M2M 的反向名为 `members`。
- 与 `ClassTeacher.subject` 无关系（后者为文本，不是外键）。

**枚举与业务规则**

- 枚举：无。
- `code` 生成：`save()` 中仅当 `not self.pk and not self.code` 时调用 `generate_unique_code()`；字母表为 `string.ascii_uppercase` 去掉 `I`、`O`，格式 `字母字母 + 数字数字 + 字母字母`，循环查重直到唯一；列 `unique=True` 且可空。
- `created_by` 不可空且 `CASCADE`：删除创建者会删除其创建的所有班级。
- `__str__` 返回 `name`。

### TBL-003 ClassTeacher

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ClassTeacher` |
| 所属 App | `userManageModule` |
| 源码 | `userManageModule/models.py` 的 `ClassTeacher` |
| 实际表名 | `userManageModule_classteacher` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='任课教师'`；`verbose_name_plural='任课教师'`；`db_table` 未设置（默认 `userManageModule_classteacher`）；`ordering` 未设置；`constraints` 无；`unique_together=('class_obj','teacher','subject')`；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `class_obj` | `ForeignKey(className, on_delete=CASCADE, related_name='teachers')` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 班级，列名 `class_obj_id` |
| `teacher` | `ForeignKey(User, on_delete=CASCADE, limit_choices_to={'user_attribute': 2})` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员 | 教师，列名 `teacher_id`；`limit_choices_to` 仅表单/Admin 过滤；反向默认 `classteacher_set` |
| `subject` | `CharField(max_length=50)` | `varchar(50)` | 否 | 无 | 联合唯一成员 | 教授科目；自由文本，不关联 `Subject` |
| `created_at` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间 |

**关系**

- `class_obj` → `className`，`on_delete=CASCADE`，不可空，`related_name='teachers'`。
- `teacher` → `User`，`on_delete=CASCADE`，不可空，反向默认 `classteacher_set`，`limit_choices_to={'user_attribute': 2}`。
- `subject` 是字符串，不是指向 `Subject` 的外键。

**枚举与业务规则**

- 枚举：无。
- `(class_obj, teacher, subject)` 由 `unique_together` 生成联合唯一约束，防止同一教师在同一班级重复登记同一科目。
- `limit_choices_to` 不构成数据库约束，直接写库可写入非教师账号。
- 模型未定义 `__str__`（使用 Django 默认字符串）。

### TBL-004 Subject

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `Subject` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `Subject` |
| 实际表名 | `questionManageModule_subject` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `questionManageModule_subject`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `name` | `CharField(max_length=100, unique=True)` | `varchar(100)` | 否 | 无 | `UNIQUE` | 科目名称 |
| `code` | `CharField(max_length=50, unique=True)` | `varchar(50)` | 否 | 无 | `UNIQUE` | 科目代码 |
| `description` | `TextField(blank=True, null=True)` | `longtext` | 是 | `NULL` | 无 | 描述 |

**关系**

- M2M `authorized_students` → `User`，`blank=True`，`related_name='authorized_subjects'`；中间表 M2M-06 `questionManageModule_subject_authorized_students`。
- 被以下外键引用：
  - `KnowledgePoint.subject` → `Subject`，`on_delete=CASCADE`，不可空，反向默认 `knowledgepoint_set`；
  - `Problem.subject` → `Subject`，`on_delete=PROTECT`，不可空，反向默认 `problem_set`。

**枚举与业务规则**

- 枚举：无。
- `name`、`code` 均有唯一约束。
- `authorized_students` 控制学生可见题目范围（业务规则见 DOC-04）。
- `__str__` 返回 `name`。

### TBL-005 KnowledgePoint

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `KnowledgePoint` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `KnowledgePoint` |
| 实际表名 | `questionManageModule_knowledgepoint` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='知识点'`；`verbose_name_plural='知识点'`；`db_table` 未设置（默认 `questionManageModule_knowledgepoint`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `subject` | `ForeignKey(Subject, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 所属科目，列名 `subject_id`；反向默认 `knowledgepoint_set` |
| `name` | `CharField(max_length=200)` | `varchar(200)` | 否 | 无 | 无 | 知识点名称 |
| `description` | `TextField(blank=True)` | `longtext` | 否 | 无 | 无 | 知识点描述；仅 `blank=True`，非空 |
| `parent` | `ForeignKey('self', on_delete=SET_NULL, null=True, blank=True, related_name='children')` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 父级知识点，列名 `parent_id`；自引用树，反向 `children` |

**关系**

- `subject` → `Subject`，`on_delete=CASCADE`，不可空，反向默认 `knowledgepoint_set`。
- `parent` → `self`，`on_delete=SET_NULL`，可空，`related_name='children'`。
- 被引用：
  - `Problem.knowledge_points` M2M → `KnowledgePoint`，`related_name='problems'`，中间表 M2M-05；
  - `StudentMastery.knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，`related_name='student_stats'`；
  - `BKTKnowledgeModel.knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，`OneToOneField`，`related_name='bkt_model'`；
  - `LearningTrace.knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，`related_name='learning_traces'`；
  - `BKTStudentState.knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，`related_name='bkt_states'`；
  - `BKTClassAnalytics.knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，反向默认 `bktclassanalytics_set`。

**枚举与业务规则**

- 枚举：无。
- 通过 `parent` 自引用形成树形结构；无环检测约束，无 `(subject, name)` 唯一约束。
- `__str__` 返回 `{subject.name} - {name}`。

### TBL-006 ProblemType

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ProblemType` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `ProblemType` |
| 实际表名 | `questionManageModule_problemtype` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `questionManageModule_problemtype`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `name` | `CharField(max_length=50, unique=True)` | `varchar(50)` | 否 | 无 | `UNIQUE` | 类型名称 |
| `code` | `CharField(max_length=20, unique=True)` | `varchar(20)` | 否 | 无 | `UNIQUE` | 类型代码 |
| `description` | `TextField(blank=True)` | `longtext` | 否 | 无 | 无 | 类型描述；仅 `blank=True`，非空 |
| `is_active` | `BooleanField(default=True)` | `tinyint(1)` | 否 | `True` | 无 | 是否激活 |

**关系**

- 无正向关系；被 `Problem.problem_type` 引用（`on_delete=PROTECT`，不可空，反向默认 `problem_set`）。

**枚举与业务规则**

- 枚举：无；`is_active` 为布尔开关。
- `name`、`code` 唯一。
- `__str__` 返回 `name`。

### TBL-007 ProblemTag

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ProblemTag` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `ProblemTag` |
| 实际表名 | `questionManageModule_problemtag` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='题目标签'`；`verbose_name_plural='题目标签'`；`db_table` 未设置（默认 `questionManageModule_problemtag`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `name` | `CharField(max_length=50, unique=True)` | `varchar(50)` | 否 | 无 | `UNIQUE` | 标签名称 |
| `description` | `TextField(blank=True)` | `longtext` | 否 | 无 | 无 | 描述 |
| `color` | `CharField(max_length=20, default='#666666')` | `varchar(20)` | 否 | `'#666666'` | 无 | 标签颜色 |
| `created_at` | `DateTimeField(auto_now_add=True, verbose_name='最新更新时间')` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间；`verbose_name` 写作「最新更新时间」但字段语义是创建时间（命名遗留） |

**关系**

- 无正向关系；被 `Problem.tags` M2M 引用（`blank=True`，未设置 `related_name`，反向默认 `problem_set`），中间表 M2M-04 `questionManageModule_problem_tags`。

**枚举与业务规则**

- 枚举：无。
- `name` 唯一；`color` 默认 `#666666`。
- `__str__` 返回 `name`。

### TBL-008 ProblemContent

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ProblemContent` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `ProblemContent` |
| 实际表名 | `questionManageModule_problemcontent` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `questionManageModule_problemcontent`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `content` | `TextField(verbose_name='题目内容text')` | `longtext` | 否 | 无 | 无 | 题目内容文本 |
| `content_data` | `JSONField(default=dict, blank=True)` | `json` | 否 | `dict`（`{}`） | 无 | 结构化题目数据（选项、填空位置等） |
| `created_at` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间 |

**关系**

- 该表本身没有指向 `Problem` 的外键；由 `Problem.content` 持有指向本表的可空外键（`on_delete=SET_NULL`，`null=True`，`blank=True`，`related_name='problems'`，列名 `content_id` 在 `Problem` 表）。同一条 `ProblemContent` 可被多个 `Problem` 引用。
- 迁移 0007 曾添加 `ProblemContent.problem`，迁移 0008 已移除，当前以 `Problem.content` 为准。

**枚举与业务规则**

- 枚举：无。
- `content_data` 默认 `{}`，由 MySQL 校验 JSON 合法性。
- `__str__` 返回 `id` 的字符串形式。

### TBL-009 Answer

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `Answer` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `Answer` |
| 实际表名 | `questionManageModule_answer` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='题目答案'`；`verbose_name_plural='题目答案'`；`db_table` 未设置（默认 `questionManageModule_answer`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `content` | `TextField(verbose_name='答案内容text(简洁：选择填空)')` | `longtext` | 否 | 无 | 无 | 答案内容（简洁文本，选择/填空等） |
| `content_data` | `JSONField(default=dict, blank=True)` | `json` | 否 | `dict`（`{}`） | 无 | 结构化答案数据 |
| `explanation` | `TextField(blank=True)` | `longtext` | 否 | 无 | 无 | 答案解析 |
| `updated_at` | `DateTimeField(auto_now=True)` | `datetime(6)` | 否 | `auto_now` | 无 | 最新更新时间 |

**关系**

- 该表本身没有指向 `Problem` 的外键；由 `Problem.answer` 持有指向本表的可空外键（`on_delete=SET_NULL`，`null=True`，`blank=True`，反向默认 `problem_set`，列名 `answer_id` 在 `Problem` 表）。

**枚举与业务规则**

- 枚举：无。
- `__str__` 返回 `content[:50]`。

### TBL-010 ScoringPoint

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ScoringPoint` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `ScoringPoint` |
| 实际表名 | `questionManageModule_scoringpoint` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='得分点'`；`verbose_name_plural='得分点'`；`db_table` 未设置（默认 `questionManageModule_scoringpoint`）；`ordering=['order']`（迁移 0014 由 `['problem','order']` 改为 `['order']`）；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `point` | `CharField(max_length=200)` | `varchar(200)` | 否 | 无 | 无 | 得分点描述 |
| `point_key` | `CharField(max_length=50, blank=True)` | `varchar(50)` | 否 | 无 | 无 | 得分点标识（用于程序自动批改识别） |
| `score` | `FloatField()` | `double` | 否 | 无 | 无 | 分值 |
| `matching_rule` | `JSONField(default=dict, blank=True)` | `json` | 否 | `dict`（`{}`） | 无 | 匹配规则 |
| `order` | `PositiveSmallIntegerField(default=0)` | `smallint unsigned` | 否 | `0` | 无 | 排序 |

**关系**

- 该表本身没有指向 `Problem` 的外键（模型中无 `problem` 字段）；由 `Problem.scoringPoint` 持有指向本表的可空外键（`on_delete=SET_NULL`，`null=True`，`blank=True`，反向默认 `problem_set`，列名 `scoringPoint_id` 在 `Problem` 表）。
- 迁移 0001 曾有 `ScoringPoint.problem` 外键与 `ordering=['problem','order']`，迁移 0004 移除该外键，迁移 0014 调整排序。

**枚举与业务规则**

- 枚举：无。
- 无唯一约束；`order` 仅用于默认排序。
- `__str__` 返回 `{id}-{point}`。

### TBL-011 ProblemAttachment

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `ProblemAttachment` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `ProblemAttachment` |
| 实际表名 | `questionManageModule_problemattachment` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `questionManageModule_problemattachment`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `file` | `FileField(upload_to='problem_attachments/%Y/%m/%d/')` | `varchar(100)` | 否 | 无 | 无 | 附件文件路径（`FileField` 默认 `max_length=100`） |
| `name` | `CharField(max_length=100)` | `varchar(100)` | 否 | 无 | 无 | 附件名称 |
| `description` | `TextField(blank=True)` | `longtext` | 否 | 无 | 无 | 描述 |
| `uploaded_at` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 上传时间 |

**关系**

- 该表本身没有指向 `Problem` 的外键；由 `Problem.attachment` 持有指向本表的可空外键（`on_delete=SET_NULL`，`null=True`，`blank=True`，反向默认 `problem_set`，列名 `attachment_id` 在 `Problem` 表）。

**枚举与业务规则**

- 枚举：无。
- 文件存储在上传路径模板 `problem_attachments/%Y/%m/%d/`。
- `__str__` 返回 `{id}-{name}`。

### TBL-012 Problem

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `Problem` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `Problem` |
| 实际表名 | `questionManageModule_problem` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name` / `verbose_name_plural` 未显式定义（Django 默认）；`db_table` 未设置（默认 `questionManageModule_problem`）；`ordering=['-create_time']`；`constraints` 无；`unique_together` 无；`indexes=[Index(fields=['problem_type']), Index(fields=['subject']), Index(fields=['difficulty'])]`（迁移中名称分别为 `questionMan_problem_e256f1_idx`、`questionMan_subject_d1bf64_idx`、`questionMan_difficu_3024b5_idx`；迁移 0004 已删除 `creator` 索引） |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `title` | `CharField(max_length=200, blank=True, null=True)` | `varchar(200)` | 是 | `NULL` | 无 | 题目标题；允许为空（历史遗留） |
| `content` | `ForeignKey(ProblemContent, on_delete=SET_NULL, null=True, blank=True, related_name='problems')` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 题目内容，列名 `content_id` |
| `problem_type` | `ForeignKey(ProblemType, on_delete=PROTECT)` | `bigint` | 否 | 无 | 外键索引（Django 默认）；Meta 索引 | 题目类型，列名 `problem_type_id`；反向默认 `problem_set` |
| `creator` | `ForeignKey('userManageModule.User', on_delete=PROTECT, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 创建人，列名 `creator_id`；反向默认 `problem_set` |
| `create_time` | `DateTimeField(auto_now_add=True, null=True, blank=True)` | `datetime(6)` | 是 | `auto_now_add` | 无 | 创建时间；列可空但 Django 写入时自动填充 |
| `difficulty` | `PositiveSmallIntegerField(choices=[(1,'简单'),(2,'中等'),(3,'困难')], default=2)` | `smallint unsigned` | 否 | `2` | Meta 索引 | 难度；1 简单 / 2 中等 / 3 困难 |
| `is_active` | `BooleanField(default=True)` | `tinyint(1)` | 否 | `True` | 无 | 是否激活；软删除/上下架标志，无索引 |
| `subject` | `ForeignKey(Subject, on_delete=PROTECT)` | `bigint` | 否 | 无 | 外键索引（Django 默认）；Meta 索引 | 所属科目，列名 `subject_id`；反向默认 `problem_set` |
| `points` | `PositiveIntegerField(default=0, null=True, blank=True)` | `int unsigned` | 是 | `0` | 无 | 总分值；可空，影响 `Submission.score_ratio` 计算 |
| `got_points` | `PositiveIntegerField(default=0, null=True, blank=True)` | `int unsigned` | 是 | `0` | 无 | 获取的分数；当前代码中仅模型/迁移定义，未见业务读写引用（历史遗留） |
| `scoringPoint` | `ForeignKey(ScoringPoint, on_delete=SET_NULL, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 评分要则，列名 `scoringPoint_id`；字段名保留驼峰 |
| `answer` | `ForeignKey(Answer, on_delete=SET_NULL, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 答案，列名 `answer_id` |
| `attachment` | `ForeignKey(ProblemAttachment, on_delete=SET_NULL, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 附件，列名 `attachment_id` |
| `estimated_time` | `PositiveIntegerField(default=5, null=True, blank=True, help_text='预计学生完成此题需要的时间(分钟)')` | `int unsigned` | 是 | `5` | 无 | 预估耗时（分钟） |

**关系**

- M2M `tags` → `ProblemTag`，`blank=True`，未设置 `related_name`（反向默认 `problem_set`）；中间表 M2M-04 `questionManageModule_problem_tags`。
- M2M `knowledge_points` → `KnowledgePoint`，`blank=True`，`related_name='problems'`；中间表 M2M-05 `questionManageModule_problem_knowledge_points`。
- `content` → `ProblemContent`，`on_delete=SET_NULL`，可空，`related_name='problems'`。
- `problem_type` → `ProblemType`，`on_delete=PROTECT`，不可空，反向默认 `problem_set`。
- `creator` → `User`，`on_delete=PROTECT`，可空，反向默认 `problem_set`。
- `subject` → `Subject`，`on_delete=PROTECT`，不可空，反向默认 `problem_set`。
- `scoringPoint` → `ScoringPoint`，`on_delete=SET_NULL`，可空，反向默认 `problem_set`。
- `answer` → `Answer`，`on_delete=SET_NULL`，可空，反向默认 `problem_set`。
- `attachment` → `ProblemAttachment`，`on_delete=SET_NULL`，可空，反向默认 `problem_set`。
- 被引用：`Submission.problem`（`CASCADE`，`related_name='submissions'`）、`Assignment.problem`（`PROTECT`，可空，反向默认 `assignment_set`）。

**枚举与业务规则**

- 枚举 `DIF_CHOICES`（`difficulty`）：`1` 简单、`2` 中等、`3` 困难；默认 `2`。
- `is_active` 为软删除/上下架标志：下架时置 `False`，不物理删除；模型没有自定义默认管理器，查询需显式过滤。
- `__str__` 返回 `{id}-{title}`；默认按 `-create_time` 排序。
- 删除策略：`problem_type`、`subject`、`creator` 为 `PROTECT`；`content`、`scoringPoint`、`answer`、`attachment` 为 `SET_NULL`（删除关联元数据时只将 `Problem` 对应列置空，不会删除题目）；删除 `Problem` 会级联删除 `Submission`，但被 `Assignment.problem` 引用时会被 `PROTECT` 阻止。

### TBL-013 StudentMastery

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `StudentMastery` |
| 所属 App | `questionManageModule` |
| 源码 | `questionManageModule/models.py` 的 `StudentMastery` |
| 实际表名 | `questionManageModule_studentmastery` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='学生掌握度'`；`verbose_name_plural='学生掌握度'`；`db_table` 未设置（默认 `questionManageModule_studentmastery`）；`ordering` 未设置；`constraints` 无；`unique_together=('student','knowledge_point')`；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `student` | `ForeignKey(User, on_delete=CASCADE, related_name='mastery_stats')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员 | 学生，列名 `student_id` |
| `knowledge_point` | `ForeignKey(KnowledgePoint, on_delete=CASCADE, related_name='student_stats')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员 | 知识点，列名 `knowledge_point_id` |
| `mastery_level` | `FloatField(default=0.0, verbose_name='掌握度评分(1-5)')` | `double` | 否 | `0.0` | 无 | 掌握度评分；默认 `0.0`，算法计算后为 1.0–5.0（保留一位小数） |
| `total_questions_attempted` | `PositiveIntegerField(default=0)` | `int unsigned` | 否 | `0` | 无 | 练习题数 |
| `last_updated` | `DateTimeField(auto_now=True)` | `datetime(6)` | 否 | `auto_now` | 无 | 更新时间 |

**关系**

- `student` → `User`，`on_delete=CASCADE`，不可空，`related_name='mastery_stats'`。
- `knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，不可空，`related_name='student_stats'`。

**枚举与业务规则**

- 枚举：无。
- `(student, knowledge_point)` 联合唯一，每个学生每个知识点最多一条记录。
- `mastery_level` 字段语义为 1.0–5.0 分制（`verbose_name`），但模型默认值为 `0.0` 且数据库无 CHECK 范围约束；`MasteryService.calculate_mastery` 在没有已批改提交时返回 `0.0`，有提交时按得分率 `ratio * 5` 保留一位小数，最低 1.0。
- 模型未定义 `__str__`。

### TBL-014 Assignment

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `Assignment` |
| 所属 App | `assignmentAndClassModule` |
| 源码 | `assignmentAndClassModule/models.py` 的 `Assignment` |
| 实际表名 | `assignmentAndClassModule_assignment` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `assignmentAndClassModule_assignment`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `problem` | `ForeignKey(Problem, on_delete=PROTECT, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 关联题目，列名 `problem_id`；可空，支持仅附件作业；反向默认 `assignment_set` |
| `title` | `CharField(max_length=200)` | `varchar(200)` | 否 | 无 | 无 | 作业标题 |
| `description` | `TextField(null=True, blank=True)` | `longtext` | 是 | `NULL` | 无 | 作业描述 |
| `teacher` | `ForeignKey(User, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 发布教师，列名 `teacher_id`；反向默认 `assignment_set` |
| `target_class` | `ForeignKey(className, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 目标班级，列名 `target_class_id`；反向默认 `assignment_set` |
| `created_at` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间 |
| `deadline` | `DateTimeField(null=True, blank=True, default=None)` | `datetime(6)` | 是 | `NULL` | 无 | 截止时间 |
| `attachment` | `FileField(upload_to='assignments/', null=True, blank=True)` | `varchar(100)` | 是 | `NULL` | 无 | 作业附件（`FileField` 默认 `max_length=100`） |
| `custom_prompt` | `TextField(null=True, blank=True, help_text='教师自定义的AI评分提示词，用于增强批改反馈')` | `longtext` | 是 | `NULL` | 无 | 自定义评分提示词（迁移 0008 新增） |

**关系**

- `problem` → `Problem`，`on_delete=PROTECT`，可空，反向默认 `assignment_set`。
- `teacher` → `User`，`on_delete=CASCADE`，不可空，反向默认 `assignment_set`。
- `target_class` → `className`，`on_delete=CASCADE`，不可空，反向默认 `assignment_set`。
- 被引用：`AssignmentStatus.assignment`（`CASCADE`，反向默认 `assignmentstatus_set`）。

**枚举与业务规则**

- 枚举：无。
- `problem` 可为空：允许创建仅附件的传统作业；非空时 `PROTECT` 保证已布置为作业的题目不被删除。
- `deadline` 可空且默认 `None`（迁移 0004 确认）。
- 模型未定义 `__str__`。

### TBL-015 AssignmentStatus

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `AssignmentStatus` |
| 所属 App | `assignmentAndClassModule` |
| 源码 | `assignmentAndClassModule/models.py` 的 `AssignmentStatus` |
| 实际表名 | `assignmentAndClassModule_assignmentstatus` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='学生作业状态'`；`verbose_name_plural='学生作业状态'`；`db_table` 未设置（默认 `assignmentAndClassModule_assignmentstatus`）；`ordering` 未设置；`constraints=[UniqueConstraint(fields=['assignment','student'], name='uniq_assignmentstatus_assignment_student')]`；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `assignment` | `ForeignKey(Assignment, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员 | 作业，列名 `assignment_id`；反向默认 `assignmentstatus_set` |
| `submission` | `ForeignKey(Submission, on_delete=CASCADE, null=True, blank=True)` | `bigint` | 是 | `NULL` | 外键索引（Django 默认） | 关联提交，列名 `submission_id`；反向默认 `assignmentstatus_set` |
| `student` | `ForeignKey(User, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员 | 学生，列名 `student_id`；反向默认 `assignmentstatus_set` |
| `submitted_at` | `DateTimeField(null=True, blank=True, verbose_name='提交时间')` | `datetime(6)` | 是 | `NULL` | 无 | 提交时间 |

**关系**

- `assignment` → `Assignment`，`on_delete=CASCADE`，不可空，反向默认 `assignmentstatus_set`。
- `submission` → `Submission`，`on_delete=CASCADE`，可空，反向默认 `assignmentstatus_set`。
- `student` → `User`，`on_delete=CASCADE`，不可空，反向默认 `assignmentstatus_set`。

**枚举与业务规则**

- 类常量 `NOT_SUBMITTED = 'NOT_SUBMITTED'`，只表示「学生尚未提交」这一作业侧情形，不是数据库字段值，也不属于 `Submission.status` 取值域。
- 模型自迁移 `assignmentAndClassModule.0007` 起没有 `status` 字段；此前的 `status`、`score`、`answer_content`、`answer_data`、`feedback`、`choose_answer` 均已移除，作业批改进度由关联 `Submission.status` 决定。
- `(assignment, student)` 唯一约束由迁移 `0009_alter_assignmentstatus_options_and_more` 在清理历史重复行后添加，约束名 `uniq_assignmentstatus_assignment_student`。
- `submission` 外键使用 `on_delete=CASCADE` 且允许 `NULL`：删除提交记录会级联删除对应的学生作业状态行，而不是将其置空。
- 模型未定义 `__str__`。

### TBL-016 Submission

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `Submission` |
| 所属 App | `gradingModule` |
| 源码 | `gradingModule/models.py` 的 `Submission` |
| 实际表名 | `gradingModule_submission` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | 未显式定义（Django 默认 `verbose_name` / `verbose_name_plural`）；`db_table` 未设置（默认 `gradingModule_submission`）；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `problem` | `ForeignKey(Problem, on_delete=CASCADE, related_name='submissions')` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 题目，列名 `problem_id` |
| `student` | `ForeignKey(User, on_delete=CASCADE, related_name='submissions')` | `bigint` | 否 | 无 | 外键索引（Django 默认） | 学生，列名 `student_id` |
| `submitted_text` | `TextField(null=True, blank=True, default='')` | `longtext` | 是 | `''` | 无 | 提交的文本 |
| `submitted_time` | `DateTimeField(auto_now_add=True)` | `datetime(6)` | 否 | `auto_now_add` | 无 | 提交时间 |
| `submitted_image` | `ImageField(upload_to='submissions/', blank=True, null=True, default=None)` | `varchar(100)` | 是 | `NULL` | 无 | 提交图片；迁移 0005 移除字符串占位默认值并清理历史占位路径 |
| `choose_answer` | `TextField(null=True, blank=True)` | `longtext` | 是 | `NULL` | 无 | 提交的选择题答案 |
| `status` | `CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, help_text='仅表示批改流程进度；答案对错请使用 is_correct')` | `varchar(20)` | 否 | `'PENDING'` | 无 | 批改状态（只表示批改进度，不表示答案对错） |
| `score` | `FloatField(null=True, blank=True)` | `double` | 是 | `NULL` | 无 | 得分 |
| `feedback` | `TextField(blank=True, null=True)` | `longtext` | 是 | `NULL` | 无 | 批改反馈（可存编译错误信息、测试用例结果等） |
| `justification` | `TextField(blank=True, null=True)` | `longtext` | 是 | `NULL` | 无 | AI 评分理由 |

**关系**

- `problem` → `Problem`，`on_delete=CASCADE`，不可空，`related_name='submissions'`。
- `student` → `User`，`on_delete=CASCADE`，不可空，`related_name='submissions'`。
- 被引用：`AssignmentStatus.submission`（`CASCADE`，可空，反向默认 `assignmentstatus_set`）。

**枚举与业务规则**

- 状态常量：
  - `STATUS_PENDING = 'PENDING'`（待批改）
  - `STATUS_GRADING = 'GRADING'`（批改中）
  - `STATUS_GRADED = 'GRADED'`（已批改，终态，`score` 已写入）
  - `STATUS_COMPILE_ERROR = 'COMPILE_ERROR'`（编译错误，终态）
  - `STATUS_RUNTIME_ERROR = 'RUNTIME_ERROR'`（运行错误，终态）
- `STATUS_CHOICES`：上述 5 项的 `(值, 中文名)` 列表；字段默认 `STATUS_PENDING`。
- 状态分组：`STATUS_IN_PROGRESS = frozenset({STATUS_PENDING, STATUS_GRADING})`；`STATUS_FAILED = frozenset({STATUS_COMPILE_ERROR, STATUS_RUNTIME_ERROR})`；`STATUS_TERMINAL = frozenset({STATUS_GRADED}) | STATUS_FAILED`。
- `CORRECT_RATIO_THRESHOLD = 0.6`：得分率达到该阈值即视为答对。
- `LEGACY_STATUS_ALIASES = {'SUBMITTED': STATUS_PENDING, 'ACCEPTED': STATUS_GRADED, 'WRONG_ANSWER': STATUS_GRADED}`：仅用于数据迁移与历史数据容错读取，新代码不得写入左侧旧值。
- 类方法 `normalize_status(raw)`：`None` 或空字符串返回 `STATUS_PENDING`；否则 `str(raw).strip().upper()` 后按 `LEGACY_STATUS_ALIASES` 映射；未知值原样返回（大写化），不静默改写。
- 类方法 `status_filter_values(raw)`：先归一化，再返回 `{code}` 加上所有映射到该 `code` 的历史别名集合，用于兼容未迁移环境的历史数据筛选。
- 属性：`is_graded`（`status == STATUS_GRADED`）、`is_failed`（`status in STATUS_FAILED`）、`score_ratio`（`score / problem.points`，裁剪到 0–1；`score` 为空、`problem` 缺失、`points` 缺失或 `<=0` 时返回 `None`）、`is_correct`（仅在 `is_graded` 且 `score_ratio >= CORRECT_RATIO_THRESHOLD` 时为 `True`，未判定状态一律 `False`）、`status_text`（等价 `get_status_display()`）。
- `__str__` 返回 `{student.username} - {problem.title} ({status})`。
- 数据库层没有对 `status` 取值的 CHECK 约束、也没有 `status`/`student` 显式索引（外键列仅各自普通索引）；`score` 无范围约束。

### TBL-017 BKTKnowledgeModel

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `BKTKnowledgeModel` |
| 所属 App | `bktModule`（AppConfig `label` 保留历史值 `BKTModule`） |
| 源码 | `bktModule/models.py` 的 `BKTKnowledgeModel` |
| 实际表名 | `bkt_knowledge_model` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='BKT知识点模型'`；`verbose_name_plural='BKT知识点模型'`；`db_table='bkt_knowledge_model'`；`ordering` 未设置；`constraints` 无；`unique_together` 无；`indexes=[Index(fields=['knowledge_point']), Index(fields=['-updated_at'])]`（迁移名 `bkt_knowled_knowled_7a5636_idx`、`bkt_knowled_updated_06facb_idx`） |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `knowledge_point` | `OneToOneField(KnowledgePoint, on_delete=CASCADE, related_name='bkt_model')` | `bigint` | 否 | 无 | `UNIQUE`（OneToOne）+ 显式索引 | 关联知识点，列名 `knowledge_point_id`，一个知识点最多一条 |
| `p_L0` | `FloatField(default=0.1, verbose_name='初始掌握概率(Prior)')` | `double` | 否 | `0.1` | 无 | 初始掌握概率 P(L0) |
| `p_T` | `FloatField(default=0.3, verbose_name='学习转移概率(Learn)')` | `double` | 否 | `0.3` | 无 | 学习转移概率 P(T) |
| `p_G` | `FloatField(default=0.1, verbose_name='猜测概率(Guess)')` | `double` | 否 | `0.1` | 无 | 猜测概率 P(G) |
| `p_S` | `FloatField(default=0.1, verbose_name='失误概率(Slip)')` | `double` | 否 | `0.1` | 无 | 失误概率 P(S) |
| `training_samples` | `PositiveIntegerField(default=0, verbose_name='训练样本数')` | `int unsigned` | 否 | `0` | 无 | 训练样本数 |
| `last_trained` | `DateTimeField(null=True, blank=True, verbose_name='最后训练时间')` | `datetime(6)` | 是 | `NULL` | 无 | 最后训练时间 |
| `decay_factor` | `FloatField(default=0.95, verbose_name='遗忘衰减因子')` | `double` | 否 | `0.95` | 无 | 知识遗忘速度因子（0–1） |
| `created_at` | `DateTimeField(auto_now_add=True, verbose_name='创建时间')` | `datetime(6)` | 否 | `auto_now_add` | 无 | 创建时间 |
| `updated_at` | `DateTimeField(auto_now=True, verbose_name='更新时间')` | `datetime(6)` | 否 | `auto_now` | Meta 索引（降序） | 更新时间 |

**关系**

- `knowledge_point` → `KnowledgePoint`，`OneToOneField`，`on_delete=CASCADE`，不可空，`related_name='bkt_model'`。

**枚举与业务规则**

- 枚举：无；四个概率参数与 `decay_factor` 的 0–1 范围为算法约定，数据库无 CHECK 约束。
- `to_dict()` 返回 `{'p_L0', 'p_T', 'p_G', 'p_S', 'decay_factor'}` 五个键，供 `BKTEngine` 与 `BKTStudentState.update_from_outcome` 使用。
- `__str__` 返回 `BKT模型-{knowledge_point.name}`。
- `bktModule/migration_models.py`（重构后已删除）未重复定义本模型；本模型仅定义一次。

### TBL-018 LearningTrace

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `LearningTrace` |
| 所属 App | `bktModule`（AppConfig `label` 保留历史值 `BKTModule`） |
| 源码 | `bktModule/models.py` 的 `LearningTrace` |
| 实际表名 | `bkt_learning_trace` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='学习轨迹记录'`；`verbose_name_plural='学习轨迹记录'`；`db_table='bkt_learning_trace'`；`ordering=['-attempt_time']`；`constraints` 无；`unique_together` 无；`indexes=[Index(fields=['student','knowledge_point']), Index(fields=['-attempt_time']), Index(fields=['knowledge_point','outcome'])]`（迁移名 `bkt_learnin_student_2b3904_idx`、`bkt_learnin_attempt_77d85c_idx`、`bkt_learnin_knowled_388b73_idx`） |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `student` | `ForeignKey(User, on_delete=CASCADE, related_name='learning_traces')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；Meta 索引成员 | 学生，列名 `student_id` |
| `knowledge_point` | `ForeignKey(KnowledgePoint, on_delete=CASCADE, related_name='learning_traces')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；Meta 索引成员 | 知识点，列名 `knowledge_point_id` |
| `outcome` | `CharField(max_length=10, choices=[('CORRECT','正确'),('INCORRECT','错误')])` | `varchar(10)` | 否 | 无 | 无 | 答题结果，无默认值 |
| `submission_id` | `PositiveIntegerField(null=True, blank=True, verbose_name='关联提交ID')` | `int unsigned` | 是 | `NULL` | 无 | 关联提交 ID；普通整数列，不是外键，无索引 |
| `attempt_time` | `DateTimeField(auto_now_add=True, verbose_name='答题时间')` | `datetime(6)` | 否 | `auto_now_add` | Meta 索引（降序） | 答题时间；创建时自动写入并覆盖传入值 |
| `predicted_mastery_before` | `FloatField(null=True, blank=True, verbose_name='答题前预测掌握度')` | `double` | 是 | `NULL` | 无 | 答题前预测掌握度 |
| `predicted_mastery_after` | `FloatField(null=True, blank=True, verbose_name='答题后预测掌握度')` | `double` | 是 | `NULL` | 无 | 答题后预测掌握度 |

**关系**

- `student` → `User`，`on_delete=CASCADE`，不可空，`related_name='learning_traces'`。
- `knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，不可空，`related_name='learning_traces'`。
- `submission_id` 不是外键：仅作为逻辑上的 `Submission.id` 引用，数据库无外键约束、无索引、无唯一约束。

**枚举与业务规则**

- 枚举 `outcome`：`CORRECT` 正确、`INCORRECT` 错误（`OUTCOME_CHOICES`）。
- 默认按 `-attempt_time` 排序。
- 无 `(submission_id, knowledge_point)` 唯一约束；重复执行批改/迁移可能写入重复轨迹（见第 8 节）。
- `attempt_time` 使用 `auto_now_add=True`，即使调用方传入历史时间也会被当前时间覆盖（`BKTDataMigrationService.migrate_existing_submissions` 中传入 `submission.submitted_time` 实际不生效）。
- `__str__` 返回 `{student.username}-{knowledge_point.name}-` 后接结果符号。

### TBL-019 BKTStudentState

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `BKTStudentState` |
| 所属 App | `bktModule`（AppConfig `label` 保留历史值 `BKTModule`） |
| 源码 | `bktModule/models.py` 的 `BKTStudentState` |
| 实际表名 | `bkt_student_state` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='学生BKT状态'`；`verbose_name_plural='学生BKT状态'`；`db_table='bkt_student_state'`；`ordering` 未设置；`constraints` 无；`unique_together=('student','knowledge_point')`；`indexes=[Index(fields=['student','knowledge_point']), Index(fields=['-mastery_probability']), Index(fields=['-last_updated'])]`（迁移名 `bkt_student_student_74cb8b_idx`、`bkt_student_mastery_f32426_idx`、`bkt_student_last_up_9f5120_idx`） |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `student` | `ForeignKey(User, on_delete=CASCADE, related_name='bkt_states')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员；显式索引成员 | 学生，列名 `student_id` |
| `knowledge_point` | `ForeignKey(KnowledgePoint, on_delete=CASCADE, related_name='bkt_states')` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员；显式索引成员 | 知识点，列名 `knowledge_point_id` |
| `mastery_probability` | `FloatField(default=0.0, help_text='学生掌握该知识点的概率(0-1)')` | `double` | 否 | `0.0` | Meta 索引（降序） | 掌握概率 |
| `last_updated` | `DateTimeField(auto_now=True, verbose_name='最后更新时间')` | `datetime(6)` | 否 | `auto_now` | Meta 索引（降序） | 最后更新时间 |
| `total_attempts` | `PositiveIntegerField(default=0, verbose_name='总答题次数')` | `int unsigned` | 否 | `0` | 无 | 总答题次数 |
| `correct_attempts` | `PositiveIntegerField(default=0, verbose_name='正确次数')` | `int unsigned` | 否 | `0` | 无 | 正确次数 |
| `streak_length` | `PositiveIntegerField(default=0, verbose_name='连续正确次数')` | `int unsigned` | 否 | `0` | 无 | 连续正确次数 |
| `predicted_performance` | `FloatField(null=True, blank=True, help_text='预测下次答题正确的概率')` | `double` | 是 | `NULL` | 无 | 预测表现 |

**关系**

- `student` → `User`，`on_delete=CASCADE`，不可空，`related_name='bkt_states'`。
- `knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，不可空，`related_name='bkt_states'`。

**枚举与业务规则**

- 枚举：无。
- `(student, knowledge_point)` 联合唯一；每个学生每个知识点只有一条状态。
- 方法 `update_from_outcome(outcome, bkt_params=None)`：在无 `bkt_params` 时取或创建该知识点的 `BKTKnowledgeModel` 并 `to_dict()`；调用 `BKTEngine.update_mastery_probability(mastery_probability, outcome == 'CORRECT')` 得到新概率；递增 `total_attempts`，答对时递增 `correct_attempts` 与 `streak_length`，答错时 `streak_length=0`；设置 `predicted_performance = engine.predict_next_performance(new_prob)`；`save()` 后返回新概率。
- 概率字段无数据库 CHECK 约束；`mastery_probability` 默认 `0.0`，取值范围由算法约定为 0–1。
- `__str__` 返回 `{student.username}-{knowledge_point.name}: {mastery_probability:.2f}`。

### TBL-020 BKTClassAnalytics

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `BKTClassAnalytics` |
| 所属 App | `bktModule`（AppConfig `label` 保留历史值 `BKTModule`） |
| 源码 | `bktModule/models.py` 的 `BKTClassAnalytics` |
| 实际表名 | `bkt_class_analytics` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='班级BKT分析'`；`verbose_name_plural='班级BKT分析'`；`db_table='bkt_class_analytics'`；`ordering` 未设置；`constraints` 无；`unique_together=('class_identifier','class_type','knowledge_point')`（迁移 0002 由 `('class_identifier','knowledge_point')` 改为三元组）；`indexes=[Index(fields=['class_identifier','class_type']), Index(fields=['knowledge_point']), Index(fields=['-calculated_at'])]`（迁移名 `bkt_class_a_class_i_668d7a_idx`、`bkt_class_a_knowled_7c7d73_idx`、`bkt_class_a_calcula_88fff4_idx`） |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `class_identifier` | `CharField(max_length=50)` | `varchar(50)` | 否 | 无 | 联合唯一成员；Meta 索引成员 | 班级标识符；`class_type='CLASS'` 时存 `className.code`，`GRADE` 时为年级标识 |
| `class_type` | `CharField(max_length=10, choices=[('GRADE','年级'),('CLASS','班级')], default='CLASS')` | `varchar(10)` | 否 | `'CLASS'` | 联合唯一成员；Meta 索引成员 | 班级类型 |
| `knowledge_point` | `ForeignKey(KnowledgePoint, on_delete=CASCADE)` | `bigint` | 否 | 无 | 外键索引（Django 默认）；联合唯一成员；Meta 索引 | 知识点，列名 `knowledge_point_id`；反向默认 `bktclassanalytics_set` |
| `student_count` | `PositiveIntegerField(default=0, verbose_name='学生人数')` | `int unsigned` | 否 | `0` | 无 | 学生人数 |
| `average_mastery` | `FloatField(default=0.0, verbose_name='平均掌握度')` | `double` | 否 | `0.0` | 无 | 平均掌握度 |
| `mastery_std` | `FloatField(default=0.0, verbose_name='掌握度标准差')` | `double` | 否 | `0.0` | 无 | 掌握度标准差 |
| `proficiency_rate` | `FloatField(default=0.0, help_text='掌握概率>0.8的学生比例')` | `double` | 否 | `0.0` | 无 | 熟练率 |
| `calculated_at` | `DateTimeField(auto_now=True, verbose_name='计算时间')` | `datetime(6)` | 否 | `auto_now` | Meta 索引（降序） | 计算时间 |

**关系**

- `knowledge_point` → `KnowledgePoint`，`on_delete=CASCADE`，不可空，反向默认 `bktclassanalytics_set`。
- `class_identifier` 是自由文本，不指向 `className`，数据库无外键约束。

**枚举与业务规则**

- 枚举 `CLASS_ID_CHOICES`（`class_type`）：`'GRADE'` 年级、`'CLASS'` 班级；默认 `'CLASS'`。
- 唯一性：`(class_identifier, class_type, knowledge_point)`；迁移 0002 先按新三元组清理重复行，再改用三元组唯一约束。
- 服务层 `BKTService.update_class_analytics`：`class_type='CLASS'` 时用 `className.objects.get(code=class_identifier)` 查班级并只统计 `user_attribute=1` 的成员；`class_type='GRADE'` 分支当前未按年级过滤，而是统计全部学生；`proficiency_rate` 按 `mastery_probability > 0.8` 的比例计算。
- `__str__` 返回 `{class_identifier}-{knowledge_point.name}: {average_mastery:.2f}`。

### TBL-021 MigrationHistory

**基本信息**

| 项 | 内容 |
| --- | --- |
| 模型类 | `MigrationHistory`（重构后仅定义于 `bktModule/models.py`；基线另在 `bktModule/migration_models.py` 有一份已删除） |
| 所属 App | `bktModule`（AppConfig `label` 保留历史值 `BKTModule`） |
| 源码 | `bktModule/models.py` 的 `MigrationHistory`（注册模型；基线 `bktModule/migration_models.py` 的同结构副本已删除） |
| 实际表名 | `bkt_migration_history` |
| 主键 | `id`（`BigAutoField`） |
| Meta 选项 | `verbose_name='迁移历史'`；`verbose_name_plural='迁移历史'`；`db_table='bkt_migration_history'`；`ordering=['-started_at']`；`constraints` 无；`unique_together` 无；`indexes` 无 |

**字段表**

| 字段名 | Django 字段类型 | MySQL 类型 | 可空 | 默认值 | 约束/索引 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | `bigint AUTO_INCREMENT` | 否 | 自增 | `PRIMARY KEY` | 主键 |
| `migration_type` | `CharField(max_length=20, choices=MIGRATION_TYPES, verbose_name='迁移类型')` | `varchar(20)` | 否 | 无 | 无 | 迁移类型 |
| `description` | `TextField(verbose_name='描述')` | `longtext` | 否 | 无 | 无 | 描述 |
| `status` | `CharField(max_length=10, choices=[('PENDING','待处理'),('RUNNING','进行中'),('SUCCESS','成功'),('FAILED','失败')], default='PENDING', verbose_name='状态')` | `varchar(10)` | 否 | `'PENDING'` | 无 | 状态 |
| `started_at` | `DateTimeField(auto_now_add=True, verbose_name='开始时间')` | `datetime(6)` | 否 | `auto_now_add` | Meta 排序 | 开始时间；默认按此字段降序 |
| `completed_at` | `DateTimeField(null=True, blank=True, verbose_name='完成时间')` | `datetime(6)` | 是 | `NULL` | 无 | 完成时间 |
| `error_message` | `TextField(blank=True, null=True, verbose_name='错误信息')` | `longtext` | 是 | `NULL` | 无 | 错误信息 |
| `records_processed` | `PositiveIntegerField(default=0, verbose_name='处理记录数')` | `int unsigned` | 否 | `0` | 无 | 处理记录数 |

**关系**

- 无外键或 M2M 关系，是独立的迁移历史记录表。

**枚举与业务规则**

- 枚举 `MIGRATION_TYPES`：`INITIAL` 初始数据迁移、`PARAMETER_UPDATE` 参数更新、`DATA_CLEANUP` 数据清理、`MODEL_CHANGE` 模型变更；当前 `bktModule/data_migration.py` 仅使用 `INITIAL` 与 `PARAMETER_UPDATE`，其余取值为预留。
- 枚举 `status`：`PENDING` 待处理、`RUNNING` 进行中、`SUCCESS` 成功、`FAILED` 失败；默认 `PENDING`。
- 使用方式：`BKTDataMigrationService` 与 `BKTParameterInitializationService` 创建记录时置 `RUNNING`，成功后写 `SUCCESS`、`records_processed`、`completed_at`，失败后写 `FAILED`、`error_message`、`completed_at`。
- `__str__` 返回 `{migration_type} - {status}`。
- 重复定义（历史）：基线 `bktModule/migration_models.py` 中的同名模型字段与 Meta 与 `models.py` 完全一致，但未被任何模块导入，Django 不会注册；重构后该文件已删除，仅保留 `models.py` 中的版本（对应迁移 `0001_initial` 与后台注册）。详见附录 C。

### 4.4 迁移说明

各 App 的迁移文件数量与关键迁移如下（文件数量不含 `__init__.py`）：

| App | 迁移文件数 | 关键迁移 / 数据迁移 |
| --- | --- | --- |
| `userManageModule` | 17 | 0001 ~ 0016，另有覆盖 0001 ~ 0014 的 squash 文件；无 RunPython 数据迁移 |
| `questionManageModule` | 14 | 0001 ~ 0014；关系反转、知识点/掌握度/授权学生；无 RunPython 数据迁移 |
| `gradingModule` | 5 | 0001 ~ 0005；0004 状态归一化与 0005 占位图清理为 RunPython 数据迁移 |
| `assignmentAndClassModule` | 9 | 0001 ~ 0009；0009 清理重复行并加唯一约束为 RunPython 数据迁移 |
| `bktModule`（`label='BKTModule'`） | 2 | 0001 建表、0002 清理重复行并补 `class_type` 联合唯一，为 RunPython 数据迁移 |
| `dktModule` | 0 | 无 `migrations` 目录，无数据表 |
| 合计 | 47 | 4 个数据迁移文件（grading 0004、grading 0005、assignment 0009、BKT 0002），其余为结构迁移 |

#### 4.4.1 userManageModule

- 迁移起点 `0001_initial` 定义早期 `class_name`、`teacher`、`students`；`0002` 创建 `User`；`0004` 改为继承 `AbstractUser` 的完整用户字段并接入 `auth`；`0007` 把 `class_name` 重命名为 `className`；`0012` 把 `User.class_in` 从外键改为 M2M（生成 M2M-01）；`0013` 增加 `className.code`、修正 `created_by` 非空并显式设置 `db_table='userManageModule_classname'`；`0014` 增加 `className.grade`、`description`、`homeroom_teacher` 并创建 `ClassTeacher`；`0015` 移除 `classname.created_at` 的临时默认值并移除 `user.password`、`user.username` 的临时默认值；`0016` 增加 `User.uid`。
- squash 迁移 `0001_initial_squashed_0014_alter_classname_options_classname_description_and_more.py` 的 `replaces` 列出 0001 ~ 0014：新库迁移时 Django 优先使用 squash 节点记录 0001 ~ 0014，再执行依赖其上的 0015、0016；原始 0001 ~ 0014 文件仍被保留，供已执行过旧迁移的数据库识别。依赖声明为 `auth.0012_alter_user_first_name_max_length`。
- 该 App 没有 RunPython 数据迁移；`user_attribute` 的枚举变化通过 `AlterField` 完成（0006、0008、0009、0010）。

#### 4.4.2 questionManageModule

- `0001_initial` 创建 `Problem`、`ProblemType`、`ProblemTag`、`Subject`、`ScoringPoint`、`ProblemContent`、`ProblemAttachment`、`Answer`，其中 `ScoringPoint`、`ProblemContent`、`ProblemAttachment` 带 `problem` 外键，`Answer` 为 `OneToOneField` 指向 `Problem`。
- `0004_remove_problem_questionman_creator_32f694_idx_and_more` 反转关系：移除 `Answer`、`ProblemAttachment`、`ProblemContent`、`ScoringPoint` 的 `problem` 字段，改为 `Problem` 持有 `answer`、`attachment`、`content`、`scoringPoint` 四个可空外键；删除 `creator` 索引并增加 `subject` 索引。
- `0007` 曾为 `ProblemContent` 增加 `problem` 外键并调整 `Problem.content` 的 `related_name`，`0008` 撤销该字段并把 `Problem.content` 的 `related_name` 改为 `problems`。
- `0009` 增加 `Problem.got_points` 并统一多个字段的 `verbose_name`；`0010` 增加 `Problem.is_active`；`0011` 创建 `KnowledgePoint` 并建立 `Problem.knowledge_points` M2M（M2M-05）；`0012` 创建 `StudentMastery`；`0013` 增加 `Subject.authorized_students` M2M（M2M-06，依赖声明引用 `userManageModule.0001_initial`）；`0014` 将 `ScoringPoint` 的 `ordering` 从 `['problem','order']` 改为 `['order']`（文件头标注由 Django 6.0.6 生成）。
- 该 App 无 RunPython 数据迁移；JSONField 曾在 0002 使用 `django_jsonfield_backport.models.JSONField`，0003 改回 `models.JSONField`。

#### 4.4.3 gradingModule

- `0001_initial` 创建 `Submission`，旧状态 choices 为 `PENDING`、`GRADING`、`ACCEPTED`、`WRONG_ANSWER`、`COMPILE_ERROR`、`RUNTIME_ERROR`；`0002` 增加 `choose_answer`，把 `submitted_image` 默认值设为 `default_submissionImage.png`、`submitted_text` 默认值设为 `''`；`0003` 扩展状态 choices（新增 `SUBMITTED`、`GRADED` 等 8 项）。
- `0004_normalize_submission_status`（数据迁移 + AlterField）：
  - 先把 `status='SUBMITTED'` 的记录更新为 `PENDING`；
  - 再把 `ACCEPTED` / `WRONG_ANSWER` 记录逐条处理：`ACCEPTED` 且 `score is None` 时补 `score=problem.points`（缺失时 0）；`WRONG_ANSWER` 且 `score is None` 时补 `score=0`；随后统一把 `status` 改为 `GRADED` 并 `save(update_fields=['status','score'])`；
  - `forwards` 之后字段 choices 收敛为现行 5 项；`backwards` 为空实现（注释说明对错信息已折叠进分数，无法无损回滚）；批量大小 `BATCH_SIZE=500`。
- `0005_alter_submission_submitted_image`（数据迁移 + AlterField）：把 `submitted_image` 默认值改为 `None`，并用 RunPython 将历史值 `default_submissionImage.png` 与 `submissions/default_submissionImage.png` 分批置为 `NULL`；反向为 `noop`（文件头标注由 Django 6.0.6 生成）。

#### 4.4.4 assignmentAndClassModule

- `0001_initial` 创建 `Assignment`、`AssignmentStatus`，早期 `AssignmentStatus` 含 `status`（pending/submitted/graded）、`score`、`submitted_at`；`0005` 增加 `Assignment.problem`，并为 `AssignmentStatus` 增加 `answer_content`、`answer_data`、`feedback`、`score` 等字段；`0006` 增加 `choose_answer`。
- `0007_remove_assignmentstatus_answer_content_and_more` 移除 `AssignmentStatus` 的 `answer_content`、`answer_data`、`choose_answer`、`feedback`、`score`、`status`，增加 `submission` 外键（可空，依赖 `gradingModule.0002`）。
- `0008` 增加 `Assignment.custom_prompt`。
- `0009_alter_assignmentstatus_options_and_more`（数据迁移 + 约束）：先执行 `dedupe_assignment_status`，按 `(assignment_id, student_id)` 找出重复组，优先保留已有 `submission_id` 的行，否则保留按 `submitted_at`、`id` 倒序的第一行，其余删除（无外键指向 `AssignmentStatus`）；随后 `AddConstraint` 建立 `UniqueConstraint(fields=('assignment','student'), name='uniq_assignmentstatus_assignment_student')`；反向为 `noop`（文件头标注由 Django 6.0.6 生成）；依赖 `gradingModule.0005` 与 `AUTH_USER_MODEL`。

#### 4.4.5 bktModule（历史 `app_label` 保留 `BKTModule`）

- `0001_initial` 一次创建 5 张表：`bkt_knowledge_model`、`bkt_learning_trace`、`bkt_student_state`、`bkt_class_analytics`、`bkt_migration_history`；其中 `BKTClassAnalytics` 初始 `unique_together=('class_identifier','knowledge_point')`；依赖 `questionManageModule.0013` 与 `AUTH_USER_MODEL`。
- `0002_alter_bktclassanalytics_unique_together`（数据迁移 + 约束）：先按 `(class_identifier, class_type, knowledge_point_id)` 清理重复行，保留按 `calculated_at`、`id` 倒序的第一行；再把 `unique_together` 改为 `('class_identifier','class_type','knowledge_point')`；反向 `noop`；依赖 `questionManageModule.0014`（文件头标注由 Django 6.0.6 生成）。
- 两个迁移文件均为结构迁移；基线 `bktModule/migration_models.py` 的重复 `MigrationHistory` 没有对应迁移（该文件重构后已删除）。
- 该 App 的目录与 `name` 为 `bktModule`，AppConfig `label` 保留 `BKTModule`；迁移文件中的 `app_label`、依赖标识（如 `BKTModule.0001_initial`、`BKTModule.0002`）与数据库 `django_migrations` 记录均保持不变，不修改迁移文件内容与 `db_table`，本轮不生成新迁移（见 [DOC-10](./10-modularization.md)）。

#### 4.4.6 跨 App 迁移依赖

- `questionManageModule.0001` 依赖 `userManageModule.0003`；`questionManageModule.0013` 依赖 `userManageModule.0001_initial`（该节点被 squash 文件替换，Django 加载器按 squash 替换关系解析依赖）。
- `gradingModule.0001` 依赖 `questionManageModule.0008`；`assignmentAndClassModule.0007` 依赖 `gradingModule.0002`；`assignmentAndClassModule.0009` 依赖 `gradingModule.0005`。
- `BKTModule.0001` 依赖 `questionManageModule.0013`；`BKTModule.0002` 依赖 `questionManageModule.0014`。
- 共 4 个 RunPython 数据迁移文件（grading 0004、grading 0005、assignment 0009、BKT 0002），其反向操作均为空实现，回滚不会恢复被清理或归一的旧数据。

## 5. 数据模型

本卷第 4 节即字段级权威数据字典，注册表见 [DOC-00 第 5 节](./00-document-standard.md#5-数据表注册表冻结)。

| 编号 | 模型 | 编号 | 模型 | 编号 | 模型 |
| --- | --- | --- | --- | --- | --- |
| [TBL-001](./02-data-model.md#tbl-001-user) | `User` | [TBL-002](./02-data-model.md#tbl-002-classname) | `className` | [TBL-003](./02-data-model.md#tbl-003-classteacher) | `ClassTeacher` |
| [TBL-004](./02-data-model.md#tbl-004-subject) | `Subject` | [TBL-005](./02-data-model.md#tbl-005-knowledgepoint) | `KnowledgePoint` | [TBL-006](./02-data-model.md#tbl-006-problemtype) | `ProblemType` |
| [TBL-007](./02-data-model.md#tbl-007-problemtag) | `ProblemTag` | [TBL-008](./02-data-model.md#tbl-008-problemcontent) | `ProblemContent` | [TBL-009](./02-data-model.md#tbl-009-answer) | `Answer` |
| [TBL-010](./02-data-model.md#tbl-010-scoringpoint) | `ScoringPoint` | [TBL-011](./02-data-model.md#tbl-011-problemattachment) | `ProblemAttachment` | [TBL-012](./02-data-model.md#tbl-012-problem) | `Problem` |
| [TBL-013](./02-data-model.md#tbl-013-studentmastery) | `StudentMastery` | [TBL-014](./02-data-model.md#tbl-014-assignment) | `Assignment` | [TBL-015](./02-data-model.md#tbl-015-assignmentstatus) | `AssignmentStatus` |
| [TBL-016](./02-data-model.md#tbl-016-submission) | `Submission` | [TBL-017](./02-data-model.md#tbl-017-bktknowledgemodel) | `BKTKnowledgeModel` | [TBL-018](./02-data-model.md#tbl-018-learningtrace) | `LearningTrace` |
| [TBL-019](./02-data-model.md#tbl-019-bktstudentstate) | `BKTStudentState` | [TBL-020](./02-data-model.md#tbl-020-bktclassanalytics) | `BKTClassAnalytics` | [TBL-021](./02-data-model.md#tbl-021-migrationhistory) | `MigrationHistory` |

中间表 M2M-01 ~ M2M-06 见[附录 A](#附录-a-自动生成的中间表m2m)，Django 内置表见[附录 B](#附录-b-django-内置表清单)。

## 6. 接口

无（接口见 [DOC-08](./08-api-spec.md)）。

## 7. 权限、事务与异常

### 7.1 权限相关的数据约束

- 本卷不定义接口权限；接口鉴权、角色权限、认证通道见 [DOC-03](./03-user-and-auth.md) 与 [DOC-08](./08-api-spec.md)。
- 角色以 `User.user_attribute` 整型字段为准（0–4），不依赖 Django `auth_permission`；`AbstractUser` 继承的 `groups`、`user_permissions` 仍会生成 M2M-02、M2M-03 两张表。
- 模型中的 `limit_choices_to={'user_attribute': 2}`（`className.homeroom_teacher`、`ClassTeacher.teacher`）仅作用于 Django 表单/Admin 的候选过滤，不是数据库约束，直接写库可以绕过。
- 学生可见题目由 `Subject.authorized_students`（M2M-06）控制，题目上下架由 `Problem.is_active` 控制；二者都是数据层字段语义，权限校验代码见 DOC-04。

### 7.2 数据完整性约束

- 主键：所有业务表使用 `BigAutoField`（`id`，`bigint AUTO_INCREMENT`），由 `settings.DEFAULT_AUTO_FIELD` 统一。
- 唯一约束：
  - `User.username`、`User.uid`、`User.openid`；
  - `className.code`；
  - `ClassTeacher (class_obj, teacher, subject)`（`unique_together`）；
  - `Subject.name`、`Subject.code`；
  - `ProblemType.name`、`ProblemType.code`；
  - `ProblemTag.name`；
  - `StudentMastery (student, knowledge_point)`（`unique_together`）；
  - `AssignmentStatus (assignment, student)`（命名约束 `uniq_assignmentstatus_assignment_student`）；
  - `BKTKnowledgeModel.knowledge_point`（`OneToOneField`）；
  - `BKTStudentState (student, knowledge_point)`（`unique_together`）；
  - `BKTClassAnalytics (class_identifier, class_type, knowledge_point)`（`unique_together`）。
- 外键删除策略分布：`CASCADE`（`className.created_by`、`ClassTeacher.class_obj`、`ClassTeacher.teacher`、`KnowledgePoint.subject`、`StudentMastery` 两端、`Assignment.teacher`、`Assignment.target_class`、`AssignmentStatus` 三端、`Submission.problem`、`Submission.student`、`BKTKnowledgeModel.knowledge_point`、`LearningTrace` 两端、`BKTStudentState` 两端、`BKTClassAnalytics.knowledge_point`）；`PROTECT`（`Problem.problem_type`、`Problem.subject`、`Problem.creator`、`Assignment.problem`）；`SET_NULL`（`className.homeroom_teacher`、`Problem.content`、`Problem.scoringPoint`、`Problem.answer`、`Problem.attachment`、`KnowledgePoint.parent`）。
- 外键列由 Django 默认建索引；`OneToOneField` 额外建唯一索引；M2M 中间表对两端组合建唯一约束（见附录 A）。
- 应用层校验：所有 `choices`（`gender`、`user_attribute`、`difficulty`、`Submission.status`、`LearningTrace.outcome`、`BKTClassAnalytics.class_type`、`MigrationHistory.migration_type/status`）、`limit_choices_to`、`blank`、`max_length` 均由 Django 模型/表单校验执行；全项目模型与迁移均未使用 `CheckConstraint`，数据库不会拒绝 choices 之外的值，也不会拒绝负数/越界分数与概率。
- 空值约定：不同表存在 `null=True, blank=True` 与仅 `blank=True` 混用（如 `ProblemType.description`、`ProblemContent` 非空；`Subject.description`、`Assignment.description`、`Submission.feedback` 可空）；数据库只按列是否可空执行约束。

### 7.3 事务与异常

- 事务模式：`settings.py` 未开启 `ATOMIC_REQUESTS`，请求默认按 Django autocommit 执行；需要原子性的流程由服务层显式使用 `transaction.atomic()`（例如 `BKTService.process_learning_event`、`BKTDataMigrationService.migrate_existing_submissions`）。接口事务边界与失败降级见 DOC-05、DOC-06。
- 迁移事务：MySQL 的 DDL 不具备事务回滚能力；数据迁移（RunPython）在失败后可能留下部分更新，执行前应备份，失败后按各迁移函数的幂等逻辑核对并处理。四个数据迁移的 `backwards` 均为 `noop`/空实现，回滚只回滚结构（如可逆的 `AlterField`/`AlterUniqueTogether`），不会恢复归一化或去重前的数据。
- 时间字段：`auto_now_add` / `auto_now` 由 Django 在保存时写入并覆盖调用方传入值；`USE_TZ=True`，时间以 UTC 入库，展示层按 `Asia/Shanghai` 转换。
- 并发与唯一性：`AssignmentStatus` 唯一约束用于防止并发 `get_or_create` 产生重复行，业务层遇到 `IntegrityError` 时应按唯一冲突处理；`User.uid` 与 `className.code` 的唯一性依赖应用层循环查重，没有数据库序列/锁保护，高并发下仍需捕获唯一冲突并重试。
- 删除异常：删除被 `PROTECT` 引用的记录（如被 `Problem` 引用的 `ProblemType`、`Subject`、`User`，或被 `Assignment.problem` 引用的 `Problem`）会抛出 `ProtectedError`；删除 `Problem` 会级联删除其 `Submission`（进而级联删除关联的 `AssignmentStatus`），与软删除约定存在冲突，需按业务规则避免物理删除。
- 数据格式异常：`JSONField` 非合法 JSON 会被 MySQL 拒绝；`CharField` 超长在 MySQL 严格模式下报错；`BigIntegerField` 手机号超出范围会报错；`Submission.score_ratio` 在 `problem.points` 为空或 `<=0` 时返回 `None` 而非抛异常。

## 8. 约束与已知问题

以下均以基线代码与迁移为准，经核对确认：

| 项 | 代码事实 | 影响 / 建议 |
| --- | --- | --- |
| 旧文档的用户表名 | `database_models.md` 写 `User` 表名为 `auth_user`；实际 `AUTH_USER_MODEL='userManageModule.User'`，表名为 `userManageModule_user`，主键 `BigAutoField` | 旧文档错误，以本卷与 DOC-00 为准 |
| 旧文档的模型数量 | 旧文档写「18 个 Django ORM 模型 + 2 个 PyTorch 模型」；实际注册业务表 21 张（TBL-001 ~ TBL-021），`dktModule` 两个类为 `nn.Module` 不是 ORM 模型 | 旧文档过期，见附录 C |
| `MigrationHistory` 重复定义（已消除） | `bktModule/models.py` 与 `bktModule/migration_models.py` 基线各定义一次，字段与 Meta 一致，均映射 `bkt_migration_history`；`migration_models.py` 未被任何模块导入，Django 只注册 `models.py` 版本 | 重构后已删除 `migration_models.py`，重复注册/漂移风险消除 |
| `AssignmentStatus` 历史字段 | 迁移 0007 移除 `status`、`score`、`answer_content`、`answer_data`、`feedback`、`choose_answer`；模型只保留 `assignment`、`submission`、`student`、`submitted_at`；「未提交」用纯常量 `NOT_SUBMITTED` 表示，无对应数据库列 | 旧代码或查询若仍按 `AssignmentStatus.status` 过滤会失效；状态统一读 `Submission.status`；`NOT_SUBMITTED` 仅用于展示/序列化 |
| `AssignmentStatus.submission` 删除语义 | `ForeignKey(Submission, on_delete=CASCADE, null=True, blank=True)`；可空但删除提交时级联删除状态行 | 删除 `Submission` 会连带删除学生作业状态，可能造成作业状态丢失；按业务应避免删除已关联的提交，重构时评估 `SET_NULL` |
| `Submission.status` 历史遗留与 DB 约束 | 当前 5 个取值仅由 `choices` 与类常量约束，无数据库 CHECK 约束；历史值由迁移 0004 归一化（`SUBMITTED→PENDING`、`ACCEPTED/WRONG_ANSWER→GRADED` 并补分数），`LEGACY_STATUS_ALIASES` 保留兼容映射；`normalize_status` 对未知值原样返回大写 | 数据库仍可写入任意字符串；筛选历史数据使用 `status_filter_values`；新代码不得写旧值 |
| `Submission` 缺少索引与范围约束 | `student`、`problem` 仅有外键列默认索引，`status` 无任何索引，也没有 `status` 组合索引或 `submitted_time` 索引；`score` 无范围约束 | 按状态/学生高频查询可能全表扫描；重构时评估组合索引与分数约束 |
| `AssignmentStatus` 唯一约束 | 迁移 0009 在去重后建立 `(assignment, student)` 唯一约束，此前版本没有唯一性保证 | 新库/已迁移库受约束保护；旧库升级必须执行 0009；并发写入需要捕获唯一冲突 |
| `Problem` 关系方向倒置 | 迁移 0004 后 `ProblemContent`/`Answer`/`ScoringPoint`/`ProblemAttachment` 上没有 `problem` 外键；由 `Problem` 持有可空 `SET_NULL` 外键；删除 `Problem` 不会删除这些关联记录，可能留下无引用元数据 | 旧文档把 `ScoringPoint.problem` 列为外键是过期描述；如业务需要随题清理，应在应用层处理 |
| `Problem` 删除与软删除冲突 | `Problem.is_active` 是软删除标志，但 `Submission.problem` 为 `CASCADE`、`Assignment.problem` 为 `PROTECT`：物理删除已布置题目会被 `Assignment` 阻止，删除无作业引用的题目却会级联删除提交记录 | 与「软删除优先」约定不一致；重构/清理时应只做上下架，不物理删除 |
| `Problem.scoringPoint` 与 `Problem.got_points` | `scoringPoint` 字段名为驼峰；`got_points` 仅在模型与迁移 0009 中出现，当前代码无读写引用；`Problem.title` 允许 `NULL`；`create_time` 同时 `auto_now_add=True` 与 `null=True` | 字段命名/可空历史遗留；`got_points` 可评估删除或明确用途；`title` 为空会影响展示与 `Submission.__str__` |
| `Problem` 索引缺口 | 迁移 0004 删除了 `creator` 索引，最终仅有 `problem_type`、`subject`、`difficulty` 三个 Meta 索引；`is_active`、`create_time` 无索引 | 软删除过滤与默认排序字段无索引，题目量大时需评估补充 |
| `StudentMastery.mastery_level` 语义 | `verbose_name` 写「掌握度评分(1-5)」，但模型默认 `0.0`，无 CHECK 约束；`MasteryService.calculate_mastery` 在无已批改提交时返回 `0.0`，否则 `ratio*5` 保留一位小数且最低 1.0；`(student, knowledge_point)` 唯一但 `knowledge_point` 单列无独立索引 | 读侧需容忍 `0.0`；若业务要求严格 1–5 应加校验与回填；按知识点聚合的查询可评估索引 |
| `User` 字段历史遗留 | `last_login`（框架）与 `last_login_time`（`auto_now=True`，任何保存都刷新）并存；`phone` 默认占位值 `13500000000` 且无唯一约束；`openid` 可空唯一；`uid` 可空唯一且依赖 `save()` 生成；`user_attribute` 无 DB CHECK；`className.created_by` 为 `CASCADE`（删除创建者会删除班级） | 新旧登录时间字段语义需统一；手机号/uid 需要应用层唯一与并发保护；删除用户前需评估班级/作业/提交级联影响 |
| `ClassTeacher.subject` 非外键 | `subject` 为 `CharField(50)` 文本，不关联 `Subject`；`teacher`/`className.homeroom_teacher` 的 `limit_choices_to` 不是数据库约束 | 科目名称可自由填写、可能与 `Subject.name` 不一致；重构时评估改为外键或枚举 |
| BKT 冗余索引 | `BKTKnowledgeModel` 对 `knowledge_point` 同时有 `OneToOne` 唯一索引与显式 `Index(fields=['knowledge_point'])`；`BKTStudentState` 对 `(student, knowledge_point)` 同时有 `unique_together` 与显式同名组合索引；`BKTClassAnalytics` 对 `(class_identifier, class_type)` 的显式索引是三元组唯一约束的前缀 | 存在冗余索引占用空间与写入开销；评估保留唯一约束索引、删除重复普通索引 |
| `LearningTrace.submission_id` 非外键且无去重 | `submission_id` 是 `PositiveIntegerField`，无外键、无索引、无唯一约束；`attempt_time` 为 `auto_now_add=True`，`BKTDataMigrationService` 传入 `submission.submitted_time` 会被覆盖；重复批改/迁移可能重复写入轨迹 | 可能出现悬空提交 ID 或重复学习轨迹；`docs/PROJECT_MEMORY.md` 待办 P1「批改任务幂等性」仍未闭环，重构时应评估 `(submission_id, knowledge_point)` 唯一约束与时间字段改为可显式指定 |
| BKT 概率范围无约束 | `p_L0`、`p_T`、`p_G`、`p_S`、`decay_factor`、`mastery_probability`、`predicted_performance`、`average_mastery` 等均为无 CHECK 约束的浮点列 | 非法概率可由直接写库或算法缺陷写入；应用层需校验 0–1 |
| `BKTClassAnalytics` 的年级统计 | `class_type='CLASS'` 时 `class_identifier` 为 `className.code`；`class_type='GRADE'` 时服务层当前分支统计全部 `user_attribute=1` 学生，未按年级过滤 | 年级维度统计口径与命名不完全一致；详见 DOC-06 |
| 迁移文件头与版本声明 | `questionManageModule.0014`、`gradingModule.0005`、`assignmentAndClassModule.0009`、`BKTModule.0002` 文件头标注由 Django 6.0.6 生成，而项目 `settings.py` 基于 Django 4.2.21 | 迁移操作使用的 API 与 Django 4.2 兼容，但工具链版本不一致；升级/降级前应确认生成版本差异，建议统一工具链 |
| 无 `CheckConstraint` | 全部模型与迁移均未定义数据库 CHECK 约束，唯一数据库级约束来自 `unique_together`、`UniqueConstraint`、`OneToOneField` 与外键 | 业务不变量（状态枚举、分数/概率范围、mastery 1–5）全靠应用层 |

## 9. 关联文档

- 文档：
  - [DOC-00 设计文档规范](./00-document-standard.md)
  - [DOC-01 系统架构](./01-architecture.md)
  - [DOC-03 用户与认证](./03-user-and-auth.md)
  - [DOC-04 题库](./04-question-bank.md)
  - [DOC-05 作业与批改](./05-assignment-and-grading.md)
  - [DOC-06 BKT](./06-bkt.md)
  - [DOC-07 DKT 与推荐](./07-dkt-and-recommendation.md)
  - [DOC-08 接口规范](./08-api-spec.md)
  - [99 文档与代码差异清单](./99-doc-code-diff.md)
- 数据表：
  - 用户与班级：[TBL-001 User](./02-data-model.md#tbl-001-user)、[TBL-002 className](./02-data-model.md#tbl-002-classname)、[TBL-003 ClassTeacher](./02-data-model.md#tbl-003-classteacher)
  - 题库：[TBL-004 Subject](./02-data-model.md#tbl-004-subject)、[TBL-005 KnowledgePoint](./02-data-model.md#tbl-005-knowledgepoint)、[TBL-006 ProblemType](./02-data-model.md#tbl-006-problemtype)、[TBL-007 ProblemTag](./02-data-model.md#tbl-007-problemtag)、[TBL-008 ProblemContent](./02-data-model.md#tbl-008-problemcontent)、[TBL-009 Answer](./02-data-model.md#tbl-009-answer)、[TBL-010 ScoringPoint](./02-data-model.md#tbl-010-scoringpoint)、[TBL-011 ProblemAttachment](./02-data-model.md#tbl-011-problemattachment)、[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)
  - 作业与批改：[TBL-014 Assignment](./02-data-model.md#tbl-014-assignment)、[TBL-015 AssignmentStatus](./02-data-model.md#tbl-015-assignmentstatus)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)
  - BKT：[TBL-017 BKTKnowledgeModel](./02-data-model.md#tbl-017-bktknowledgemodel)、[TBL-018 LearningTrace](./02-data-model.md#tbl-018-learningtrace)、[TBL-019 BKTStudentState](./02-data-model.md#tbl-019-bktstudentstate)、[TBL-020 BKTClassAnalytics](./02-data-model.md#tbl-020-bktclassanalytics)、[TBL-021 MigrationHistory](./02-data-model.md#tbl-021-migrationhistory)
- 代码目录：
  - [userManageModule/](../../userManageModule/)（`models.py`、`migrations/`）
  - [questionManageModule/](../../questionManageModule/)（`models.py`、`migrations/`）
  - [assignmentAndClassModule/](../../assignmentAndClassModule/)（`models.py`、`migrations/`）
  - [gradingModule/](../../gradingModule/)（`models.py`、`migrations/`）
  - [bktModule/](../../bktModule/)（`models.py`、`data_migration.py`、`migrations/`；`migration_models.py` 已删除）
  - [dktModule/](../../dktModule/)（`models.py` 为 shim、`ml/network.py` 定义 PyTorch 模块，非数据表）
  - [IntelligentHomeworkGradingSystem/](../../IntelligentHomeworkGradingSystem/)（`settings.py`）

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |

## 附录 A 自动生成的中间表（M2M）

以下中间表由 Django 自动创建，不占 TBL 编号；列结构与约束为按 Django 规则推导，以实际数据库为准。

| 编号 | 表名 | 来源字段 | 两端 | 中间表列与约束（推导） | 说明 |
| --- | --- | --- | --- | --- | --- |
| M2M-01 | `userManageModule_user_class_in` | `User.class_in` | `User` ↔ `className` | `id`（`bigint AUTO_INCREMENT` 主键）；`user_id`（`bigint` 非空）；`classname_id`（`bigint` 非空）；`(user_id, classname_id)` 唯一；两列外键索引 | `User` 中未设置 `through`；反向 `className.members` |
| M2M-02 | `userManageModule_user_groups` | `AbstractUser.groups` | `User` ↔ `auth.Group` | `id` 主键；`user_id`、`group_id`（`bigint`）；`(user_id, group_id)` 唯一；外键索引 | Django 认证组关系；项目权限判断未使用 |
| M2M-03 | `userManageModule_user_user_permissions` | `AbstractUser.user_permissions` | `User` ↔ `auth.Permission` | `id` 主键；`user_id`、`permission_id`（`bigint`）；`(user_id, permission_id)` 唯一；外键索引 | Django 用户权限关系；项目权限判断未使用 |
| M2M-04 | `questionManageModule_problem_tags` | `Problem.tags` | `Problem` ↔ `ProblemTag` | `id` 主键；`problem_id`、`problemtag_id`（`bigint`）；`(problem_id, problemtag_id)` 唯一；外键索引 | 未设置 `related_name`，反向默认 `problem_set` |
| M2M-05 | `questionManageModule_problem_knowledge_points` | `Problem.knowledge_points` | `Problem` ↔ `KnowledgePoint` | `id` 主键；`problem_id`、`knowledgepoint_id`（`bigint`）；`(problem_id, knowledgepoint_id)` 唯一；外键索引 | 反向 `knowledge_point.problems` |
| M2M-06 | `questionManageModule_subject_authorized_students` | `Subject.authorized_students` | `Subject` ↔ `User` | `id` 主键；`subject_id`、`user_id`（`bigint`）；`(subject_id, user_id)` 唯一；外键索引 | 反向 `user.authorized_subjects`；控制学生可见题目范围 |

## 附录 B Django 内置表清单

以下表由 `INSTALLED_APPS` 中的 Django 内置应用生成，不占 TBL 编号。

| 表名 | 用途 |
| --- | --- |
| `auth_group` | Django 认证组表，存放用户组名称；被 `User.groups`（M2M-02）引用，本项目未使用自定义权限体系。 |
| `auth_group_permissions` | `auth_group` 与 `auth_permission` 的多对多中间表。 |
| `auth_permission` | Django 权限项表（按 `content_type` 与 `codename` 定义权限），被 `User.user_permissions`（M2M-03）引用。 |
| `django_admin_log` | Django Admin 后台操作日志（增删改记录），记录操作人、对象与变更内容。 |
| `django_content_type` | Django 模型类型注册表（`app_label` + `model`），是权限与 contenttypes 框架的基础。 |
| `django_migrations` | 迁移系统状态表，记录每个 App 已应用的迁移名称与应用时间。 |
| `django_session` | Session 会话表，存储 `session_key`、序列化会话数据与过期时间，网页端 Session 认证使用。 |

## 附录 C 差异与注意点

| 项 | 旧文档 / 表象 | 代码事实 | 去向 |
| --- | --- | --- | --- |
| `User` 实际表名 | 根目录旧文档 `database_models.md` 写 `auth_user`（Django 默认） | `AUTH_USER_MODEL='userManageModule.User'`，表名 `userManageModule_user`；主键 `BigAutoField` | 本卷 TBL-001；DOC-03 |
| 旧文档模型总数 | 旧文档写「18 个 Django ORM 模型 + 2 个 PyTorch 模型」 | 实际 21 张业务表（TBL-001 ~ TBL-021）；`dktModule` 的 `DKTModel`、`DKT` 是 `torch.nn.Module`，不是数据库模型 | 本卷 3.3 与附录 C；DOC-07 |
| `MigrationHistory` 重复定义（已消除） | 基线两个文件各有一个同名模型 | `bktModule/models.py` 与 `bktModule/migration_models.py` 字段、choices、Meta 一致，均映射 `bkt_migration_history`；重构后 `migration_models.py` 已删除，Django 仅注册 `models.py` 版本 | 本卷 TBL-021；DOC-06；99 差异清单 |
| `ScoringPoint` 关系与排序 | 旧文档列 `ScoringPoint.problem` 外键与 `ordering=['problem','order']` | 迁移 0004 移除 `ScoringPoint.problem` 外键；`Problem.scoringPoint` 为 `Problem` 侧可空外键；迁移 0014 将 `ordering` 改为 `['order']` | 本卷 TBL-010、TBL-012 |
| `Answer` / `ProblemContent` / `ProblemAttachment` 关系 | 旧文档未记录 0004 的关系反转与 0008 的再次调整 | 迁移 0004 反转关系，0008 移除 `ProblemContent.problem`；当前均为 `Problem` 侧可空外键（`SET_NULL`） | 本卷 TBL-008、TBL-009、TBL-011、TBL-012 |
| `BKTClassAnalytics` 唯一约束 | 旧文档写 `unique_together = ('class_identifier', 'knowledge_point')` | 迁移 0002 已改为 `('class_identifier', 'class_type', 'knowledge_point')` 并先清理重复行 | 本卷 TBL-020；DOC-06 |
| `Assignment` / `AssignmentStatus` 字段 | 旧文档 `Assignment` 未列 `problem`、`custom_prompt` | `Assignment.problem` 由迁移 0005 增加（`PROTECT`、可空），`custom_prompt` 由 0008 增加；`AssignmentStatus` 0007 后无 `status`/`score` 等旧字段，仅保留 `assignment`、`submission`、`student`、`submitted_at` | 本卷 TBL-014、TBL-015；DOC-05 |
| `Submission` 状态与默认图 | 旧文档未完整记录历史状态；早期迁移有 `ACCEPTED`/`WRONG_ANSWER` 与 `default_submissionImage.png` | 迁移 0004 归一化为 5 个批改流程状态并补齐分数；0005 将 `submitted_image` 默认值改为 `None` 并清理占位路径；`LEGACY_STATUS_ALIASES` 仅用于兼容读取 | 本卷 TBL-016；DOC-05 |
| `userManageModule` squash 迁移 | 目录同时存在 `0001_initial.py` 与 `0001_initial_squashed_0014_*.py`，编号 0002 ~ 0014 也在 | squash 文件 `replaces` 覆盖 0001 ~ 0014；0015、0016 以 squash 为依赖；原文件保留供旧库识别，不能贸然删除 | 本卷 4.4.1、4.4.6 |
| 迁移依赖引用被替换节点 | `questionManageModule.0013` 的依赖写 `('userManageModule', '0001_initial')` | `0001_initial` 已被 squash 文件 `replaces`；Django 加载器按 squash 替换关系解析依赖，保留原文件是解析前提 | 本卷 4.4.6 |
| 迁移文件生成版本 | 项目基于 Django 4.2.21 | `questionManageModule.0014`、`gradingModule.0005`、`assignmentAndClassModule.0009`、`BKTModule.0002` 文件头标注由 Django 6.0.6 生成 | 本卷 4.4；重构前确认/统一工具链 |
| `dktModule` 模型 | 旧文档把 `DKTModel`/`DKT` 写在数据库模型文档中 | 二者为 `torch.nn.Module`（当前实现含 `interaction_emb`、双层 GRU、`score` 线性层等，旧文档的简化结构已过期）；无 Django 表、无迁移、无 `migrations` 目录 | DOC-07 |
| `LearningTrace` 关联提交 | 字段名 `submission_id` 容易被误认为外键 | 实际是 `PositiveIntegerField` 普通整数列，无外键/索引/唯一约束；`attempt_time` 的 `auto_now_add=True` 会覆盖迁移传入的历史时间 | 本卷 TBL-018、第 8 节；DOC-06 |
| 命名与可空约定不一致 | 代码中 `className`（模型小写开头）、`Problem.scoringPoint`、`User.wx_nickName`、`LearningTrace.submission_id` 为驼峰/小写命名；部分文本字段 `null=True`，部分仅 `blank=True`；`ProblemTag.created_at` 的 `verbose_name` 误写「最新更新时间」；`Problem.got_points` 无业务引用 | 以代码为准，字段名与迁移保持一致；重构时统一命名与空值策略前需做兼容评估 | 本卷第 8 节；99 差异清单 |
| 业务不变量缺少数据库约束 | 仅 `unique_together`、`UniqueConstraint`、`OneToOneField` 与外键为数据库级约束 | 无任何 `CheckConstraint`；状态枚举、难度、性别、角色、概率范围、`mastery_level` 1–5、`score` 范围均只靠应用层校验 | 本卷第 7、8 节 |
