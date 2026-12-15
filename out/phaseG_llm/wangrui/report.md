# 王瑞（Rui Wang）引用影响力调研报告

- 生成时间：2026-12-15T02:42:01+08:00
- run_id：20261212-143037-phase4
- spec：2.8.1
- 输入：configs/input_wangrui.json
- 数据源：S2 / OpenAlex / Crossref / Unpaywall / Europe PMC / arXiv / OA / 出版社付费墙 / Crossref-only / 其他/未知
- 人工配置项：0

> 阶段：input-only。只给 scholar + scope；代表作、别名、field keywords、身份门全部自动生成；pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。

## 摘要

本次调研覆盖 3 篇代表作、69 条证据；60 条完成正文定位，55 条候选正向。

逐篇摘要见 §4；本次未生成代表作摘要。

所有结论限定于实际核查材料；not_cited、paywalled、context_only、needs_review 单独记录，不当作「没有引用」。

## 0. 输入与范围

| 字段 | 值 |
|---|---|
| 学者 | 王瑞（Rui Wang） |
| 机构 | 上海交通大学 |
| 主页 | https://wangruinlp.github.io/ |
| ORCID | 0000-0001-8007-2503 |
| scope 年份 | 2015–2026 |
| scope 数据源 | openalex, semantic_scholar |
| focus | — |
| 代表作上限 | 3 |
| 每篇施引论文上限 | cue 候选全读（上限 200）；无 cue 篇 6 条覆盖 |
| 预算 | 请求/源 80；全文下载 100；分钟 60 |
| 人工配置项 | 0 |

输入文件：`configs/input_wangrui.json`；阶段：input-only。所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。

## 1. 身份门

| author id | 姓名 | 状态 | ORCID | 机构 | 依据 |
|---|---|---|---|---|---|
| `A5100431149` | Rui Wang | accepted | 0000-0001-8007-2503 | Huaqiao University; Shanghai Jiao Tong University | display_name='Rui Wang' 与输入姓名匹配；输入无 ORCID，跳过 ORCID 校验；last_known_institutions 含目标机构：Huaqiao University; Shanghai Jiao Tong University；作品级机构证据：47/200 篇的目标姓名署名目标机构（24%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Multimodal Machine Learning Applications'] 有重合的 9 篇（90%；outlier 阈值 < 20%）；判定 accepted：last_known_institutions 与输入机构一致 |
| `A5092029646` | Rui Wang | accepted | 0000-0002-2006-7742 | Shanghai Jiao Tong University; Peking University | display_name='Rui Wang' 与输入姓名匹配；输入无 ORCID，跳过 ORCID 校验；last_known_institutions 含目标机构：Shanghai Jiao Tong University; Peking University；作品级机构证据：1/4 篇的目标姓名署名目标机构（25%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 4 作品中 2 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Multimodal Machine Learning Applications'] 有重合的 2 篇（100%；outlier 阈值 < 20%）；判定 accepted：last_known_institutions 与输入机构一致 |
| `A5092013127` | Rui Wang | accepted | 0009-0003-0840-7008 | Shanghai Jiao Tong University | display_name='Rui Wang' 与输入姓名匹配；输入无 ORCID，跳过 ORCID 校验；last_known_institutions 含目标机构：Shanghai Jiao Tong University；作品级机构证据：3/5 篇的目标姓名署名目标机构（60%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 5 作品中 3 篇有 topics，与领域剖面 ['Topic Modeling', 'Natural Language Processing Techniques', 'Multimodal Machine Learning Applications'] 有重合的 3 篇（100%；outlier 阈值 < 20%）；判定 accepted：last_known_institutions 与输入机构一致 |

- accepted：—
- rejected：—
- suspect：—
- 身份路线：author_id_identity_gate；状态：resolved

## 2. 代表作

| work_key | 标题 | 年份 | 被引 | type | selection_rule | 选择理由 |
|---|---|---|---|---|---|---|
| `Do-NOT-Think-That-Much` | Do NOT Think That Much for 2+3=? On the Overthinking of o1-Like LLMs | 2025 | 785 | method | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 1，type=method（方法），cited_by_count=785，year=2025 |
| `DeepMath-103K` | DeepMath-103K: A Large-Scale, Challenging, Decontaminated, and Verifiable Mathematical Dataset for Advancing Reasoning | 2026 | 379 | dataset | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 2，type=dataset（数据集），cited_by_count=379，year=2026 |
| `EHTS` | Exploring Human-Like Translation Strategy with Large Language Models | 2024 | 297 | model | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 3，type=model（模型/系统），cited_by_count=297，year=2024 |

候选池：9 篇；selection_rule：`auto_top_cited_soft_diverse`。代表作按被引 + 类型软多样性自动选择，不是组内人工认定。

## 3. 证据与覆盖

| 指标 | 数量 | 口径 |
|---|---|---|
| selected（选中施引论文） | 73 | manifest.totals.selected |
| evidence（证据行） | 69 | finding + estimation evidence_rows |
| finding（发现层） | 55 | evidence_finding.json |
| estimation（覆盖层） | 14 | evidence_estimation.json |
| located（全文定位） | 60 | text_status=fulltext_located |
| positive | 55 | polarity=positive |
| context_only | 6 | 只有 S2 context |
| paywalled | 1 | fulltext_sources 分布 |
| needs_review（证据行） | 7 | 行级 needs_review |
| finding：located / positive | 49 / 53 | finding 单独口径 |
| estimation：located / positive | 11 / 2 | estimation 只作覆盖 |

