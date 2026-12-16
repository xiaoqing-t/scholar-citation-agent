# 学者引用影响力调研智能体 · 可运行包

这个包可以直接启动系统、实时运行 UI 和查看三份最终报告。数据与前端快照已包含，不需要重新下载论文。

## 1. 启动实时 UI

```bash
cd scholar_cite_agent_v3
pip install -r requirements.txt
PYTHONUTF8=1 python ui_demo/live_server.py
```

浏览器打开：

```text
http://127.0.0.1:8765/
```

首页显示 **“实时服务已连接”**。新建调研页底部有可折叠的 **LLM 接口**：

- Base URL → `ANTHROPIC_BASE_URL`
- Model → `ANTHROPIC_DEFAULT_HAIKU_MODEL`
- Token → `ANTHROPIC_AUTH_TOKEN`

留空则使用启动 `live_server.py` 的进程环境；Token 只交给本次子进程，不写日志、不写前端数据、不落盘。缺少配置时服务返回 503，不会静默改用规则版。

实时运行会复用 `out/phaseF_final` 里已经定位的证据，不重新下载论文；LLM 判定是真实调用（`cache/llm_evidence_final` 只负责缓存重复调用）。

## 2. 静态回放

直接双击：

```text
ui_demo/standalone.html
```

这是已保存记录的离线回放，不需要服务；运行过程仍是阶段门控，未到阶段不显示结果。

## 3. 命令行运行

```bash
# 对三位老师重新走 LLM 直出（缓存优先）
PYTHONUTF8=1 python run_llm_system.py --scholars chenlu,kaiyu,wangrui
```

输出写到 `out/phaseG_llm/`。也可以只跑一位：

```bash
PYTHONUTF8=1 python run_llm_system.py --scholars kaiyu --out-dir out/live_demo
```

如果要从 scholar + scope 生成内部 config，使用 `run_input_only.py` / `run_phase4.py`；完整重跑需要网络与 `cache/`。

## 4. 包内内容

| 路径 | 内容 |
|---|---|
| `run_llm_system.py` | 当前最终 LLM 直出入口 |
| `ui_demo/live_server.py` | 本地实时服务，启动真实子进程并轮询进度 |
| `ui_demo/standalone.html` | 离线回放工作台 |
| `out/phaseF_final/` | 系统已定位的证据、config、coauthor review（实时运行输入） |
| `out/phaseG_llm/` | 最终三份报告、证据表、manifest（134 正向 / 129 高置信） |
| `cache/llm_evidence_final/` | LLM 调用缓存，可删除后重新调用 |
| `llm/` / `extract/` / `report/` / `sources/` | 判定、定位、报告与数据源代码 |
| `configs/` | 三位老师输入示例 |

## 5. 当前结果

| 学者 | 选样 | 正文定位 | LLM 正向 | 高置信确认 |
|---|---:|---:|---:|---:|
| 陈露 | 30 | 22 | 5 | 5 |
| 俞凯 | 130 | 113 | 74 | 71 |
| 王瑞 | 73 | 60 | 55 | 53 |
| **合计** | **233** | **195** | **134** | **129** |

证据表里 `nature_judgments[0]` 保存 relation、impact_type、polarity、span、rationale、confidence 与 guard_signals。`fallback` 或 `confidence != high` 的正向不计入 129。

## 6. 注意

- 这里是系统直出的 134/129，不是 `out/phaseF_final/audit` 的离线审计合并结果。
- 方法采用与方法/模型资源复用的边界仍有分歧；证据表保留每条的判定理由，报告里也标了局限。
- 本包不含你的 `D:\obsidian笔记`，也不含 API 密钥。

## 7. 重跑差异

`run_llm_system.py` 是 cache-first；同一 prompt 命中缓存时结果稳定。清空 `cache/llm_evidence_final` 后重新调用模型，个别边界行（主要是方法采用 vs 模型资源复用）可能变化，`out/phaseG_llm/` 保留的是本包生成时的参考结果。
