# 自动 config 候选审阅（需人工确认）

生成时间：2026-12-10T01:50:21+08:00

> 本文件由 `bootstrap_config.py` 生成。所有代表作、别名、关键词都是**自动候选**，不是系统「猜对了」；请逐项人工确认后再用于正式报告。

## 1. 输入

| 项 | 值 |
|---|---|
| 学者 | Kai Yu |
| 机构 | Shanghai Jiao Tong University |
| 年份 | 2010–2026 |
| 代表作数 | 3 |
| 调用预算 | 7 条/篇 (finding 4 + coverage 2 + random 1) |
| 文献来源 | OpenAlex author works + S2 被引缓存 + 全文缓存 |

## 2. 作者消歧

| 项 | 值 |
|---|---|
| 路线 | author_id |
| OpenAlex id | A5043098653 |
| OpenAlex 姓名 | Kai Yu |
| ORCID | https://orcid.org/0000-0002-7102-9826 |
| 机构 | Shanghai Jiao Tong University |

- 已用作者传入的 OpenAlex author id 消歧

## 3. 代表作候选（按被引降序）

| 排名 | 年份 | 被引 | 标题 | 决定 | 理由 |
|---|---|---|---|---|---|
| 1 | 2025 | 756 | F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching | 选中 | auto_top_cited |
| 2 | 2016 | 373 | Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition | 选中 | auto_top_cited |
| 3 | 2021 | 282 | LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations | 选中 | auto_top_cited |
| — | 2025 | 43 | SLAM-Omni: Timbre-Controllable Voice Interaction System with Single-Stage Training | 排除 | 按标题去重，保留被引更高的版本 |
| — | 2021 | 19 | LET: Linguistic Knowledge Enhanced Graph Transformer for Chinese Short Text Matching | 排除 | 按标题去重，保留被引更高的版本 |
| — | 2009 | 563 | The Hidden Information State model: A practical framework for POMDP-based spoken dialogue  | 排除 | 年份 2009 < 2010 |
| — | 2020 | 365 | Towards a new generation of artificial intelligence in China | 排除 | 无摘要且标题无方法/实验对象信号（疑似评论/政策文章） |
| — | 2009 | 127 | Spoken language understanding from unaligned data using discriminative classification mode | 排除 | 年份 2009 < 2010 |
| — | 2006 | 65 | Training LVCSR Systems on Thousands of Hours of Data | 排除 | 年份 2006 < 2010 |
| — | 2009 | 41 | k-nearest neighbor Monte-Carlo control algorithm for POMDP-based dialogue systems | 排除 | 年份 2009 < 2010 |
| — | 2008 | 40 | Training and evaluation of the HIS POMDP dialogue system in noise | 排除 | 年份 2008 < 2010 |
| — | 2008 | 31 | Evaluating semantic-level confidence scores with multiple hypotheses | 排除 | 年份 2008 < 2010 |
| — | 2004 | 27 | Generating and evaluating segmentations for automatic speech recognition of conversational | 排除 | 年份 2004 < 2010 |
| — | 2006 | 26 | Discriminative cluster adaptive training | 排除 | 年份 2006 < 2010 |
| — | 2009 | 24 | Unsupervised Adaptation With Discriminative Mapping Transforms | 排除 | 年份 2009 < 2010 |
| — | 2007 | 24 | Bayesian Adaptive Inference and Adaptive Training | 排除 | 年份 2007 < 2010 |
| — | 2009 | 23 | Transformation-based learning for semantic parsing | 排除 | 年份 2009 < 2010 |
| — | 2009 | 22 | Probablistic modelling of F0 in unvoiced regions in HMM based speech synthesis | 排除 | 年份 2009 < 2010 |
| — | 2007 | 22 | Development of a phonetic system for large vocabulary Arabic speech recognition | 排除 | 年份 2007 < 2010 |
| — | 2007 | 21 | Speech Recognition System Combination for Machine Translation | 排除 | 年份 2007 < 2010 |

## 4. 选中的代表作与自动别名

### 1. F5-TTS

- 标题：F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching
- 年份：2025；被引：756
- DOI：10.18653/v1/2025.acl-long.313；arXiv：2410.06885
- OpenAlex：W4412945617
- 选择规则：`auto_top_cited`
- 选择理由：OpenAlex author id A5043098653 下按 cited_by_count 降序，年份 2010-2026，排除非研究条目后第 1 篇（cited_by_count=756）
- 贡献（自动摘要，需确认）：This paper introduces F5-TTS, a fully non-autoregressive text-to-speech system based on flow matching with Diffusion Transformer (DiT).

