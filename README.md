# 智能作业批改系统

[![CI](https://github.com/L1r0gn/Intelligent-Homework-Grading-System/actions/workflows/ci.yml/badge.svg)](https://github.com/L1r0gn/Intelligent-Homework-Grading-System/actions/workflows/ci.yml)

一个基于 Django 的智能作业批改系统，支持用户管理、题目管理、作业批改和知识追踪等功能。

详细设计文档见 [docs/design/README.md](docs/design/README.md)。

## 技术栈

- **后端框架**: Django 4.2 + Django REST Framework
- **数据库**: MySQL
- **任务队列**: Celery + Redis
- **认证**: JWT (djangorestframework-simplejwt)
- **AI集成**: OpenAI API

## 项目结构

```
├── coreModule/             # 共享内核（上传、日志、兼容响应、事件）
├── userManageModule/       # 用户管理模块
├── questionManageModule/   # 题目管理模块
├── gradingModule/          # 批改模块
├── assignmentAndClassModule/ # 作业与班级模块
├── bktModule/              # 贝叶斯知识追踪模块
├── dktModule/              # 深度知识追踪模块
├── apiModule/              # /api/v1/ JSON 路由聚合
├── tests/                  # 路由/迁移/越权/架构/命名守护测试
├── docs/                   # 设计文档（见 docs/design/10-modularization.md）
└── IntelligentHomeworkGradingSystem/  # 项目配置
```

> 模块命名约定：业务模块使用小驼峰 + `Module` 后缀（如 `userManageModule`、`dktModule`）。
> `bktModule` 的 Django `app_label` 仍保留历史值 `BKTModule` 以兼容既有迁移与 `django_migrations`，请勿修改。
> 模块内部按 `views/`（参数解析与响应）、`services/`（业务/事务）、`selectors.py`（只读查询）分层。

## 运行方法

### 一键启动（推荐）

**Windows：双击 `start.bat`，或在命令行执行**

```bat
start.bat check      :: 只做环境自检
start.bat dev        :: 启动（Redis + Celery + Django）
start.bat dev --no-celery
```

**Linux / macOS**

```bash
./start.sh           # 等价于 python deploy.py dev
python deploy.py check
```

`start.bat` 会自动寻找一个**已安装项目依赖**的 Python（依次尝试 `IHGS_PYTHON` 环境变量、`.venv`、已激活的 conda 环境、conda 具名环境、`py -3.10`、PATH 上的 python）。
所以即使 Windows 把 `python` 指向了应用商店存根（提示 `Python was not found`），也能正常启动。

脚本会自动完成：环境自检 → 检查/拉起 Redis(6380) → 数据库迁移 → 启动 Celery → 启动 Django。
按 `Ctrl+C` 会连同子进程一起退出。

其他常用命令：

```bash
python deploy.py dev --port 8080            # 换端口
python deploy.py migrate                    # 只执行数据库迁移
python deploy.py prod --workers 4           # 生产模式：collectstatic + Celery + gunicorn
```

> `deploy.py` 使用「当前解释器」启动所有子进程，不写死 `.venv` 路径。
> 因此 conda 环境、venv、系统 Python 都可以，只要该环境里装好了依赖。

### 首次准备

1. **Python 3.10 / 3.11**（项目按这两个版本验证；3.12+ 尚未验证）
2. **安装依赖**

   ```bash
   pip install -r requirements.txt
   # requirements.txt 已包含 torch 与 numpy；如安装失败可手动补：
   pip install torch numpy
   ```

3. **创建数据库**（库名固定 `ihgs`）

   ```bash
   mysql -uroot -p -e "CREATE DATABASE ihgs CHARACTER SET utf8mb4;"
   ```

4. **准备配置文件**

   ```bash
   cp config.example.py config.py   # 然后填入 MySQL 密码、大模型 Key、微信凭证
   ```

   配置齐全后运行 `python deploy.py check` 自检，全绿再启动。

### 手动启动（不用脚本时）

```bash
redis-server --port 6380                    # Redis 必须跑在 6380
python manage.py migrate
celery -A IntelligentHomeworkGradingSystem worker -l info --pool=solo   # Windows 需要 --pool=solo
python manage.py runserver
```

访问 http://127.0.0.1:8000 使用系统；接口统一在 `/api/v1/` 下。

## CI 与发布

- CI 总入口：`.github/workflows/ci.yml`（`secret-scan` / `static-checks` / `no-torch-smoke` / `django-tests`（Python 3.10、3.11 + MySQL 8 + Redis 7）/ `windows-smoke`），所有分支与 PR 都会触发。
- 每个业务模块均有可被测试发现器发现的 `tests.py` 模块级冒烟测试；`tests/test_architecture.py`、`tests/test_module_naming.py`、`tests/test_ci_guard.py` 守护架构与 CI 配置。
- CI 详细说明与本地等价命令见 [docs/CI.md](docs/CI.md)。
- 发布流程：CI 全绿后创建附注标签 `v1.0`（消息 `v1.0 正式版`）并推送，`.github/workflows/release.yml` 会自动创建 GitHub Release（标题 `v1.0 正式版`）。

