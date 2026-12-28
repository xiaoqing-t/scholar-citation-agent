# 俞凯（Kai Yu）引用影响力调研报告

- 生成时间：2026-12-15T02:40:35+08:00
- run_id：20261212-142841-phase4
- spec：2.8.1
- 输入：C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_kaiyu.json
- 数据源：S2 / OpenAlex / Crossref / ORCID / Unpaywall / Europe PMC / arXiv / IOP / OA / 出版社付费墙 / Crossref-only / 其他/未知
- 人工配置项：0

> 阶段：input-only。只给 scholar + scope；代表作、别名、field keywords、身份门全部自动生成；pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。

## 摘要

本次调研覆盖 3 篇代表作、125 条证据；113 条完成正文定位，74 条判为正向（其中 71 条高置信）。

**F5-TTS**：核查 108 篇，形成 108 条证据，100 条完成正文定位，72 条判为正向（其中 69 条高置信）。主要类型：数据/资源复用 40 条、方法采用 22 条、方法扩展 10 条。代表证据：FlowTTS-GRPO: Online Reinforcement Learning with Multi-Objective… [F001]（方法采用）；PoDAR: Power-Decoupled Audio Representation for Generative Model… [F002]（方法采用）；AuK Technical Report: An Open-Source Foundational Model for Spee… [F003]（数据/资源复用）。

**very-deep-CNN**：核查 8 篇，形成 3 条证据，2 条完成正文定位，0 条判为正向（其中 0 条高置信）。本次未判出正向证据；未发现不等于没有影响。

**LGESQL**：核查 14 篇，形成 14 条证据，11 条完成正文定位，2 条判为正向（其中 2 条高置信）。主要类型：方法采用 1 条、方法扩展 1 条。代表证据：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL… [F107]（方法扩展）；TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with… [F110]（方法采用）。

所有结论限定于实际核查材料；not_cited、paywalled、context_only、needs_review 单独记录，不当作「没有引用」。

## 0. 输入与范围

| 字段 | 值 |
|---|---|
| 学者 | 俞凯（Kai Yu） |
| 机构 | 上海交通大学 |
| 主页 | https://x-lance.sjtu.edu.cn/~kaiyu/ |
| ORCID | 0000-0002-7102-9826 |
| scope 年份 | 2015–2026 |
| scope 数据源 | openalex, semantic_scholar |
| focus | — |
| 代表作上限 | 3 |
| 每篇施引论文上限 | cue 候选全读（上限 200）；无 cue 篇 6 条覆盖 |
| 预算 | 请求/源 80；全文下载 100；分钟 60 |
| 人工配置项 | 0 |

输入文件：`C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_kaiyu.json`；阶段：input-only。所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。

## 1. 身份门

| author id | 姓名 | 状态 | ORCID | 机构 | 依据 |
|---|---|---|---|---|---|
| `A5043098653` | Kai Yu | accepted | 0000-0002-7102-9826 | Shanghai Jiao Tong University | display_name='Kai Yu' 与输入姓名匹配；ORCID 输入 0000-0002-7102-9826，record 0000-0002-7102-9826：一致；last_known_institutions 含目标机构：Shanghai Jiao Tong University；作品级机构证据：129/200 篇的目标姓名署名目标机构（64%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Speech Recognition and Synthesis', 'Speech and Audio Processing', 'Speech and dialogue systems', 'Topic Modeling', 'Natural Language Processing Techniques'] 有重合的 9 篇（90%；outlier 阈值 < 20%）；判定 accepted：ORCID 与输入一致 |

- accepted：A5043098653
- rejected：—
- suspect：—
- 身份路线：author_id_identity_gate；状态：resolved

## 2. 代表作

| work_key | 标题 | 年份 | 被引 | type | selection_rule | 选择理由 |
|---|---|---|---|---|---|---|
| `F5-TTS` | F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching | 2025 | 756 | method | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 1，type=method（方法），cited_by_count=756，year=2025 |
| `very-deep-CNN` | Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition | 2016 | 373 | model | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 2，type=model（模型/系统），cited_by_count=373，year=2016 |
| `LGESQL` | LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations | 2021 | 282 | model | auto_top_cited_soft_diverse | 被引优先（auto_top_cited_soft_diverse）：候选池按 cited_by_count 降序，取前 3 篇；全局第 3，type=model（模型/系统），cited_by_count=282，year=2021 |

候选池：9 篇；selection_rule：`auto_top_cited_soft_diverse`。代表作按被引 + 类型软多样性自动选择，不是组内人工认定。

## 3. 证据与覆盖

| 指标 | 数量 | 口径 |
|---|---|---|
| selected（选中施引论文） | 130 | manifest.totals.selected |
| evidence（证据行） | 125 | finding + estimation evidence_rows |
| finding（发现层） | 118 | evidence_finding.json |
| estimation（覆盖层） | 7 | evidence_estimation.json |
| located（全文定位） | 113 | text_status=fulltext_located |
| positive | 74 | polarity=positive |
| context_only | 11 | 只有 S2 context |
| paywalled | 7 | fulltext_sources 分布 |
| needs_review（证据行） | 12 | 行级 needs_review |
| finding：located / positive | 107 / 74 | finding 单独口径 |
| estimation：located / positive | 6 / 0 | estimation 只作覆盖 |

selected 共 130 条，其中 125 条落到证据行；全文源覆盖 130 条。finding 与 estimation 分开计数，不把 estimation 的 positive 并入 finding 的正向率。

正向行去重：74 条正向行对应 74 篇唯一施引论文；没有跨代表作重复。

## 4. finding（逐篇证据）

每条证据对应一组“目标代表作 × 施引论文”。下面按代表作先列正向证据，保留原句、章节与来源；其余证据列成简表，完整字段（题录、身份、定位方式、LLM 理由等）见 evidence_finding.json / evidence_estimation.json。

### F5-TTS · F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching

核查 108 篇，finding 证据 106 条：正向 72 条、其余 34 条；正文定位 98 条。本代表作另有 2 条覆盖层证据，见 §5。

#### 正向证据（72 条）

#### F001 · 方法采用 · 高置信

- 施引论文：FlowTTS-GRPO: Online Reinforcement Learning with Multi-Objective Reward Optimization for Flow-Matching Based Text-to-Speech（2026，Interspeech）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.3 Training and Model Configuration；来源：https://arxiv.org/html/2606.23190
- 引用者：verified / Xiangang Li / 0009-0003-7164-935X / Alibaba Group (China)

> We fine-tune CosyVoice 3.0 [ 6 ] (CV3-2512 version) and F5-TTS [ 13 ] (Base_v1) with 8 GPUs.

#### F002 · 方法采用 · 高置信

- 施引论文：PoDAR: Power-Decoupled Audio Representation for Generative Modeling（2026）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：Generator baseline.；来源：https://arxiv.org/html/2605.10084
- 引用者：partial / Xingzhe He / 0000-0002-3460-4879 / —

> We use F5-TTS ( Chen et al., 2025 ) as the text-to-speech generator, adapted to operate on the continuous autoencoder latents introduced in Section 4.1 . We follow the published F5-TTS v1 Base recipe and modify the input/output projections to match the autoencoder latent dimension.

#### F003 · 数据/资源复用 · 高置信

- 施引论文：AuK Technical Report: An Open-Source Foundational Model for Speech Generation and Editing（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.3 Paralinguistic Editing；来源：https://arxiv.org/html/2609.08936
- 引用者：partial / Xie Chen / 0000-0001-7423-617X / —

> We mask the event and its immediate context, then use F5-TTS [ 6 ] to reconstruct an event-free waveform while preserving the surrounding speech, speaker identity, and prosody.

#### F004 · 方法采用 · 高置信

- 施引论文：More Data, Fewer Diacritics: Scaling Arabic TTS（2026，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：4 TTS Models；来源：https://arxiv.org/html/2603.01622
- 引用者：partial / Kareem M. Darwish / — / —

> To train our TTS models, We selected F5-TTS Chen et al. (2024) , a diffusion transformer model integrated with ConvNeXt V2, a fully convolutional masked autoencoder network with global response normalization. F5-TTS delivers superior performance and enhanced efficiency with a real time factor of 0.15.

#### F006 · 数据/资源复用 · 高置信

- 施引论文：Speech-based Person Retrieval（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Data Construction；来源：https://arxiv.org/html/2611.35952
- 引用者：partial / Cao Min / — / Soochow University

> Specifically, we sample 289 high-quality reference speakers across 12 regions from GLOBE [ 57 ] to serve as timbre sources and employ F5-TTS model [ 9 ] to generate speech from reference captions.

