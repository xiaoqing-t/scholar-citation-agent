# legacy

这里保留早期 Phase 0–6 的探索脚本，用于追溯选样、身份门和早期报告格式的演进。

当前入口不依赖这里的脚本：

- 最终 LLM 直出：`run_llm_system.py`
- 实时 UI：`ui_demo/live_server.py`
- 从输入重跑：`run_input_only.py` / `run_phase4.py`

旧脚本里的 `ROOT` 已改为仓库根目录；直接运行时把仓库根目录和 `legacy/` 加入 `PYTHONPATH`：

```bash
PYTHONPATH=.:legacy PYTHONUTF8=1 python legacy/run_phase1.py --help
```
