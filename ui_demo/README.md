# 引文观察

双击 `standalone.html` 即可离线打开。点击原文、DOI、机构主页等外部链接需要网络。

- **新建调研**：从空表单开始，只填姓名、机构、ORCID、年份与抽样上限；提交后进入运行视图。
- **运行过程**：身份门 → 代表作 → 引用框 → 全文 → 定位 → LLM 分类 → 身份核验 → 报告，逐阶段显示真实计数与过程日志。
- **研究总览**：每位学者的选样、证据、正文定位、LLM 正向与系统确认；点击数字进入证据库。
- **证据库**：组合筛选、搜作者与原句；详情展示原句、段落、定位方式、LLM 判定理由与身份核验。
- **决策回放**：根据 `coauthor_review.json` 分步呈现署名、机构与荣誉；支持方向键和全屏。

在项目根目录运行：

```bash
PYTHONUTF8=1 python ui_demo/build_data.py
```

从 `out/phaseG_llm` 的 LLM 直出证据、`coauthor_review.json` 与 manifest 构建 `data.json`、`data.js`、`standalone.html`。开发时编辑 `index.html`、`dashboard.css`、`dashboard.js`。

## 实时运行（本地服务）

静态 `standalone.html` 里的“运行过程”是已保存记录的回放。要做真实调用：

```bash
cd C:/Users/25716/Default-Workspace/scholar_cite_agent_v3
PYTHONUTF8=1 python ui_demo/live_server.py
# 浏览器打开 http://127.0.0.1:8765/
```

启动页会显示“实时服务已连接”，并出现 Base URL / Model / Token 三栏；留空则使用服务端环境变量。提交后后端调用 `run_llm_system.py`，把进度写入 `out/live/<run_id>/progress.jsonl`；页面轮询 `/api/status/<run_id>`，未完成的阶段仍然显示“待执行/—”。Token 只传给子进程环境，不写 data.js、不写日志、不落盘。实时模式复用已定位的系统证据，不重新下载论文；LLM 判定是真实调用（缓存优先）。

复核状态来自 LLM 证据行：正向、`confidence=high` 且非规则回退记为“系统确认”；medium/low 记为“系统待复核”。这不是人工 gold。