selected 共 73 条，其中 69 条落到证据行；全文源覆盖 73 条。finding 与 estimation 分开计数，不把 estimation 的 positive 并入 finding 的正向率。

正向行去重：55 条正向行对应 55 篇唯一施引论文；没有跨代表作重复。

## 4. finding（逐篇证据）

逐篇给出 finding 证据数、located、positive 与 E 编号；每条 E 再列 quote / section / version / identity。

### Do-NOT-Think-That-Much · Do NOT Think That Much for 2+3=? On the Overthinking of o1-Like LLMs

- 证据数：0；located：0；positive：0
- E 编号：—

### DeepMath-103K · DeepMath-103K: A Large-Scale, Challenging, Decontaminated, and Verifiable Mathematical Dataset for Advancing Reasoning

- 证据数：55；located：49；positive：53
- E 编号：F001, F002, F003, F004, F005, F006, F007, F008, F009, F010, F011, F012, F013, F014, F015, F016, F017, F018, F019, F020, F021, F022, F023, F024, F025, F026, F027, F028, F029, F030, F031, F032, F033, F034, F035, F036, F037, F038, F039, F040, F041, F042, F043, F044, F045, F046, F047, F048, F049, F050, F051, F052, F053, F054, F055

### F001 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Sequential Beats Joint: On the Interplay between On-Policy Distillation and RLVR
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：A.1.2 Mathematical Reasoning Task；version：https://arxiv.org/html/2609.04108
- identity：partial / Xi Ye / — / —

> We train on DeepMath-103K ( He et al., 2025 ) training split, a large-scale dataset of approximately 103 103 K problems curated specifically for mathematical reasoning RL.

### F002 · DeepMath-103K

- work：DeepMath-103K
- citing_title：DiffAdapt: Difficulty-Adaptive Reasoning for Token-Efficient LLM Inference
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.1 Experimental Setting；version：https://arxiv.org/html/2510.19669
- identity：partial / Eunsol Choi / — / —

> Dataset We use DeepMath-103K dataset ( He et al., 2025 ) , a large-scale, challenging, decontaminated, and verifiable mathematical dataset designed for advancing reasoning capabilities.

### F003 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Staying in the Sweet Spot: Responsive Reasoning Evolution via Capability-Adaptive Hint Scaffolding
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Zhi-Hong Deng / — / —

> We use DeepMath-103K (He et al., 2025) as the initial dataset.

### F004 · DeepMath-103K

- work：DeepMath-103K
- citing_title：DeepSearch: Overcome the Bottleneck of Reinforcement Learning with Verifiable Rewards via Monte Carlo Tree Search
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Datasets and Base Models.；version：https://arxiv.org/html/2509.25454
- identity：partial / Ye-Jin Choi / — / —

> We train DeepSearch based on Nemotron-Research-Reasoning-Qwen-1.5B v2 ( Liu et al., 2025a ) and employ DeepMath-103K ( He et al., 2025c ) as the raw dataset. DeepMath-103K is a large-scale mathematical dataset designed to be highly challenging and rigorously decontaminated across numerous benchmarks.

### F005 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Unpacking the Compute Efficiency of Strong-to-Weak OPD against GRPO
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Data.；version：https://arxiv.org/html/2611.08453
- identity：partial / Semih Yavuz / — / —

> For math we train on DAPO-Math-17K ( Yu et al., 2025 ) and DeepMath-103k ( He et al., 2025 ) .

### F006 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Asymmetric Proximal Policy Optimization: mini-critics boost LLM reasoning
- polarity：unclear；impact_type：unclear；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2510.01656
- identity：partial / Ling Pan / — / —

> GRPO ( He et al., 2025 ) , and its variants, including GSPO ( Zheng et al., 2025 ) in the Qwen series and DAPO ( Yu et al., 2025 ) , have achieved great success in replacing value functions with group sampling and average-advantage baselines for coarse-grained estimation of advantages.

### F007 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Learning to Revise Reasoning with Segment-wise On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：A.4 Details of Datasets；version：https://arxiv.org/html/2610.02703
- identity：partial / Tian-Xiang Zhao / — / —

> Following ( Cai et al., 2026 ) , we fully leverage domain-specialized capabilities by training the model on DeepMath-103K ( He et al., 2025b ) for mathematical reasoning and Eurus-RL-Code ( Cui et al., 2025 ) for competitive programming. After filtering, the training datasets contain 57,046 DeepMath-103K problems and 25,276 Eurus-RL-Code problems, covering a wide range of topics and difficulty levels.

### F008 · DeepMath-103K

- work：DeepMath-103K
- citing_title：From Abstract to Contextual: What LLMs Still Cannot Do in Mathematics
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 End-to-End Training；version：https://arxiv.org/html/2601.23048
- identity：partial / Fu-Ru Wei / — / —

> (i) Original Data : We use DeepMath-103K ( He et al., 2025 ) , a large-scale dataset of challenging mathematical problems spanning Algebra, Calculus, and Geometry.

### F009 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Balancing Reference Guidance and Free Generation in Trajectory Rollouts for Reasoning RL
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Experimental Setting；version：https://arxiv.org/html/2610.11128
- identity：partial / Vaishnav Tadiparthi / — / —

> We use DeepMath-103k with offline reference solutions ( He et al., 2026 ) as our training set.

