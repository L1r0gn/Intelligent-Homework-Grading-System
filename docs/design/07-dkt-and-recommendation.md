# DOC-07 GRU 深度知识追踪（DKT）与题目推荐

| 项 | 内容 |
| --- | --- |
| 文档编号 | DOC-07 |
| 版本 | v1.0 |
| 状态 | 定稿（重构基线） |
| 最后更新 | 2026-12-25 |
| 维护人 | 项目组 |
| 基线 | 分支 `fix/grading-status-consistency` @ `d315997` |

> **模块化重构同步（DOC-10）**：`dktModule/views.py` 已拆为 `views/` 包（`pages.py`、`api.py`，`views/__init__.py` re-export `get_student_mastery_view`、`my_mastery_view`、`student_list_view`、`view_student_mastery` 并保留 `_load_dkt_model` 可导入）；模型/数据/推理拆为 `ml/`（`network.py`、`data.py`、`predict.py`），掌握度推理与推荐拆入 `services/`（`prediction_service.py`、`recommendation.py`）；`models.py`、`dkt_utils.py`、`recommendation_utils.py` 保留为惰性/兼容 shim（仅 `ml/network.py` 顶层 `import torch`，导入 shim 不触发 torch 加载）；页面命名空间 `dkt`、模板目录 `dktModule/templates/dktModule/`、权重 `dktModule/trained_models/dkt_model.pth` 均已随改名落地；`questionManageModule` 的 DKT 集成位于 `services/random_question_service.py` 函数内延迟导入。现状以当前代码与 [DOC-10](./10-modularization.md) 为准。

## 1. 目的与范围

本篇记录 `dktModule`（深度知识追踪，Deep Knowledge Tracing，DKT）的 as-built 现状设计，覆盖网络结构、数据装载、训练与推理流程、掌握度接口、题目推荐链路、权重文件约定以及权限与已知问题，作为重构、评审与交接的基线。

包含：

- `dktModule/ml/network.py` 中 `DKTModel` 与 `DKT` 的网络结构、超参数、输入输出张量形状与语义（`models.py` 为惰性兼容 shim）。
- `dktModule/ml/data.py` 与 `ml/predict.py`（`dkt_utils.py` 为兼容 shim）的 `Data_Loader`、`train`、`get_student_predictions`。
- `dktModule/management/commands/` 下三个管理命令的行为与参数（现状均无自定义参数）。
- `dktModule/views/` 包（`pages.py`、`api.py`）、`urls.py`、`api_urls.py` 的页面与 JSON 接口，以及模板与自定义模板标签。
- `dktModule/services/recommendation.py`（`recommendation_utils.py` 为兼容 shim）的掌握度概率计算，以及 `questionManageModule` 中基于该概率的题目推荐算法。
- 权重文件 `dktModule/trained_models/dkt_model.pth` 的路径、保存与加载方式。
- 权限、异常降级、依赖（PyTorch / NumPy）与核实过的风险结论。

不包含（Out of Scope）：

- 题目检索、题目详情缓存、随机出题的完整题库逻辑（见 DOC-04）；本篇只描述推荐链路中调用 DKT 掌握度的部分。
- 贝叶斯知识追踪（BKT）的参数与状态更新（见 DOC-06）。
- `Submission` 的批改状态机与视觉大模型批改链路（见 DOC-05）。
- 全量路由与接口编号（见 DOC-08）；URL 规范化规格已实施（见 `docs/URL_SPEC.md` 第 9 节）。

## 2. 术语与缩写

| 术语 | 代码标识 / 英文 | 说明 |
| --- | --- | --- |
| 深度知识追踪 | DKT（Deep Knowledge Tracing） | `dktModule` 中基于 GRU 的序列模型，按学生作答序列预测各知识点的掌握概率 |
| 知识点维度 | `knowledge_dim` / `topic_size` | 等于 `KnowledgePoint` 表记录数；DKT 的输入/输出维度与它绑定 |
| 知识点索引 | `knowledge_point_map` | 按 `KnowledgePoint.objects.all().order_by('id')` 生成的 0 起始下标 |
| 交互索引 | `interaction_idx` | `q.argmax(dim=-1) + topic_size * r.long()`，取值落在 `[0, topic_size * 2)`，用于 `interaction_emb` |
| 隐状态 | `h` | GRU 隐状态，形状 `(2, 1, topic_size)`（2 层、batch=1、hidden=topic_size） |
| 遗忘衰减 | `h = h * 0.999` | 每步更新前对旧隐状态乘 0.999 |
| 平滑系数 | `alpha = 0.5` | `h_final = (1 - alpha) * h_next + alpha * h` |
| 作答二值化 | `binary_score` | `Submission.score / Problem.points >= 0.6` 映射为 1.0，否则 0.0 |
| 掌握度概率 | `mastery` / `probabilities` | `sigmoid(all_logits)` 得到的 0–1 数值 |
| 数据项 | `Item` | `namedtuple('Item', ['exer_id', 'score', 'knowledge_code'])` |
| 权重文件 | `dkt_model.pth` | `torch.save(DKT.state_dict(), ...)` 生成的二进制文件，位于 `dktModule/trained_models/` |

## 3. 概述

`dktModule` 是一个算法型 Django App：它不定义任何 Django ORM 模型，只用 PyTorch 定义 `DKTModel` / `DKT` 两个 `nn.Module`，从既有业务表（知识点、题目、提交记录、用户）只读地构造序列样本，离线训练后把 `state_dict` 保存为仓库内的权重文件；在线请求时在进程内加载权重，按学生历史 `Submission` 推理各知识点的掌握概率并渲染页面或返回 JSON。题目推荐由 `questionManageModule` 的随机出题接口调用本模块的掌握度概率函数完成。

模块职责与依赖上下文如下：`Submission`、`KnowledgePoint`、`Problem` 是唯一的数据来源；`StudentMastery` 与 BKT 相关表（`LearningTrace`、`BKTStudentState` 等）**不参与** DKT 的训练与推理，DKT 也不回写它们，两条知识追踪链路彼此独立。

```mermaid
flowchart LR
    KP["KnowledgePoint (TBL-005)"] --> DL["Data_Loader (dkt_utils.py)"]
    SUB["Submission (TBL-016)"] --> DL
    P["Problem (TBL-012)"] --> DL
    DL --> TR["train / train_dkt 命令"]
    TR --> W["dktModule/trained_models/dkt_model.pth"]
    W --> VI["views._load_dkt_model"]
    W --> RU["recommendation_utils._load_dkt_model_and_mappings"]
    SUB --> VI
    KP --> VI
    VI --> GP["get_student_predictions"]
    GP --> JP["JSON 掌握度接口 / my_mastery.html"]
    RU --> REC["questionManageModule 随机出题推荐"]
    SM["StudentMastery / BKT 表"] -. "不读取、不写入" .-> REC
```

## 4. 详细设计

### 4.1 模块文件与职责

