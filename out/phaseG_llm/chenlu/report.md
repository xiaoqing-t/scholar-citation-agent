# 陈露（Lu Chen）引用影响力调研报告

- 生成时间：2026-12-15T02:39:13+08:00
- run_id：20261214-192024-phase4
- spec：2.8.1
- 输入：configs/input_chenlu.json
- 数据源：S2 / OpenAlex / Crossref / ORCID / Unpaywall / arXiv / OA / 出版社付费墙 / Crossref-only / 其他/未知
- 人工配置项：0

> 阶段：input-only。只给 scholar + scope；代表作、别名、field keywords、身份门全部自动生成；pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。

## 摘要

本次调研覆盖 3 篇代表作、27 条证据；22 条完成正文定位，5 条候选正向。

逐篇摘要见 §4；本次未生成代表作摘要。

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

输入文件：`configs/input_chenlu.json`；阶段：input-only。所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。

## 1. 身份门

| author id | 姓名 | 状态 | ORCID | 机构 | 依据 |
|---|---|---|---|---|---|
| `A5101471992` | Lu Chen | rejected | 0000-0002-5284-5393 | Hohai University; Jiangsu University of Technology; Xizang Agricultural and Animal Husbandry University; Huazhong University of Science and Technology | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0002-5284-5393：不一致；last_known_institutions 不含目标机构：Hohai University; Jiangsu University of Technology; Xizang Agricultural and Animal Husbandry University; Huazhong University of Science and Technology；作品级机构证据：2/144 篇的目标姓名署名目标机构（1%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 1 篇（10%；outlier 阈值 < 20%）；判定 rejected：ORCID 不一致、机构不符且 top 作品主题属于另一领域 |
| `A5101046520` | Lu Chen | suspect | 0009-0005-5258-5922 | Beijing Institute of Technology; Xijing University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0009-0005-5258-5922：不一致；last_known_institutions 不含目标机构：Beijing Institute of Technology; Xijing University；作品级机构证据：4/39 篇的目标姓名署名目标机构（10%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 6 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 4 篇（67%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |
| `A5100605093` | Lu Chen | accepted | 0000-0001-8687-4806 | Nanchang University; Shanghai Jiao Tong University; Sir Run Run Shaw Hospital; Shanghai Innovation Institute; Zhejiang University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0001-8687-4806：一致；last_known_institutions 含目标机构：Nanchang University; Shanghai Jiao Tong University; Sir Run Run Shaw Hospital; Shanghai Innovation Institute; Zhejiang University；作品级机构证据：28/32 篇的目标姓名署名目标机构（88%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 6 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 2 篇（33%；outlier 阈值 < 20%）；判定 accepted：ORCID 与输入一致 |
| `A5100432093` | Lu Chen | suspect | 0000-0002-5685-7017 | Kunming University of Science and Technology; Anhui Medical University; Northern Jiangsu People's Hospital; Southwest Jiaotong University; Zhejiang University; Lanzhou University; Southeast University | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0002-5685-7017：不一致；last_known_institutions 不含目标机构：Kunming University of Science and Technology; Anhui Medical University; Northern Jiangsu People's Hospital; Southwest Jiaotong University; Zhejiang University; Lanzhou University; Southeast University；作品级机构证据：16/200 篇的目标姓名署名目标机构（8%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 2 篇（20%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |
| `A5100432108` | Lu Chen | suspect | 0000-0003-0351-7980 | Shanghai Jiao Tong University; Renji Hospital; Shanghai Sixth People's Hospital | display_name='Lu Chen' 与输入姓名匹配；ORCID 输入 0000-0001-8687-4806，record 0000-0003-0351-7980：不一致；last_known_institutions 含目标机构：Shanghai Jiao Tong University; Renji Hospital; Shanghai Sixth People's Hospital；作品级机构证据：44/115 篇的目标姓名署名目标机构（38%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Speech and dialogue systems'] 有重合的 1 篇（10%；outlier 阈值 < 20%）；判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核 |

- accepted：—
- rejected：—
- suspect：—
- 身份路线：author_id_identity_gate；状态：resolved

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

逐篇给出 finding 证据数、located、positive 与 E 编号；每条 E 再列 quote / section / version / identity。

### LGESQL · LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations

- 证据数：12；located：9；positive：2
- E 编号：F001, F002, F003, F004, F005, F006, F007, F008, F009, F010, F011, F012