#### F007 · 数据/资源复用 · 高置信

- 施引论文：Chaboom at ImageCLEF 2026 Deepfake Task: Multimodal Deepfake Detection and Generation（2026，Conference and Labs of the Evaluation Forum）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.2. Audio Generation；来源：https://ceur-ws.org/Vol-4283/paper267.pdf
- 引用者：partial / Jinseo Kim / — / Soonchunhyang University

> We employ F5-TTS [11], a flow-matching-based text-to-speech model with zero-shot voice cloning capabilities, for audio generation. Our complete pipeline consists of four components: (1) reference audio selection from provided recordings, (2) F5-TTS inference for speech synthesis, (3) a four-stage post- processing pipeline including high-frequency noise removal, silence trimming, LUFS-based loudness normalization, and fade in/out application, and (4) adversarial evasion experiments to improve detector evasion scores.

#### F008 · 方法扩展 · 高置信

- 施引论文：Transcript-Free Flow-Matching Text-to-Speech via Speech Feature Conditioning（2026，Interspeech）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：2 Method；来源：https://arxiv.org/html/2606.20266
- 引用者：partial / Chang D. Yoo / — / Korea Advanced Institute of Science and Technology

> We propose RTFree-F5 ( R eference T ranscript- Free F5 -TTS), which extends F5-TTS [ 6 ] by replacing its text-based reference conditioning with self-supervised speech representations, eliminating the need for a reference transcript at inference time.

#### F009 · 方法采用 · 高置信

- 施引论文：PFluxTTS: Hybrid Flow-Matching TTS with Robust Cross-Lingual Voice Cloning and Inference-Time Model Fusion（2026，IEEE International Conference on Acoustics, Speech, and Signal Processing）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.1 Overall architecture；来源：https://arxiv.org/html/2602.04160
- 引用者：partial / Dmitrii Vypirailenko / — / —

> Following F5-TTS [ 4 ] , we use a DiT-style conditional decoder and expand the phoneme sequence with learned filler tokens to match the acoustic length T T and predict the mel with CFM without a duration module.

#### F010 · 方法扩展 · 高置信

- 施引论文：LEMAS: Large A 150K-Hour Large-scale Extensible Multilingual Audio Suite with Generative Speech Models（2026，arXiv.org）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：1 Introduction；来源：https://arxiv.org/html/2601.04233
- 引用者：partial / Yu Li / — / —

> Without language-specific alignment regularization, flow-matching models suffer from alignment drift that degrades intelligibility in low-resource languages, as well as accent leakage that replaces target prosody with that of higher-resource languages [ 9 ] , ultimately undermining zero-shot cross-lingual fidelity. To address these challenges, we extend the F5-TTS [ 9 ] architecture with language-aware stabilization mechanisms.

#### F011 · 方法采用 · 高置信

- 施引论文：EZ-VC: Easy Zero-shot Any-to-Any Voice Conversion（2025，Conference on Empirical Methods in Natural Language Processing）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.2 Units-to-Speech；来源：https://arxiv.org/html/2505.16691
- 引用者：partial / S. Umesh / — / —

> We choose the F5-TTS Chen et al. (2024b) architecture for our speech generation system. Building upon the work of E2-TTS Eskimez et al. (2024) and Voicebox, F5-TTS manages to alleviate several of their shortcomings such as duration modelling, phoneme alignment and slow convergence.

#### F012 · 方法采用 · 高置信

- 施引论文：VoiceDesigner: Text-to-Voice Generation and Editing via Unified Diffusion Modeling and Data Augmentation（2026，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：V-D 1 Architecture Comparison；来源：https://arxiv.org/html/2608.13613
- 引用者：partial / Ze-Yu Jin / — / —

> Under the voice cloning setting, for CapSpeech-NAR and VD-DiT-v1, we follow the speaker conditioning strategy adopted in F5-TTS [ 1 ] and E2-TTS [ 3 ] , where speaker embeddings are concatenated with the noisy latent along the channel dimension and masked regions are filled with empty tokens. For VD-DiT-v1 and VD-DiT-v2, speaker condition tokens are assigned a flow-matching time step of 1, such that Gaussian noise is not injected into these tokens, while diffusion noise is applied to all remaining generation tokens.

#### F013 · 方法扩展 · 高置信

- 施引论文：Towards Real-world Environment-aware Zero-shot Text-to-speech Synthesis via Disentangled Audio Infilling（2026）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：III-A System Overview；来源：https://arxiv.org/html/2608.03011
- 引用者：partial / J. Yamagishi / — / —

> Built upon F5-TTS [ 8 ] , a flow-matching-based zero-shot TTS framework that operates in the mel-spectrogram domain via masked audio infilling [ 7 ] , the system introduces two core components to enable environment-aware generation: an SES module (Fig. 3 ) for disentangling speaker and environment information and environment conditioning mechanism in the TTS module (Fig. 2 ) for controllable recombination.

#### F015 · 数据/资源复用 · 高置信

- 施引论文：Sparse Alignment Enhanced Latent Diffusion Transformer for Zero-Shot Speech Synthesis（2025，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3. Then, we provide detailed explanations of the；来源：https://arxiv.org/pdf/2502.18924v4
- 引用者：partial / Zhou Zhao / — / —

> We also conduct the experiments on the LibriSpeech-PC test-clean set provided by F5-TTS and the results are shown in Table 2, which also demonstrates that our method achieves state-of-the- art performance in terms of speaker similarity and speech intelligibility.

#### F016 · 数据/资源复用 · 高置信

- 施引论文：AffectDF: The Most Comprehensive Benchmark for Speech Deepfake Detection against Emotionally Expressive Attacks（2026，Proceedings of the 2026 Conference on Empirical Methods in Natural Language Processing）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.3 Acted vs. Spontaneous Emotional Speech；来源：https://arxiv.org/html/2608.05507
- 引用者：partial / Berrak Şişman / — / —

> We use generation models, GenVC Cai et al. (2025) , StyleTTS2 Li et al. (2023) , and F5-TTS Chen et al. (2025) , to generate both acted and spontaneous speech conditions.

#### F018 · 数据/资源复用 · 高置信

- 施引论文：Seeing What You Say: Expressive Image Generation from Speech（2025，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Appendix A VoxEmoset；来源：https://arxiv.org/html/2511.03423
- 引用者：partial / Soo-Whan Chung / — / —

> For speech generation, we use state-of-the-art F5-TTS [ 6 ] , where the vocoder is trained on 24kHz.

#### F021 · 方法采用 · 高置信

- 施引论文：SenSE: Semantic-Aware High-Fidelity Universal Speech Enhancement（2025，IEEE International Conference on Multimedia and Expo）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：II-B Semantic-Guided Speech Enhancement with Flow Matching；来源：https://arxiv.org/html/2509.24708
- 引用者：partial / Lei Xie / — / —

> Dual-path masked conditional training As illustrated in Fig. 2 , the second-stage flow matching model is trained on a conditioned speech infilling task using a DiT [ 17 ] backbone. We adopt DiT blocks following the F5-TTS design [ 2 ] , with a zero-initialized adaptive Layer Normalization (adaLN-zero) module as the final modulation mechanism.

#### F022 · 数据/资源复用 · 高置信

- 施引论文：Quantifying the Generation Modality Gap in Speech-Text Language Models（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：IV-A Datasets；来源：https://arxiv.org/html/2609.14743
- 引用者：partial / K. Livescu / — / —

> For C4, we use F5-TTS [ 25 ] to synthesize sampled sentences ( ∼ \sim 2M).

#### F024 · 方法采用 · 高置信

- 施引论文：VoiceTTA: Enhancing Zero-Shot Text-to-Speech via Reinforcement Learning-Based Test-Time Adaptation（2026，Interspeech）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Experimental Settings；来源：https://arxiv.org/html/2606.26534
- 引用者：partial / Li Liu / — / —

> We use F5-TTS [ 21 ] as our backbone and the baseline.

#### F025 · 方法扩展 · 高置信

- 施引论文：EZ-Ar-VC: Robust Arabic Voice Anonymization with Generalization across Dialects and Code-Switching（2026）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.2 Voice Conversion Models；来源：https://arxiv.org/html/2611.01268
- 引用者：partial / S. Umesh / — / —

> In both settings, we use F5-TTS [ 10 ] as the backbone and extend its vocabulary with the corresponding discrete units, initializing their embeddings by randomly sampling from the existing F5-TTS vocabulary to facilitate faster convergence. Starting from the F5-TTS model pretrained on 100K hours of speech, we fine-tune the two unit-to-speech models for 150K steps.

