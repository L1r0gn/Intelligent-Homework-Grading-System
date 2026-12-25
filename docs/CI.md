# CI/CD 与发布流程

| 项 | 内容 |
| --- | --- |
| 适用范围 | 仓库 CI 质量门禁与 GitHub Release 发布 |
| 工作流 | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)、[`.github/workflows/release.yml`](../.github/workflows/release.yml) |
| 守护测试 | [`tests/test_ci_guard.py`](../tests/test_ci_guard.py) |
| 维护人 | 项目组 |

本文面向仓库维护者，说明 CI 工作流的结构与触发条件、每个 job 的职责、本地等价命令、各业务模块 `tests.py` 约定、架构/命名守护测试，以及从提交到发布 GitHub Release 的标准流程。

## 1. 总览

仓库当前使用两套 GitHub Actions 工作流：

- **`.github/workflows/ci.yml`**：统一质量门禁入口。任何分支 push、Pull Request 以及手动 `workflow_dispatch` 都会触发，包含 `secret-scan`、`static-checks`、`no-torch-smoke`、`django-tests`、`windows-smoke` 五个 job。
- **`.github/workflows/release.yml`**：推送 `v*` 标签时创建或更新 GitHub Release，标题为 `<tag> 正式版`（例如 `v1.0 正式版`）。

旧的 `.github/workflows/url-ci.yml`（`URL Convention CI`，原先只有单一 `url-convention` job，且 `push` 仅匹配 `main`）已删除：它的密钥检查、`compileall`、`manage.py check`、全量测试与路由清单导出已并入统一门禁 `ci.yml`，并扩展为五个 job、所有分支 push、Python 3.10/3.11 矩阵、MySQL 8 + Redis 7 与 Windows 冒烟；`tests/test_ci_guard.py::LegacyCIWorkflowCleanupTest` 会断言旧文件不再存在，避免两套 CI 配置漂移。

## 2. 触发条件与全局约定

| 工作流 | 触发条件 | 权限 / 并发 |
| --- | --- | --- |
| `ci.yml` | `push` 到所有分支（`branches: ['**']`）、`pull_request`、`workflow_dispatch` | `permissions: contents: read`；`concurrency` 按 `工作流名 + ref` 分组，`cancel-in-progress: true` |
| `release.yml` | `push` 标签 `v*` | `permissions: contents: write`（使用 `GH_TOKEN: secrets.GITHUB_TOKEN` 调用 `gh` CLI） |

重要约定：

- **没有 `paths` / `paths-ignore` 过滤**：任何分支、任何文件改动（Python、模板、配置、文档等）都会触发完整 CI。`tests/test_ci_guard.py` 会检查 `ci.yml` 中不得出现行首的 `paths:` 或 `paths-ignore:`，防止后续误加路径过滤。
- `ci.yml` 的 `push` 只匹配分支，不匹配标签；标签推送走 `release.yml`（只做语法编译检查 + 创建 Release，不跑完整测试）。因此**打 tag 前必须先确认目标提交上的 CI 已全部通过**。
- 同一分支连续推送时，旧的后台 CI 运行会被 `concurrency` 取消；以最新一次运行结果为准。

## 3. CI jobs 说明

| Job | Runner / Python | 依赖服务 | 超时 | 作用 |
| --- | --- | --- | --- | --- |
| `secret-scan` | `ubuntu-latest`（不配置 Python 环境） | 无 | 5 分钟 | 扫描硬编码密钥，失败最快 |
| `static-checks` | `ubuntu-latest` / Python 3.10 | 无 | 10 分钟 | `compileall` 语法编译检查 + 模块目录命名 / 旧目录清理检查 |
| `no-torch-smoke` | `ubuntu-latest` / Python 3.10 | 无（不安装 `torch`） | 15 分钟 | 最小依赖下执行 Django 自检，并验证 URLConf 加载不导入 `torch` |
| `django-tests` | `ubuntu-latest` / Python 3.10、3.11 矩阵（`fail-fast: false`） | MySQL 8.0 + Redis 7 | 30 分钟 | 迁移完整性检查 + 全量 Django 测试（`--noinput -v 2`） |
| `windows-smoke` | `windows-latest` / Python 3.10 | 无（不安装 `torch`） | 20 分钟 | Windows 兼容冒烟：语法编译 + Django 自检 + 无 `torch` 断言 |

### 3.1 `secret-scan`