### F010 · DeepMath-103K

- work：DeepMath-103K
- citing_title：E$^2$-OPSD: Taming Entropy Overshoot in On-Policy Self-Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Models & Datasets.；version：https://arxiv.org/html/2610.05048
- identity：partial / Zhang-Yang Gao / — / —

> Following Pan et al. (2026) , we use DeepMath-103K ( He et al., 2025 ) for training, with a difficulty band assigned to each configuration (Appendix A.1 ).

### F011 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Staying in the Sweet Spot: Boost Reasoning Evolution via Responsive Rollout Difficulty Manipulation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Setup；version：https://arxiv.org/html/2509.06923
- identity：partial / Zhi-Hong Deng / — / —

> We select DeepMath-103K as our training dataset. DeepMath-103K [ 18 ] is a large-scale, decontaminated SFT dataset featuring challenging and verifiable mathematical problems, with a strong focus on higher-difficulty problems.

### F012 · DeepMath-103K

- work：DeepMath-103K
- citing_title：DelTA: Discriminative Token Credit Assignment for Reinforcement Learning from Verifiable Rewards
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2605.21467
- identity：partial / Yankai Lin / — / —

> We train on two backbones, Qwen3-8B-Base ( Yang et al., 2025 ) and Qwen3-14B-Base, using DeepMath-103K ( He et al., 2025 ) with VeRL ( Sheng et al., 2024 ) .

### F013 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Advantage Matching: A General Reinforcement Learning Framework for LLM Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1.1 Datasets and Models；version：https://arxiv.org/html/2611.38931
- identity：partial / Tuc Nguyen / — / —

> We perform online RL-based finetuning using DeepMath-103k [ 12 ] .

### F014 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Thinking vs. NoThinking: Towards Interpreting Reasoning Mechanisms of Large Language Models via Sparse Autoencoders
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1.2 Dataset；version：https://arxiv.org/html/2608.08168
- identity：partial / Yuan Wu / — / —

> To capture the sparse features underlying complex reasoning mechanisms, we employ DeepMath-103K ( He et al., 2025 ) as the training corpus for the sparse autoencoders. The large-scale dataset comprises 103,000 mathematical problems, primarily sourced from Math StackExchange 1 1 1 https://math.stackexchange.com , and is specifically curated to advance reasoning capabilities.

### F015 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Filter, Then Reweight: Rethinking Optimization Granularity in On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Training Data.；version：https://arxiv.org/html/2606.02684
- identity：partial / Tao Feng / — / —

> For the strong-to-weak and single-teacher scenarios, we use the DeepMath-103K He et al. (2025b) dataset filtered to difficulty level 6, following Yang et al. (2026b) .

### F016 · DeepMath-103K

- work：DeepMath-103K
- citing_title：ABC: Advantage-Based Control Variates for Reinforcement Learning with Verifiable Rewards
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4 Experiments；version：https://arxiv.org/html/2609.36058
- identity：partial / B. Schölkopf / — / —

> We use the DeepMath-103k dataset ( He et al., 2026 ) , a large dataset of challenging math question-answer pairs spanning a wide range of topics.

### F017 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Unlocking Data Value in Finance: A Study on Distillation and Difficulty-Aware Training
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.3 Ablation Study on SFT Data Composition；version：https://arxiv.org/html/2603.07223
- identity：partial / Li-Jun Wu / — / —

> We merge our domain-specific distilled CoT data with two supplementary subsets: 5k samples of mathematical reasoning from DeepMath-103K [ 11 ] to enhance calculation precision, and 5k samples of general-purpose CoT data from Ring-Light [ 30 ] to strengthen logical coherence.

### F018 · DeepMath-103K

- work：DeepMath-103K
- citing_title：A Stronger Teacher Within: Strengthening MoE Models via On-Policy Bidirectional Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：C.1 Training Datasets；version：https://arxiv.org/html/2610.23185
- identity：partial / Wen-Ge Rong / — / —

> For mathematical reasoning, we mix 25 25 K problems from OpenMathInstruct-2 ( Toshniwal et al., 2025 ) (CC BY 4.0 license), synthesized from the GSM8K and MATH training sets and therefore easy to medium grade-school and high-school exercises, with 25 25 K samples from DeepMath-103K ( He et al., 2025 ) (MIT license), drawn from a broader pool of competition and university-level material, for a total of 50 50 K training instances.

### F019 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Beyond Repeated Sampling: Learning Search Policies for LLM Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：6.1 Setup；version：https://arxiv.org/html/2609.26704
- identity：partial / J. Kempe / — / —

> Training uses problems and ground truths from DeepMath-103k ( He et al., 2026 ) .

### F020 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Risk-Sensitive RL for Alleviating Exploration Dilemmas in Large Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Datasets；version：https://arxiv.org/html/2509.24261
- identity：partial / Lin Yan / — / —

> • deepmath103k [ 22 ] : zwhe99/DeepMath-103K

### F021 · DeepMath-103K

- work：DeepMath-103K
- citing_title：On the Overscaling Curse of Parallel Thinking: System Efficacy Contradicts Sample Efficiency
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Training/Validation Data.；version：https://arxiv.org/html/2601.21619
- identity：partial / Rui Wang / — / —

> For difficulty diversity, we adopt the open-source Deepmath-103K corpus [ 18 ] , which contains 10 difficulty levels and covers diverse mathematical subdomains.

