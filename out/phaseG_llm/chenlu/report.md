# 陈露（Lu Chen）引用影响力调研报告

- 生成时间：2026-12-15T02:39:13+08:00
- run_id：20261214-192024-phase4
- spec：2.8.1
- 输入：C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_chenlu.json
- 数据源：S2 / OpenAlex / Crossref / ORCID / Unpaywall / arXiv / OA / 出版社付费墙 / Crossref-only / 其他/未知
- 人工配置项：0

> 阶段：input-only。只给 scholar + scope；代表作、别名、field keywords、身份门全部自动生成；pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。

## 摘要

本次调研覆盖 3 篇代表作、27 条证据；22 条完成正文定位，5 条判为正向（其中 5 条高置信）。

**LGESQL**：核查 14 篇，形成 14 条证据，11 条完成正文定位，2 条判为正向（其中 2 条高置信）。主要类型：方法采用 1 条、方法扩展 1 条。代表证据：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL… [F001]（方法扩展）；TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with… [F004]（方法采用）。

**SciEval**：核查 8 篇，形成 8 条证据，6 条完成正文定位，3 条判为正向（其中 3 条高置信）。主要类型：数据/资源复用 3 条。代表证据：The WoW: A Large-Scale World Knowledge Corpus for Full-Lifecycle… [F013]（数据/资源复用）；Evolving from Tool User to Creator via Training-Free Experience… [F015]（数据/资源复用）；Demystifying Scientific Problem-Solving in LLMs by Probing Knowl… [F016]（数据/资源复用）。

**SMDST**：核查 8 篇，形成 5 条证据，5 条完成正文定位，0 条判为正向（其中 0 条高置信）。本次未判出正向证据；未发现不等于没有影响。

所有结论限定于实际核查材料；not_cited、paywalled、context_only、needs_review 单独记录，不当作「没有引用」。

## 0. 输入与范围

| 字段 | 值 |
|---|---|
| 学者 | 陈露（Lu Chen） |
| 机构 | 上海交通大学 |
| 主页 | https://coai-sjtu.github.io/ |
| ORCID | 0000-0001-8687-4806 |
| scope 年份 | 2015–2026 |
| scope 数据源 | openalex, semantic_scholar |
| focus | — |
| 代表作上限 | 3 |
| 每篇施引论文上限 | cue 候选全读（上限 200）；无 cue 篇 6 条覆盖 |
| 预算 | 请求/源 80；全文下载 100；分钟 60 |
| 人工配置项 | 0 |

输入文件：`C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_chenlu.json`；阶段：input-only。所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。

## 1. 身份门

| author id | 姓名 | 状态 | ORCID | 机构 | 依据 |
|---|---|---|---|---|---|
| `A5101471992` | Lu Chen | rejected | 0000-0002-5284-5393 | Hohai University; Jiangsu University of Technology; Xizang Agricultural and Animal Husbandry University; Huazhong University of Science and Technology | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0002-5284-5393：不一致；last_known_institutions 不含目标机构：Hohai University; Jiangsu University of Technology; Xizang Agricultural and Animal Husbandry University; Huazhong University of Science and Technology；作品级机构证据：2/144 篇的目标姓名署名目标机构（1%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 1 篇（10%；outlier 阈值 < 20%）；判定 rejected：ORCID 不一致、机构不符且 top 作品主题属于另一领域 |
| `A5101046520` | Lu Chen | suspect | 0009-0005-5258-5922 | Beijing Institute of Technology; Xijing University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0009-0005-5258-5922：不一致；last_known_institutions 不含目标机构：Beijing Institute of Technology; Xijing University；作品级机构证据：4/39 篇的目标姓名署名目标机构（10%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 6 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 4 篇（67%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |
| `A5100605093` | Lu Chen | accepted | 0000-0001-8687-4806 | Nanchang University; Shanghai Jiao Tong University; Sir Run Run Shaw Hospital; Shanghai Innovation Institute; Zhejiang University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0001-8687-4806：一致；last_known_institutions 含目标机构：Nanchang University; Shanghai Jiao Tong University; Sir Run Run Shaw Hospital; Shanghai Innovation Institute; Zhejiang University；作品级机构证据：28/32 篇的目标姓名署名目标机构（88%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 6 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 2 篇（33%；outlier 阈值 < 20%）；判定 accepted：ORCID 与输入一致 |
| `A5100432093` | Lu Chen | suspect | 0000-0002-5685-7017 | Kunming University of Science and Technology; Anhui Medical University; Northern Jiangsu People's Hospital; Southwest Jiaotong University; Zhejiang University; Lanzhou University; Southeast University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0002-5685-7017：不一致；last_known_institutions 不含目标机构：Kunming University of Science and Technology; Anhui Medical University; Northern Jiangsu People's Hospital; Southwest Jiaotong University; Zhejiang University; Lanzhou University; Southeast University；作品级机构证据：16/200 篇的目标姓名署名目标机构（8%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 2 篇（20%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |
| `A5100432108` | Lu Chen | suspect | 0000-0003-0351-7980 | Shanghai Jiao Tong University; Renji Hospital; Shanghai Sixth People's Hospital | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0003-0351-7980：不一致；last_known_institutions 含目标机构：Shanghai Jiao Tong University; Renji Hospital; Shanghai Sixth People's Hospital；作品级机构证据：44/115 篇的目标姓名署名目标机构（38%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 1 篇（10%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |

- accepted：A5100605093
- rejected：A5101471992
- suspect：A5101046520, A5100432093, A5100432108
- 身份路线：author_id_identity_gate；状态：resolved

被拒绝的 id 只停在身份门，不参与代表作、引用框或证据生成；报告不静默丢弃，也不把它们写成「没有引用」。

## 2. 代表作

| work_key | 标题 | 年份 | 被引 | type | selection_rule | 选择理由 |
|---|---|---|---|---|---|---|
| `LGESQL` | LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations | 2021 | 282 | model | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 1，type=model（模型/系统），cited_by_count=282，year=2021 |
| `SciEval` | SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research | 2024 | 215 | benchmark | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 2，type=benchmark（评测基准），cited_by_count=215，year=2024 |
| `SMDST` | Schema-Guided Multi-Domain Dialogue State Tracking with Graph Attention Neural Networks | 2020 | 175 | model | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 3，type=model（模型/系统），cited_by_count=175，year=2020 |

候选池：9 篇；selection_rule：`auto_top_cited_soft_diverse`。代表作按被引 + 类型软多样性自动选择，不是组内人工认定。

## 3. 证据与覆盖

| 指标 | 数量 | 口径 |
|---|---|---|
| selected（选中施引论文） | 30 | manifest.totals.selected |
| evidence（证据行） | 27 | finding + estimation evidence_rows |
| finding（发现层） | 16 | evidence_finding.json |
| estimation（覆盖层） | 11 | evidence_estimation.json |
| located（全文定位） | 22 | text_status=fulltext_located |
| positive | 5 | polarity=positive |
| context_only | 2 | 只有 S2 context |
| paywalled | 3 | fulltext_sources 分布 |
| needs_review（证据行） | 2 | 行级 needs_review |
| finding：located / positive | 13 / 5 | finding 单独口径 |
| estimation：located / positive | 9 / 0 | estimation 只作覆盖 |

selected 共 30 条，其中 27 条落到证据行；全文源覆盖 30 条。finding 与 estimation 分开计数，不把 estimation 的 positive 并入 finding 的正向率。

正向行去重：5 条正向行对应 5 篇唯一施引论文；没有跨代表作重复。

## 4. finding（逐篇证据）

每条证据对应一组“目标代表作 × 施引论文”。下面按代表作先列正向证据，保留原句、章节与来源；其余证据列成简表，完整字段（题录、身份、定位方式、LLM 理由等）见 evidence_finding.json / evidence_estimation.json。

### LGESQL · LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations

核查 14 篇，finding 证据 12 条：正向 2 条、其余 10 条；正文定位 9 条。本代表作另有 2 条覆盖层证据，见 §5。

#### 正向证据（2 条）

#### F001 · 方法扩展 · 高置信

- 施引论文：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL Parsing（2022，Conference on Empirical Methods in Natural Language Processing）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：5.2 Model Comparison on Downstream Tasks；来源：https://arxiv.org/html/2210.11888
- 引用者：partial / Yongbin Li / 0009-0008-4504-2163 / Alibaba DAMO Academy (China); Alibaba Group (China)

> In the experiments, we choose LGESQL Cao et al. (2021) as our base model given its superior performance. Since LGESQL is originally developed for single-turn setting, we extend LGESQL to context-dependent setting by taking as input the concatenation of historical and current utterances.