| 文件 | 职责 |
| --- | --- |
| `dktModule/apps.py` | `DktModuleConfig`，`name = 'dktModule'`（无 Django 模型/迁移） |
| `dktModule/ml/network.py` | 定义 PyTorch 模块 `DKTModel` 与包装类 `DKT`（无 Django ORM 模型） |
| `dktModule/ml/data.py` | `Item`、`Data_Loader`、`train` |
| `dktModule/ml/predict.py` | `get_student_predictions` |
| `dktModule/models.py` | 兼容 shim：惰性转发 `DKTModel` / `DKT` 到 `ml/network.py`（导入不触发 torch） |
| `dktModule/dkt_utils.py` | 兼容 shim：re-export `ml/data.py` 与 `ml/predict.py` 的名字 |
| `dktModule/services/prediction_service.py` | 页面/接口使用的模型加载 `_load_dkt_model` 与推理服务 |
| `dktModule/services/recommendation.py` | 进程内缓存 DKT 模型与知识点映射；`get_user_mastery_probabilities` 输出每个知识点的掌握概率 |
| `dktModule/recommendation_utils.py` | 兼容 shim：re-export `services/recommendation.py`（含旧缓存属性转发） |
| `dktModule/views/` 包 | `pages.py`：页面视图 `my_mastery_view`、`student_list_view`、`view_student_mastery`；`api.py`：JSON 视图 `get_student_mastery_view` |
| `dktModule/urls.py` | 页面路由，`app_name = 'dkt'`（旧名 `dkt_app`；路径仍在 `/dkt/` 下，见 [DOC-10](./10-modularization.md)） |
| `dktModule/api_urls.py` | JSON 路由，`app_name = 'dkt_api'`，挂载在 `/api/v1/` 下 |
| `dktModule/management/commands/train_dkt.py` | 训练并覆盖保存权重文件 |
| `dktModule/management/commands/test_dkt_prediction.py` | 直接调用 `get_student_mastery_view` 自测响应字段 |
| `dktModule/management/commands/create_test_data.py` | 创建测试学生、知识点、题目与提交记录 |
| `dktModule/templatetags/dkt_extras.py` | 模板过滤器与简单标签（当前模板只用到 `multiply`） |
| `dktModule/templates/dktModule/my_mastery.html` | 掌握度分析页面（ECharts 折线图与知识点表格） |
| `dktModule/templates/dktModule/student_list.html` | 学生列表页面（教师/管理员入口） |
| `dktModule/trained_models/dkt_model.pth` | 唯一的权重文件（二进制，约 314 KB） |
| `dktModule/tests.py` | 空测试文件，仅导入 `TestCase`，无用例 |

`dktModule` 没有 `migrations/` 目录，`admin.py` 为空（未向 Django Admin 注册任何模型）。`DKTModel`、`DKT` 虽然通过 `models.py` 兼容 shim 暴露，但实际定义在 `ml/network.py`，都是 `torch.nn.Module` 子类，不参与 Django 模型发现，也不产生数据库表。

### 4.2 网络结构

`DKTModel(topic_size, emb_size=64)` 由以下层组成（数值均为代码实际取值）：

- 交互嵌入层：`interaction_emb = nn.Embedding(topic_size * 2, emb_size)`。行数为 `topic_size * 2`，因为每个知识点有“答对 / 答错”两种交互状态；默认嵌入维度 64。
- 循环层：`rnn = nn.GRU(emb_size, topic_size, num_layers=2, batch_first=True, dropout=0.2)`。输入维度 `emb_size`，隐层维度 `topic_size`，2 层，层间 dropout 0.2。
- 输出 dropout：`dropout = nn.Dropout(0.4)`，作用在 `h[-1]` 上再进入打分层。
- 打分层：`score = nn.Linear(topic_size, topic_size)`，把隐状态映射为每个知识点的 logit；偏置通过 `nn.init.constant_(self.score.bias, -3.0)` 初始化为 `-3.0`，使初始掌握概率接近 `sigmoid(-3) ≈ 0.047`。
- 遗忘衰减：`forward` 开始时执行 `h = h * 0.999`（保留 99.9%，即衰减 0.1%；代码注释写“衰减 3%”，与实现不一致）。
- 平滑系数：取 `alpha = 0.5`，`h_final = (1 - alpha) * h_next + alpha * h`，其中 `h` 是衰减后的旧隐状态。

`DKT(knowledge_n)` 是对 `DKTModel` 的薄包装：构造 `self.seq_model = DKTModel(knowledge_n)`（`emb_size` 固定使用默认值 64，未暴露为参数），`forward(topic, score, hidden=None)` 直接返回 `self.seq_model(topic, score, hidden)`。保存与加载的 `state_dict` 键名因此带有 `seq_model.` 前缀（如 `seq_model.interaction_emb.weight`、`seq_model.rnn.*`、`seq_model.score.*`）。

输入输出形状与语义：

| 张量 | 形状 | 语义 |
| --- | --- | --- |
| `q`（`forward` 的 `topic`） | `(topic_size,)` | 知识点 one-hot（多知识点题目为 multi-hot，值为 0/1 的浮点张量） |
| `r`（`forward` 的 `score`） | `(1,)` | 本次作答结果，`0.0` 表示答错、`1.0` 表示答对 |
| `h` | `(2, 1, topic_size)` | GRU 隐状态；传入 `None` 时由 `default_hidden()` 生成全零张量 |
| `all_logits` | `(1, topic_size)` | 所有知识点的未归一化掌握 logit（对 `sigmoid` 后即掌握概率） |
| `score_pred` | `(1,)` | 当前题目对应知识点的预测 logit；若 `q` 为 multi-hot，则对相应位置 logit 求和 |
| `h_final` | `(2, 1, topic_size)` | 本步更新并平滑后的隐状态，供下一步使用 |
| `interaction_idx` | `(1, 1)` | `q.argmax(dim=-1) + topic_size * r.long()`，送入 `interaction_emb` |
| `x_emb` | `(1, 1, 64)` | 交互嵌入输出，送入 GRU |
| `h_next` | `(2, 1, topic_size)` | GRU 输出隐状态；`h_final = 0.5 * h_next + 0.5 * h` |

注意两点实现语义：

1. 代码硬编码 batch=1（`q.view(1, -1)`、`view(1, 1)`、`hidden = torch.zeros(2, 1, topic_size)`），模型一次只处理一个学生的一个时间步。
2. `all_logits` 由**更新当前交互之前**的衰减后隐状态 `h[-1]` 经 dropout 与 `score` 计算，因此第 t 步返回的预测是“看到第 t 次作答之前”的掌握度；最后一步的 `h_final` 不会再次经过 `score`，所以界面展示的“当前掌握度”实际对应最后一条提交之前的隐状态。训练循环中 `s_pred` 也同样是先预测当前题、再用当前作答更新隐状态（标准 DKT 的单步 teacher forcing 顺序）。

网络结构流程如下：

```mermaid
flowchart TD
    IN["输入: q (topic_size,), r (1,), h (2,1,topic_size) 或 None"] --> DH{"h 是否为 None"}
    DH -- "是" --> Z["default_hidden: zeros(2, 1, topic_size)"]
    DH -- "否" --> DEC["遗忘衰减: h = h * 0.999"]
    Z --> DEC
    DEC --> LOGIT["all_logits = score(dropout(h[-1])) 形状 (1, topic_size)"]
    LOGIT --> SP["score_pred = sum(all_logits * q.view(1,-1), dim=1) 形状 (1,)"]
    DEC --> IDX["interaction_idx = (q.argmax + topic_size * r.long()).view(1,1)"]
    IDX --> EMB["interaction_emb: Embedding(topic_size*2, 64) 输出 (1,1,64)"]
    EMB --> GRU["GRU(64 -> topic_size, 2 层, dropout 0.2) + h 输出 h_next (2,1,topic_size)"]
    GRU --> SMOOTH["平滑: h_final = 0.5 * h_next + 0.5 * h"]
    SMOOTH --> OUT["返回 score_pred, all_logits, h_final"]
    SP --> OUT
```

训练与推理的调用差异：

- 训练：`DKT(knowledge_n)` 保持默认 train 模式，`dropout` 生效；`train` 中不调用 `eval()`，不包 `torch.no_grad()`。
- 推理：`views._load_dkt_model` 与 `recommendation_utils._load_dkt_model_and_mappings` 加载后调用 `dkt_model.eval()`；`get_student_predictions` 再次调用 `eval()` 并在 `with torch.no_grad():` 下逐步前向。