### F022 · DeepMath-103K

- work：DeepMath-103K
- citing_title：On The Fragility of Benchmark Contamination Detection in Reasoning Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：D.1 Contamination Pipelines；version：https://arxiv.org/html/2510.02386
- identity：partial / Huan Zhang / — / —

> For RL contamination, we replicate the questions in the member set 2 times, and randomly select 4096 samples from DeepMath-103K ( He et al., 2025 ) as the clean RL training set.

### F023 · DeepMath-103K

- work：DeepMath-103K
- citing_title：GIFT: Gradient Informed Filtering for Distillation Augmented Reasoning RL
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2610.30796
- identity：partial / Hang Yu / — / —

> For mathematical reasoning, we train on the DeepMath-103K dataset ( He et al., 2025 ) , using progressively harder difficulty splits for larger models, and evaluate on the AMC23 ( math-ai, 2023 ) , AIME24 ( Zhang and Math-AI Team, 2024 ) , and AIME25 ( Zhang and Math-AI Team, 2025 ) benchmarks.

### F024 · DeepMath-103K

- work：DeepMath-103K
- citing_title：VASPO: Self-Distillation with Privileged Value Estimation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：D.1 Datasets and Models；version：https://arxiv.org/html/2610.20516
- identity：partial / Jun Du / — / —

> We train mathematical models on the full DeepMath-103K dataset ( He et al., 2026 ) , using all 103,022 problems without filtering or reserving a development subset from this dataset.

### F025 · DeepMath-103K

- work：DeepMath-103K
- citing_title：GIFT: Reconciling Post-Training Objectives via Finite-Temperature Gibbs Initialization
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：—
- identity：partial / Wen-Tao Zhang / — / —

> We utilize DeepMath-103k (He et al., 2025), a large-scale mathematical dataset specifically curated for high-difficulty reasoning tasks.

### F026 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Shattering the Autoregressive Curse: Dynamic Epistemic Entropy Orchestrated Erasable Reinforcement Learning for LLMs
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2606.17735
- identity：partial / Yi-Chao Wu / — / —

> We selected 51k samples from the DeepMath-103k ( He et al., 2025b ) dataset for reinforcement learning training.

### F027 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Reasoning with OmniThought: A Large CoT Dataset with Verbosity and Cognitive Difficulty Annotations
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.1 Basic Modules: Source Collector , CoT Generator and CoT Validator；version：https://arxiv.org/html/2505.10937
- identity：partial / Xiangzhong Fang / — / —

> For this study, we leverage OpenThoughts2-1M 6 6 6 https://huggingface.co/datasets/open-thoughts/OpenThoughts2-1M and DeepMath-103K [ 11 ] . OpenThoughts2-1M contains approximately 640K reasoning problems across various domains, such as mathematics, coding, science, and puzzles, while DeepMath-103K comprises 103K mathematical problems of varying difficulty levels.

### F028 · DeepMath-103K

- work：DeepMath-103K
- citing_title：QATFactory: A Versatile, Deployment-Aligned Framework for Quantization-aware Training and Distillation of LLMs
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2609.39223
- identity：partial / B. Athiwaratkun / — / —

> For reinforcement learning, we train Qwen3-8B-Base [ Yang et al., 2025 ] on DeepMath-103K [ He et al., 2026 ] for 1,024 steps using GRPO [ Shao et al., 2024 ] with the DAPO loss [ Yu et al., 2026 ] .

### F029 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Diverse Alternative Reasoning Traces for Hard Math Problems
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5 Post-training on mined DART traces；version：https://arxiv.org/html/2611.34928
- identity：partial / Sinead Williamson / — / —

> We mine separate training corpora from 8k problems drawn from DeepMath-103K ( He et al., 2025 ) and 16k problems drawn from OpenMathInstruct-2 ( Toshniwal et al., 2025 ) .

### F030 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Rethinking Relative Policy Differences Transfer of On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Training and evaluation.；version：https://arxiv.org/html/2610.13205
- identity：partial / Jian-Biao Mei / — / —

> We follow the prior work Fu et al. (2026) , proxy pairs are obtained by RL or SFT on DeepMath-103K He et al. (2025) for math and Eurus-RL-Code Cui et al. (2025) for code, using a ruled verifiable reward.

### F031 · DeepMath-103K

- work：DeepMath-103K
- citing_title：On the effectiveness of reward functions in reinforcement learning for confidence calibration of large language models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Datasets Used；version：https://arxiv.org/html/2607.04332
- identity：partial / Wee-Sun Lee / — / —

> For our experiments, we used the HotpotQA ( Yang et al., 2018 ) , HotpotQA-Modified (inspired by ( Damani et al., 2026 ) ), BigMath ( Albalak et al., 2025 ) and DeepMath-103K ( He et al., 2025 ) datasets.

### F032 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Advancing Entropy-Level Credit Assignment in RLVR via Proximal Entropy Policy Optimization
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Training.；version：https://arxiv.org/html/2609.39402
- identity：partial / Nojun Kwak / — / —

> For the main experiments, we use the ROLL framework ( Wang et al., 2025b ) with the DeepMath-103K dataset ( He et al., 2025 ) .

### F033 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Advantage Scale Calibration Imbalance in Group-Relative Optimization under Low-Variance Rewards: Diagnosis and Bounded Recovery
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Empirical Results and Core Diagnostics；version：https://arxiv.org/html/2609.19164
- identity：partial / Fei Ding / — / —