#### F026 · 数据/资源复用 · 高置信

- 施引论文：Sidon: Fast and Robust Open-Source Multilingual Speech Restoration for Large-scale Dataset Cleansing（2025，IEEE International Conference on Acoustics, Speech, and Signal Processing）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.3 TTS evaluation using cleansed in-the-wild ASR dataset；来源：https://arxiv.org/html/2509.17052
- 引用者：partial / H. Saruwatari / — / —

> For TTS model, we used F5-TTS [ 45 ] , which is a zero-shot TTS model based on flow matching [ 46 ] .

#### F027 · 数据/资源复用 · 高置信

- 施引论文：Lost in Phonation: Voice Quality Variation as an Evaluation Dimension for Speech Foundation Models（2025，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.1.2 Target voice synthesis；来源：https://arxiv.org/html/2510.25577
- 引用者：partial / E. Szekely / — / —

> We used F5-TTS [ 22 ] , a state-of-the-art zero-shot TTS system to synthesize the prompts.

#### F028 · 数据/资源复用 · 高置信

- 施引论文：P-MUSE: Prompt-MIDI-Optional Model for Unified Instrumental Music Synthesis and Editing（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Ablation on Tail-Drop Strategy；来源：https://arxiv.org/html/2608.01920
- 引用者：partial / Zhi-Zheng Wu / — / —

> To evaluate the generalizability of the Tail-Drop strategy across Transcription-to-Audio systems, we assess its performance on both MTM using P-MUSE and TTS using F5-TTS ( Chen et al. 2025 ) .

#### F029 · 数据/资源复用 · 高置信

- 施引论文：UniAVGen: Unified Audio and Video Generation with Asymmetric Cross-Modal Interactions（2025，Computer Vision and Pattern Recognition）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.2 Comparison with previous methods；来源：https://arxiv.org/html/2511.03334
- 引用者：partial / Limin Wang / — / —

> We select representative methods from two categories of paradigms for comparison: (1) Two-stage Generation : Since we focus on human=centric joint audio-video generation, we first generate audio using F5-TTS [ 4 ] , then generate video from audio with state-of-the-art OmniAvatar [ 17 ] and Wan-S2V [ 18 ] .

#### F032 · 方法采用 · 高置信

- 施引论文：F5R-TTS: Improving Flow-Matching based Text-to-Speech with Group Relative Policy Optimization（2025，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：1 Introduction；来源：https://arxiv.org/html/2504.02407
- 引用者：partial / Bao-Xun Wang / — / —

> In this paper, we introduce F5R-TTS which is a novel TTS system adapting GRPO to flow-matching models through two key innovations. First, we reformulate the deterministic outputs of a flow-matching based model into probabilistic sequences, where F5-TTS [ 7 ] is adopted as the backbone for our modifications.

#### F033 · 方法扩展 · 高置信

- 施引论文：Semantic-VAE: Semantic-Alignment Latent Representation for Better Speech Synthesis（2025，Interspeech）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.2 Zero-shot TTS Model Setup；来源：https://arxiv.org/html/2509.22167
- 引用者：partial / Xie Chen / — / —

> We use the F5-TTS [ 9 ] as the baseline and adopt its training setup.

#### F034 · 数据/资源复用 · 高置信

- 施引论文：UltraEdit: Text-Guided Editing with Adaptive Coupling（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Generalization to other models, modalities, and tasks.；来源：https://arxiv.org/html/2611.35262
- 引用者：partial / Lin Zhao / — / —

> On the audio and speech generators TangoFlux [ 17 ] and F5-TTS [ 9 ] , we test whether the attention region matters by comparing with the same code run with an empty region ( μ ≡ 0 \mu\equiv 0 ): tempo and rhythm edits pass on 10/14 runs against 2/14, and word edits on 43/44 against 19/44.

#### F035 · 数据/资源复用 · 高置信

- 施引论文：Synthetic Audio Generation Framework for Air Traffic Control Speech Recognition（2026，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.2 Synthetic data generation；来源：https://arxiv.org/html/2606.21340
- 引用者：partial / Emmanuel Vincent / — / —

> For this, we chose the F5-TTS model [ 27 ] which is a flow-matching diffusion Transformer.

#### F036 · 数据/资源复用 · 高置信

- 施引论文：Improving Contextual Biasing in Chinese ASR via Multimodal Large Language Models（2026，IEEE Access）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：仅 S2 上下文
- 引用位置：—；来源：paywalled
- 引用者：partial / J. Jang / — / —

> For TTS model selection, we adopt the F5-TTS model [53].

#### F037 · 数据/资源复用 · 高置信

- 施引论文：Improved Intelligibility of Dysarthric Speech using Conditional Flow Matching（2025，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Data Generation；来源：https://arxiv.org/html/2506.16127
- 引用者：partial / S. Umesh / — / —

> For data generation, we employ the F5-TTS [ 1 ] architecture, a Diffusion Transformer-based model trained using the flow-matching technique. Unlike traditional TTS models, F5-TTS eliminates the need for a complex alignment mechanism, such as a duration predictor.

#### F038 · 方法采用 · 高置信

- 施引论文：DeepDubber-V1: Towards High Quality and Dialogue, Narration, Monologue Adaptive Movie Dubbing Via Multi-Modal Chain-of-Thoughts Reasoning Guidance（2025，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.3.1 Speech Generation Foundation Pre-Training；来源：https://arxiv.org/html/2503.23660
- 引用者：partial / Xinhan Di / — / —

> We adopt the same architecture as F5-TTS [ 9 ] , which employs a diffusion transformer (DiT) as the backbone.

#### F039 · 方法采用 · 高置信

- 施引论文：NormToken: Speaker- and Duration-Normalized Semantic Speech Tokens via Iterative S2U-T2U Refinement（2026）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.3 Token-Conditioned Speech Synthesis；来源：https://arxiv.org/html/2608.16235
- 引用者：partial / Lin-Qi Song / — / —

> We adopt the CA-F5-TTS de-tokenizer used in Speech-Omni-Lite [ 26 , 6 ] .

#### F040 · 方法采用 · 高置信

- 施引论文：MM-MovieDubber: Towards Multi-Modal Learning for Multi-Modal Movie Dubbing（2025，Interspeech）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.3.1 Stage 2.1: Speech Generation Foundation Pre-Training；来源：https://arxiv.org/html/2505.16279
- 引用者：partial / Xinhan Di / — / —

> We use the same architecture as F5-TTS [ 16 ] , which employs a diffusion transformer (DiT) as the backbone and is trained to output a vector field v τ v_{\tau} with the conditional flow-matching objective ℒ C ​ F ​ M \mathcal{L}_{CFM} [ 17 ] .

#### F041 · 数据/资源复用 · 高置信

- 施引论文：Fish Audio Drama 3 Technical Report（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：5.3.1 Cloning from Multiple References；来源：https://arxiv.org/html/2610.18010
- 引用者：partial / Xiang-Yu Zhang / — / —

> No public benchmark reports multi-reference cloning, so we extend the LibriSpeech-PC ( Meister et al., 2023 ) test-clean list of F5-TTS ( Chen et al., 2025 ) , 1,127 sentences from 39 speakers, with two more clips of each target speaker that never include the target sentence.

#### F042 · 数据/资源复用 · 高置信

- 施引论文：DiTReducio: A Training-Free Acceleration for DiT-Based TTS via Progressive Calibration（2025，Annual Meeting of the Association for Computational Linguistics）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Model；来源：https://arxiv.org/html/2509.09748
- 引用者：partial / Zhou Zhao / — / —

> We evaluate DiTReducio on F5-TTS Chen et al. (2024b) and MegaTTS 3 Jiang et al. (2025) , both of which employ DiT for conditional flow matching.

#### F043 · 方法采用 · 高置信

- 施引论文：Habibi: Laying the Open-Source Foundation of Unified-Dialectal Arabic Speech Synthesis（2026，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.4. Linguistically-Informed Curriculum Learning；来源：https://arxiv.org/html/2601.13802
- 引用者：partial / Xie Chen / — / —

> In the first stage, we initialize from F5-TTS ( Chen et al., 2025b ) , pre-trained on approximately 95K hours of Chinese and English data (§ 3.1 ).

#### F047 · 数据/资源复用 · 高置信

- 施引论文：Data Augmentation for Spoken Grammatical Error Correction（2025，Slate）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.3 TTS module；来源：https://arxiv.org/html/2507.19374
- 引用者：partial / K. Knill / — / —