### 4.3 数据装载与训练

`dkt_utils.Data_Loader` 在构造时依次执行 `_load_data_from_django_models` 与 `_data_clean`，输出 `data_st`（`defaultdict(list)`，键为学生 ID，值为 `Item` 列表）和 `knowledge_dim`。数据来源核实如下：

- 知识点：`KnowledgePoint.objects.all().order_by('id')`，生成 `{kp.id: i}` 的 0 起始映射，`knowledge_dim = len(all_knowledge_points)`。
- 提交记录：`Submission.objects.select_related('student', 'problem').prefetch_related('problem__knowledge_points').order_by('student__id', 'submitted_time')`，**不按批改状态、科目或题目 `is_active` 过滤**。
- 作答结果二值化：`problem_points = sub.problem.points`；若为空或 `<= 0`，记 `0.0`；否则 `score` 为空记 `0.0`，`score / points >= 0.6` 记 `1.0`，其他（含 `ValueError`、`ZeroDivisionError`）记 `0.0`。阈值 `0.6` 与 `Submission.CORRECT_RATIO_THRESHOLD` 数值一致，但此处为字面量而非引用常量。
- 知识点编码：题目关联的每个知识点取其 0 起始下标写入 `Item.knowledge_code`；未关联知识点时列表为空，该条记录在 `_data_clean` 中被丢弃；清洗后没有有效记录的学生整体丢弃。
- 清洗统计通过 `logger.info` 输出（被丢弃的记录数、学生数与剩余学生数）。

`dkt_utils.train(data_st, opts)` 的训练过程：

- `opts` 需要 `knowledge_n`（即 `knowledge_dim`）与 `epoch_n` 两个键。
- 优化器 `torch.optim.Adam(dkt.parameters(), lr=0.01, weight_decay=1e-5)`；损失使用 `F.binary_cross_entropy_with_logits(s_pred, score.view_as(s_pred))`。同文件定义的 `criterion = torch.nn.MSELoss()` 未被使用。
- 每个 epoch：将学生 ID 列表打乱；对每个学生执行一次 `optimizer.zero_grad()`，沿该学生的 `Item` 序列逐步前向（`h` 初始为 `None`），逐步累加 BCE 损失；序列结束后 `loss /= item_num`，再 `loss.backward()` 与 `optimizer.step()`（即每个学生序列更新一次参数，batch=1）。
- 每个 epoch 打印 `Epoch {n}: Avg Loss {avg}`（`total_loss / total_seq_cnt`）。
- 返回 `(H, score_all, dkt)`；`H` 记录每个学生最后的隐状态，`score_all[student]` 每轮被重置为空列表且从未写入，实际恒为空列表，`train_dkt` 命令只取 `trained_model`。

`dktModule/management/commands/train_dkt.py` 的训练入口流程：无自定义命令行参数（未定义 `add_arguments`）；先构造 `Data_Loader()`，若 `data_st` 为空则输出警告并中止；固定 `epoch_n = 50`；调用 `train`；最后用 `torch.save(trained_model.state_dict(), model_path)` 覆盖保存到 `os.path.join(BASE_DIR, 'dktModule', 'trained_models', 'dkt_model.pth')`（目录不存在时自动创建）。训练在 CPU 上执行，未做训练/验证集切分、未设置随机种子、未保存优化器状态。

```mermaid
flowchart TD
    A["python manage.py train_dkt"] --> B["Data_Loader()"]
    B --> C["读取全部 KnowledgePoint (按 id 升序) 得到 knowledge_dim 与 0 起始映射"]
    B --> D["读取全部 Submission (按 student id, submitted_time 升序)"]
    D --> E["构造 Item: exer_id=problem.id, score=二值化(>=0.6), knowledge_code=0 起始知识点下标"]
    E --> F["_data_clean: 丢弃无知识点记录与学生"]
    C --> G{"data_st 是否为空"}
    F --> G
    G -- "空" --> ABORT["输出警告并中止"]
    G -- "非空" --> H["opts = knowledge_n=knowledge_dim, epoch_n=50"]
    H --> I["DKT(knowledge_dim) + Adam(lr=0.01, weight_decay=1e-5)"]
    I --> J["按 epoch 循环 (1..50), 每轮打乱学生顺序"]
    J --> K["逐学生: 逐 Item 构造 q (one-hot) 与 r (0/1), 前向得到 s_pred 与 h"]
    K --> L["累加 binary_cross_entropy_with_logits, 除以 item_num 后 backward 与 step"]
    L --> M{"所有学生处理完"}
    M -- "否" --> K
    M -- "是" --> N{"epoch 达到 50"}
    N -- "否" --> J
    N -- "是" --> O["torch.save(trained_model.state_dict(), dktModule/trained_models/dkt_model.pth)"]
```

**知识点增删后必须重训**（该约束由代码结构直接决定，见 §8）：`knowledge_dim` 在每次 `Data_Loader()` 时按 `KnowledgePoint.objects.all()` 的当前数量动态计算，并同时作为 `DKTModel` 的 `interaction_emb` 行数、GRU 隐层维度、`score` 的输入输出维度与 `all_logits` 长度。`KnowledgePoint` 增删后旧权重文件的张量形状与新模型的 `state_dict` 不一致，`load_state_dict` 会抛出形状不匹配的 `RuntimeError`，因此必须重新运行 `train_dkt`。此外 `views` 与 `recommendation_utils` 均使用模块级缓存，重训或知识点变更后需重启服务进程（或改进缓存失效机制）才能加载新权重与新维度。

### 4.4 推理与掌握度预测

`dkt_utils.get_student_predictions(dkt_model, student_items, knowledge_n)` 是唯一的推理函数：

- 先调用 `dkt_model.eval()`；在 `torch.no_grad()` 下遍历 `student_items`。
- 每个 `Item` 构造 `knowledge = torch.zeros(knowledge_n)`，对 `item.knowledge_code` 中满足 `0 <= code < knowledge_n` 的下标置 1.0；`score = torch.FloatTensor([float(item.score)])`。
- 调用 `s, all_logits, h = dkt_model(knowledge, score, h)`；对 `all_logits` 取 `sigmoid` 并转为 NumPy 一维向量追加到列表；`exercise_seq` 追加 `{'score': item.score, 'concept_idx': main_k_idx}`，其中 `main_k_idx` 取 `item.knowledge_code[0]`（空列表时为 0）。
- 返回 `np.array(pred_matrix_list).T`，形状为 `(knowledge_n, T)`（T 为提交条数），以及长度为 T 的 `exercise_seq`。若 `student_items` 为空，`np.array([]).T` 形状为 `(0,)`，调用方需自行处理（视图在调用前已判空）。

`dktModule/services/prediction_service.py` 的模型加载 `_load_dkt_model()`（`views/__init__.py` 仍暴露该名）与推理视图：