### F001 · LGESQL

- work：LGESQL
- citing_title：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL Parsing
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：5.2 Model Comparison on Downstream Tasks；version：https://arxiv.org/html/2210.11888
- identity：partial / Yongbin Li / 0009-0008-4504-2163 / Alibaba DAMO Academy (China); Alibaba Group (China)

> In the experiments, we choose LGESQL Cao et al. (2021) as our base model given its superior performance. Since LGESQL is originally developed for single-turn setting, we extend LGESQL to context-dependent setting by taking as input the concatenation of historical and current utterances.

### F002 · LGESQL

- work：LGESQL
- citing_title：Assessing the utility of text-to-SQL approaches for satisfying software developer information needs
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：15 Page 4 of 48；version：https://link.springer.com/content/pdf/10.1007/s10664-023-10374-z.pdf
- identity：partial / Patrick Mäder / 0000-0001-6871-2707 / Technische Universität Ilmenau; Friedrich Schiller University Jena

> Eventually, we selected the following five approaches for comparative evaluation: SQLNet (Xu et al. 2017), RatSQL (Wang et al. 2020), LGESQL (Cao et al. 2021), SmBoP+GraPPa (Rubin and Berant 2021), and T5 + PICARD (Scholak et al. 2021). Fig. 1 An example from the SEOSS-Queries dataset (Tomova et al. 2022) to illustrate the text-to-SQL task, in which the inputs to a text-to-SQL model are a DB schema and an utterance and the output is supposed to be a correctly predicted SQL query.

### F003 · LGESQL

- work：LGESQL
- citing_title：G³R: A Graph-Guided Generate-and-Rerank Framework for Complex and Cross-domain Text-to-SQL Generation
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：—
- identity：partial / De-Yu Zhou / — / —

> Regarding baseline models, LGESQL achieves the best performance and our proposed G3R clearly outperforms it by a substantial margin which shows the superiority of our approach.

### F004 · LGESQL

- work：LGESQL
- citing_title：TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with Linking Information
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：Implementation Details；version：http://www.lrec-conf.org/proceedings/lrec-coling-2024/pdf/2024.main-1.1451.pdf
- identity：partial / Min Yang / — / Chinese Academy of Sciences; Shenzhen Institutes of Advanced Technology

> In the downstream phase, we choose the LGESQL (Cao et al., 2021) as the downstream 16691 Model SParC CoSQL QM(%) IM(%) QM(%) IM(%) Previous Parsing Systems.

### F005 · LGESQL

- work：LGESQL
- citing_title：SIGMA: A Dataset for Text-to-Code Semantic Parsing with Statistical Analysis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2504.04301
- identity：verified / Liqiang Wang / 0000-0002-1265-4656 / University of Central Florida

> To evaluate the quality and diversity of this dataset, we conducted experiments using three semantic parsing models: LGESQL [ 3 ] , SLSQL [ 9 ] , and SmBoP [ 17 ] . Our experimental findings indicate that the LGESQL model delivers the highest performance in structural accuracy, while the SmBoP model attains good results in execution accuracy.

### F006 · LGESQL

- work：LGESQL
- citing_title：Proton: Probing Schema Linking Information from Pre-trained Language Models for Text-to-SQL Parsing
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2.2. Encoder；version：https://arxiv.org/html/2206.14017
- identity：partial / Yongbin Li / 0009-0008-4504-2163 / Alibaba Group (China)

> The reader can refer to ( Cao et al., 2021 ) for the implementation details of LGESQL.

### F007 · LGESQL

- work：LGESQL
- citing_title：xDBTagger: explainable natural language interface to databases using keyword mappings and schema graph
- polarity：unclear；impact_type：unclear；text_status：not_cited
- section：—；version：https://arxiv.org/html/2210.03768
- identity：verified / Özgür Ulusoy / 0000-0002-6887-3778 / Bilkent University

> （not_cited：目标文献未被正文引用）

### F008 · LGESQL

- work：LGESQL
- citing_title：SeSQL: Yet Another Large-scale Session-level Chinese Text-to-SQL Dataset
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：Appendix A Benchmark Approaches；version：https://arxiv.org/html/2208.12711
- identity：partial / Min Zhang / 0000-0002-3895-5510 / Soochow University

