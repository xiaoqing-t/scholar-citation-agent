# 俞凯 · 引文观察

学者引用影响力调研智能体：输入学者信息与调查范围，系统自动找代表作、读取施引论文正文、定位引用句、判断引用性质、核验引用者身份，并生成中文报告与 JSON 证据表。

当前仓库以俞凯老师为展示案例，包含 F5-TTS、VDCNN、LGESQL 三篇代表作的调研快照，以及双模型审核和正文/表格联合判断两套扩展。核心的输入契约、marker-first 定位、LLM 分类和报告渲染按 `scholar` / `work_key` 通用处理。

## 快速开始

离线界面不需要安装依赖：

1. 下载或 clone 本仓库：

   ```bash
   git clone https://github.com/xiaoqing-t/scholar-citation-agent.git
   ```

2. 双击打开 `ui_demo/standalone.html`。

实时运行需要 Python 3.11+ 和模型接口配置：

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt

PYTHONUTF8=1 python ui_demo/live_server.py
```

打开 `http://127.0.0.1:8765/`。首页显示“实时服务已连接”后，可用“新建调研”重新运行；实时服务当前只接受俞凯。初始页的“LLM 接口”可以填 Base URL、Model、Token；留空使用启动服务的环境变量：

| 页面字段 | 环境变量 |
|---|---|
| Base URL | `ANTHROPIC_BASE_URL` |
| Model | `ANTHROPIC_DEFAULT_HAIKU_MODEL` |
| Token | `ANTHROPIC_AUTH_TOKEN` |

Token 只传给本次运行的子进程，不写入页面数据或日志。缺少配置时服务返回 503，不会静默改用规则版。

## 界面

| 页面 | 内容 |
|---|---|
| 新建调研 | 学者、机构、ORCID、年份、代表作数、每篇施引上限 |
| 运行过程 | 身份门、代表作、引用框、全文、定位、LLM 分类和报告阶段；未到阶段不显示结果 |
| 研究总览 | 130 条选样、125 条证据、113 条正文定位、74 条正向、71 条高置信确认 |
| 证据库 | 原句、章节、定位标记、判定理由与身份 |
| 双模型审核 | 主方案与 SciBERT 预测对照，默认显示分歧，可排除训练论文并导出 |
| 联合判断 | 206 篇施引论文的正文/表格证据、模型预测与 AI 参考 |
| 决策回放 | 共同作者补查和停止案例 |
| ReAct 回放 | 工作台内置页：Thought → Action → Observation 工具调用轨迹（4 条 trace，可选 LLM/脚本基线） |

## ReAct 工具调用演示

除了确定性流水线，仓库还带一个 ReAct 控制器 `agent_loop.py`：把已有阶段封装为工具，模型每步按 `Thought → Action → Observation` 决定下一步查什么，直到 `Finish`。

- 工作台 `ui_demo/standalone.html` 的「ReAct 回放」页：内置 4 条 trace（F047 共同作者核验、MAGIC-TTS 表格补判的 LLM 版本和离线脚本基线）；同时保留独立页面 `ui_demo/agent_demo.html`。
- `docs/agent_runs/`：每条 trace 的 JSON 和 Markdown 记录，含每步 `thought / action / action_input / observation`。
- `agent_loop.py`：工具清单包括 `get_overview`、`find_evidence`、`get_evidence`、`get_identity`、`get_coauthor_review`、`get_joint_review`、`get_dual_review`、`request_human_review`、`finish`。
- 控制器支持 `--controller llm`（读取 `ANTHROPIC_*` 环境变量，缓存优先，不写密钥）和 `--controller scripted`（离线确定性基线）。

```bash
PYTHONUTF8=1 python agent_loop.py --task f047 --controller scripted
PYTHONUTF8=1 python agent_loop.py --task magic --controller llm --out docs/agent_runs/magic_llm.json
PYTHONUTF8=1 python build_agent_demo.py
PYTHONUTF8=1 python -m pytest tests/test_agent_loop.py -q
```