- 加载顺序：检查三个模块级缓存变量（模型、`knowledge_dim`、索引到名称的反向映射）；未命中时先构造 `Data_Loader()` 取得 `knowledge_dim`（会全量读取知识点与全部提交记录，属于重查询），再按 `KnowledgePoint.objects.all().order_by('id')` 生成 `{i: kp.name}` 的名称映射；随后 `DKT(knowledge_dim)`，检查 `settings.BASE_DIR/dktModule/trained_models/dkt_model.pth` 是否存在，缺失则抛出 `FileNotFoundError`；存在则执行 `torch.load(model_path)`（未指定 `map_location`，未显式传 `weights_only`）并 `load_state_dict`，再 `eval()`；最后写入模块级缓存。
- `get_student_mastery_view(request, student_id)`：无登录/权限装饰器，也不检查 `request.method`。先 `get_object_or_404(User, id=student_id)`，再调用 `_load_dkt_model()`；查询该学生 `Submission`（按 `submitted_time` 升序，`select_related` + `prefetch_related`），构造 `Item`：`knowledge_code` 为知识点 0 起始下标 **加 1**（代码注释称 1-indexed 逻辑），二值得分条件为 `sub.score is not None`、`sub.problem.points` 非零且 `score / points >= 0.6`。
- 若无提交记录，返回 HTTP 200 的 `{'message': 'No submission data for this student.', 'mastery_predictions': [], 'exercise_sequence': []}`（字段比正常响应少）。
- 否则调用 `get_student_predictions`，得到 `(knowledge_dim, T)` 矩阵与 `exercise_seq`；从 `student_items_list` 中取出所有 `knowledge_code - 1` 得到学生实际练习过的知识点下标集合（去重排序），映射为 `filtered_concept_labels`；把预测矩阵转置为 `(T, knowledge_dim)`，按这些下标筛选每个时间步的预测值，计算平均掌握度历史、每知识点历史曲线、最后一步的 `last_concept_mastery`、`current_avg_mastery` 与 `exercise_times`（`练习1`…）。
- 正常响应字段：`student_id`、`student_name`、`knowledge_dim`、`mastery_predictions`（T 行 × 练习过的知识点数）、`exercise_sequence`（含 `score`、`concept_idx`、`problem_id`）、`concept_labels`、`avg_mastery_history`、`last_concept_mastery`（知识点名称到掌握度的字典）、`current_avg_mastery`、`exercise_times`、`concept_mastery_history`（知识点名称到各步掌握度列表的字典）；浮点值按 4 位小数取整（`current_avg_mastery` 直接取 `avg_mastery_history` 末值）。
- 任何异常（包括 `get_object_or_404` 抛出的 `Http404`、`FileNotFoundError`、`load_state_dict` 维度不匹配、推理异常）都会被 `except Exception` 捕获，记录错误日志并返回 HTTP 500 的 `{'error': 'Error getting predictions: ...'}`，响应中带异常文本。

页面视图与 JSON 视图的调用关系：`my_mastery_view`（学生）与 `view_student_mastery`（教师/管理员）都通过直接调用 `get_student_mastery_view` 取得 JSON，再 `json.loads` 后渲染 `my_mastery.html`。请求处理时序如下：

```mermaid
sequenceDiagram
    participant C as 浏览器或小程序
    participant U as URL 路由
    participant V as views.get_student_mastery_view
    participant L as views._load_dkt_model
    participant DB as MySQL
    participant M as DKT 与 get_student_predictions
    C->>U: GET /dkt/my-mastery/ 或 /dkt/students/student_id/mastery/ 或 /api/v1/students/student_id/mastery/
    U->>V: 分发到视图 (页面视图先做登录与角色检查)
    V->>DB: get_object_or_404(User, id=student_id)
    V->>L: 请求模型与 knowledge_dim
    alt 缓存未命中
        L->>DB: Data_Loader() 全量读取知识点与提交, 计算 knowledge_dim
        L->>L: DKT(knowledge_dim) 并 torch.load(dkt_model.pth) 后 load_state_dict + eval()
        L-->>V: 返回模型, knowledge_dim, 名称反向映射
    else 缓存命中
        L-->>V: 返回缓存的模型与映射
    end
    V->>DB: 按 submitted_time 查询该学生 Submission 及题目知识点
    V->>M: get_student_predictions(模型, Item 列表, knowledge_dim)
    M-->>V: pred_matrix (knowledge_dim, T) 与 exercise_seq
    V->>V: 按实际练习知识点过滤, 计算历史曲线与汇总字段
    V-->>C: JsonResponse (200) 或 error JSON (500)
    Note over C,V: 页面视图随后用 dkt_data 渲染 my_mastery.html
```

### 4.5 题目推荐

`dktModule/recommendation_utils.py`（实现位于 `dktModule/services/recommendation.py`，前者为兼容 shim）只做一件事：把某个学生的 DKT 掌握度概率算出来。它**不包含**按掌握度选题的算法，选题逻辑位于 `questionManageModule/services/random_question_service.py::select_random_question`（由 `questionManageModule/views/wx_views.py::wx_question_detail_random` 调用）。

`recommendation_utils` 的实现要点：

- 模块级缓存：`_dkt_model_cache`、`_knowledge_dim_cache`、`_knowledge_point_id_to_idx_map_cache`、`_knowledge_point_map_reverse_cache`、`_knowledge_point_id_to_obj_map_cache`。
- `_load_dkt_model_and_mappings()`：`KnowledgePoint.objects.all().order_by('id')` 生成 id→0 起始下标映射、下标→名称映射、id→对象映射；`knowledge_dim = len(all_knowledge_points)`；`DKT(knowledge_dim)`；权重路径为 `os.path.join(settings.BASE_DIR, 'dktModule', 'trained_models', 'dkt_model.pth')`；文件不存在时记录错误日志并返回 `(None, None, None, None)`；存在时 `torch.load(model_path, map_location=torch.device('cpu'))` 后 `load_state_dict` 并 `eval()`；随后写缓存并返回模型、维度、id→下标映射、id→对象映射。缓存一旦写入不会因重训或知识点变更失效。
- `get_user_mastery_probabilities(user: User) -> dict`：输入为学生用户对象；返回 `{KnowledgePoint 对象: 0–1 掌握概率}`。
  - 模型加载失败返回 `{}`，并记录错误日志。
  - 查询该学生 `Submission`（按 `submitted_time` 升序，`select_related('problem')`、`prefetch_related('problem__knowledge_points')`），二值化阈值 0.6；知识点编码为 0 起始下标 **加 1**（comment 标为 1-indexed）。
  - 若学生没有任何提交，返回所有知识点默认掌握度 `0.5` 的字典。
  - 否则调用 `get_student_predictions(dkt_model, student_items_list, knowledge_dim)`，取预测矩阵最后一列（最后时间步）作为各知识点最终掌握度；下标越界时回退为 0.5；推理异常时记录错误并返回所有知识点 `0.5` 的默认字典。
- 依赖：`numpy`（`np.full` 回退）、`torch`、Django ORM 模型 `User`、`KnowledgePoint`、`Problem`、`Submission`（`Problem` 与 `namedtuple` 导入未实际使用）。

与 `StudentMastery` / BKT 数据的关系：`recommendation_utils.py` 与 `dkt_utils.py` 中**没有任何**对 `StudentMastery`、`LearningTrace`、`BKTStudentState`、`BKTKnowledgeModel` 的导入或查询；DKT 的掌握度完全由 `Submission` 实时投喂模型计算，与 `StudentMastery`（1–5 分制）和 BKT 状态互不同步。小程序端能力画像 `GET /api/v1/students/me/stats/`（`wx_get_student_stats`）读取的是 `StudentMastery`，与 DKT 掌握度是两套口径；重构时若需要统一口径必须显式设计数据流，不能假设二者已关联。

题目推荐算法位于 `questionManageModule.views.wx_question_detail_random`（`GET /api/v1/questions/random/`，`@jwt_login_required`、`@csrf_exempt`）：