- 只检出代码，不安装依赖，使用 `git grep -nE` 扫描疑似硬编码凭据，命中即失败。
- 扫描模式覆盖：GitHub PAT（`ghp_...` / `github_pat_...`）、`sk-...` API Key、`AKID...`、PEM 私钥头（`-----BEGIN ... PRIVATE KEY-----`）；排除 `*.lock` 与 `package-lock.json`。
- 历史背景：`__init__.py` 的部署注释里曾提交过 GitHub PAT 并触发 secret scanning 告警，因此该 job 作为第一道门禁。
- 处理方式：密钥统一放在被 `.gitignore` 排除的 `config.py` 或环境变量中，模板见仓库根 `config.example.py`；不要把真实值写入源码、注释、测试或工作流文件。

### 3.2 `static-checks`

配置 Python 3.10 后执行两步（均不安装项目依赖）：

1. 语法编译检查：

   ```bash
   python -m compileall -q \
     manage.py deploy.py file_uploads.py \
     apiModule bktModule coreModule dktModule gradingModule \
     userManageModule questionManageModule assignmentAndClassModule \
     IntelligentHomeworkGradingSystem tests
   ```

2. 模块目录命名与旧目录清理检查（内嵌 Python 脚本）：
   - 旧模块目录 `BKTModule`、`dkt_app`、`api` 必须不存在；
   - 6 个业务模块（`userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule`）加 `coreModule`、`apiModule` 共 8 个目录必须存在，且匹配 `^[a-z][A-Za-z0-9]*Module$`；
   - 仓库根目录不允许出现其它 `*Module`、`*_app`、`BKT*` 形式的模块目录。

### 3.3 `no-torch-smoke`

- 配置 Python 3.10，安装最小业务依赖（固定版本，**不含 `torch`**；依赖清单直接维护在 `ci.yml` 中）。
- 生成 CI 占位用的 `config.py`（`DATABASES_PASSWORD='ci-root'`、占位 API Key / 微信凭证、`DOMAIN_ID='127.0.0.1'`、`DOMAIN_NAME='localhost'`），因为 `config.py` 被 `.gitignore` 排除。
- 再次执行 `compileall`，然后执行 `python manage.py check`。
- 通过 `django.setup()` 加载 URLConf 并递归遍历 `URLResolver`，最后断言 `'torch' not in sys.modules`。这保证 URLConf 加载链路（包括 `dktModule` 相关导入）不会在模块导入阶段拉入 `torch`；`torch` 只允许在需要它的函数内部惰性导入（例如 `dktModule/ml/network.py`）。

### 3.4 `django-tests`

- 使用 Python 3.10 / 3.11 矩阵（`fail-fast: false`，任一版本失败都会暴露）。
- 启动两个服务容器（详见第 4 节）：`mysql:8.0` 与 `redis:7`（Redis 映射到宿主端口 `6380`，与 `settings.py` 中 `redis://localhost:6380/0`（Celery）和 `redis://localhost:6380/1`（缓存）保持一致）。
- 安装与 `no-torch-smoke` 相同的固定版本业务依赖，另从 PyTorch CPU 源安装 `torch==2.4.1`（`https://download.pytorch.org/whl/cpu`，避免拉取 CUDA 依赖）。
- 生成 `config.py`（`DATABASES_PASSWORD='ci-root'` 与 MySQL service 一致），分别轮询等待 MySQL 和 Redis 就绪（各最多 30 次、每次 2 秒）。
- 依次执行：
  1. `python manage.py check`
  2. `python manage.py makemigrations --check --dry-run`（模型有改动但未生成迁移文件时失败）
  3. `python manage.py test --noinput -v 2`（发现并运行 `tests/` 与各 App `tests.py` 的全部测试）
- 最后一步“导出路由清单”使用 `if: always()` 且 `continue-on-error: true`，把不含 Django Admin 的业务路由表写入 GitHub Actions Job Summary，便于排查路由变化，不影响测试结果判定。
- 说明：仓库的 `requirements.txt` 历史上是 UTF-16 编码且末行被拼接，因此 CI 不直接 `pip install -r requirements.txt`，而是在工作流中显式列出固定版本依赖；升级依赖时需要同步修改 `no-torch-smoke`、`django-tests`、`windows-smoke` 三处安装清单。

### 3.5 `windows-smoke`