> In the context-independent setting, we use a widely-used approach RATSQL Wang et al. (2020a) and a SOTA approach LGESQL Cao et al. (2021) as the benchmark approaches to understand the characteristics of our dataset. We evaluate RATSQL and LGESQL on all context-independent pairs.

### F009 · LGESQL

- work：LGESQL
- citing_title：Few-shot Text-to-SQL Translation using Structure and Content Prompt Learning
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：paywalled
- identity：verified / Xiaoyong Du / 0000-0002-5757-9135 / Renmin University of China

> 5 - - - LGESQL + ELECTRA-Large [3] 38.

### F010 · LGESQL

- work：LGESQL
- citing_title：FGCSQL: A Three-Stage Pipeline for Large Language Model-Driven Chinese Text-to-SQL
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5.1. Results on CSpider；version：https://mdpi-res.com/d_attachment/electronics/electronics-14-01214/article_deploy/electronics-14-01214.pdf?version=1742395978
- identity：partial / Wei Li / — / Xidian University

> We compared our proposed method with the following methods: RAT-SQL [4], LGESQL [39], FastRAT [40], ChatGPT [9], Heterogeneous Graph + Relative Position Attention [21], RESDSQL [3], and Auto-SQL-Correction [33].

### F011 · LGESQL

- work：LGESQL
- citing_title：CSS: A Large-scale Cross-schema Chinese Text-to-SQL Medical Dataset
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：5.2 Syntactic Role Prediction；version：https://arxiv.org/html/2305.15891
- identity：verified / Kai Yu / 0000-0002-7102-9826 / Shanghai Jiao Tong University

> Following Cao et al. (2021) , we raise a similar auxiliary task named syntactic role prediction (SRP).

### F012 · LGESQL

- work：LGESQL
- citing_title：S^2SQL: Injecting Syntax to Question-Schema Interaction Graph Encoder for Text-to-SQL Parsers
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3.3 Baseline Models.；version：https://arxiv.org/html/2203.06958
- identity：partial / Yongbin Li / — / Alibaba Group (China)

> • LGESQL Cao et al. (2021) a line graph enhanced Text-to-SQL model to mine the underlying relational features without constructing metapaths.

### SciEval · SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research

- 证据数：4；located：4；positive：3
- E 编号：F013, F014, F015, F016

### F013 · SciEval

- work：SciEval
- citing_title：The WoW: A Large-Scale World Knowledge Corpus for Full-Lifecycle LLM Training
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Appendix A Experimental Settings；version：https://arxiv.org/html/2611.13487
- identity：partial / Yuanjian Xu / — / Hong Kong University of Science and Technology

> SciEval ( Sun et al., 2024 ) uses the 10,704 multiple-choice items of its locally released test set.

### F014 · SciEval

- work：SciEval
- citing_title：Environmental sustainability assessment based on accounting information audit
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.3. Model comparison；version：https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0345544&type=printable
- identity：partial / Qihang Wang / — / Zhengzhou Technology and Business University

> In the comparative experiments, we selected four widely recognized benchmark methods—LLM [32], OR [33], Scieval [34], and AECC [35]—to ensure a fair and rigorous comparison.

### F015 · SciEval

- work：SciEval
- citing_title：Evolving from Tool User to Creator via Training-Free Experience Reuse in Multimodal Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Experimental Settings；version：https://arxiv.org/html/2602.01983
- identity：partial / Kun Zhan / — / —

> For scientific benchmarks, we employ reasoning related qa-pairs in Scibench [ 32 ] and Scieval [ 27 ] .

### F016 · SciEval

- work：SciEval
- citing_title：Demystifying Scientific Problem-Solving in LLMs by Probing Knowledge and Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2 Related Work；version：https://arxiv.org/html/2508.19202
- identity：partial / Arman Cohan / — / —

> To address this fragmentation, our study systematically incorporates 10 prominent scientific benchmarks, GPQA, MMLU-Pro ( Wang et al., 2024b ) , SuperGPQA ( Team et al., 2025b ) , LabBench, OlympiadBench ( He et al., 2024 ) , SciBench ( Wang et al., 2024a ) , SciRIFF, UGPhysics ( Xu et al., 2025 ) , SciEval ( Sun et al., 2024 ) , and SciKnowEval ( Feng et al., 2025 ) , enabling a unified, comprehensive, and reproducible evaluation suite of scientific reasoning capabilities.

