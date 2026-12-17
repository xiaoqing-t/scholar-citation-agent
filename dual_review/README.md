# 双模型引用意图审核（实验分支）

基于 main 的 9cc9e51。双击 ui_demo/standalone.html，进入「双模型审核」。默认显示分歧，可按学者和原句筛选、排除训练论文、按论文对去重并导出。实时工作台完成后可查看本次结果。

## 审核规则

主方案结合原 LLM 判定与多标签规则。SciBERT 只读取被引工作简称与引用句，使用冻结 CLS 表示和三个逻辑回归分类头。A 表示方法或组件采用（含扩展），B 表示基线比较，R 表示资源复用。各项分数达到 0.5 即选中，未经校准，允许多选和空集。

保留原影响类型、极性和置信度。分歧进入 needs_review，原有待复核、缺原句、模型不可用、规则回退和缺全文的记录也保留待复核状态。dual_review.json 含所有结果，review_queue.json 含待复核项，priority_queue.json 仅含排除训练论文并按施引标题及被引工作去重后的分歧。标题变体可能影响匹配。

## 探索性对照

参考标签由 AI 依据引文片段给出，未做独立人工标注。开发与规则调整使用前两批 68 篇，末批排除 2 个不确定项后剩 23 篇，沿用前次实验样本。样本少且参考与规则设计来自同一助手，可能有偏差，不能据此推断真实准确率。

| 方案 | 完全匹配 | Micro-F1 |
| --- | ---: | ---: |
| 原版影响类型映射到 A/B/R | 15/23 | 0.611 |
| 主方案多标签 | 19/23 | 0.800 |
| SciBERT CLS | 18/23 | 0.857 |

原待复核标记选出 0 篇，双模型审核选出 8 篇，覆盖主方案与参考不符的 4 篇，另有 4 篇与参考相符。审核不自动改判。原 221 条快照中 212 条可比较，77 条分歧，排除训练论文并去重后剩 63 条。缓存回放中 kaiyu-F112 的主判定不同，分歧共 76 条，优先队列仍有 63 条。

## 本地复现

在项目根目录执行以下命令。前两项读取保留的快照与预测分数，无需 API 密钥。proxy_labels.json 仅用于评估。

~~~sh
python -m dual_review.evaluate
python ui_demo/build_data.py
python replay_dual.py
python smoke_test.py
python -m pytest -q dual_review
~~~

离线回放写入 out/dual_smoke。真实运行沿用项目的 LLM 参数与计费方式。scores.json 按工作简称和完整引文的 SHA-256 匹配，包含 202 个不同输入，覆盖快照中有引文的 214 条记录。

新引文需另备 allenai/scibert_scivocab_uncased 版本 24f92d32b1bfb0bcaf9ab193ff3ad01e87732fc1 的 config.json、vocab.txt 和 pytorch_model.bin，放在 SCIBERT_HOME 指向的目录下的 model 子目录。SCIBERT_PYTHON 指向推理解释器，已测 Python 3.12、torch 2.8.0 CPU、transformers 4.53.3、numpy 1.26.4。分类头 classifier.npz 随代码提供。推理校验权重与分类头指纹，缺少依赖时保留原判并标为模型不可用。