- 运行在 `windows-latest` + Python 3.10，安装最小依赖（不含 `torch`），用 PowerShell 生成 UTF-8 的占位 `config.py`。
- 执行 `compileall`（单行参数）与 `python manage.py check`，再通过 PowerShell here-string 把 Python 代码管道给 `python -`，验证 URLConf 加载不导入 `torch`。
- 目的是提前发现 Windows 下的路径分隔符、编码、PowerShell 引号/续行、大小写敏感等兼容问题；本地代码不要在导入阶段依赖 Bash 或 POSIX 专有行为。

## 4. CI 依赖服务（仅 `django-tests`）

| 服务 | 镜像 | 端口映射（宿主 → 容器） | 环境 / 认证 | 健康检查 |
| --- | --- | --- | --- | --- |
| MySQL | `mysql:8.0` | `3306:3306` | `MYSQL_ROOT_PASSWORD=ci-root`、`MYSQL_DATABASE=ihgs` | `mysqladmin ping -h 127.0.0.1 -uroot -pci-root` |
| Redis | `redis:7` | `6380:6379` | 无密码 | `redis-cli ping` |

- MySQL 用于 Django `TestCase` 建测试库与需要数据库的测试（如 `userManageModule/tests.py` 的既有测试、`tests/test_authorization.py` 等），以及迁移健康度检查。
- Redis 端口映射到 `6380` 是因为 `IntelligentHomeworkGradingSystem/settings.py` 固定使用 `redis://localhost:6380/0`（Celery broker/result）与 `redis://localhost:6380/1`（Django 缓存）。
- `secret-scan`、`static-checks`、`no-torch-smoke`、`windows-smoke` 不启动 MySQL / Redis：它们只做静态检查、`manage.py check` 或 URLConf 导入验证。

## 5. 本地等价命令

本地复现 CI 前，先准备 `config.py`（从 `config.example.py` 复制并填入本地值；CI 使用占位值 `DATABASES_PASSWORD='ci-root'` 等）。运行完整测试需要本地 MySQL 8（库名 `ihgs`、用户 `root`、端口 3306，密码与 `config.py` 的 `DATABASES_PASSWORD` 一致）与 Redis 7（端口映射到 `6380`），例如：

```bash
docker run --name ihgs-mysql -e MYSQL_ROOT_PASSWORD=ci-root -e MYSQL_DATABASE=ihgs -p 3306:3306 -d mysql:8.0
docker run --name ihgs-redis -p 6380:6379 -d redis:7
```

常用本地等价命令（在仓库根执行）：

```bash
# 与 static-checks 一致：语法编译检查
python -m compileall -q \
  manage.py deploy.py file_uploads.py \
  apiModule bktModule coreModule dktModule gradingModule \
  userManageModule questionManageModule assignmentAndClassModule \
  IntelligentHomeworkGradingSystem tests

# 与 no-torch-smoke / django-tests 一致：Django 自检
python manage.py check

# 与 django-tests 一致：模型改动必须已有对应迁移文件
python manage.py makemigrations --check --dry-run

# 与 django-tests 一致：全量测试（-v 2 输出详细用例）
python manage.py test --noinput -v 2

# 只跑 CI 配置与模块测试入口守护（改工作流或 tests.py 后建议先跑）
python manage.py test tests.test_ci_guard -v 2
```

补充说明：

- Windows PowerShell 不支持 `\` 续行，`compileall` 请写成单行或使用反引号 `` ` `` 续行（与 `ci.yml` 的 `windows-smoke` 一致）。
- 本地若已安装 `torch`，无法仅凭 `manage.py check` 验证“URLConf 加载不导入 torch”；可在未安装 `torch` 的虚拟环境中复现 `no-torch-smoke`，或直接查看 CI 结果。CI 的 `no-torch-smoke` / `windows-smoke` 安装清单刻意不包含 `torch`。
- 单独复现某个模块的测试可使用 `python manage.py test <module>.tests -v 2`（例如 `questionManageModule.tests`）。

## 6. 各业务模块 `tests.py` 约定

6 个业务模块（`userManageModule`、`questionManageModule`、`assignmentAndClassModule`、`gradingModule`、`bktModule`、`dktModule`）各自必须有可被 `python manage.py test` 发现的测试入口：