- 入参：查询参数 `kp_id`（指定知识点时直接在该知识点下随机选题，跳过 DKT）、`subject_id`、`problem_type_id`。
- 若未指定 `kp_id`：调用 `get_user_mastery_probabilities(user)` 得到掌握度字典；阈值 `T = 0.7`，只保留 `mastery < 0.7` 的知识点作为薄弱知识点（`eligible_kps_with_mastery`）。
- 若没有薄弱知识点（或掌握度字典为空，例如模型加载失败），退化为在可用题目中随机推荐一道。
- 否则计算薄弱度 `weakness = 1 - mastery`，权重 `weakness ** alpha`（`alpha = 0.7`）并归一化为 `selection_probabilities`；用 `np.random.choice` 采样一个知识点，最多尝试 `max_attempts = 5` 次，每次在该知识点下随机取一道 `is_active=True` 且满足科目/题型过滤的题目；学生用户还要满足 `authorized_subjects` 授权范围。
- 成功返回 `{'question': {'id', 'content', 'problem_type'}}`；无可用题目返回 HTTP 404 `{'error': 'No questions available'}`；未预期异常返回 HTTP 500 `{'error': 'Internal server error'}`。
- 因 `get_user_mastery_probabilities` 在模型缺失、维度不匹配或推理异常时返回 `{}` 或全 0.5，推荐链路会自然降级为随机推荐，不会因 DKT 故障阻断出题。

```mermaid
flowchart TD
    A["GET /api/v1/questions/random/ (jwt_login_required)"] --> B{"是否带 kp_id"}
    B -- "是" --> B1["按知识点与授权范围随机取题, 跳过 DKT"]
    B -- "否" --> C["get_user_mastery_probabilities(user)"]
    C --> D["筛选 mastery < 0.7 的薄弱知识点 (T=0.7)"]
    D --> E{"薄弱知识点是否为空"}
    E -- "是 (含模型失败返回空字典)" --> R["随机取一道可用题目"]
    E -- "否" --> F["权重 = (1 - mastery) ^ 0.7 并归一化"]
    F --> G["np.random.choice 采样知识点, 最多尝试 5 次"]
    G --> H{"找到该知识点下可用题目"}
    H -- "是" --> Q["返回 question JSON"]
    H -- "否 (5 次均失败)" --> R
    B1 --> Q
    R --> Q
```

### 4.6 视图、路由与模板

**页面路由**（`dktModule/urls.py`，`app_name = 'dkt'`，主路由 `IntelligentHomeworkGradingSystem/urls.py` 以 `dkt/` 前缀 include，命名空间 `dkt`；旧命名空间 `dkt_app` 已改，路径 `/dkt/` 不变，见 [DOC-10](./10-modularization.md)）：

| METHOD 路径 | 视图函数 | 权限（现状） | 行为 |
| --- | --- | --- | --- |
| `GET /dkt/students/` | `student_list_view` | `@login_required`；教师/管理员（`user_attribute in [2, 3, 4]`） | 列出学生卡片；非教师/管理员渲染同一模板并带 `error` 上下文，但模板未使用该变量 |
| `GET /dkt/students/<int:student_id>/mastery/` | `view_student_mastery` | `@login_required`；教师/管理员（`user_attribute in [2, 3, 4]`） | 调用 `get_student_mastery_view` 获取数据并渲染 `my_mastery.html`，带 `is_teacher_viewing=True`、`current_user` |
| `GET /dkt/my-mastery/` | `my_mastery_view` | `@login_required`；任意登录用户 | 教师/管理员（`[2, 3, 4]`）在视图内直接调用 `student_list_view(request)` 渲染学生列表；学生（其他角色）调用 `get_student_mastery_view(request, user.id)` 并渲染自己的 `my_mastery.html` |

视图虽未用 `@require_http_methods` 限制方法，但逻辑均为读取，按 GET 使用。

**JSON 接口**（`dktModule/api_urls.py`，`app_name = 'dkt_api'`，由 `apiModule/v1/urls.py` 以空前缀 include）：

| METHOD 路径 | 视图函数 | 权限（现状） |
| --- | --- | --- |
| `GET /api/v1/students/<int:student_id>/mastery/` | `get_student_mastery_view` | 无认证装饰器、无角色或本人校验（匿名可访问任意 `student_id`） |

完整接口目录与 `API-*` 编号见 DOC-08。

`student_list_view` 的查询逻辑：`User.objects.filter(user_attribute=1).order_by('username')` 得到所有学生；若 `user.class_in.exists()`，取该教师所在班级（`user.class_in.all()`）中的学生作为 `class_students`，其余作为 `other_students`；否则 `class_students = students`、`other_students = User.objects.none()`。上下文传入 `class_students`、`other_students`、`is_teacher_or_admin=True`。

**模板概览**：

- `dktModule/templates/dktModule/student_list.html`：继承 `page_base.html`；顶部搜索框（按 `data-student-name` 与 `data-student-id` 做前端过滤）；只遍历渲染 `class_students`，卡片展示 `username` 首字母、`username`、`id`、`last_login`，链接指向 `{% url 'dkt:student_mastery' student.id %}`（与 `urls.py` 中 `name='student_mastery'` 匹配）；标题处使用 `{{ students|length }}`，但视图未传 `students` 上下文；`other_students` 未在模板渲染；不显示 `error`。
- `dktModule/templates/dktModule/my_mastery.html`：继承 `backend_sys_base_page.html`，`{% load dkt_extras %}`；引入 jsDelivr CDN 的 ECharts 5.4.3，用 `dkt_data.concept_labels`、`concept_mastery_history`、`exercise_times` 绘制各知识点掌握度折线图（`|safe` 直接输出到脚本）；学生信息卡片（首字母头像、`student_name`、`student_id`）、练习总数（`exercise_sequence` 长度）、平均掌握度（`current_avg_mastery` 经 `multiply:100`）、教师视图返回按钮（`is_teacher_viewing`），以及基于 `last_concept_mastery` 的表格（进度条、百分比、状态徽标：`> 0.8` 精通、`> 0.6` 良好、否则待加强）。页面中的 `#advice-list` 容器为空，没有脚本填充学习建议；不显示 `error`。
- `dkt_app/templates/dkt_app/README.md` 是历史说明文件，与当前模板有多处不一致（见 §8），已在本次整理中移除。

**模板标签** `dktModule/templatetags/dkt_extras.py` 注册了过滤器 `get_item`、`last`、`first`、`enumerate_filter`、`multiply`、`divide`、`avg`、`yesno`、`subtract`、`percentage`、`length`、`get_trend_class`、`get_mastery_class` 与简单标签 `get_trend_icon`、`get_mastery_label`、`get_study_advice`；当前两个模板实际只使用了 `multiply`。

### 4.7 管理命令

三个命令均位于 `dktModule/management/commands/`，都继承 `BaseCommand` 且未定义 `add_arguments`，因此均无可选或必需命令行参数。

| 命令 | 行为 | 输出与副作用 |
| --- | --- | --- |
| `python manage.py train_dkt` | 构造 `Data_Loader()`；无数据则警告并返回；否则以 `knowledge_n=knowledge_dim`、`epoch_n=50` 调用 `train`；保存 `state_dict` | 覆盖写入 `dktModule/trained_models/dkt_model.pth`；标准输出打印加载统计、每轮平均损失与保存路径 |
| `python manage.py test_dkt_prediction` | 查找 `username='dkt_test_student'` 的用户；用 `RequestFactory().get('/api/v1/students/<id>/mastery/')` 构造匿名请求并直接调用 `get_student_mastery_view` | 校验 HTTP 200 及 9 个必填字段（`student_id`、`student_name`、`mastery_predictions`、`exercise_sequence`、`concept_labels`、`avg_mastery_history`、`last_concept_mastery`、`current_avg_mastery`、`exercise_times`；未校验 `knowledge_dim` 与 `concept_mastery_history`），打印学生、练习数、知识点数与平均掌握度摘要；不改库 |
| `python manage.py create_test_data` | `get_or_create` 创建测试学生 `dkt_test_student`（`user_attribute=1`）、5 个知识点 `概念A`–`概念E`、8 道题 `问题1`–`问题8`（绑定知识点）与 10 条 `Submission`（得分依次 0.5、1.0、0.0、1.0、0.8、0.2、0.9、0.1、1.0、0.7，`submitted_time` 按分钟递增） | 写入 `User`、`KnowledgePoint`、`Problem`、`Submission`；无事务包裹；按当前模型字段该命令存在完整性问题（见 §8） |