> Our chosen TTS is a pretrained F5-TTS model [ 20 ] , a flow-matching non-autoregressive TTS system based on Diffusion Transformer [ 21 ] . Trained on a 100 ​ K 100K hours multilingual dataset, F5-TTS demonstrates natural and expressive zero-shot capabilities and offers faster inference compared to other diffusion-based models.

#### F048 · 数据/资源复用 · 高置信

- 施引论文：Learning task-specific subspaces via interventional post-training of speech foundation models（2026，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3 Synthetic Interventional Dataset；来源：https://arxiv.org/html/2606.17967
- 引用者：partial / J. Barker / — / —

> To obtain interventional data over these variables, we synthesise speech using a zero-shot tts model, F5-TTS [ 24 ] .

#### F049 · 方法扩展 · 高置信

- 施引论文：Dialospeech: Dual-Speaker Dialogue Generation with LLM and Flow Matching（2025，Asia-Pacific Signal and Information Processing Association Annual Summit and Conference）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.3.1 Conditional Flow Matching；来源：https://arxiv.org/html/2510.08373
- 引用者：partial / Lei Xie / — / —

> Our reconstruction module uses a CFM framework built upon an F5-TTS [ 20 ] architecture.

#### F052 · 数据/资源复用 · 高置信

- 施引论文：Time-Layer Adaptive Alignment for Speaker Similarity in Flow-Matching Based Zero-Shot TTS（2025）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.3 Performance on different model structures；来源：https://arxiv.org/html/2511.09995
- 引用者：partial / Kai Yu / — / —

> To evaluate the structural generalization of TLA-SA, we conduct experiments on both LM-based (e.g., CosyVoice [ 3 ] ) and LM-free (e.g., F5-TTS [ 7 ] ) FM-based TTS decoders.

#### F054 · 数据/资源复用 · 高置信

- 施引论文：Toward Human-Aligned Judgement of Speech Emotion Similarity（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.2 Data Construction；来源：https://arxiv.org/html/2609.32504
- 引用者：partial / Hung-Yi Lee / — / —

> We generate TTS candidates using CosyVoice 3 [ 8 ] , Step-Audio-EditX [ 26 ] , F5-TTS [ 6 ] , and IndexTTS2 [ 29 ] , and VC candidates using AdaptVC [ 14 ] , EZ-VC [ 13 ] , Vevo2 [ 28 ] , and FreeVC [ 15 ] . The TTS systems include autoregressive and non-autoregressive models, while the VC systems include VITS-based and flow-matching architectures.

#### F058 · 数据/资源复用 · 高置信

- 施引论文：Local Diagnostics of Continuous Normalizing Flow for Out-of-Distribution Detection（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.2.1 Experimental Settings；来源：https://arxiv.org/html/2606.00684
- 引用者：partial / Giampiero Salvi / — / —

> We use a publicly available pretrained model for TTS called F5-TTS [ 6 ] . This is a CNF-based model trained with flow-matching with optimal-transport path on roughly 100,000 hours of diverse speech data (details in Appendix A ).

#### F059 · 方法采用 · 高置信

- 施引论文：JoyVoice: Long-Context Conditioning for Anthropomorphic Multi-Speaker Conversational Synthesis（2025，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.2 Model Configuration；来源：https://arxiv.org/html/2512.19090
- 引用者：partial / Xin Wang / — / —

> For the Flow Matching component, we employ the Diffusion Transformer (DiT) architecture from F5-TTS [ 3 ] , comprising approximately 300 million parameters.

#### F060 · 数据/资源复用 · 高置信

- 施引论文：Flow2GAN: Hybrid Flow Matching and GAN with Multi-Resolution Network for Few-step High-Fidelity Audio Generation（2025，International Conference on Learning Representations）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：5.1 Experimental Setup；来源：https://arxiv.org/html/2512.23278
- 引用者：partial / D. Povey / — / —

> To evaluate Flow2GAN as a vocoder in Mel-based TTS systems, we combine it with F5-TTS Base ( Chen et al., 2025 ) , a recent zero-shot TTS model, and compare against various state-of-the-art vocoders. Note that F5-TTS provides two official checkpoints corresponding to librosa and torchaudio mel-spectrogram implementations 2 2 2 https://github.com/SWivid/F5-TTS .

#### F061 · 数据/资源复用 · 高置信

- 施引论文：Beyond Utterance-Level Speaker Similarity: Perception-Aligned Segmental Evaluation of Accent in Speech Generation（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.1 Subjective Listening Tests；来源：https://arxiv.org/html/2610.37912
- 引用者：partial / Korin Richmond / — / —

> For synthesis, we select two representative SOTAZS-TTSsystems: MaskGCT [ 20 ] and F5-TTS [ 3 ] , representing two-stage and one-stage acoustic modelling, respectively.

#### F062 · 方法采用 · 中置信

- 施引论文：Adaptive Elderly Health Management via Joint Optimization of Voice Cloning and Domain-Specific Large Language Models（2025，Proceedings of the 2025 International Conference on Health Informatization and Data Analytics）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：仅 S2 上下文
- 引用位置：—；来源：paywalled
- 引用者：partial / Chen Xu / — / —

> After a comprehensive assessment, we select two open-source voice cloning tools: Fish-Speech [8] and F5-TTS [9], and conduct a systematic analysis of them in Table 1.

#### F064 · 数据/资源复用 · 高置信

- 施引论文：TTS-Q: Speaker-Aware Post-Training Quantization of Text-to-Speech Diffusion Transformers（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Models and data.；来源：https://arxiv.org/html/2610.12474
- 引用者：partial / Lin Chen / — / —

> We evaluate LongCat-AudioDiT-1B and -3.5B ( Xin et al., 2026 ) , which generate waveform latents, and F5-TTS ( Chen et al., 2025b ) , which generates mel-spectrograms.

#### F065 · 方法采用 · 中置信

- 施引论文：Zero-Shot TTS with Enhanced Audio Prompts: BSC Submission for the 2026 WildSpoof Challenge TTS Track（2026，IEEE International Conference on Acoustics, Speech, and Signal Processing）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：1 Introduction；来源：https://arxiv.org/html/2602.05770
- 引用者：partial / C. España-Bonet / — / —

> To address these challenges, our approach combines: (1) speech enhancement to improve training data quality, (2) non-autoregressive architectures (F5-TTS [ 1 ] and StyleTTS2 [ 9 ] ) with flexible duration modeling, and (3) systematic analysis of inference parameters (prompt quality and length) to maximize audio quality and intelligibility.

#### F066 · 数据/资源复用 · 中置信

- 施引论文：ZipL-Dialog: Memory-Efficient Long-Form Spoken Dialog Synthesis via Latent Flow Matching（2026，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.7 Ablation Study: Latent Types, Auxiliary Loss, and Downsampling；来源：https://arxiv.org/html/2607.12496
- 引用者：partial / N. Kim / — / —

> For a single-speaker zero-shot TTS evaluation, we follow the F5-TTS protocol [ 22 ] and report WER, SIM-o, and UTMOS on the LibriSpeech-PC test-clean set [ 23 ] .

#### F068 · 数据/资源复用 · 高置信

- 施引论文：Few-Shot Speech Deepfake Detection Adaptation with Gaussian Processes（2025，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Datasets Generation；来源：https://arxiv.org/html/2505.23619
- 引用者：partial / Ethan Fetaya / — / —

> We used: (i) yourTTS [ 3 ] , (ii) Whisper-Speech [ 29 ] , (iii) Vall-e-x [ 30 ] , (iv) F5-TTS [ 4 ] , and (v) 11Labs.

#### F071 · 方法采用 · 高置信

- 施引论文：The State Of TTS: A Case Study with Human Fooling Rates（2025，Interspeech）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：3 Evaluation of State-of-the-Art TTS；来源：https://arxiv.org/html/2508.04179
- 引用者：partial / Mitesh M. Khapra / — / —

> Based on these criteria, we select the following open-source models: StyleTTS2 [ 8 ] , XTTS [ 9 ] , GPT-SoVITS [ 10 ] , F5-TTS [ 11 ] , and VoiceCraft [ 12 ] .

#### F072 · 数据/资源复用 · 高置信

- 施引论文：Probabilistic Verification of Voice Anti-Spoofing Models（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.2 Parametric transformations and speech generation models；来源：https://arxiv.org/html/2603.10713
- 引用者：partial / O. Rogov / — / —