### SMDST · Schema-Guided Multi-Domain Dialogue State Tracking with Graph Attention Neural Networks

- 证据数：0；located：0；positive：0
- E 编号：—

## 5. estimation（覆盖层）

estimation 只用于覆盖/比例描述，不并入 finding 的正向结论。`n_h` 取 manifest 的层内选中数；located / unknown / positive 从 estimation 证据行现算。

| work | 层 | n_h | located | unknown | positive | E 编号 |
|---|---|---|---|---|---|---|
| LGESQL | coverage | 1 | 1 | 0 | 0 | C001 |
| LGESQL | random | 1 | 1 | 0 | 0 | C002 |
| SciEval | coverage | 4 | 2 | 2 | 0 | C003, C004, C005, C006 |
| SMDST | coverage | 8 | 5 | 3 | 0 | C007, C011, C012, C013, C014 |

estimation 证据行 11 条；located 9 条，positive 0 条。unknown 含未定位全文与 unclear/off_topic。

### estimation 证据明细（仅作覆盖）

### C001 · LGESQL · coverage

- work：LGESQL；层：coverage
- citing_title：A comprehensive evaluation of ChatGPT's zero-shot Text-to-SQL capability
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：4 Related Work；version：https://arxiv.org/html/2303.13547
- identity：verified / Philip S. Yu / 0000-0002-3491-5968 / University of Illinois Chicago; Tsinghua University

> On the classic Spider dataset Yu et al. (2018) , many classic works such as RatSQL Wang et al. (2019) and LGESQL Cao et al. (2021) have achieved excellent results. Since Text-to-SQL is a very complex task involving both user input questions and database structure, the robustness of the model is crucial.

### C002 · LGESQL · random

- work：LGESQL；层：random
- citing_title：Self-Correcting Text-to-SQL Agent with Error Feedback: A Reproducible Closed-Loop Evaluation on Compact Executable SQLite Benchmarks
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2 Software Engineering, UC Irvine, CA, USA；version：https://scipublication.com/index.php/JACS/article/download/396/364
- identity：partial / Jacob Ma / — / University of California, Irvine

> RAT-SQL, LGESQL, and related graph encoders improve schema linking by encoding database structure directly [15], [22].

### C003 · SciEval · coverage

- work：SciEval；层：coverage
- citing_title：The Virtual Lab of AI agents designs new SARS-CoV-2 nanobodies
- polarity：unclear；impact_type：unclear；text_status：reference_only
- section：—；version：https://www.biorxiv.org/content/biorxiv/early/2024/11/12/2024.11.11.623004.full.pdf
- identity：verified / James Zou / 0000-0001-8880-4764 / Chan Zuckerberg Biohub San Francisco; Stanford University

> （reference_only：只命中参考文献列表，未进入正文）

### C004 · SciEval · coverage

- work：SciEval；层：coverage
- citing_title：SciRIFF: A Resource to Enhance Language Model Instruction-Following over Scientific Literature
- polarity：unclear；impact_type：unclear；text_status：not_cited
- section：—；version：https://arxiv.org/html/2406.07835
- identity：verified / Arman Cohan / 0000-0002-8954-2724 / Yale University; Allen Institute for Artificial Intelligence

> （not_cited：目标文献未被正文引用）

### C005 · SciEval · coverage

- work：SciEval；层：coverage
- citing_title：Polymath: A Challenging Multi-modal Mathematical Reasoning Benchmark
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：Appendix A Extended Related Work；version：https://arxiv.org/html/2410.14702
- identity：verified / Chitta R. Baral / 0000-0002-7549-723X / Arizona State University

> Prior work has evaluated their text-based abilities in QA, math, medicine, coding, and science [ 47 , 48 , 112 , 113 , 114 , 16 , 115 , 116 , 117 , 110 ] .

### C006 · SciEval · coverage

- work：SciEval；层：coverage
- citing_title：RxnOptBench: Benchmarking LLMs for Reaction-Condition Optimization in Organic Methodology
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：Chemistry LLMs and benchmarks.；version：https://arxiv.org/html/2610.02242
- identity：partial / Conghui He / — / Shanghai Artificial Intelligence Laboratory

> Broader suites [ 13 , 21 , 22 ] probe curriculum-level reasoning, and ChemTable [ 23 ] and MMSci-Eval [ 24 ] target scientific tables.