> Tables 1 – 2 separate benchmark, diagnostic, and ablation evidence. We use Qwen3-32B and Qwen3-Next-80B-A3B-Thinking; train on decontaminated DeepMath-103K and OpenCodeReasoning ( He et al. 2025 ; Ahmad et al. 2025 ) ; and evaluate on AIME25, HMMT25, and LiveCodeBench v6 ( MAA Communications 2024 ; Balunović et al. 2026 ; Jain et al. 2024 ) . All methods share five seeds, data, sampling budget, optimizer, learning rate, β kl \beta_{\mathrm{kl}} , max length, batch size, G = 16 G=16 , validation prompts, and checkpoint indices; baseline scale hyperparameters use the shared beta audit and prespecified method-specific settings documented in the supplement, with p = 90 p=90 fixed before training for the p ​ 90 p90 reference and τ res = δ res \tau_{\mathrm{res}}=\delta_{\mathrm{res}} fixed outside validation search for MaxNorm-RLOO.

### F034 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Reconciling Conflicting Signals in LLM Post-Training
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Training.；version：https://arxiv.org/html/2611.37385
- identity：partial / S. Li / — / —

> For mathematics, we train on DeepMath-103K problems with difficulty scores of at least 6 ( He et al., 2025 ) , using a DAPO-style boxed-answer verifier ( Yu et al., 2025 ) .

### F035 · DeepMath-103K

- work：DeepMath-103K
- citing_title：DeepCompress: A Dual Reward Strategy for Dynamically Exploring and Compressing Reasoning Chains
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Model；version：https://arxiv.org/html/2510.27419
- identity：partial / Dong Yu / — / —

> We conducted experiments on DeepMath-Zero-3B 1 1 1 https://huggingface.co/zwhe99/DeepMath-Zero-3B and DeepMath-Zero-7B 2 2 2 https://huggingface.co/zwhe99/DeepMath-Zero-7B , which are created by finetuning Qwen models on DeepMath-103K ( He et al., 2025 ) dataset via Zero RL.

### F036 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Proxy Exploration and Reusable Guidance: A Modular LLM Post-Training Paradigm via Proxy-Guided Update Signals
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Yu Qiao / — / —

> We train on DeepMath-103K [18] for the math domain (filtered following prior work) and on Eurus-RL-Code [19] for the code domain, using a rule-based verifiable reward (1 for correct answers and 0 otherwise).

### F037 · DeepMath-103K

- work：DeepMath-103K
- citing_title：ResOPD: Tail Residualization for Sparse On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2610.04882
- identity：partial / Yuhang Zang / — / —

> Experiments cover five settings: GSM8K [ 4 ] (32 prompts) across 0.8B/4B, 4B/27B and 9B/27B pairs; all 33 HMMT26 prompts [ 5 ] (4B/27B); and 64 prompts sampled from DeepMath-103K [ 10 ] (4B/27B).

### F038 · DeepMath-103K

- work：DeepMath-103K
- citing_title：LEGO-OPD: Factorized Teacher Composition for Multimodal On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：C.5 Baseline Implementations；version：https://arxiv.org/html/2610.00333
- identity：partial / Jong Chul Ye / — / —

> We adapt it to the multimodal setting by routing examples from our multimodal training data (the 54,840-example MMFineReason subset in Section 4.1 ) to the VLM teacher and DeepMath-103K ( He et al., 2026 ) examples to the LLM teacher at a 1 : 1 1{:}1 ratio.

### F039 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Spend Your Rollouts Where It Counts: Rollout Allocation for Group-Based RL Post-Training
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Data and Models；version：https://arxiv.org/html/2605.26606
- identity：partial / Jialu Liu / — / —

> For the 1.5B model, we train on DeepMath-103K ( He et al., 2025 ) , which was extensively decontaminated against standard evaluation benchmarks.

### F040 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Dr. OPD: Learning What to Follow for Optimal On-Policy Distillation of Large Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Experimental setup；version：https://arxiv.org/html/2609.38025
- identity：partial / Yi-Fan Hu / — / —

> For mathematical reasoning, we train on DeepMath-103K ( He et al., 2026 ) .

### F041 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Figure It Out: Improving the Frontier of Reasoning with Active Visual Thinking
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Jie Zhou / — / —

> When fine-tuning the base model on DeepMath-103K, supervised fine-tuning (SFT) leads to a notable performance drop (e.g., on AIME 2025, accuracy decreases from 66.20% to 53.33%).

### F042 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Proxy OPD: On-Policy Distillation with Transferable Relative Proxy Update
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：—
- identity：partial / Yu Qiao / — / —

> For Math, we train the proxy base model Qwen3-4B with GRPO for 500 steps on DeepMath-103K [31] 1 , producing the proxy expert Qwen3-4B Math (RL).

### F043 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Beyond Token-Local Imitation: Reward-Compatible Temporal Credit Assignment for On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Appendix E Experiment Details；version：https://arxiv.org/html/2609.16937
- identity：partial / S. Li / — / —

> For mathematical reasoning, we train on DeepMath-103K ( He et al., 2025 ) , retaining examples with difficulty level at least 6.

### F044 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Not only where, But when: Temporal Scheduling for RLVR
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2605.25381
- identity：partial / Jia-Qi Wang / — / —