> To evaluate the efficiency of the method against TTS and VC methods, we generated data using the following open-source generative models: Vosk 1 1 1 https://pypi.org/project/vosk-tts , Silero 2 2 2 https://pypi.org/project/silero-tts , Coqui XTTS-v2 3 3 3 https://huggingface.co/coqui/XTTS-v2 [ 1 ] , f5-TTS [ 52 ] , CosyVoice 4 4 4 https://github.com/FunAudioLLM/CosyVoice , and proprietary models of ElevenLabs 5 5 5 https://elevenlabs.io and Finevoice 6 6 6 https://finevoice.ai .

#### F073 · 数据/资源复用 · 高置信

- 施引论文：TwinShift: Benchmarking Audio Deepfake Detection across Synthesizer and Speaker Shifts（2025，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.1 Experimental Setup；来源：https://arxiv.org/html/2510.23096
- 引用者：partial / H. Cho / — / —

> Axis 1 (Synthesis model): We select 2 different synthesis models when generating the spoof dataset: HierSpeech++ [ 20 ] and F5-TTS [ 21 ] . These models reflect fundamentally different paradigms, with HierSpeech++ based on hierarchical latent factorization [ 22 ] and F5-TTS on flow-matching transport [ 23 ] .

#### F078 · 方法采用 · 高置信

- 施引论文：A Scalable Pipeline for Enabling Non-Verbal Speech Generation and Understanding（2025，IEEE International Conference on Multimedia and Expo）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：Implementation Details；来源：https://arxiv.org/html/2508.05385
- 引用者：partial / Zhi-Yong Wu / — / —

> In the non-verbal speech generation task, we use F5-TTS ( Chen et al. 2024 ) as the base model. It is a fully non-autoregressive speech synthesis model that adopts a flow-matching method combined with a transformer architecture.

#### F081 · 数据/资源复用 · 高置信

- 施引论文：MovieBench: A Hierarchical Movie Level Dataset for Long Video Generation（2024，Computer Vision and Pattern Recognition）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：7.2 Baseline and Analysis；来源：https://arxiv.org/html/2411.15262
- 引用者：partial / M. Shou / — / —

> The four audio customization methods—YourTTS [ 9 ] , xTTS [ 10 ] , VALL-E-X [ 70 ] , and F5-TTS [ 13 ] were used in MovieBench for evaluation. We performed direct zero-shot testing without any additional training, with F5-TTS achieving the best performance, as shown in Table 7 .

#### F082 · 方法采用 · 高置信

- 施引论文：LIUM Submission for IWSLT 2026 Low-resource Speech Translation Track（2026，International Workshop on Spoken Language Translation）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：0.9. Hallucinations in ˆTs or ˆTt are detected us-；来源：https://aclanthology.org/2026.iwslt-1.15.pdf
- 引用者：partial / Marie Tahon / — / —

> 5 TTS+MT pipeline We fine-tuned three mono-speaker Central Kurdish TTS systems based on F5-TTS (Chen et al., 2025), one for each dataset: audiobook-M (10h51min, 6044 utterances), audiobook-F (10h54min, 5572 utterances), and studio-M (13h35min, 6055 utter- ances).

#### F083 · 数据/资源复用 · 高置信

- 施引论文：Scoring L2 Pronunciation Without Synthesis: Counterfactual Velocity Contrast in Frozen Flow-Matching TTS（2026）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3 Experimental Setup；来源：https://arxiv.org/html/2611.29985
- 引用者：partial / Ze-Han Liu / — / —

> Four frozen models are tested with M = 8 M{=}8 and fixed seeds: F5-TTS v1 and v0 (336M, DiT, 100k h Emilia [ 15 , 21 ] ) and E2-TTS (336M [ 14 ] ) on t ∈ [ 0.05 , 0.14 ] t\in[0.05,0.14] , and ZipVoice trained on 585 h LibriTTS only (123M [ 16 , 22 ] ) on the mapped window.

#### F084 · 数据/资源复用 · 高置信

- 施引论文：MADBench: A Benchmark for Modality-Aware Audio Deepfake Detection（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Speech synthesis.；来源：https://arxiv.org/html/2608.09593
- 引用者：partial / Ting Dang / — / —

> F5-TTS ( Chen et al. 2025 ) and IndexTTS2 ( Zhou et al. 2026 ) are used for this branch.

#### F086 · 方法扩展 · 高置信

- 施引论文：DEFINE: Exemplar-Guided Accent Control for Zero-Shot TTS（2026，arXiv.org）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Backbone and accent injection；来源：https://arxiv.org/html/2609.32777
- 引用者：partial / Dorien Herremans / — / —

> We build on F5-TTS [ 4 ] (Figure 1 ), a non-autoregressive text-to-speech model trained with conditional flow matching [ 16 ] on mel spectrograms.

#### F087 · 数据/资源复用 · 高置信

- 施引论文：SNAP: Speaker Nulling for Artifact Projection in Speech Deepfake Detection（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.4 Robustness in Unseen TTS Scenarios；来源：https://ar5iv.labs.arxiv.org/html/2603.20686
- 引用者：partial / Cheonbok Park / — / —

> By using original audio as prompts and identical transcripts for CosyVoice2 (Du et al., 2024 ) and F5-TTS (Chen et al., 2024 ) , we generate synthetic data preserving speaker and linguistic content.

#### F088 · 数据/资源复用 · 高置信

- 施引论文：VoXtream2: Full-stream TTS with dynamic speaking rate control（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.4 Evaluation；来源：https://arxiv.org/html/2603.13518
- 引用者：partial / G. Skantze / — / —

> The first is the LibriSpeech-PC [ 58 ] test-clean subset, where we follow the cross-sentence protocol introduced in F5-TTS [ 27 ] .

#### F091 · 方法扩展 · 高置信

- 施引论文：Erasing Your Voice Before It's Heard: Training-free Speaker Unlearning for Zero-shot Text-to-Speech（2026，IEEE International Conference on Acoustics, Speech, and Signal Processing）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：2.1 Motivation and problem formulation；来源：https://arxiv.org/html/2601.20481
- 引用者：partial / Jiyoung Lee / — / —

> Given a TTS model G ⁡ ( x , u ) G(x,u) that generates speech from text x x conditioned on a reference utterance u u , our objective is to control the generated speech based on whether u u belongs to 𝒪 \mathcal{O} . Our TruS is built upon the recent fabulous TTS model, F5-TTS [ 6 ] .

#### F092 · 方法采用 · 高置信

- 施引论文：DMOSpeech 2: Reinforcement Learning for Duration Prediction in Metric-Optimized Speech Synthesis（2025，AAAI Conference on Artificial Intelligence）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.1 Experimental Setup；来源：https://arxiv.org/html/2507.14988
- 引用者：partial / N. Mesgarani / — / —

> Training For our teacher model, we adopt F5-TTS [ 27 ] with approximately 300M parameters, trained for 2M steps on the Emilia dataset. We maintain the same hyperparameter configuration as in the original F5-TTS, with a batch size of 307,200 audio frames (0.91 hours), using the AdamW optimizer [ 47 ] with a peak learning rate of 7.5e-5, linear warmup for 20K updates, and linear decay afterwards.

#### F093 · 方法扩展 · 高置信

- 施引论文：Region-Aware Masking for Accent-Robust Cross-Lingual Text-to-Speech（2026）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：1 Introduction；来源：https://arxiv.org/html/2610.07524
- 引用者：partial / Ying-Hong Lan / — / —

> Building on F5-TTS [ 10 ] , we construct pseudo-bilingual examples by concatenating utterances from two distinct languages, optionally guided by speaker-embedding similarity.

#### F095 · 数据/资源复用 · 高置信

- 施引论文：ReaFlow-TTS: Realization-Conditioned Flow Matching for High-Quality and Controllable Speech Synthesis（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.1.1 Datasets.；来源：https://arxiv.org/html/2609.28906
- 引用者：partial / Chang-Sheng Ma / — / —

> Synthesis quality was evaluated on 1,127 same-speaker, cross-sentence pairs from F5-TTS [ 1 ] (LibriSpeech-PC test-clean [ 14 ] ).

#### F096 · 方法采用 · 高置信

- 施引论文：Scaling phoneme-based TTS augmentation for ASR: A unified pipeline and controlled study（2026，arXiv.org）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：仅 S2 上下文
- 引用位置：—；来源：Crossref-only
- 引用者：partial / Wei Liang / — / —

> We train a shared phoneme-based TTS model from scratch with the F5-TTS architecture [2] on naturally recorded Arabic, French, Italian, and Portuguese speech.

#### F097 · 方法采用 · 高置信

- 施引论文：ReStyle-TTS: Relative and Continuous Style Control for Zero-Shot Speech Synthesis（2026，Annual Meeting of the Association for Computational Linguistics）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：4.1 Experimental Setup；来源：https://arxiv.org/html/2601.03632
- 引用者：partial / Xie Chen / — / —