### C007 · SMDST · coverage

- work：SMDST；层：coverage
- citing_title：DialMed: A Dataset for Dialogue-based Medication Recommendation
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：Graph Neural Networks.；version：https://arxiv.org/html/2203.07094
- identity：partial / Jian Wu / — / Zhejiang University

> Chen et al. (2020) used Graph attention and recurrent GAT to fully encode dialogue utterances, schema graphs, and previous dialogue states for dialogue state tracking.

### C011 · SMDST · coverage

- work：SMDST；层：coverage
- citing_title：Contextual Data Augmentation for Task-Oriented Dialog Systems
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2310.10380
- identity：partial / Jing Huang / 0000-0002-3294-5725 / Amazon (United States)

> Task-oriented dialog models form the core technology behind these applications, which understands users’ natural language utterances [ 1 , 2 ] , keeps track of the conversation [ 3 , 4 ] , performs requested tasks (e.g. API calls) [ 5 , 6 ] , and generates appropriate meaningful response to the user [ 7 , 8 ] .

### C012 · SMDST · coverage

- work：SMDST；层：coverage
- citing_title：Schema-Guided User Satisfaction Modeling for Task-Oriented Dialogues
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2 Related Work；version：https://arxiv.org/html/2305.16798
- identity：partial / Gabriella Kazai / 0009-0002-5158-6630 / Amazon (United Kingdom)

> Task-oriented dialogue systems can be divided into module-based methods ( Feng et al., 2022b ; Ye et al., 2022 ; Su et al., 2022 ; Heck et al., 2020 ; Chen et al., 2020a ; Wu et al., 2019a ; Lei et al., 2018 ; Liu and Lane, 2016 ) and end-to-end methods ( Feng et al., 2022a ; Qin et al., 2020 ; Yang et al., 2020 ; Madotto et al., 2018 ; Yao et al., 2014 ) .

### C013 · SMDST · coverage

- work：SMDST；层：coverage
- citing_title：Knowing What You Know: Calibrating Dialogue Belief State Distributions via Ensembles
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：6 Results；version：https://arxiv.org/html/2010.02586
- identity：partial / Milica Gašić / 0000-0003-0318-9147 / Heinrich Heine University Düsseldorf

> Here we see that we outperform the best performing belief tracker but the state-of-the-art (SOTA) state trackers Heck et al. (2020) ; Chen et al. (2020) ; Hosseini-Asl et al. (2020) have a significantly higher JGA.

### C014 · SMDST · coverage

- work：SMDST；层：coverage
- citing_title：GEM: Graph-Enhanced Mixture-of-Experts with ReAct Agents for Dialogue State Tracking
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：Related work；version：https://arxiv.org/html/2605.04449
- identity：partial / Iman Abbasnejad / 0009-0005-6987-5803 / Amazon (United States)

> Existing graph-based DST methods ( Chen et al. 2020 ) often rely on static, predefined ontologies that cannot dynamic dialogue evolution.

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
- G1 不是 human gold：positive 标签来自规则 + 审计员候选标签，不能当独立人工 gold；报告同时保留 finding 与 estimation 的原始计数。
- 样本量：selected 30 条，证据行 27 条（finding 16 + estimation 11）。finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。
- 别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 not_run，命中 0。通用词被黑名单挡住，社区昵称可能漏掉；roster 覆盖不足不等于没有高声誉引用。

## 9. 复现

```text
PYTHONUTF8=1 python run_input_only.py --input configs/input_chenlu.json --out-dir out/phaseG_llm/chenlu --offline
PYTHONUTF8=1 python run_input_only.py --out-dir out/phaseG_llm/chenlu --render-only
```

| 项 | 值 |
|---|---|
| 输入 | configs/input_chenlu.json |
| 输出目录 | out/phaseG_llm/chenlu |
| run_id | 20261214-192024-phase4 |
| spec | 2.8.1 |
| 产物 | report.md / report.html / evidence_finding.json / evidence_estimation.json / run_manifest.json / run_log.jsonl / fulltext_sources.json |
| pipeline 原始报告 | out/phaseG_llm/chenlu/report_pipeline.md（保留，不拼进本报告） |

复现命令只读缓存（`--offline`）；`--render-only` 只重渲染报告，不改 evidence / frames / screen_rows。