> We train our models on a challenging 30K dataset curated from OpenMathReasoning ( Moshkov et al., 2025 ) and DeepMath-103K ( He et al., 2025 ) , and processed through deduplication and difficulty filtering.

### F045 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Demystifying Data Organization for Enhanced LLM Training
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：C.2 Data；version：https://arxiv.org/html/2605.30334
- identity：partial / Scarlett Li / — / —

> We utilize DeepMath-103K ( He et al., 2025 ) to assess mathematical reasoning capabilities.

### F046 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Incorporating Self-Rewriting into Large Language Model Reasoning Reinforcement
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Datasets；version：https://arxiv.org/html/2511.16331
- identity：partial / Yangyang Kang / — / —

> For training datasets, we randomly sample 10K pieces from DeepMath-103K ( He et al. 2025 ) following previous work ( Dai et al. 2025 ) .

### F047 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Agon: Competitive Cross-Model RL with Implicit Rival Grading of Reasoning
- polarity：unclear；impact_type：unclear；text_status：not_cited
- section：—；version：https://arxiv.org/html/2607.07690
- identity：partial / V. Beliaev / — / —

> （not_cited：目标文献未被正文引用）

### F048 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Knowing What to Solve Before How: Preplan Empowered LLM Mathematical Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2605.30245
- identity：partial / Liang Zhang / — / —

> We build our training corpus from DeepMath-103K ( He et al., 2025b ) , a large-scale mathematical reasoning dataset with per-problem difficulty annotations.

### F049 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Confidence-Calibrated Small-Large Language Model Collaboration for Cost-Efficient Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Models and Dataset；version：https://arxiv.org/html/2603.03752
- identity：partial / Yaxiao Liu / — / —

> Training and In-Domain Evaluation Datasets: We construct our training and in-domain evaluation sets by randomly sampling from the DeepMath-103K He et al. (2025) dataset, a meticulously curated mathematical dataset containing 103K question-answer pairs of varying difficulty levels, which also excludes common math benchmark datasets.

### F050 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Distilling the Shape of Uncertainty: What On-Policy Distillation Learns and How to Predict It
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Setup.；version：https://arxiv.org/html/2610.39020
- identity：partial / Angel X. Chang / — / —

> Using DeepMath-103K ( He et al., 2026 ) , we construct two correctness-controlled subsets of 7,000 prompts each, where a prompt is labeled as solved by a teacher if a single sampled rollout reaches the correct final answer.

### F051 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Improving Data Efficiency for LLM Reinforcement Fine-tuning Through Difficulty-targeted Online Data Selection and Rollout Replay
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：LLMs and RL training datasets；version：https://arxiv.org/html/2506.05316
- identity：partial / Huan Zhang / — / —

> We adopt four open-source datasets for training: MATH [ 13 ] , DeepScaleR-40K [ 30 ] , Open-Reasoner-Zero-57K (ORZ) [ 15 ] and DeepMath-103K [ 12 ] .

### F052 · DeepMath-103K

- work：DeepMath-103K
- citing_title：ETR: Entropy Trend Reward for Efficient Chain-of-Thought Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：6.1 Experimental Setup；version：https://arxiv.org/html/2604.05355
- identity：partial / Yang Wang / — / —

> Our training data consists of 7,000 problems randomly sampled from DeepMath-103K ( He et al., 2025 ) , covering difficulty levels from 5 to 10 only.

### F053 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Reward-Aligned Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Experimental Settings；version：https://arxiv.org/html/2610.14572
- identity：partial / Vijay Lingam / — / —

> Following ExOPD ( Yang et al., 2026 ) , we train on 57,046 problems from DeepMath-103K ( He et al., 2025 ) with difficulty ratings of at least 6.

### F054 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Parallel Test-Time Scaling with Multi-Sequence Verifiers
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2603.03417
- identity：partial / Juho Lee / — / —

> The DeepMath-103K dataset [ 13 ] is used for training and validation of MSV and Probe, and evaluation is conducted on MATH [ 14 ] , OlympiadBench [ 12 , OB;] , AMC12, AIME, and Omni-MATH [ 9 , OM;] .

### F055 · DeepMath-103K

- work：DeepMath-103K
- citing_title：Efficient Paths and Dense Rewards: Probabilistic Flow Reasoning for Large Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2601.09260
- identity：partial / Yangdong Deng / — / —

> The LLM is trained on DeepMath-103K He et al. 2025 ; Liu et al. 2025c .

### EHTS · Exploring Human-Like Translation Strategy with Large Language Models

- 证据数：0；located：0；positive：0
- E 编号：—

## 5. estimation（覆盖层）

estimation 只用于覆盖/比例描述，不并入 finding 的正向结论。`n_h` 取 manifest 的层内选中数；located / unknown / positive 从 estimation 证据行现算。

| work | 层 | n_h | located | unknown | positive | E 编号 |
|---|---|---|---|---|---|---|
| Do-NOT-Think-That-Much | coverage | 8 | 8 | 0 | 0 | C001, C002, C003, C004, C005, C006, C007, C008 |
| DeepMath-103K | coverage | 1 | 1 | 0 | 1 | C009 |
| DeepMath-103K | random | 1 | 0 | 1 | 1 | C010 |
| EHTS | coverage | 8 | 2 | 6 | 0 | C011, C012, C015, C017 |

estimation 证据行 14 条；located 11 条，positive 2 条。unknown 含未定位全文与 unclear/off_topic。

### estimation 证据明细（仅作覆盖）