> Instead of training the TTS model from scratch, we fine-tune the well-known F5-TTS ( Chen et al., 2024a ) .

#### F100 · 数据/资源复用 · 高置信

- 施引论文：SV++’s Vietnamese Spoofing-Aware Speaker Verification Systems for VLSP 2025
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：仅 S2 上下文
- 引用位置：—；来源：—
- 引用者：partial / Khanh / — / —

> For TTS augmentation, we utilized the pre-trained F5-TTS-Vietnamese-100h model [15], released on Hugging Face.

#### F101 · 数据/资源复用 · 高置信

- 施引论文：On the Distillation Loss Functions of Speech VAE for Unified Reconstruction, Understanding, and Generation（2026，arXiv.org）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3 Experimental Setup；来源：https://arxiv.org/html/2604.12383
- 引用者：partial / Yan-Min Qian / — / —

> A small F5-TTS [ 15 ] model is trained on LibriTTS [ 28 ] with a per-GPU batch size of 6400 over 8 GPUs and a learning rate of 10 − 4 10^{-4} (For Encodec, gradient explosion would occur under the same learning rate, so we train F5-TTS under this representation with a learning rate of 10 − 5 10^{-5} .).

#### F103 · 数据/资源复用 · 高置信

- 施引论文：Towards Emotionally Consistent Text-Based Speech Editing: Introducing EmoCorrector and The ECD-TSE Dataset（2025，Interspeech）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：2 Dataset: ECD-TSE；来源：https://arxiv.org/html/2505.20341
- 引用者：partial / Hai-Zhou Li / — / —

> Emotional Speech Generation: For emotional speech generation, we utilize three advanced expressive TTS systems, that are Microsoft Azure [ 16 ] , CosyVoice2 [ 17 ] , and F5-TTS [ 18 ] , as the synthesizer.

#### F104 · 数据/资源复用 · 高置信

- 施引论文：Listening Between the Frames: Bridging Temporal Gaps in Large Audio-Language Models（2025，AAAI Conference on Artificial Intelligence）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：Timeline Speech Summarization.；来源：https://arxiv.org/html/2511.11039
- 引用者：partial / Xiang-Dong Wang / — / —

> We utilize F5-TTS ( Chen et al. 2024 ) to synthesize speech from CNN/DailyMail summarization ( Nallapati et al. 2016 ) , with 43018 samples.

#### F105 · 数据/资源复用 · 高置信

- 施引论文：ILT-Iterative LoRA Training through Focus-Feedback-Fix for Multilingual Speech Recognition（2025，Workshop on Multilingual Conversational Speech Language Model (MLC-SLM)）
- 判定：数据/资源复用（dataset_or_resource_reuse）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.2.2 Audio Augmentation Strategy；来源：https://arxiv.org/html/2507.08477
- 引用者：partial / Qing Zhao / — / —

> For English dialects, F5-TTS [ 26 ] and Spark-TTS [ 27 ] are employed to synthesize additional training samples.

#### F106 · 方法扩展 · 高置信

- 施引论文：X-Voice: Enabling Everyone to Speak 30 Languages via Zero-Shot Cross-Lingual Voice Cloning（2026，arXiv.org）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：3.1 Preliminaries: Flow-matching based DiT；来源：https://arxiv.org/html/2605.05611
- 引用者：partial / Xie Chen / — / —

> X-Voice is built upon F5-TTS ( Chen et al., 2025b ) , a Flow Matching model using Diffusion Transformer (DiT) ( Peebles and Xie, 2023 ) architecture, trained on the text-guided speech-infilling task.

#### 其余证据（34 条）

