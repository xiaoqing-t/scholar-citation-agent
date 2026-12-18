# 运行说明

## 离线界面

双击 `ui_demo/standalone.html`。界面包含新建调研、运行过程、研究总览、证据库、双模型审核、联合判断和决策回放。

## 实时服务

```bash
pip install -r requirements.txt
PYTHONUTF8=1 python ui_demo/live_server.py
```

打开 `http://127.0.0.1:8765/`。实时服务当前只接受俞凯，复用 `out/phaseF_final/` 中已经定位的证据，不重新下载论文。模型接口可在启动页的「LLM 接口」栏填写，或使用服务端环境变量：

- `ANTHROPIC_BASE_URL`
- `ANTHROPIC_DEFAULT_HAIKU_MODEL`
- `ANTHROPIC_AUTH_TOKEN`

Token 只传给本次子进程，不写入页面数据或日志。缺少配置时服务返回 503。

## 命令行

```bash
# 只跑俞凯（缓存优先）
PYTHONUTF8=1 python run_llm_system.py --scholars kaiyu --cache-only

# 重新运行双模型审核与联合判断
python replay_dual.py
python evaluate_joint.py
python -m dual_review.evaluate
```

## 输出

| 路径 | 内容 |
|---|---|
| `out/phaseG_llm/kaiyu/` | 调研报告、证据表、manifest |
| `out/phaseF_final/` | 已定位证据与配置快照 |
| `dual_review/` | 双模型审核规则、分数与测试 |
| `joint_data/` | 206 篇联合判断实验输入、结果与指标 |
| `ui_demo/standalone.html` | 离线工作台 |

## 模型文件

双模型审核使用 SciBERT 时，需要把 `config.json`、`vocab.txt` 和 `pytorch_model.bin` 放在 `SCIBERT_HOME` 下的 `model/` 目录，并用 `SCIBERT_PYTHON` 指向推理环境。模型权重不随仓库分发；缺少权重时保留原判并标为不可用。

本包不包含全文缓存和 API 密钥。