### C001 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：The Illusion of Thinking: Understanding the Strengths and Limitations of Reasoning Models via the Lens of Problem Complexity
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2 Related Works；version：https://arxiv.org/html/2506.06941
- identity：partial / Mehrdad Farajtabar / — / —

> Recent studies have explored various aspects of reasoning behavior: Large Reasoning Models have shown emergent behaviors such as discrepancy between thought traces and final answers ( 28 , 29 ) as well as efficiency concerns through what researchers term the “overthinking phenomenon” ( 30 , 31 , 32 , 33 ) , where models produce verbose, redundant outputs, even after finding the solution, creating significant inference computational overhead. In this work, we systematically analyze how much the model thinks with respect to task complexity.

### C002 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：O1-Pruner: Length-Harmonizing Fine-Tuning for O1-Like Reasoning Pruning
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2 Related Work；version：https://arxiv.org/html/2501.12570
- identity：partial / Li Shen / — / —

> Some concurrent works, such as ( Chen et al., 2024 ) , have identified the issue of overthinking in O1 reasoning and employs SimPO ( Meng et al., 2024 ) for optimization, which is based on the view of preference learning.

### C003 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：Understanding LLM Scientific Reasoning through Promptings and Model's Explanation on the Answers
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：V Discussion；version：https://arxiv.org/html/2505.01482
- identity：partial / Venkat Bhat / — / —

> The maximum number of completion token was set to 4,096 as required to explain GPQA questions [ 34 ] and to avoid mistakes caused by overthinking. [ 35 ] The multipath technique was intentionally designed to try to induce hallucination by justifying for all the provided choices before answering the questions.

### C004 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：DeepDiver: Adaptive Web-Search Intensity Scaling via Reinforcement Learning
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：Problem of Over-searching；version：https://arxiv.org/html/2505.24332
- identity：partial / Li-Feng Shang / — / —

> Prior work has shown that reasoning LLMs trained in RL environments often suffer from “overthinking” [ 5 ] , generating excessively long reasoning sequences—sometimes spanning thousands of tokens—even for simple questions.

### C005 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：Forget Faster, Think Shorter: Efficient Reasoning from Recurrent Memory in Hybrid Language Models
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2611.40077
- identity：partial / M. Amini / — / —

> Reasoning models often keep going after they have found the answer, re-checking results that are already settled ( Chen et al., 2024a ) .

### C006 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：KTAE: A Model-Free Algorithm to Key-Tokens Advantage Estimation in Mathematical Reasoning
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：I.1 Large Reasoning Language Models；version：https://arxiv.org/html/2505.16826
- identity：partial / Jia-Jun Zhang / — / —

> At the same time, a lot of work has been done to alleviate the overthinking [ 50 , 51 , 52 , 53 , 54 , 55 ] problem of LRM and the problem of too long generation length [ 56 , 57 , 58 , 59 , 60 , 61 , 62 , 63 ] .

### C007 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：ThinkTrap: Denial-of-Service Attacks against Black-box LLM Services via Infinite Thinking
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：I Introduction；version：https://arxiv.org/html/2512.07086
- identity：partial / Min-Yi Guo / — / —

> Previous attack attempts to induce long or non-terminating outputs from LLMs can be broadly classified into three categories, i.e. , semantic-based [ 11 ] [ 12 ] , gradient-based [ 9 ] [ 13 ] , and heuristic-based [ 14 ] [ 10 ] .

### C008 · Do-NOT-Think-That-Much · coverage

- work：Do-NOT-Think-That-Much；层：coverage
- citing_title：Efficient Test-Time Scaling via Self-Calibration
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2503.00031
- identity：partial / Jia-Xin Huang / — / —

> This is particularly inefficient for simple questions like “2 + 3 = ?”, where a few samples are sufficient to find the correct solution Chen et al. (2024b) , and extensive sampling is unnecessary.

### C009 · DeepMath-103K · coverage

- work：DeepMath-103K；层：coverage
- citing_title：MOPD-Router: Rethinking Teacher Routing in Multi-Teacher On-Policy Distillation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2609.30837
- identity：partial / Gang Yu / — / —

> Our second training set is a domain-labeled post-training dataset comprising 25K mathematics prompts from DeepMath-103K ( He et al., 2025 ) , 25K code prompts from Eurus-RL-Code ( Cui et al., 2025 ) , and 16K instruction-following prompts from HiR-16K ( Zhang et al., 2025 ) .

### C010 · DeepMath-103K · random

- work：DeepMath-103K；层：random
- citing_title：Nice Fold or Hero Call: Learning Budget-Efficient Thinking for Adaptive Reasoning
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Jun-Da Lin / — / —

> Both stages train on a stratified 20K subset of DeepMath-103K [17], sampled uniformly across difficulty labels and decontaminated against all evaluation benchmarks.

### C011 · EHTS · coverage

- work：EHTS；层：coverage
- citing_title：Advanced Sign Language Video Generation with Compressed and Quantized Multi-Condition Tokenization
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：4.1 Experimental Settings；version：https://arxiv.org/html/2506.15980
- identity：partial / Qing Gu / — / —

> COMET is widely used for machine translation tasks [ 19 , 1 , 24 ] and is considered more suitable than BLEU and ROUGE.

### C012 · EHTS · coverage