工具底层复用现有证据表、共同作者补查与联合规则；控制器只决定调用顺序、停止条件和是否转人工复核，不直接改写证据。

## 方法

- **身份门**：姓名、机构、ORCID、研究主题交叉校验；同名不同人不进入代表作与引用框。
- **代表作**：被引排序加软多样性；dataset/benchmark 合计最多 1 篇，method/model 至少 1 篇；替换阈值 0.75 倍被引。
- **选样与全文**：cue 候选全读（单篇上限 200）；全文只走合法 OA、作者主页和出版社免费版本；付费墙只记状态。
- **定位**：解析施引论文参考文献，匹配目标条目，再找正文 `[n]` 或作者-年份标记；参考文献解析失败才退回别名匹配。
- **LLM 分类**：一条证据一次调用，输入全部候选原句与所在段落；输出 relation、影响类型、极性、span、理由和置信度；规则版只在 LLM 失败时回退。
- **双模型审核**：主方案（LLM + 多标签规则）与 SciBERT CLS 分开运行；A 表示方法/组件采用，B 表示基线比较，R 表示资源复用；分歧和新增补判只进入复核。
- **联合判断**：在原文之外检查实验表格，要求目标模型行、同表对照数值和评测指标同时出现；否定或排除语境保留原判。
- **共同作者补查**：在发现层正向且已正文定位的证据上，逐一核对施引论文全部署名；缩写先对齐全名，HTML 无法绑定机构时回读 PDF 首页，再查 ISCA / Emmanuel / Stanford HAI 目录与机构主页；证据不足就停在待查。结论只限「团队论文采用」，不写成个人推荐。

## 当前结果

俞凯的三篇代表作：

| 代表作 | 选样 | 证据 | 正文定位 | LLM 正向 | 高置信确认 |
|---|---:|---:|---:|---:|---:|
| F5-TTS | 108 | 108 | 100 | 72 | 69 |
| VDCNN | 8 | 3 | 2 | 0 | 0 |
| LGESQL | 14 | 14 | 11 | 2 | 2 |
| **合计** | **130** | **125** | **113** | **74** | **71** |

- 正文定位率 86.9%。
- 高置信指 LLM 置信度为 high 且不是规则回退；3 条中置信正向保留在证据表但不计入 71。
- 仓库同时保留三位老师的汇总快照：陈露 30/27/22，俞凯 130/125/113，王瑞 73/69/60；总计 233 选样、221 证据、195 正文定位、134 正向、129 高置信。

双模型与联合判断的参考标签由 AI 依据引文片段给出，不是独立人工标注，不能当作真实准确率：

| 实验 | 结果 |
|---|---|
| 23 条探索性对照 | 原投影 15/23，规则多标签 19/23，SciBERT 18/23 |
| 206 篇主划分 | Micro-F1 77.71% → 79.78% → 80.11%；完全匹配 143 → 146 → 147 |
| 10 次重复五折 | 平均 Micro-F1 76.76% → 78.54% → 78.95% |

## 复现

在项目根目录执行：

```bash
# 重建联合判断回放和单文件页面（标准库）
python evaluate_joint.py
python ui_demo/build_data.py

# 重新训练各折分类头并核对主划分预测
python -m pip install -r joint_data/requirements.txt
python repeat_joint.py
python ui_demo/build_data.py

# 缓存回放智能体、生成报告并运行测试
python -m pip install -r requirements.txt pytest
python replay_dual.py
python -m pytest dual_review/test_joint.py dual_review/test_dual_review.py dual_review/test_table_context_v33.py tests/test_recheck.py tests/test_agent_loop.py tests/test_cache_ttl.py -q

# 共同作者补查：离线重放 identity_cache（0 次网络请求）
python -m prestige.recheck --root out/phaseF --offline --budget 0
# 需要访问公开来源时去掉 --offline；--audit 可指定复核标签文件

# 缓存更新（可选）：超过 7 天视为过期，或强制刷新全部缓存
python run_input_only.py --input configs/input_kaiyu.json --out-dir out/run_kaiyu --cache-ttl-days 7
python run_input_only.py --input configs/input_kaiyu.json --out-dir out/run_kaiyu --refresh-cache

# SciBERT 三头线性分类器训练（给定带 A/B/R 标签的特征文件）
python -m pip install -r joint_data/requirements.txt
python -m dual_review.train_head --features joint_data/features.npz --inputs joint_data/inputs.json --out dual_review/head_demo.npz
```

