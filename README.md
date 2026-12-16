# Scholar Citation Agent

> 实验分支 · [引用意图多标签与双模型审核](dual_review/README.md) · 打开 ui_demo/standalone.html 中的「双模型审核」查看分歧。原有影响类型和置信度保留。

学者引用影响力调研智能体：只输入 **学者信息 + 调查范围**，系统自动找代表作、读施引论文正文、定位引用句、判断引用性质、核验引用者身份，最后生成中文报告与 JSON 证据表。

它不统计引用次数，不算综合影响力分数，也不复现施引论文的实验。每条结论都回到一条原句、一个章节和一个定位标记。

> 课程项目，不是生产系统。使用前请看「限制」。

---

## 当前状态（2026-12-15）

最终主路径是 **LLM 逐条判定 + 确定性守卫**，不是规则版：

| 学者 | 选样 | 证据 | 正文定位 | LLM 正向 | 高置信确认 |
|---|---:|---:|---:|---:|---:|
| 陈露 | 30 | 27 | 22 | 5 | 5 |
| 俞凯 | 130 | 125 | 113 | 74 | 71 |
| 王瑞 | 73 | 69 | 60 | 55 | 53 |
| **合计** | **233** | **221** | **195** | **134** | **129** |

- 正文定位率：**195/233 = 83.7%**。
- 这里的 **134/129 是系统直出**，不是离线审计合并。
- 与审计合并版 `out/phaseF_final/audit` 对照：候选同为 134，高置信 129 vs 128；正向集合重叠 **126/133**，系统少 7 条、多 8 条，差异集中在 F5-TTS 的「方法采用 vs 模型资源复用」边界。
- 高置信定义：`polarity=positive`、`llm_mode != fallback`、`confidence=high`。`medium` 的 5 条保留在证据表，但不计入 129。

---

## 快速开始

### 1. 实时工作台（推荐）

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt

PYTHONUTF8=1 python ui_demo/live_server.py
```

打开：

```text
http://127.0.0.1:8765/
```

首页显示 **「实时服务已连接」** 后，可以填学者、机构、ORCID、年份、代表作数、每篇施引上限。底部折叠栏「LLM 接口」可填：

| 字段 | 环境变量 |
|---|---|
| Base URL | `ANTHROPIC_BASE_URL` |
| Model | `ANTHROPIC_DEFAULT_HAIKU_MODEL` |
| Token | `ANTHROPIC_AUTH_TOKEN` |

留空则使用启动 `live_server.py` 的进程环境。Token 只随本次请求传给本机服务子进程，不写日志、不写 `data.js`、不落盘；缺少配置时服务返回 `503`，不会偷偷退回规则版。

实时模式复用 `out/phaseF_final/` 里已经定位好的证据，不重新下载论文；LLM 判定是真实调用（`cache/llm_evidence_final/` 缓存重复调用）。

### 2. 离线回放

直接双击：

```text
ui_demo/standalone.html
```

这是已经保存的运行记录回放，不需要服务；运行过程同样按阶段门控，未到的阶段显示 `待执行/—`。

### 3. 命令行

```bash
# 对三位老师重新走 LLM 直出（缓存优先）
PYTHONUTF8=1 python run_llm_system.py --scholars chenlu,kaiyu,wangrui

