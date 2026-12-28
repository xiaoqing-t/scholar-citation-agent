# SciBERT 分类头训练说明

## 结构

- 编码器：`allenai/scibert_scivocab_uncased`（commit `24f92d32b1bfb0bcaf9ab193ff3ad01e87732fc1`），**冻结，不微调**；
- 输入：pair `(work_key, 去重后的候选引文文本)`，`truncation="only_second"`，`max_length=512`；
- 特征：最后一层 CLS，768 维；
- 分类头：三个独立二分类逻辑回归（A / B / R），标准化后 `p = sigmoid(z)`，`p >= 0.5` 选中，允许多选和空集。

`classifier.npz` 字段：

```text
mean      (768,)   标准化均值
scale     (768,)   标准化标准差
coef      (3, 768) A/B/R 三个线性头
bias      (3,)     偏置
threshold 0.5      固定阈值
labels    A B R
```

## 拟合方式

与 `repeat_joint.py` 的五折实验一致：

```text
StandardScaler
→ 每个标签一个 LogisticRegression(C=0.01, class_weight="balanced", max_iter=500)
```

`train_head.py` 实现同一流程，并输出与 `infer.py` 兼容的 npz。

## 用已有特征重训

```bash
python -m pip install -r joint_data/requirements.txt
python -m dual_review.train_head \
  --features joint_data/features.npz \
  --inputs joint_data/inputs.json \
  --out dual_review/classifier.npz
```

`inputs.json` 的 `reference` 字段是 AI 依据引文片段给出的代理标签，不是人工 gold；这份 206 篇数据用于开发对照，重训结果不等同于原 `classifier.npz`。

也可以传自己的标签：

```bash
python -m dual_review.train_head \
  --features features.npz --labels labels.json --out head.npz
```

`labels.json` 格式为 `{"key": "ABR"}`，空集写 `"-"`。

## 从原文重算 CLS 再训练

需要本机有 torch + transformers 和 SciBERT 权重目录（`$SCIBERT_HOME/model/`）：

```bash
python -m dual_review.train_head --pairs pairs.json --out head.npz
```

`pairs.json`：

```json
[
  {"work_key": "F5-TTS", "text": "We fine-tune F5-TTS ...", "labels": "A"},
  {"work_key": "F5-TTS", "text": "We compare against F5-TTS ...", "labels": "B"}
]
```

脚本会校验 SciBERT 权重 sha256，按与 `infer.py` 相同的方式抽 CLS 再拟合线性头。

## 原始 68 篇训练集说明

- `scores.json` 保存了 `training_ids` / `training_titles`（68 篇，dev 论文）和 202 个输入的预测分数；
- 仓库**没有保留这 68 篇的逐条 A/B/R 标签文件**，因此不能从仓库一键复现原 `classifier.npz`；
- 本脚本提供的是可复现的训练方法；要复现原分类头，需要用同一批 68 篇的标签重新拟合。

## 评估口径

- 23 条探索性对照（`proxy_labels.json`）：原影响类型投影 15/23、主方案多标签 19/23、SciBERT CLS 18/23；
- 206 篇五折（`joint_data/metrics.csv`）：基线 SciBERT Micro-F1 77.71%，+正文 79.78%，+表格 80.11%；
- 所有参考标签都是 AI 代理标签，不是独立人工标注。