- 入口可以是模块根目录的 `tests.py`，或模块下的 `tests/` 测试包（其中的 `test*.py`）；
- 文件/文件集必须非空、语法合法，且至少定义一个类名包含 `Test` 的测试类（如 `SimpleTestCase` / `TestCase` 子类）；
- 当前约定以**模块级 `SimpleTestCase`** 为主：不访问数据库、网络与 Redis，可在无 MySQL / Redis 的环境独立运行，覆盖：
  - 页面与 API 路由反向解析结果（`reverse`）；
  - 模块 `views` 包公开导出、`services`/`selectors` 可导入、兼容 shim 可导入；
  - 模块级 import 边界（如 `questionManageModule` 顶层不得 import `torch` / `numpy` / `dktModule`；`dktModule` 的 torch 只能惰性导入）；
- `userManageModule/tests.py` 保留既有的模型、表单与页面 `TestCase`（这些测试由 `django-tests` 的 MySQL/Redis 服务支撑），并在文件末尾补充模块级 `SimpleTestCase` 测试类。

守护测试 `tests/test_ci_guard.py::ModuleTestEntryGuardTest` 会检查上述入口存在、非空、语法合法且定义了测试类。它只使用标准库 `ast` 解析源码，**不 import 各模块 `tests.py`**（避免触发 Django 模型或第三方依赖的导入副作用），也不依赖 PyYAML。

约定：新增业务模块或调整测试布局时，需要同步更新：

1. `.github/workflows/ci.yml` 中 `static-checks` 的 `compileall` 列表与命名检查脚本；
2. `tests/test_module_naming.py` 的模块目录与命名断言；
3. `tests/test_ci_guard.py` 的 `BUSINESS_MODULES` 与 CI 守门关键词；
4. 本文档与相关设计文档。

## 7. 架构 / 命名与 CI 守护测试

这些测试都位于仓库根 `tests/`，随 `python manage.py test --noinput -v 2` 全量运行：

| 测试文件 | 守护内容 |
| --- | --- |
| [`tests/test_module_naming.py`](../tests/test_module_naming.py) | 8 个模块目录存在且符合小驼峰 + `Module` 命名；旧目录 `BKTModule`/`dkt_app`/`api` 不存在；仓库 `.py` 不再 import 旧目录；`INSTALLED_APPS`、`bktModule` 的 `label='BKTModule'`、`dktModule` 页面 namespace `dkt` 等契约 |
| [`tests/test_architecture.py`](../tests/test_architecture.py) | 跨 App 分层依赖约束、`coreModule` 不反向依赖业务模块、`questionManageModule` 顶层禁止 `torch`/`numpy`/`dktModule`、`gradingModule/tasks.py` 顶层导入约束、`admin_required` 唯一定义位置、兼容 shim 可导入 |
| [`tests/test_decorators.py`](../tests/test_decorators.py) | `admin_required` / `teacher_required` / `student_required` 的权限判断、跳转目标与日志行为契约 |
| [`tests/test_ci_guard.py`](../tests/test_ci_guard.py) | `ci.yml` 必须包含 5 个 job、`mysql`/`redis`、关键命令与 `python-version` 3.10/3.11 矩阵、`push` + `pull_request` + `workflow_dispatch` 触发；禁止 `paths`/`paths-ignore`；旧 `url-ci.yml` 已删除；`release.yml` 包含 `tags:`、`gh release create` 与“正式版”；6 个业务模块测试入口存在、非空、语法合法且含测试类 |
| [`tests/test_url_convention.py`](../tests/test_url_convention.py) | 路由命名、尾斜杠、命名空间、`LOGIN_URL` 与登录落地页等 URL 契约 |
| [`tests/test_authorization.py`](../tests/test_authorization.py) | 提交、提交详情、作业提交列表等越权防护 |
| [`tests/test_migrations.py`](../tests/test_migrations.py) | 本地 App 迁移健康度、`bktModule` 历史 `label` 兼容与 pending model changes 检查 |
| [`tests/test_p1_hardening.py`](../tests/test_p1_hardening.py) | 图片 URL / base64 回退、题目缓存索引退化与详情缓存契约 |

## 8. 发布流程（GitHub Release）

标准顺序：**提交改动 → push 分支 → 等 CI 全部通过 → 打附注标签 → push 标签 → 等待 Release workflow 成功**。

1. 确认工作区干净，改动已 commit 并 push 到远端目标分支（如 `main`）：

   ```bash
   git status
   git push origin <branch>
   ```