### 4.8 关键超参数与常量

| 项目 | 取值 | 代码位置 |
| --- | --- | --- |
| 嵌入维度 `emb_size` | 64（默认值） | `dktModule/models.py` 的 `DKTModel` |
| 嵌入表行数 | `topic_size * 2` | 同上 |
| GRU 层数 / 隐层维度 / dropout | 2 / `topic_size` / 0.2 | 同上 |
| 输出 dropout | 0.4 | 同上 |
| `score` 层偏置初值 | `-3.0` | 同上 |
| 遗忘衰减系数 | 0.999 | 同上 |
| 隐状态平滑 `alpha` | 0.5 | 同上 |
| 优化器 / 学习率 / 权重衰减 | Adam / 0.01 / 1e-5 | `dktModule/dkt_utils.py` 的 `train` |
| 损失函数 | `binary_cross_entropy_with_logits` | 同上 |
| `train_dkt` 训练轮数 | 50 | `dktModule/management/commands/train_dkt.py` |
| 作答二值化阈值 | 0.6 | `dktModule/ml/data.py`、`ml/predict.py`、`services/prediction_service.py`、`services/recommendation.py`（字面量；`dkt_utils.py`/`recommendation_utils.py` 为兼容 shim） |
| 无提交时的默认掌握度 | 0.5 | `dktModule/recommendation_utils.py` |
| 推荐薄弱知识点阈值 `T` | 0.7 | `questionManageModule/services/random_question_service.py` |
| 推荐权重指数 `alpha` | 0.7 | 同上 |
| 推荐最多尝试次数 | 5 | 同上 |

### 4.9 与其它模块的集成点

- `IntelligentHomeworkGradingSystem/settings.py`：`INSTALLED_APPS` 注册 `dktModule.apps.DktModuleConfig`。
- `IntelligentHomeworkGradingSystem/urls.py`：`path('dkt/', include('dktModule.urls', namespace='dkt'))`。
- `apiModule/v1/urls.py`：`path('', include('dktModule.api_urls'))`，使 `/api/v1/students/<int:student_id>/mastery/` 生效。
- `questionManageModule/services/random_question_service.py`：在函数内延迟导入 `get_user_mastery_probabilities`，用于 `wx_question_detail_random`（`GET /api/v1/questions/random/`）的薄弱知识点加权推荐（重构前位于 `questionManageModule/views.py` 顶层，现改为函数内导入，见 [DOC-10](./10-modularization.md)）；这是本模块对外唯一被其它业务 App 调用的入口。
- `IntelligentHomeworkGradingSystem/templates/backend_sys_base_page.html`：后台导航下拉项链接 `{% url 'dkt:my_mastery' %}`，并以 `'dkt' in request.resolver_match.url_name` 判断激活态。
- 数据读取：`dktModule` 只读依赖 `userManageModule.User`（TBL-001）、`questionManageModule.KnowledgePoint`（TBL-005）与 `Problem`（TBL-012）、`gradingModule.Submission`（TBL-016）；`gradingModule`、`bktModule`、`assignmentAndClassModule` 均不导入 `dktModule`。
- 测试命令 `test_dkt_prediction` 直接导入 `dktModule.views.get_student_mastery_view`，不经过 URL 路由与认证中间件。

## 5. 数据模型

无（不涉及 TBL 表；模型参数保存在权重文件）。