`python run_llm_system.py --src-dir <run_input_only 输出目录> --out-dir <LLM 输出目录> --scholars kaiyu` 可把从零跑出的定位证据送入 LLM 直出阶段；`python ui_demo/live_server.py` 启动后访问 `http://127.0.0.1:8765/` 可重新运行现有调研证据。新引文需要配置 `SCIBERT_HOME` 和 `SCIBERT_PYTHON`；模型目录需包含 `model/`，分类头为仓库中的 `dual_review/classifier.npz`。缺少模型时保留原判并显示不可用。

## 数据与输出

- `joint_data/metrics.csv`、`repeated.csv`：主划分与十次重复五折结果。
- `joint_data/review.json`：逐篇输入、原判、补判依据、建议和定位。
- `joint_data/inputs.json`：冻结的实验输入，包含 AI 参考与折外基线。
- `dual_review/joint.py`：正文与表格联合规则；`table_index.json` 按代表作和 arXiv 编号保存表格片段，不含标签。
- `out/phaseG_llm/`：调研报告、证据表与 manifest；`out/phaseF_final/`：已定位证据快照。
- `ui_demo/standalone.html`：离线工作台；`ui_demo/live_server.py`：本地实时服务。
- `prestige/recheck.py` + `identity_cache/`：共同作者补查规则与 19 份结构化来源摘录；`out/phaseF/<scholar>/coauthor_review.json` 可离线重放。
- `dual_review/train_head.py`、`dual_review/TRAINING.md`：SciBERT 线性头训练脚本与说明（原 68 篇训练集的逐条标签未保留）。
- `prepare_joint.py`：可选预处理脚本；重建输入时需要原实验目录、证据表和分页文本。仓库包含已处理片段，不含全文 PDF 或外部模型密钥。

## 限制

完整清单见 [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md)，要点：

- 参考标签为 AI 代理，不是人工 gold；样本少且规则开发时看过本批错例，评估分数只能作开发对照。
- LLM 判定只看最多 3 个候选窗口 + 最多 1600 字符段落，看不到目标摘要/全文；方法采用 vs 资源复用的边界仍有分歧。
- SciBERT 是冻结编码器 + 三个线性头；原 `classifier.npz` 的训练集 68 条只保留了 id/标题，逐条标签未入库，`train_head.py` 给出同样拟合流程但不能一键复现原权重。
- 表格解析依赖文本顺序与小数格式，可能漏跨页表、图像表、缩写行或误并相邻行；联合规则只覆盖三篇代表作。
- 全文覆盖受付费墙影响：整体定位率 83.7%，VDCNN 约 25%；`0 正向` 不等于没有影响。
- 工作台快照已支持陈露 / 俞凯 / 王瑞三位老师切换（总览 221 条证据、证据库按学者筛选、双模型审核按学者筛选）；实时新建入口与联合补判仍只支持俞凯快照。
- 本地文献缓存默认是带 `fetched_at` 的静态快照（cache-first、无 TTL）；已支持可选 `--cache-ttl-days` 与环境变量 `CITATION_CACHE_TTL_DAYS`，以及 `--refresh-cache` / `CITATION_REFRESH_CACHE=1` 强制刷新；没有定时任务。
- 没有跨学者「影响力库」数据库；只有引用证据库（JSON 证据 + 工作台证据库页）。
- `agent_loop.py` 是已有确定性阶段的 ReAct 外壳，工具只读现有快照与补查/联合记录，不改变主结果数字。

## 许可

代码使用 MIT License；第三方数据与全文遵循原始条款，见 `NOTICE`。