# 只跑一位，输出到单独目录
PYTHONUTF8=1 python run_llm_system.py --scholars kaiyu --out-dir out/live_demo
```

完整从 scholar + scope 重新抓取、选样、定位：

```bash
python run_input_only.py --input configs/input_chenlu.json --out-dir out/chenlu
# 或
python run_phase4.py --config configs/kaiyu_v3.json --out-dir out/phase4_kaiyu --marker-first
```

完整重跑需要网络和完整 `cache/`；当前仓库包含演示所需的 `out/phaseF_final/` 与 LLM 缓存。

---

## 系统做什么

1. **身份门**：姓名、机构、ORCID、研究主题四项校验；同名不同人直接拒绝。
2. **代表作**：按被引降序取前 `max_works × 3` 作为候选池，再取前 `max_works` 篇；dataset/benchmark 最多 1 篇，method/model 至少 1 篇；替换阈值 0.75 倍被引。
3. **引用框**：OpenAlex / Semantic Scholar 获取施引论文；429 重试并降级到另一源。
4. **选样**：cue-positive 候选全读（单篇上限 200）；cue 不足 8 条用覆盖样本补到 8 条；cue 为 0 只取 8 条覆盖样本。
5. **全文**：arXiv / 作者主页 / OA / 出版社；付费墙只记录 `paywalled`，不绕过。
6. **marker-first 定位**：先解析施引论文参考文献，匹配目标条目，再在正文找 `[n]` 或作者-年份标记；参考文献解析失败才退回标题/别名匹配；越界/拼接引用拒绝。
7. **LLM 判定**：一条证据一次调用，输入全部候选原句、所在段落、目标论文与施引论文元数据；LLM 先选最能说明关系的窗口，再输出 `relation`、`impact_type`、`polarity`、`span`、`rationale`、`confidence`。
8. **确定性守卫**：处理多引用无别名、纯列表、baseline-only、pointer-to-details、frozen/testbed、模型资源复用等边界；规则版只在 LLM 失败时回退并标 `fallback`。
9. **身份核验**：最后作者姓名 + 机构 + ORCID；共同作者补查可回读 PDF 首页、机构主页与荣誉名单。
10. **报告**：固定 0–9 节；数字从证据与全文源文件现算。

### LLM 分类的关系

```text
component        → method_adoption
extension        → method_extension
resource_model   → dataset_or_resource_reuse (resource_kind=model)
resource_dataset → dataset_or_resource_reuse (resource_kind=dataset)
resource_code    → dataset_or_resource_reuse (resource_kind=code)
testbed          → dataset_or_resource_reuse (resource_kind=model)
positive_evaluation → positive_evaluation
baseline         → baseline_comparison
background       → background_mention
no_use / uncertain → unclear
```

---

## 输入

示例：`configs/input_chenlu.json`

```json
{
  "scholar": {
    "name": "陈露",
    "name_en": "Lu Chen",
    "institution": "上海交通大学",
    "homepage": "https://coai-sjtu.github.io/",
    "orcid": "0000-0001-8687-4806",
    "author_ids": ["A5101471992", "A5101046520", "A5100605093"]
  },
  "scope": {
    "year_from": 2015,
    "year_to": 2026,
    "sources": ["openalex", "semantic_scholar"],
    "max_works": 3,
    "max_citing_per_work": 12,
    "budget": {
      "max_requests_per_source": 80,
      "max_fulltext_downloads": 100,
      "max_minutes": 60
    }
  }
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `scholar.name` / `name_en` | 是 | 中文名 / 英文检索名 |
| `scholar.institution` | 是 | 消歧用；建议英文机构名 |
| `scholar.orcid` | 可选 | 有则作为唯一锚点优先核验 |
| `scholar.author_ids` | 可选 | OpenAlex 作者 id；系统会先过作者身份门 |
| `scope.year_from/to` | 是 | 施引论文年份范围 |
| `scope.sources` | 是 | `openalex` / `semantic_scholar` |
| `scope.max_works` | 是 | 代表作数 |
| `scope.max_citing_per_work` | 兼容字段 | 当前按 cue 候选全读；该字段只作记录 |
| `scope.budget` | 是 | 请求数、全文下载数、分钟数上限 |

---

## 输出

`out/phaseG_llm/<scholar>/`：

| 文件 | 内容 |
|---|---|
| `report.md` / `report.html` | 中文报告 |
| `evidence_finding.json` | 发现层证据：quote、section、span、marker、LLM 判定、身份 |
| `evidence_estimation.json` | 覆盖层证据；只用于覆盖/比例，不并入 finding 的正向结论 |
| `fulltext_sources.json` | 每个选中施引论文的全文源与状态 |
| `run_manifest.json` | 运行元数据与计数 |
| `llm_metrics.json` | 模型、缓存命中、请求数、错误 |
| `config_auto.json` | 解析后的内部 config |

每条证据都有 `Fxxx` / `Cxxx` 编号。LLM 判定在：

```json
{
  "nature_judgments": [{
    "impact_type": "dataset_or_resource_reuse",
    "polarity": "positive",
    "resource_kind": "model",
    "quote_id": "F047-Q1",
    "span": "Our chosen TTS is a pretrained F5-TTS model ...",
    "rationale": "...",
    "confidence": "high",
    "relation": "resource_model",
    "guard_signals": []
  }]
}
```

`out/phaseF_final/` 是实时运行的输入快照：系统已定位的证据、config、coauthor review、manifest。它保留为数据输入，不是最终报告口径。

---

## 目录

| 路径 | 内容 |
|---|---|
| `run_llm_system.py` | 最终 LLM 直出入口（读 `out/phaseF_final/`，写 `out/phaseG_llm/`） |
| `ui_demo/live_server.py` | 本地实时服务；启动 `run_llm_system.py` 并暴露进度接口 |
| `ui_demo/standalone.html` | 离线回放工作台 |
| `llm/evidence_classify.py` | 证据级 LLM 分类、关系映射与守卫 |
| `llm/client.py` | Anthropic 兼容客户端；缓存、重试、密钥不落日志 |
| `extract/` | marker-first 定位、参考文献解析、规则分类 |
| `report/` | 标准报告渲染 |
| `sources/` | OpenAlex / S2 / Crossref / ORCID / 全文 / PDF |
| `prestige/` | roster 与头衔匹配 |
| `out/phaseF_final/` | 三位老师的已定位证据与配置 |
| `out/phaseG_llm/` | 最终三份报告与证据表 |
| `legacy/` | 早期 Phase 0–6 探索脚本（仅追溯，不被当前入口依赖） |
| `docs/RUNNER.md` | 可运行包说明与目录 |
| `cache/llm_evidence_final/` | LLM 响应缓存 |

---

## 测试

仓库快照不包含旧阶段测试夹具；开发工作区的完整测试套件为 **511 passed**。当前快照可直接运行：

```bash
PYTHONUTF8=1 python smoke_test.py
```

---

## 限制

- **范围**：只核查选中的施引论文，不穷举；所有比例只在本次核查材料内成立。
- **判断不是人工 gold**：134/129 是 LLM 直出；129 条高置信仍建议人工抽查。
- **边界分歧**：方法采用 vs 模型资源复用仍约三成不一致；报告和证据表保留每条理由，不静默改标签。
- **上下文限制**：`context_only` 的正向可能是真的，但没有正文全文，已标 `needs_review`。
- **全文覆盖**：IEEE / ACM / T&F 付费墙不绕过；跨到医学/BCI 领域覆盖率会下降。
- **代表人物**：类型是标题/摘要启发式；代表作按被引 + 软多样性，不是领域共识。
- **共同作者**：只说明团队论文层面的采用/复用，不推断个人评价或独立增益。
- **实时运行**：复用已定位证据，不重新下载论文；LLM 缓存命中时很快结束。

---

## 数据源与许可

OpenAlex、Semantic Scholar、Crossref、arXiv、ORCID、Unpaywall。第三方数据与全文仍受原始条款约束，见 `NOTICE`。

代码使用 MIT License。