| ID | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|
| F005 | Computational Narrative Understanding for Expressive Text-to-Speech | 基线对比 / 中性 | 正文已定位 | We compare four recent open-source TTS systems: SparkTTS Wang et al. (2025) , F5-TTS Che… |
| F014 | MegaTTS 3: Sparse Alignment Enhanced Latent Diffusion Transformer for Zero-Shot Speech Synthesis | 基线对比 / 中性 | 正文已定位 | We compare the zero-shot speech synthesis performance of MegaTTS 3 with 11 strong baseli… |
| F017 | Cross-Lingual F5-TTS: Towards Language-Agnostic Voice Cloning and Speech Synthesis | 基线对比 / 中性 | 正文已定位 | Our baseline is open-sourced F5-TTS-Base [ 9 ] , which employs a diffusion transformer (… |
| F019 | What Makes a Good Audio Prompt for Zero-Shot TTS? Learning Prompt Selection from Synthesis Outcomes | 基线对比 / 中性 | 正文已定位 | We use four open zero-shot TTS models from three families with their default inference s… |
| F020 | Best-of-N TTS Evaluation is Confounded by ASR Family Alignment | 基线对比 / 中性 | 正文已定位 | We use the publicly released F5-TTS base model ( Chen et al., 2025 ) with its default in… |
| F023 | CineBrain: A Large-Scale Multi-Modal Brain Dataset During Naturalistic Audiovisual Narrative Processing | 背景提及 / 中性 | 正文已定位 | Consequently, DiT has been effectively applied across multiple modalities, including tex… |
| F030 | Zero-Shot Lombard Speech Synthesis with Controllable Style Embeddings | 基线对比 / 中性 | 正文已定位 | We adopt F5-TTS [ 7 ] as the baseline for controllable Lombard speech synthesis due to i… |
| F031 | Hi-Reco: High-Fidelity Real-Time Conversational Digital Humans | 基线对比 / 中性 | 正文已定位 | We compared our model against CosyVoice [ 4 ] and F5-TTS [ 3 ] , using both objective an… |
| F044 | Beyond Sentence-level Labels: Integrating Conversational Context and Personal Experience for Natural Emotional Expression | 背景提及 / 中性 | 仅 S2 上下文 | Following the evaluation protocol of F5-TTS (Chen et al., 2025), we employ traditional o… |
| F045 | DELTA-TTS: Adapting Autoregressive Model into Diffusion Language Model for Text-to-Speech | 基线对比 / 中性 | 正文已定位 | For LibriSpeech-PC Subset B, baseline numbers are taken from F5-TTS [ 7 ] and DiTAR [ 23… |
| F046 | FC-TTS: Style and Timbre Control in Zero-Shot Text-to-Speech with Disentangled Speech Representations | 基线对比 / 中性 | 正文已定位 | Specifically, we include NaturalSpeech 3 ( 13 ) , which represents one of the strongest… |
| F050 | SCDF: A Speaker Characteristics DeepFake Speech Dataset for Bias Analysis | 基线对比 / 中性 | 正文已定位 | We employed two TTS models (XTTSv2 [ 6 ] , F5-TTS [ 7 ] ) and two VC models (Open Voice… |
| F051 | Certas Palavras: A 1980s-90s Brazilian Radio Corpus to Test TTS Models in Noisy Multi-Speaker Dialogues | 背景提及 / 中性 | 仅 S2 上下文 | F5-TTS implements a non-autoregressive TTS system via Conditional Flow Matching with Opt… |
| F053 | MM-Sonate: Multimodal Controllable Audio-Video Generation with Zero-Shot Voice Cloning | 基线对比 / 中性 | 正文已定位 | For TTS task, we compare against MaskGCT Wang et al. (2024b) , E2-TTS Eskimez et al. (20… |
| F055 | Multi-Backbone Self-Supervised Ensembles for Audio Deepfake Detection and a Cross-Track Analysis of Generation-Detection Asymmetry | 基线对比 / 中性 | 正文已定位 | We selected four text-to-speech systems — GLM-TTS, F5-TTS v1 Chen et al. (2024) , XTTS v… |
| F056 | SafeSpeech: Robust and Universal Voice Protection Against Malicious Speech Synthesis | 基线对比 / 中性 | 正文已定位 | In this section, we utilize five advanced SOTA TTS models, i.e., TorToise-TTS [ 7 ] , XT… |
| F057 | Ovi: Twin Backbone Cross-Modal Fusion for Audio-Video Generation | 基线对比 / 中性 | 正文已定位 | For text-to-speech (TTS), we evaluate against Fish Speech ( Liao et al., 2024 ) and F5-T… |
| F063 | SyncSpeech: Low-Latency and Efficient Dual-Stream Text-to-Speech based on Temporal Masked Transformer | 基线对比 / 中性 | 仅 S2 上下文 | Additionally, we compared the open-sourced TTS model MaskGCT (Wang et al., 2024), F5-TTS… |
| F067 | Spoken question answering for visual queries | 基线对比 / 中性 | 正文已定位 | First, we use two different high-quality zero-shot TTS systems: StyleTTS2 [ 5 ] and F5-T… |
| F069 | Streaming Sequence-to-Sequence Learning with Delayed Streams Modeling | 基线对比 / 中性 | 正文已定位 | We provide the results in Tables 7 and 8 , with comparisons to F5-TTS ( Chen et al., 202… |
| F070 | Tacit-TTS: From Autoregressive Decoding to Masked Prediction for Efficient Transcript-Free Voice Cloning | 基线对比 / 中性 | 正文已定位 | We compare against the open zero-shot systems evaluated by IndexTTS2—CosyVoice2 ( Du et… |
| F074 | PilotTTS: A Disciplined Modular Recipe for Competitive Speech Synthesis | 基线对比 / 中性 | 正文已定位 | In total, we compare against eight systems spanning diverse architectures and training s… |
| F075 | Speech Quality-Based Localization of Low-Quality Speech and Text-to-Speech Synthesis Artefacts | 基线对比 / 中性 | 正文已定位 | We choose two state-of-the-art systems that showed to produce very human-like sounding s… |
| F076 | MRSAudio: A Large-Scale Multimodal Recorded Spatial Audio Dataset with Refined Annotations | 基线对比 / 中性 | 正文已定位 | Additionally, we compare with cascaded pipelines that combine monaural TTS models (CosyV… |
| F077 | FlexSpeech: Towards Stable, Controllable and Expressive Text-to-Speech | 背景提及 / 中性 | 正文已定位 | To achieve better decoupling and controllability, we employ reference speaker embedding… |
| F079 | TTS-CtrlNet: Time varying emotion aligned text-to-speech generation with ControlNet | 基线对比 / 中性 | 正文已定位 | We compare TTS-CtrlNet with flow-matching based zero-shot TTS models: VoiceBox [ 3 ] , E… |
| F080 | When Text-to-Speech Speaks in Your Voice: A Study on Public Perception | 基线对比 / 中性 | 仅 S2 上下文 | Based on the benchmarks, we chose three models trained on the same multilingual, diverse… |
| F085 | SARA: A Dual-Stream VAE for High-Fidelity Speech Generation via Integrating Semantic and Acoustic Representations | 未判定 / 未判定 | 正文已定位 | • Downstream Zero-Shot TTS : We assess the zero-shot synthesis performance on the LibriS… |
| F089 | Nord-Parl-TTS: Finnish and Swedish TTS Dataset from Parliament Speech | 基线对比 / 中性 | 正文已定位 | To validate the effectiveness of our Nord-Parl-TTS , we train two non-autoregressive (NA… |
| F090 | CAST-TTS: A Simple Cross-Attention Framework for Unified Timbre Control in TTS | 基线对比 / 中性 | 正文已定位 | For the speech-prompted synthesis task, we benchmark our CAST-TTS against several leadin… |
| F094 | OmniVoice: Towards Omnilingual Zero-Shot Text-to-Speech with Diffusion Language Models | 基线对比 / 中性 | 正文已定位 | OmniVoice-Emilia surpasses all NAR baselines (F5-TTS [ 14 ] , ZipVoice [ 16 ] , MaskGCT… |
| F098 | InstructAudio: Unified speech and music generation with natural language instruction | 基线对比 / 中性 | 正文已定位 | For TTS, we benchmark fundamental capabilities against MaskGCT [ 31 ] , E2-TTS [ 10 ] ,… |
| F099 | VISAGENT: An Agent-Based End-to-End Voice Interaction System | 基线对比 / 中性 | 正文已定位 | Speech synthesis quality is evaluated on SEEDTTS test-zh by comparing the VISAGENT synth… |
| F102 | Phir Hera Fairy: An English Fairytaler is a Strong Faker of Fluent Speech in Low-Resource Indian Languages | 背景提及 / 中性 | 正文已定位 | For instance, the F5-TTS [ 10 ] model has been trained on 100K hours of speech data, req… |

### very-deep-CNN · Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition

核查 8 篇，finding 证据 0 条：正向 0 条、其余 0 条；正文定位 0 条。本代表作另有 3 条覆盖层证据，见 §5。

### LGESQL · LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations

核查 14 篇，finding 证据 12 条：正向 2 条、其余 10 条；正文定位 9 条。本代表作另有 2 条覆盖层证据，见 §5。

#### 正向证据（2 条）

#### F107 · 方法扩展 · 高置信

- 施引论文：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL Parsing（2022，Conference on Empirical Methods in Natural Language Processing）
- 判定：方法扩展（method_extension）｜极性：正向｜正文状态：正文已定位
- 引用位置：5.2 Model Comparison on Downstream Tasks；来源：https://arxiv.org/html/2210.11888
- 引用者：partial / Yong-Bin Li / — / —

> In the experiments, we choose LGESQL Cao et al. (2021) as our base model given its superior performance. Since LGESQL is originally developed for single-turn setting, we extend LGESQL to context-dependent setting by taking as input the concatenation of historical and current utterances.

#### F110 · 方法采用 · 高置信

- 施引论文：TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with Linking Information（2024，International Conference on Language Resources and Evaluation）
- 判定：方法采用（method_adoption）｜极性：正向｜正文状态：正文已定位
- 引用位置：Implementation Details；来源：http://www.lrec-conf.org/proceedings/lrec-coling-2024/pdf/2024.main-1.1451.pdf
- 引用者：partial / Min Yang / — / —

> In the downstream phase, we choose the LGESQL (Cao et al., 2021) as the downstream 16691 Model SParC CoSQL QM(%) IM(%) QM(%) IM(%) Previous Parsing Systems.

#### 其余证据（10 条）

| ID | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|
| F108 | Assessing the utility of text-to-SQL approaches for satisfying software developer information needs | 基线对比 / 中性 | 正文已定位 | Eventually, we selected the following five approaches for comparative evaluation: SQLNet… |
| F109 | G³R: A Graph-Guided Generate-and-Rerank Framework for Complex and Cross-domain Text-to-SQL Generation | 基线对比 / 中性 | 仅 S2 上下文 | Regarding baseline models, LGESQL achieves the best performance and our proposed G3R cle… |
| F111 | SIGMA: A Dataset for Text-to-Code Semantic Parsing with Statistical Analysis | 基线对比 / 中性 | 正文已定位 | To evaluate the quality and diversity of this dataset, we conducted experiments using th… |
| F112 | Proton: Probing Schema Linking Information from Pre-trained Language Models for Text-to-SQL Parsing | 基线对比 / 中性 | 正文已定位 | However, previous methods with PLMs still fail to capture these reference linking ( Lei… |
| F113 | xDBTagger: explainable natural language interface to databases using keyword mappings and schema graph | 未判定 / 未判定 | 正文未引用 | （not_cited：目标文献未被正文引用） |
| F114 | SeSQL: Yet Another Large-scale Session-level Chinese Text-to-SQL Dataset | 基线对比 / 中性 | 正文已定位 | In the context-independent setting, we use a widely-used approach RATSQL Wang et al. (20… |
| F115 | Few-shot Text-to-SQL Translation using Structure and Content Prompt Learning | 基线对比 / 中性 | 仅 S2 上下文 | 5 - - - LGESQL + ELECTRA-Large [3] 38. |
| F116 | FGCSQL: A Three-Stage Pipeline for Large Language Model-Driven Chinese Text-to-SQL | 基线对比 / 中性 | 正文已定位 | We compared our proposed method with the following methods: RAT-SQL [4], LGESQL [39], Fa… |
| F117 | CSS: A Large-scale Cross-schema Chinese Text-to-SQL Medical Dataset | 背景提及 / 中性 | 正文已定位 | Following Cao et al. (2021) , we raise a similar auxiliary task named syntactic role pre… |
| F118 | S^2SQL: Injecting Syntax to Question-Schema Interaction Graph Encoder for Text-to-SQL Parsers | 基线对比 / 中性 | 正文已定位 | • LGESQL Cao et al. (2021) a line graph enhanced Text-to-SQL model to mine the underlyin… |

## 5. estimation（覆盖层）

estimation 只用于覆盖/比例描述，不并入 finding 的正向结论。`n_h` 取 manifest 的层内选中数；located / unknown / positive 从 estimation 证据行现算。

| work | 层 | n_h | located | unknown | positive | E 编号 |
|---|---|---|---|---|---|---|
| F5-TTS | coverage | 1 | 1 | 0 | 0 | C001 |
| F5-TTS | random | 1 | 1 | 0 | 0 | C002 |
| very-deep-CNN | coverage | 8 | 2 | 6 | 0 | C004, C006, C008 |
| LGESQL | coverage | 1 | 1 | 0 | 0 | C011 |
| LGESQL | random | 1 | 1 | 0 | 0 | C012 |

estimation 证据行 7 条；located 6 条，positive 0 条。unknown 含未定位全文与 unclear/off_topic。

#### estimation 证据明细（仅作覆盖）

| ID | 代表作 | 层 | 施引论文 | 判定 | 正文状态 | 原句节选 |
|---|---|---|---|---|---|---|
| C001 | F5-TTS | coverage | VoiceCraft-X: Unifying Multilingual, Voice-Cloning Speech Synthesis and Speech Editing | 基线对比 / 中性 | 正文已定位 | For the English and Chinese Zero-shot TTS tasks, we compared our model with FireRedTTS (… |
| C002 | F5-TTS | random | Traceable TTS: Toward Watermark-Free TTS with Strong Traceability | 背景提及 / 中性 | 正文已定位 | In recent years, the rapid development of Text-To-Speech (TTS) technology ( Tan et al.,… |
| C004 | very-deep-CNN | coverage | Linguistic Search Optimization for Deep Learning Based LVCSR | 背景提及 / 中性 | 正文已定位 | Recent advances in more potent neural networks enable stronger modeling effects in the c… |
| C006 | very-deep-CNN | coverage | Exploring sequence transformation in magnetic resonance imaging via deep learning using data from a single asymptomatic patient | 背景提及 / 中性 | 正文已定位 | These algorithms are of interest owing to their ability to carry out identification [16,… |
| C008 | very-deep-CNN | coverage | A Review on Deep Learning Architectures for Speech Recognition | 背景提及 / 中性 | 仅 S2 上下文 | Qian et al. (2016) proposed a very deep CNN model for noise robust speech recognition an… |
| C011 | LGESQL | coverage | A comprehensive evaluation of ChatGPT's zero-shot Text-to-SQL capability | 背景提及 / 中性 | 正文已定位 | On the classic Spider dataset Yu et al. (2018) , many classic works such as RatSQL Wang… |
| C012 | LGESQL | random | Self-Correcting Text-to-SQL Agent with Error Feedback: A Reproducible Closed-Loop Evaluation on Compact Executable SQLite Benchmarks | 背景提及 / 中性 | 正文已定位 | RAT-SQL, LGESQL, and related graph encoders improve schema linking by encoding database… |

## 6. 全文源

以下计数全部从 `fulltext_sources.json` 的 `citing_papers` 现算；每篇选中施引论文一行，状态与全文源互不混淆。

| 全文源 | 施引论文数 |
|---|---|
| arXiv | 107 |
| IOP | 1 |
| OA | 6 |
| Crossref-only | 6 |
| paywalled（出版社付费墙） | 7 |
| 其他/未知 | 3 |

citing_papers=130；located=113；positive=74；paywalled=7（publisher_paywall 源）；Crossref-only=6（Crossref 源）。arXiv、IOP、OA 为合法全文源；IEEE/ACM/T&F 等出版社付费墙只记 paywalled，不抓全文。

状态（互斥，来自同一文件）：located 113；context_only 11；not_cited 1；reference_only 0；paywalled 3；crossref_only 2；other 0。

| 代表作 | 最佳源 | 可用源 |
|---|---|---|
| `F5-TTS` | arXiv | arXiv |
| `very-deep-CNN` | paywalled | paywalled |
| `LGESQL` | arXiv | arXiv |

## 7. 失败与未知

| 类别 | 数量 | 证据编号 / work |
|---|---|---|
| not_cited | 1 | F113 |
| alias_fallback | 2 | F015, F074 |
| weak_context | 0 | — |
| marker_unverified | 4 | F015, F082, F108, F110 |
| paywalled（状态） | 3 | C003, C005, C007 |
| publisher_paywall（全文源） | 7 | F036, F062, F080, F115, C003, C005, C007 |
| frame_empty | 0 | — |
| context_only | 11 | F036, F044, F051, F062, F063, F080, F096, F100, F109, F115, C008 |
| needs_review | 12 | F030, F036, F044, F051, F062, F063, F080, F096, F100, F109, F115, C008 |

`paywalled`、`not_cited`、`context_only` 分开列：前者是全文覆盖问题，中者是正文未引用，后者只有 S2 context；三者都不算 positive。

## 8. 局限

- 全文源限制：IEEE Xplore / ACM DL / T&F 等出版社付费墙的登录全文不抓、不绕过；本次 paywalled 7 条（按全文源计）。
- 全文覆盖状态：located 113/130，context_only 11 条，not_cited 1 条，reference_only 0 条，Crossref-only 2 条，其他/未知 0 条。全文不可得首先是覆盖问题，不等于「没有引用」。
- LLM 标签不是 human gold：正向来自 LLM 逐条判定加确定性守卫，不是独立人工标注；高置信指 confidence=high 且不是规则回退。
- 样本量：selected 130 条，证据行 125 条（finding 118 + estimation 7）。finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。
- 别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 done，命中 0。候选 784 人，T1 0 / T2 0 / T3 0。T1/T2 本次 0 命中。通用词被黑名单挡住，社区昵称可能漏掉；roster 覆盖不足不等于没有高声誉引用。

### 共同作者补查 · 与原始名单分列

补查来源限 ISCA 名录、剑桥 Emmanuel 与 Stanford HAI 人员目录。荣誉按主页当前信息，不推断论文发表时的身份。

核实 1 篇团队采用或复用案例。逐条决策见 coauthor_decisions.jsonl，来源见 coauthor_review.json。

#### F047 · F5-TTS · Data Augmentation for Spoken Grammatical Error Correction

[施引正文](https://arxiv.org/html/2507.19374) · 2.3 TTS module · bib.bib20

> Our chosen TTS is a pretrained F5-TTS model [ 20 ] , a flow-matching non-autoregressive TTS system based on Diffusion Transformer [ 21 ] . Trained on a 100 ​ K 100K hours multilingual dataset, F5-TTS demonstrates natural and expressive zero-shot capabilities and offers faster inference compared to other diffusion-based models.

[Mark J. F. Gales](https://www.emma.cam.ac.uk/people/prof-mark-gales) · University of Cambridge · IEEE Fellow, ISCA Fellow

- 正文已有采用或复用线索，逐一检查所有署名，名单仅作候选
- Meng-Jie Qian · 原核查记录：OpenAlex 未找到同名作者记录
- 核对 arXiv 署名 · Meng-Jie Qian → Mengjie Qian
- M. Gales · 原核查记录：OpenAlex 未找到同名作者记录
- 核对 arXiv 署名 · M. Gales → Mark J. F. Gales
- K. Knill · 原核查记录：OpenAlex 未找到同名作者记录
- 核对 arXiv 署名 · K. Knill → Kate M. Knill
- 原文段落与参考条目 bib.bib20 均匹配目标论文
- HTML 未能绑定个人机构，回读 PDF 首页，仅接受单一机构署名
- PDF 首页 · Data Augmentation for Spoken Grammatical Error Correction Penny Karanasou, Mengjie Qian, Stefano Bann`o, Mark J.F. Gales, Kate M. Knill 1ALTA Institute, Department of Engineering, University of Cambridge, UK
- 机构主页未同时确认姓名与荣誉，保留待查
- 查到学会名单 · Mark Gales / ISCA Fellow 2019，继续核对机构
- 机构主页确认 · Mark J. F. Gales / IEEE Fellow, ISCA Fellow
- 查到学会名单 · Kate Knill / ISCA Fellow 2023，继续核对机构
- 共同署名团队证据成立，仅说明论文层面的使用，不推断个人评价或独立增益

## 9. 复现

```text
PYTHONUTF8=1 python run_llm_system.py --scholars kaiyu --out-dir out/phaseG_llm/kaiyu --cache-only
PYTHONUTF8=1 python -m dual_review.evaluate
PYTHONUTF8=1 python ui_demo/build_data.py
```

| 项 | 值 |
|---|---|
| 输入 | C:\Users\25716\Default-Workspace\scholar_cite_agent_v3\configs\input_kaiyu.json |
| 输出目录 | out/phaseG_llm/kaiyu |
| run_id | 20261212-142841-phase4 |
| spec | 2.8.1 |
| 产物 | report.md / report.html / evidence_finding.json / evidence_estimation.json / run_manifest.json / llm_metrics.json / fulltext_sources.json |

`--cache-only` 只回放本地 LLM 缓存，不发起网络请求，也不读取审计标签。