- work：EHTS；层：coverage
- citing_title：A cross-domain topic recommendation system for enhancing media-academic exchange in cybersecurity
- polarity：unclear；impact_type：unclear；text_status：reference_only
- section：—；version：https://link.springer.com/content/pdf/10.1007/s41060-026-01352-x.pdf
- identity：partial / Morteza Zihayat / — / —

> （reference_only：只命中参考文献列表，未进入正文）

### C015 · EHTS · coverage

- work：EHTS；层：coverage
- citing_title：CITER: Collaborative Inference for Efficient Large Language Model Decoding with Token-Level Routing
- polarity：unclear；impact_type：unclear；text_status：not_cited
- section：—；version：https://arxiv.org/html/2502.01976
- identity：partial / Huaxiu Yao / — / —

> （not_cited：目标文献未被正文引用）

### C017 · EHTS · coverage

- work：EHTS；层：coverage
- citing_title：New Trends for Modern Machine Translation with Large Reasoning Models
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2503.10351
- identity：partial / Zi-Fu Shang / — / —

> Unlike traditional NMT systems that rely on extensive parallel corpora, LLMs excel in zero-shot and few-shot translation scenarios, often achieving performance comparable to supervised systems [ Jiao et al., 2023 , Robinson et al., 2023 , Moslem et al., 2023 , Pang et al., 2024 , Lyu et al., 2024 , Zhang et al., 2025 ] . Beyond their translation capabilities, LLMs have demonstrated remarkable versatility in tasks such as style transfer, summarization, and question answering [ Bang et al., 2023 , Laskar et al., 2023 , Li et al., 2023a ] , opening new avenues for MT research [ He et al., 2023 , He et al., 2024 ] . However, LLMs also introduce challenges, such as privacy concerns and the need for interpretability in their decision-making processes [ Klymenko et al., 2022 , Feyisetan et al., 2022 , Li et al., 2023b ] .

## 6. 全文源

以下计数全部从 `fulltext_sources.json` 的 `citing_papers` 现算；每篇选中施引论文一行，状态与全文源互不混淆。

| 全文源 | 施引论文数 |
|---|---|
| arXiv | 62 |
| OA | 1 |
| Crossref-only | 6 |
| paywalled（出版社付费墙） | 1 |
| 其他/未知 | 3 |

citing_papers=73；located=60；positive=55；paywalled=1（publisher_paywall 源）；Crossref-only=6（Crossref 源）。arXiv、OA 为合法全文源；IEEE/ACM/T&F 等出版社付费墙只记 paywalled，不抓全文。

状态（互斥，来自同一文件）：located 60；context_only 6；not_cited 2；reference_only 1；paywalled 1；crossref_only 2；other 1。

| 代表作 | 最佳源 | 可用源 |
|---|---|---|
| `Do-NOT-Think-That-Much` | arXiv | arXiv |
| `DeepMath-103K` | arXiv | arXiv |
| `EHTS` | arXiv | arXiv |

## 7. 失败与未知

| 类别 | 数量 | 证据编号 / work |
|---|---|---|
| not_cited | 2 | F047, C015 |
| alias_fallback | 1 | C012 |
| weak_context | 2 | C001, C017 |
| marker_unverified | 1 | C012 |
| paywalled（状态） | 1 | C013 |
| publisher_paywall（全文源） | 1 | C013 |
| frame_empty | 0 | — |
| context_only | 6 | F003, F025, F036, F041, F042, C010 |
| needs_review | 7 | F003, F025, F035, F036, F041, F042, C010 |

`paywalled`、`not_cited`、`context_only` 分开列：前者是全文覆盖问题，中者是正文未引用，后者只有 S2 context；三者都不算 positive。

## 8. 局限

- 全文源限制：IEEE Xplore / ACM DL / T&F 等出版社付费墙的登录全文不抓、不绕过；本次 paywalled 1 条（按全文源计）。
- 全文覆盖状态：located 60/73，context_only 6 条，not_cited 2 条，reference_only 1 条，Crossref-only 2 条，其他/未知 1 条。全文不可得首先是覆盖问题，不等于「没有引用」。
- G1 不是 human gold：positive 标签来自规则 + 审计员候选标签，不能当独立人工 gold；报告同时保留 finding 与 estimation 的原始计数。
- 样本量：selected 73 条，证据行 69 条（finding 55 + estimation 14）。finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。
- 别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 done，命中 0。候选 435 人，T1 0 / T2 0 / T3 0。T1/T2 本次 0 命中。通用词被黑名单挡住，社区昵称可能漏掉；roster 覆盖不足不等于没有高声誉引用。

## 9. 复现

```text
PYTHONUTF8=1 python run_input_only.py --input configs/input_wangrui.json --out-dir out/phaseG_llm/wangrui --offline
PYTHONUTF8=1 python run_input_only.py --out-dir out/phaseG_llm/wangrui --render-only
```

| 项 | 值 |
|---|---|
| 输入 | configs/input_wangrui.json |
| 输出目录 | out/phaseG_llm/wangrui |
| run_id | 20261212-143037-phase4 |
| spec | 2.8.1 |
| 产物 | report.md / report.html / evidence_finding.json / evidence_estimation.json / run_manifest.json / run_log.jsonl / fulltext_sources.json |
| pipeline 原始报告 | out/phaseG_llm/wangrui/report_pipeline.md（保留，不拼进本报告） |

复现命令只读缓存（`--offline`）；`--render-only` 只重渲染报告，不改 evidence / frames / screen_rows。