| 别名 | 来源 | 置信度 | 需人工确认 |
|---|---|---|---|
| `F5-TTS` | 标题冒号前 | high | 是 |

- 关键词（自动候选）：Speech Recognition and Synthesis, Speech and Audio Processing, Voice and Speech Disorders

### 2. VDCNN

- 标题：Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition
- 年份：2016；被引：373
- DOI：10.1109/taslp.2016.2602884；arXiv：—
- OpenAlex：W2515753980
- 选择规则：`auto_top_cited`
- 选择理由：OpenAlex author id A5043098653 下按 cited_by_count 降序，年份 2010-2026，排除非研究条目后第 2 篇（cited_by_count=373）
- 贡献（自动摘要，需确认）：In the proposed very deep CNN architecture, we study the best configuration for the sizes of filters, pooling, and input feature maps: the sizes of filters and poolings are reduced and dimensions of input features are extended to allow f...

| 别名 | 来源 | 置信度 | 需人工确认 |
|---|---|---|---|
| `very deep CNN` | 摘要 proposed ... architecture/model | medium | 是 |
| `Very Deep Convolutional Neural Networks` | 标题首个名词短语 | medium | 是 |
| `VDCNN` | 标题大写词首字母缩写 | low | 是 |

- 关键词（自动候选）：Speech Recognition and Synthesis, Speech and Audio Processing, Phonetics and Phonology Research, noise, aurora4, lstm-rnn

### 3. LGESQL

- 标题：LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations
- 年份：2021；被引：282
- DOI：10.18653/v1/2021.acl-long.198；arXiv：2106.01093
- OpenAlex：W3175488485
- 选择规则：`auto_top_cited`
- 选择理由：OpenAlex author id A5043098653 下按 cited_by_count 降序，年份 2010-2026，排除非研究条目后第 3 篇（cited_by_count=282）
- 贡献（自动摘要，需确认）：To this end, we propose a Line Graph Enhanced Text-to-SQL (LGESQL) model to mine the underlying relational features without constructing meta-paths.

| 别名 | 来源 | 置信度 | 需人工确认 |
|---|---|---|---|
| `LGESQL` | 标题冒号前 | high | 是 |
| `Line Graph Enhanced Text-to-SQL` | 摘要 propose/introduce/present | medium | 是 |

- 关键词（自动候选）：Topic Modeling, Advanced Graph Neural Networks, Natural Language Processing Techniques, graph, text-to-sql, line, local, non-local, relations, enhanced

## 5. 自动别名的已知风险

- **通用词黑名单**：VGG、CNN、LLM、BERT、GPT、AI、NLP、TTS、ASR、SQL 等不能单独当别名，避免把领域通用词当成某篇论文的名字。
- **社区昵称可能漏掉**：例如 very deep CNN 方向的论文在领域内常直接叫 **VGG**；自动规则因 VGG 在黑名单里不会生成它。如果人工确认某篇论文就是 VGG，需要在 config 里手工补 `VGG` 并说明理由。
- **缩写可能不唯一**：自动缩写只作为低置信候选；引用上下文里的缩写可能指别的系统，正式报告需人工核对。

## 6. 与手填 config 的差异

对照：`C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\kaiyu_v3.json`

> 自动与手填的代表作相同，不代表系统「知道」手填答案：按被引降序时，第 3 名实际是 2020 年 Nature Machine Intelligence 的评论《Towards a new generation of artificial intelligence in China》（365 次被引）；它因「无摘要且标题无方法/实验对象信号」被判为非研究条目，排除后才轮到 LGESQL（282 次）。排除理由见第 3 节，不是为了对齐手填 config。

| 项 | 自动 | 手填 |
|---|---|---|
| 代表作 | F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching, Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition, LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations | F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching, Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition, LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations |
| VDCNN 别名 | very deep CNN, Very Deep Convolutional Neural Networks, VDCNN | VGG, very deep convolutional, very deep CNN |
| LGESQL 别名 | LGESQL, Line Graph Enhanced Text-to-SQL | LGESQL |

## 7. 人工确认清单

- [ ] 中文姓名/英文姓名是否对应同一位学者
- [ ] 机构与主页/ORCID 是否一致
- [ ] 3 篇代表作是否符合课程语境下的「代表作」
- [ ] 别名是否覆盖领域常用叫法（尤其社区昵称）
- [ ] 关键词是否准确描述方向
- [ ] 年份区间、调用预算、筛选规则是否写进报告
- [ ] roster 是否适用（允许 0 命中）