#### F004 · 方法采用 · 高置信

- 施引论文：TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with Linking Information（2024，International Conference on Language Resources and Evaluation）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：Implementation Details；来源：http://www.lrec-conf.org/proceedings/lrec-coling-2024/pdf/2024.main-1.1451.pdf
- 引用者：partial / Min Yang / — / Chinese Academy of Sciences; Shenzhen Institutes of Advanced Technology

> In the downstream phase, we choose the LGESQL (Cao et al., 2021) as the downstream 16691 Model SParC CoSQL QM(%) IM(%) QM(%) IM(%) Previous Parsing Systems.

#### 其余证据（10 条）

| ID | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|
| F002 | Assessing the utility of text-to-SQL approaches for satisfying software developer information needs | 基线对比 / 中性 | 正文已定位 | Eventually, we selected the following five approaches for comparative evaluation: SQLNet… |
| F003 | G³R: A Graph-Guided Generate-and-Rerank Framework for Complex and Cross-domain Text-to-SQL Generation | 基线对比 / 中性 | 仅 S2 上下文 | Regarding baseline models, LGESQL achieves the best performance and our proposed G3R cle… |
| F005 | SIGMA: A Dataset for Text-to-Code Semantic Parsing with Statistical Analysis | 基线对比 / 中性 | 正文已定位 | To evaluate the quality and diversity of this dataset, we conducted experiments using th… |
| F006 | Proton: Probing Schema Linking Information from Pre-trained Language Models for Text-to-SQL Parsing | 背景提及 / 中性 | 正文已定位 | The reader can refer to ( Cao et al., 2021 ) for the implementation details of LGESQL. |
| F007 | xDBTagger: explainable natural language interface to databases using keyword mappings and schema graph | 未判定 / 未判定 | 正文未引用 | （not_cited：目标文献未被正文引用） |
| F008 | SeSQL: Yet Another Large-scale Session-level Chinese Text-to-SQL Dataset | 基线对比 / 中性 | 正文已定位 | In the context-independent setting, we use a widely-used approach RATSQL Wang et al. (20… |
| F009 | Few-shot Text-to-SQL Translation using Structure and Content Prompt Learning | 基线对比 / 中性 | 仅 S2 上下文 | 5 - - - LGESQL + ELECTRA-Large [3] 38. |
| F010 | FGCSQL: A Three-Stage Pipeline for Large Language Model-Driven Chinese Text-to-SQL | 基线对比 / 中性 | 正文已定位 | We compared our proposed method with the following methods: RAT-SQL [4], LGESQL [39], Fa… |
| F011 | CSS: A Large-scale Cross-schema Chinese Text-to-SQL Medical Dataset | 背景提及 / 中性 | 正文已定位 | Following Cao et al. (2021) , we raise a similar auxiliary task named syntactic role pre… |
| F012 | S^2SQL: Injecting Syntax to Question-Schema Interaction Graph Encoder for Text-to-SQL Parsers | 基线对比 / 中性 | 正文已定位 | • LGESQL Cao et al. (2021) a line graph enhanced Text-to-SQL model to mine the underlyin… |

### SciEval · SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research

核查 8 篇，finding 证据 4 条：正向 3 条、其余 1 条；正文定位 4 条。本代表作另有 4 条覆盖层证据，见 §5。

#### 正向证据（3 条）

#### F013 · 数据/资源复用 · 高置信

- 施引论文：The WoW: A Large-Scale World Knowledge Corpus for Full-Lifecycle LLM Training（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Appendix A Experimental Settings；来源：https://arxiv.org/html/2611.13487
- 引用者：partial / Yuanjian Xu / — / Hong Kong University of Science and Technology

> SciEval ( Sun et al., 2024 ) uses the 10,704 multiple-choice items of its locally released test set.

#### F015 · 数据/资源复用 · 高置信

- 施引论文：Evolving from Tool User to Creator via Training-Free Experience Reuse in Multimodal Reasoning（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：5.1 Experimental Settings；来源：https://arxiv.org/html/2602.01983
- 引用者：partial / Kun Zhan / — / —

> For scientific benchmarks, we employ reasoning related qa-pairs in Scibench [ 32 ] and Scieval [ 27 ] .

#### F016 · 数据/资源复用 · 高置信

- 施引论文：Demystifying Scientific Problem-Solving in LLMs by Probing Knowledge and Reasoning（2025，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2 Related Work；来源：https://arxiv.org/html/2508.19202
- 引用者：partial / Arman Cohan / — / —

> To address this fragmentation, our study systematically incorporates 10 prominent scientific benchmarks, GPQA, MMLU-Pro ( Wang et al., 2024b ) , SuperGPQA ( Team et al., 2025b ) , LabBench, OlympiadBench ( He et al., 2024 ) , SciBench ( Wang et al., 2024a ) , SciRIFF, UGPhysics ( Xu et al., 2025 ) , SciEval ( Sun et al., 2024 ) , and SciKnowEval ( Feng et al., 2025 ) , enabling a unified, comprehensive, and reproducible evaluation suite of scientific reasoning capabilities.

#### 其余证据（1 条）

| ID | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|
| F014 | Environmental sustainability assessment based on accounting information audit | 基线对比 / 中性 | 正文已定位 | In the comparative experiments, we selected four widely recognized benchmark methods—LLM… |

### SMDST · Schema-Guided Multi-Domain Dialogue State Tracking with Graph Attention Neural Networks

核查 8 篇，finding 证据 0 条：正向 0 条、其余 0 条；正文定位 0 条。本代表作另有 5 条覆盖层证据，见 §5。

## 5. estimation（覆盖层）

estimation 只用于覆盖/比例描述，不并入 finding 的正向结论。`n_h` 取 manifest 的层内选中数；located / unknown / positive 从 estimation 证据行现算。

| work | 层 | n_h | located | unknown | positive | E 编号 |
|---|---|---|---|---|---|---|
| LGESQL | coverage | 1 | 1 | 0 | 0 | C001 |
| LGESQL | random | 1 | 1 | 0 | 0 | C002 |
| SciEval | coverage | 4 | 2 | 2 | 0 | C003, C004, C005, C006 |
| SMDST | coverage | 8 | 5 | 3 | 0 | C007, C011, C012, C013, C014 |

estimation 证据行 11 条；located 9 条，positive 0 条。unknown 含未定位全文与 unclear/off_topic。

#### estimation 证据明细（仅作覆盖）

| ID | 代表作 | 层 | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|---|---|
| C001 | LGESQL | coverage | A comprehensive evaluation of ChatGPT's zero-shot Text-to-SQL capability | 背景提及 / 中性 | 正文已定位 | On the classic Spider dataset Yu et al. (2018) , many classic works such as RatSQL Wang… |
| C002 | LGESQL | random | Self-Correcting Text-to-SQL Agent with Error Feedback: A Reproducible Closed-Loop Evaluation on Compact Executable SQLite Benchmarks | 背景提及 / 中性 | 正文已定位 | RAT-SQL, LGESQL, and related graph encoders improve schema linking by encoding database… |
| C003 | SciEval | coverage | The Virtual Lab of AI agents designs new SARS-CoV-2 nanobodies | 未判定 / 未判定 | 仅参考文献 | （reference_only：只命中参考文献列表，未进入正文） |
| C004 | SciEval | coverage | SciRIFF: A Resource to Enhance Language Model Instruction-Following over Scientific Literature | 未判定 / 未判定 | 正文未引用 | （not_cited：目标文献未被正文引用） |
| C005 | SciEval | coverage | Polymath: A Challenging Multi-modal Mathematical Reasoning Benchmark | 背景提及 / 中性 | 正文已定位 | Prior work has evaluated their text-based abilities in QA, math, medicine, coding, and s… |
| C006 | SciEval | coverage | RxnOptBench: Benchmarking LLMs for Reaction-Condition Optimization in Organic Methodology | 背景提及 / 中性 | 正文已定位 | Broader suites [ 13 , 21 , 22 ] probe curriculum-level reasoning, and ChemTable [ 23 ] a… |
| C007 | SMDST | coverage | DialMed: A Dataset for Dialogue-based Medication Recommendation | 背景提及 / 中性 | 正文已定位 | Chen et al. (2020) used Graph attention and recurrent GAT to fully encode dialogue utter… |
| C011 | SMDST | coverage | Contextual Data Augmentation for Task-Oriented Dialog Systems | 背景提及 / 中性 | 正文已定位 | Task-oriented dialog models form the core technology behind these applications, which un… |
| C012 | SMDST | coverage | Schema-Guided User Satisfaction Modeling for Task-Oriented Dialogues | 背景提及 / 中性 | 正文已定位 | Task-oriented dialogue systems can be divided into module-based methods ( Feng et al., 2… |
| C013 | SMDST | coverage | Knowing What You Know: Calibrating Dialogue Belief State Distributions via Ensembles | 基线对比 / 中性 | 正文已定位 | Here we see that we outperform the best performing belief tracker but the state-of-the-a… |
| C014 | SMDST | coverage | GEM: Graph-Enhanced Mixture-of-Experts with ReAct Agents for Dialogue State Tracking | 背景提及 / 中性 | 正文已定位 | Existing graph-based DST methods ( Chen et al. 2020 ) often rely on static, predefined o… |

## 6. 全文源

以下计数全部从 `fulltext_sources.json` 的 `citing_papers` 现算；每篇选中施引论文一行，状态与全文源互不混淆。

| 全文源 | 施引论文数 |
|---|---|
| arXiv | 19 |
| OA | 6 |
| Crossref-only | 1 |
| paywalled（出版社付费墙） | 3 |
| 其他/未知 | 1 |

citing_papers=30；located=22；positive=5；paywalled=3（publisher_paywall 源）；Crossref-only=1（Crossref 源）。arXiv、OA 为合法全文源；IEEE/ACM/T&F 等出版社付费墙只记 paywalled，不抓全文。

状态（互斥，来自同一文件）：located 22；context_only 2；not_cited 2；reference_only 1；paywalled 2；crossref_only 1；other 0。

| 代表作 | 最佳源 | 可用源 |
|---|---|---|
| `LGESQL` | arXiv | arXiv |
| `SciEval` | arXiv | arXiv |
| `SMDST` | Crossref-only | Crossref-only |

## 7. 失败与未知

| 类别 | 数量 | 证据编号 / work |
|---|---|---|
| not_cited | 2 | F007, C004 |
| alias_fallback | 1 | C003 |
| weak_context | 0 | — |
| marker_unverified | 2 | F002, F004 |
| paywalled（状态） | 2 | C009, C010 |
| publisher_paywall（全文源） | 3 | F009, C009, C010 |
| frame_empty | 0 | — |
| context_only | 2 | F003, F009 |
| needs_review | 2 | F003, F009 |

`paywalled`、`not_cited`、`context_only` 分开列：前者是全文覆盖问题，中者是正文未引用，后者只有 S2 context；三者都不算 positive。

## 8. 局限

- 全文源限制：IEEE Xplore / ACM DL / T&F 等出版社付费墙的登录全文不抓、不绕过；本次 paywalled 3 条（按全文源计）。
- 全文覆盖状态：located 22/30，context_only 2 条，not_cited 2 条，reference_only 1 条，Crossref-only 1 条，其他/未知 0 条。全文不可得首先是覆盖问题，不等于「没有引用」。
- LLM 标签不是 human gold：正向来自 LLM 逐条判定加确定性守卫，不是独立人工标注；高置信指 confidence=high 且不是规则回退。
- 样本量：selected 30 条，证据行 27 条（finding 16 + estimation 11）。finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。
- 别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 not_run，命中 0。通用词被黑名单挡住，社区昵称可能漏掉；roster 覆盖不足不等于没有高声誉引用。

### 共同作者补查 · 与原始名单分列

补查来源限 ISCA 名录、剑桥 Emmanuel 与 Stanford HAI 人员目录。荣誉按主页当前信息，不推断论文发表时的身份。

核实 0 篇团队采用或复用案例。逐条决策见 coauthor_decisions.jsonl，来源见 coauthor_review.json。

## 9. 复现

```text
PYTHONUTF8=1 python run_llm_system.py --scholars chenlu --out-dir out/phaseG_llm/chenlu --cache-only
PYTHONUTF8=1 python -m dual_review.evaluate
PYTHONUTF8=1 python ui_demo/build_data.py
```

| 项 | 值 |
|---|---|
| 输入 | C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_chenlu.json |
| 输出目录 | out/phaseG_llm/chenlu |
| run_id | 20261214-192024-phase4 |
| spec | 2.8.1 |
| 产物 | report.md / report.html / evidence_finding.json / evidence_estimation.json / run_manifest.json / llm_metrics.json / fulltext_sources.json |

`--cache-only` 只回放本地 LLM 缓存，不发起网络请求，也不读取审计标签。