- `dktModule/models.py` 中的 `DKTModel` 与 `DKT` 均为 PyTorch `torch.nn.Module` 子类，不是 Django ORM 模型；`dktModule` 没有 `migrations/` 目录、没有数据库表、未注册 Admin。
- 模型参数保存在权重文件 `dktModule/trained_models/dkt_model.pth`（基线仓库中该目录仅此一个文件，约 314 KB，已纳入版本控制）；文件内容为 `DKT.state_dict()`，由 `train_dkt` 命令的 `torch.save` 写入。
- 权重文件命名与路径在代码中固定：保存于 `dktModule/management/commands/train_dkt.py`（`BASE_DIR/dktModule/trained_models/dkt_model.pth`），加载于 `dktModule/services/prediction_service.py` 的 `_load_dkt_model` 与 `dktModule/services/recommendation.py` 的 `_load_dkt_model_and_mappings`（同一路径；`views/__init__.py` 与 `recommendation_utils.py` 保留旧名/旧路径兼容）。
- 本模块只读引用以下表，不拥有、不修改其结构：[TBL-001 User](./02-data-model.md#tbl-001-user)、[TBL-005 KnowledgePoint](./02-data-model.md#tbl-005-knowledgepoint)、[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)。
- 与本模块口径相关但**未被 DKT 读取**的表：[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)、[TBL-018 LearningTrace](./02-data-model.md#tbl-018-learningtrace)、[TBL-019 BKTStudentState](./02-data-model.md#tbl-019-bktstudentstate)。其字段定义分别见 DOC-04 与 DOC-06。

## 6. 接口

| METHOD 路径 | 视图函数 | 权限（现状） | 说明 |
| --- | --- | --- | --- |
| `GET /dkt/students/` | `student_list_view` | `@login_required` + 教师/管理员（`user_attribute in [2, 3, 4]`） | 渲染学生列表页面；非教师/管理员仍渲染模板并附 `error`（模板未显示） |
| `GET /dkt/students/<int:student_id>/mastery/` | `view_student_mastery` | `@login_required` + 教师/管理员（`user_attribute in [2, 3, 4]`） | 渲染指定学生掌握度页面；不校验学生是否在本人班级 |
| `GET /dkt/my-mastery/` | `my_mastery_view` | `@login_required`（任意角色） | 学生渲染本人掌握度页面；教师/管理员转到学生列表渲染逻辑 |
| `GET /api/v1/students/<int:student_id>/mastery/` | `get_student_mastery_view` | 无（无装饰器、无角色/本人校验） | 返回学生掌握度预测 JSON；异常返回 HTTP 500 JSON |

补充说明：

- `get_student_mastery_view` 未限制请求方法，也未设置 CSRF 例外；GET 请求不受 CSRF 影响。
- 相关但归属其他卷的接口：`GET /api/v1/questions/random/`（`questionManageModule.views.wx_question_detail_random`，`@jwt_login_required`）内部调用 `get_user_mastery_probabilities` 完成基于 DKT 的题目推荐；接口定义与权限见 DOC-04 与 DOC-08。
- 完整路由清单与 `API-*` 编号统一见 [DOC-08](./08-api-spec.md)。

## 7. 权限、事务与异常

**权限现状**：

- 页面路由均使用 `@login_required`（未登录跳转到 `settings.LOGIN_URL = '/user/login/'`）。
- `student_list_view` 与 `view_student_mastery` 用 `user.user_attribute in [2, 3, 4]` 判断教师/管理员/超级管理员，不满足时渲染模板并传 `error` 文本（模板未展示），**不返回 403 状态码**。
- `view_student_mastery` 只校验角色，不校验目标学生是否属于该教师班级，教师/管理员可查看任意学生 ID 的掌握度。
- `my_mastery_view` 对所有登录用户开放：`user_attribute` 为 0/1 的用户按学生处理，只能查看自己的 `user.id`；`user_attribute` 为 2/3/4 的用户直接进入学生列表逻辑（视图内直接调用 `student_list_view(request)` 返回渲染结果，不产生重定向，浏览器地址仍为 `/dkt/my-mastery/`）。
- JSON 接口 `get_student_mastery_view` **没有任何认证与权限校验**：匿名请求可访问任意 `student_id` 的掌握度数据；`test_dkt_prediction` 用无用户的 `RequestFactory` 直接调用该函数也印证了这一点。这是现状缺陷（见 §8）。

**事务**：

- `dktModule` 的查询与推理均为只读，不使用 `transaction.atomic()`；训练与推理均不写业务表。
- 唯一写库的代码是 `create_test_data` 命令，它逐条 `get_or_create` / `create`，没有事务包裹，失败时会留下部分测试数据。
- 权重文件写入为 `torch.save` 直接覆盖目标文件，没有临时文件 + 原子替换，也没有旧文件备份。

**异常与降级行为**：

| 场景 | 行为 |
| --- | --- |
| 权重文件缺失（`dkt_model.pth` 不存在） | `views._load_dkt_model` 抛出 `FileNotFoundError`，被 `get_student_mastery_view` 的 `except Exception` 捕获，返回 HTTP 500 `{'error': 'Error getting predictions: ...'}`；页面视图解析该 JSON 后渲染 `my_mastery.html` 并带 `error`（模板未展示）。`recommendation_utils` 则记录错误日志并返回空元组，`get_user_mastery_probabilities` 返回 `{}`，随机出题退化为纯随机推荐 |
| 知识点数量变化导致权重维度不匹配 | `load_state_dict` 抛出 `RuntimeError`；views 路径返回 HTTP 500；推荐路径吞掉异常并返回全 0.5 或 `{}` 默认值，推荐退化为随机 |
| 模型加载/推理其他异常 | views 返回 HTTP 500 且响应带异常文本；recommendation_utils 记录日志并返回默认掌握度（`{}` 或全 0.5） |
| 学生不存在（`user_id` 无效） | `get_object_or_404` 抛出 `Http404`，被 `except Exception` 捕获，返回 HTTP 500 而非 404 |
| 学生没有提交记录 | API 返回 HTTP 200，体为 `{'message': ..., 'mastery_predictions': [], 'exercise_sequence': []}`，缺少正常响应的多数键；页面视图拿到该 JSON 后模板各字段为空；推荐路径为所有知识点返回 0.5（均低于 0.7，权重均匀） |
| 学生提交的题目无知识点 | `Item.knowledge_code` 为空：训练侧 `Data_Loader._data_clean` 丢弃该条；推理侧 `get_student_predictions` 生成全零 `knowledge`（`q.argmax` 为 0）并把 `concept_idx` 记为 0 |
| `torch` / `numpy` 未安装 | 基线 `dktModule/views.py`、`dkt_utils.py`、`models.py`、`recommendation_utils.py` 在模块顶层 `import torch` / `numpy`；重构后仅 `dktModule/ml/network.py` 顶层 `import torch`，其余模块改为函数内导入，`models.py`/`dkt_utils.py`/`recommendation_utils.py` 为惰性 shim（导入不触发 torch）；缺失依赖在加载模型/推理时仍会抛 `ModuleNotFoundError`（`urls.py` 与 `apiModule/v1/urls.py` 可正常加载） |
| 推理过程无 `no_grad` 风险 | `get_student_predictions` 已使用 `torch.no_grad()`；`_load_dkt_model` 已 `eval()`，因此推理阶段 dropout 关闭 |

## 8. 约束与已知问题

以下逐条核对 `docs/PROJECT_MEMORY.md` 的结论并补充本次代码核查的新发现。

**PROJECT_MEMORY 结论核对：**

- **R4（依赖清单不完整）——部分过期，核心风险仍成立。**
  - 基线 `requirements.txt`（UTF-8）末尾已追加 `numpy==2.2.6` 与 `torch==2.14.1`（文件所载），因此"三个 requirements 文件都没有 torch / numpy"不再完全准确；但 `requirements_py3.8.txt` 与 `requirements_py3.10.txt` 仍然不含 torch / numpy。PROJECT_MEMORY 正文（最后更新 2026-10-31）与当前文件不一致，需更新备忘。
  - 基线代码在模块顶层直接 `import torch`、`import torch.nn`、`import numpy`；重构后仅 `dktModule/ml/network.py` 顶层 `import torch`，`ml/data.py`、`ml/predict.py`、`services/recommendation.py`、`services/prediction_service.py` 均在函数内导入，`models.py`/`dkt_utils.py`/`recommendation_utils.py` 为惰性兼容 shim。
  - R4 中提到的 `weights_only` 兼容问题：基线代码未显式传 `weights_only` 参数（`views.py` 为 `torch.load(model_path)`，`recommendation_utils.py` 为 `torch.load(model_path, map_location=torch.device('cpu'))`；重构后分别位于 `services/prediction_service.py` 与 `services/recommendation.py`）。由于保存的是纯 `state_dict`（`OrderedDict[str, Tensor]`），在新版 PyTorch 默认 `weights_only=True` 下通常可加载，但**未显式锁定与验证**，随机升级 torch 仍存在加载失败风险。
  - `views.py` 的 `torch.load` 未指定 `map_location`；当前训练脚本在 CPU 上保存权重，风险较低，但若未来在 GPU 上训练保存，无 GPU 的部署环境将无法加载（`services/recommendation.py` 已显式映射到 CPU，两处不一致）。
- **R8（测试覆盖极低）——仍成立。** `dktModule/tests.py` 只有 `TestCase` 导入与占位注释，没有任何用例；`test_dkt_prediction` 是管理命令而非自动化测试。重构后根目录 `tests/` 增至 7 个测试模块（共 57 个测试方法，含命名/架构/装饰器守护），仍无 DKT 行为回归测试。
- **PROJECT_MEMORY §7.3（知识点变更后必须重训）——仍成立。** 代码依据：`Data_Loader` 与 `recommendation_utils._load_dkt_model_and_mappings` 均以 `len(KnowledgePoint.objects.all())` 作为 `knowledge_dim`，`DKT(knowledge_dim)` 的嵌入表、GRU 隐层与 `score` 层形状都随其变化；旧权重 `state_dict` 与新模型形状不一致时 `load_state_dict` 失败。此外 `views` 与 `recommendation_utils` 的进程内缓存不会自动失效，重训或知识点增删后需要重启服务。
- **PROJECT_MEMORY §2.2 / §4.1 中"`recommendation_utils.py` 负责题目推荐"——需修正表述。** 实际 `recommendation_utils.py`（实现位于 `services/recommendation.py`）仅提供掌握度概率，按薄弱知识点加权的选题算法位于 `questionManageModule/services/random_question_service.py::select_random_question`（由 `questionManageModule/views/wx_views.py::wx_question_detail_random` 调用）。

**新发现（本次代码核查，未做运行验证的已注明"静态核查"）：**

1. **推理侧知识点下标偏移 1 位。** 训练（`Data_Loader` → `train`）与 `get_student_predictions` 均按 0 起始下标使用 `knowledge_code`；但 `views.get_student_mastery_view` 与 `recommendation_utils.get_user_mastery_probabilities` 构造 `Item` 时写入 `map[kp.id] + 1`，随后 `get_student_predictions` 直接用该值作为 `knowledge[code]` 下标。结果是推理输入 one-hot 整体右移一位，最后一个知识点（下标 `knowledge_dim`）越界被丢弃；视图过滤时又用 `code - 1` 还原标签，导致预测值与知识点错位。属于影响推理正确性的缺陷，重构时应统一为 0 起始下标。
2. **`views._load_dkt_model` 通过 `Data_Loader()` 取维度，开销大且耦合训练数据。** 进程首次推理会全量读取所有知识点与全部提交记录（并触发清洗和日志），只为取得 `knowledge_dim`；应改为直接 `KnowledgePoint.objects.count()` 或缓存元数据。该调用还把"训练数据为空"等无关状态引入推理路径。（重构后 _load_dkt_model 位于 `services/prediction_service.py`，逻辑未改）
3. **模型与知识点映射缓存无失效机制。** `services/prediction_service.py` 与 `services/recommendation.py` 各自维护一套模块级缓存（`_dkt_model_cache` 等，旧路径 `views`/`recommendation_utils` 经 shim 暴露），重训覆盖权重文件或增删知识点后，运行中的进程继续使用旧模型/旧维度/旧名称映射，直到重启。
4. **JSON 接口无认证、无权限、无方法限制。** `GET /api/v1/students/<int:student_id>/mastery/` 未加 `@login_required` 或 JWT 校验，也没有"学生只能查自己"的限制，任何人可按自增 ID 遍历学生掌握度；且该接口把异常文本直接放入 500 响应，可能泄漏内部细节。
5. **页面权限提示未被模板展示。** `student_list_view`、`view_student_mastery`、`my_mastery_view` 在权限不足或数据错误时都传 `error` 上下文，但 `student_list.html` 与 `my_mastery.html` 都未引用 `error`，用户看到的是空白列表/空图表而非错误提示；越权访问返回 HTTP 200 页面。
6. **`student_list.html` 上下文不一致。** 视图提供 `class_students` 与 `other_students`，模板只渲染 `class_students`（"其他学生"永远不显示，与 `templates/dkt_app/README.md` 描述不符）；标题统计使用未定义的 `students` 变量；卡片未展示 README 所称的微信昵称。
7. **`my_mastery.html` 与模板 README / 旧文档不一致。** 实际使用 jsDelivr CDN 的 ECharts 5.4.3（README 写 Chart.js 3.9.1），没有平均趋势线、双雷达图、学习建议标签；`#advice-list` 为空容器无脚本填充；`dkt_extras.py` 中大多数过滤器/标签未被模板使用。模板把 `concept_labels`、`concept_mastery_history`、`exercise_times` 以 `|safe` 直接拼进 `<script>`，受知识点名称含引号/反斜杠等字符影响，存在脚本语法破坏或注入风险。
8. **无提交时的响应结构与正常响应不一致。** 返回体只有 `message`、`mastery_predictions`、`exercise_sequence` 三个键，`test_dkt_prediction` 的必填字段校验在此场景下会报告缺失字段；推荐路径则以全 0.5 掌握度参与权重计算。
9. **`create_test_data` 与当前表结构不兼容（静态核查）。** `KnowledgePoint.subject`、`Problem.subject`、`Problem.problem_type` 在当前模型中均为非空外键，而命令创建知识点/题目时未提供这些字段，执行时会触发数据库完整性错误；另外 `Problem.points` 默认值为 0，命令也未设置分值，即使记录能写入，按 `score / points >= 0.6` 规则所有提交都会被二值化为 0.0。`get_or_create(name=...)` 在存在重名知识点时还可能抛 `MultipleObjectsReturned`。
10. **训练数据口径与训练过程的技术债。** `Data_Loader` 不过滤 `Submission.status`（未批改或批改失败的提交也会进入样本，`score` 为空按 0 处理）、不过滤 `Problem.is_active`、不区分科目；`train` 没有训练/验证划分、没有随机种子、不做多知识点平衡，每学生一次参数更新（batch=1）且损失按题数平均；`score_all` 返回值恒为空；`criterion = MSELoss()` 未被使用；遗忘衰减注释（"衰减 3%"）与实现（乘 0.999，衰减 0.1%）不一致。
11. **日志噪声与信息暴露。** `views/pages.py` 在 `view_student_mastery` 中以 INFO 级别记录原始响应数据（代码含 `# test - wrong` 注释）以及教师/学生的 `wx_nickName`；`get_student_mastery_view` 异常响应回显异常字符串。
12. **旧文档 `dkt_app/BUGFIX_REPORT.md` 已过时。** 其中记录的 URL（`/dkt/my_mastery/`、`/dkt/student/<student_id>/mastery/`、`/dkt/mastery/<student_id>/`）与当前 `urls.py`/`api_urls.py`（`/dkt/my-mastery/`、`/dkt/students/<student_id>/mastery/`、`/api/v1/students/<student_id>/mastery/`）不一致，URL 名称（`view_student_mastery`/`get_student_mastery` 与当前 `student_mastery`）也不一致；该文件只能作为历史线索，不作为设计依据。
13. **`test_dkt_prediction` 校验字段不完整。** 必填字段列表未包含 `knowledge_dim` 与 `concept_mastery_history`；该命令依赖 `dkt_test_student` 与 `create_test_data`，而后者按当前表结构存在上述问题。

## 9. 关联文档

- [DOC-00 设计文档规范](./00-document-standard.md)
- [DOC-02 数据模型](./02-data-model.md)：[TBL-001 User](./02-data-model.md#tbl-001-user)、[TBL-005 KnowledgePoint](./02-data-model.md#tbl-005-knowledgepoint)、[TBL-012 Problem](./02-data-model.md#tbl-012-problem)、[TBL-013 StudentMastery](./02-data-model.md#tbl-013-studentmastery)、[TBL-016 Submission](./02-data-model.md#tbl-016-submission)
- [DOC-04 题库](./04-question-bank.md)：知识点树、题目元数据、题目推荐接口所在模块
- [DOC-05 作业与批改](./05-assignment-and-grading.md)：`Submission` 状态机、得分率与 `is_correct` 口径、批改链路
- [DOC-06 贝叶斯知识追踪](./06-bkt.md)：BKT 参数、`LearningTrace`、`BKTStudentState`
- [DOC-08 接口规范](./08-api-spec.md)：全量路由与 `API-*` 编号
- 差异清单：[99-doc-code-diff.md](./99-doc-code-diff.md)
- 项目背景与风险台账：[docs/PROJECT_MEMORY.md](../PROJECT_MEMORY.md)（R4、R8 及 §7.3 知识点变更约束）
- 代码目录与关键文件：
  - [dktModule/](../../dktModule/)：`models.py`（shim）、`dkt_utils.py`（shim）、`recommendation_utils.py`（shim）、`ml/`（`network.py`、`data.py`、`predict.py`）、`services/`（`prediction_service.py`、`recommendation.py`）、`views/`（`pages.py`、`api.py`）、`urls.py`、`api_urls.py`、`templatetags/dkt_extras.py`
  - [dktModule/management/commands/](../../dktModule/management/commands/)：`train_dkt.py`、`test_dkt_prediction.py`、`create_test_data.py`
  - [dktModule/templates/dktModule/](../../dktModule/templates/dktModule/)：`my_mastery.html`、`student_list.html`、原 `README.md`（已过时，本次整理移除，见 DOC-00 第 10 节）
  - [dktModule/trained_models/](../../dktModule/trained_models/)：`dkt_model.pth`
  - [questionManageModule/services/random_question_service.py](../../questionManageModule/services/random_question_service.py)：`select_random_question` 的 DKT 推荐集成（由 `views/wx_views.py::wx_question_detail_random` 调用）
  - [apiModule/v1/urls.py](../../apiModule/v1/urls.py)：`dktModule.api_urls` 挂载点
  - [IntelligentHomeworkGradingSystem/urls.py](../../IntelligentHomeworkGradingSystem/urls.py)：`dkt/` 页面路由挂载点
  - 旧文档 dkt_app/BUGFIX_REPORT.md 已过时，已在本次整理中移除（见 DOC-00 第 10 节）

## 10. 修订记录

| 版本 | 日期 | 修改人 | 说明 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-25 | 项目组 | 初稿 |