2. 等待 GitHub Actions 中该提交对应的 **CI** 工作流五个 job 全部变绿（`secret-scan`、`static-checks`、`no-torch-smoke`、`django-tests` 的 Python 3.10 与 3.11 两个矩阵、`windows-smoke`）。CI 未通过时不要打标签——`release.yml` 只做 `compileall`，不会重跑测试。

3. 打带说明的附注标签（版本标签必须以 `v` 开头，才会匹配 `release.yml` 的 `tags: ['v*']`）：

   ```bash
   git tag -a v1.0 -m "v1.0 正式版"
   ```

4. 推送标签，触发 Release 工作流：

   ```bash
   git push origin v1.0
   ```

5. 等待 **Release** 工作流执行成功（GitHub Actions → `Release` → `创建 GitHub Release`）：
   - 检出完整历史（`fetch-depth: 0`），配置 Python 3.10 并执行与 CI 相同的 `compileall` 语法编译检查；
   - 使用 `GH_TOKEN: secrets.GITHUB_TOKEN` 调用 GitHub CLI：若该 tag 的 Release 已存在，则 `gh release edit "$TAG" --title "$TAG 正式版"` 更新标题；否则 `gh release create "$TAG" --title "$TAG 正式版" --generate-notes` 创建 Release；
   - 成功后 GitHub Releases 页面出现标题为 `<tag> 正式版`（如 `v1.0 正式版`）的 Release，发布说明由 GitHub 自动生成。

6. 验证 Release 页面标题、tag 指向的提交与发布说明正确。若 `release.yml` 失败，先排查语法编译或 `gh` 权限问题，再在 Actions 页面重跑；已存在 Release 的 tag 重复触发时工作流会更新标题而不是创建重复 Release。

## 9. 注意事项

- **无 `paths` 过滤**：`ci.yml` 对所有分支 push、PR、手动触发都运行全部 job；修改文档也会跑完整 CI。不要为了省时间添加 `paths` / `paths-ignore`，否则 `tests/test_ci_guard.py` 会失败，且容易漏掉真正需要门禁的改动。
- **`secret-scan`**：严禁提交任何硬编码密钥（PAT、API Key、私钥等）；本地配置写在 `config.py`（已 gitignore）或环境变量中，模板为 `config.example.py`。一旦密钥进入 git 历史，应立即轮换并清理历史，而不是只删文件。
- **Windows 兼容**：`windows-smoke` 在 `windows-latest` + PowerShell 下运行。代码与测试应使用 `pathlib`/跨平台路径与显式 UTF-8 编码；避免 Bash-only 语法、`/` 假设或 POSIX 权限语义；修改构建/配置生成逻辑时同时考虑 Windows。
- **Python 3.10 / 3.11**：`django-tests` 同时覆盖 3.10 与 3.11，其余 job 使用 3.10。不要使用仅 3.11+ 或 3.12+ 才支持的语法/标准库特性（如 `typing.Self`、`tomllib`、`except*` 等），保持 Python 3.10 可运行。
- **无 `torch` 路径边界**：`URLConf` 加载、`manage.py check`、`manage.py test` 的收集阶段不得隐式导入 `torch`。`torch` 仅在 `django-tests` 中安装（CPU 版），且只应在 `dktModule` 的推理函数内部惰性导入；新增顶层 import 可能触发 `no-torch-smoke` / `windows-smoke` 或 `tests/test_architecture.py` 失败。
- **迁移检查**：修改模型后本地先运行 `python manage.py makemigrations` 并提交迁移文件，确保 `python manage.py makemigrations --check --dry-run` 在 `django-tests` 中通过。
- **修改 CI 配置时**：同步更新 `tests/test_ci_guard.py` 中断言的关键词/结构（如果是有意变更）与本文档；本地先跑 `python manage.py test tests.test_ci_guard -v 2`；检查三处依赖安装清单与两处 `config.py` 生成逻辑保持一致。

## 10. 关联文档

- [设计文档索引](./design/README.md)
- [DOC-10 模块化重构：目标结构与约定](./design/10-modularization.md)（模块命名、测试守护与后续待办）
- [DOC-08 接口规格与全量路由清单](./design/08-api-spec.md)（路由规范与测试现状）
- [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) / [`.github/workflows/release.yml`](../.github/workflows/release.yml)
- [`tests/test_ci_guard.py`](../tests/test_ci_guard.py)
