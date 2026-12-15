# 俞凯（Kai Yu）引用影响力调研报告

- 生成时间：2026-12-15T02:40:35+08:00
- run_id：20261212-142841-phase4
- spec：2.8.1
- 输入：configs/input_kaiyu.json
- 数据源：S2 / OpenAlex / Crossref / ORCID / Unpaywall / Europe PMC / arXiv / IOP / OA / 出版社付费墙 / Crossref-only / 其他/未知
- 人工配置项：0

> 阶段：input-only。只给 scholar + scope；代表作、别名、field keywords、身份门全部自动生成；pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。

## 摘要

本次调研覆盖 3 篇代表作、125 条证据；113 条完成正文定位，74 条候选正向。

逐篇摘要见 §4；本次未生成代表作摘要。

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

输入文件：`configs/input_kaiyu.json`；阶段：input-only。所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。

## 1. 身份门

| author id | 姓名 | 状态 | ORCID | 机构 | 依据 |
|---|---|---|---|---|---|
| `A5043098653` | Kai Yu | accepted | 0000-0002-7102-9826 | Shanghai Jiao Tong University | display_name='Kai Yu' 与输入姓名匹配；ORCID 输入 0000-0002-7102-9826，record 0000-0002-7102-9826：一致；last_known_institutions 含目标机构：Shanghai Jiao Tong University；作品级机构证据：129/200 篇的目标姓名署名目标机构（64%；阈值：至少 3 篇且 ≥25%，或 ≥50%）；top 10 作品中 10 篇有 topics，与领域剖面 ['Speech Recognition and Synthesis', 'Speech and Audio Processing', 'Speech and dialogue systems', 'Topic Modeling', 'Natural Language Processing Techniques'] 有重合的 9 篇（90%；outlier 阈值 < 20%）；判定 accepted：ORCID 与输入一致 |

- accepted：—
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

逐篇给出 finding 证据数、located、positive 与 E 编号；每条 E 再列 quote / section / version / identity。

### F5-TTS · F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching

- 证据数：106；located：98；positive：72
- E 编号：F001, F002, F003, F004, F005, F006, F007, F008, F009, F010, F011, F012, F013, F014, F015, F016, F017, F018, F019, F020, F021, F022, F023, F024, F025, F026, F027, F028, F029, F030, F031, F032, F033, F034, F035, F036, F037, F038, F039, F040, F041, F042, F043, F044, F045, F046, F047, F048, F049, F050, F051, F052, F053, F054, F055, F056, F057, F058, F059, F060, F061, F062, F063, F064, F065, F066, F067, F068, F069, F070, F071, F072, F073, F074, F075, F076, F077, F078, F079, F080, F081, F082, F083, F084, F085, F086, F087, F088, F089, F090, F091, F092, F093, F094, F095, F096, F097, F098, F099, F100, F101, F102, F103, F104, F105, F106

### F001 · F5-TTS

- work：F5-TTS
- citing_title：FlowTTS-GRPO: Online Reinforcement Learning with Multi-Objective Reward Optimization for Flow-Matching Based Text-to-Speech
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3.3 Training and Model Configuration；version：https://arxiv.org/html/2606.23190
- identity：verified / Xiangang Li / 0009-0003-7164-935X / Alibaba Group (China)

> We fine-tune CosyVoice 3.0 [ 6 ] (CV3-2512 version) and F5-TTS [ 13 ] (Base_v1) with 8 GPUs.

### F002 · F5-TTS

- work：F5-TTS
- citing_title：PoDAR: Power-Decoupled Audio Representation for Generative Modeling
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：Generator baseline.；version：https://arxiv.org/html/2605.10084
- identity：partial / Xingzhe He / 0000-0002-3460-4879 / —

> We use F5-TTS ( Chen et al., 2025 ) as the text-to-speech generator, adapted to operate on the continuous autoencoder latents introduced in Section 4.1 . We follow the published F5-TTS v1 Base recipe and modify the input/output projections to match the autoencoder latent dimension.

### F003 · F5-TTS

- work：F5-TTS
- citing_title：AuK Technical Report: An Open-Source Foundational Model for Speech Generation and Editing
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2.3 Paralinguistic Editing；version：https://arxiv.org/html/2609.08936
- identity：partial / Xie Chen / 0000-0001-7423-617X / —

> We mask the event and its immediate context, then use F5-TTS [ 6 ] to reconstruct an event-free waveform while preserving the surrounding speech, speaker identity, and prosody.

### F004 · F5-TTS

- work：F5-TTS
- citing_title：More Data, Fewer Diacritics: Scaling Arabic TTS
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：4 TTS Models；version：https://arxiv.org/html/2603.01622
- identity：partial / Kareem M. Darwish / — / —

> To train our TTS models, We selected F5-TTS Chen et al. (2024) , a diffusion transformer model integrated with ConvNeXt V2, a fully convolutional masked autoencoder network with global response normalization. F5-TTS delivers superior performance and enhanced efficiency with a real time factor of 0.15.

### F005 · F5-TTS

- work：F5-TTS
- citing_title：Computational Narrative Understanding for Expressive Text-to-Speech
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5 Benchmarking with LibriQuote- test；version：https://arxiv.org/html/2509.04072
- identity：partial / Christophe Cerisara / — / Laboratoire Lorrain de Recherche en Informatique et ses Applications; Idiap Research Institute

> We compare four recent open-source TTS systems: SparkTTS Wang et al. (2025) , F5-TTS Chen et al. (2024) , MaskGCT Wang et al. (2024) and IndexTTS2 Zhou et al. (2025) .

### F006 · F5-TTS

- work：F5-TTS
- citing_title：Speech-based Person Retrieval
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.1 Data Construction；version：https://arxiv.org/html/2611.35952
- identity：partial / Cao Min / — / Soochow University

> Specifically, we sample 289 high-quality reference speakers across 12 regions from GLOBE [ 57 ] to serve as timbre sources and employ F5-TTS model [ 9 ] to generate speech from reference captions.

### F007 · F5-TTS

- work：F5-TTS
- citing_title：Chaboom at ImageCLEF 2026 Deepfake Task: Multimodal Deepfake Detection and Generation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.2. Audio Generation；version：https://ceur-ws.org/Vol-4283/paper267.pdf
- identity：partial / Jinseo Kim / — / Soonchunhyang University

> We employ F5-TTS [11], a flow-matching-based text-to-speech model with zero-shot voice cloning capabilities, for audio generation. Our complete pipeline consists of four components: (1) reference audio selection from provided recordings, (2) F5-TTS inference for speech synthesis, (3) a four-stage post- processing pipeline including high-frequency noise removal, silence trimming, LUFS-based loudness normalization, and fade in/out application, and (4) adversarial evasion experiments to improve detector evasion scores.

### F008 · F5-TTS

- work：F5-TTS
- citing_title：Transcript-Free Flow-Matching Text-to-Speech via Speech Feature Conditioning
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：2 Method；version：https://arxiv.org/html/2606.20266
- identity：partial / Chang D. Yoo / — / Korea Advanced Institute of Science and Technology

> We propose RTFree-F5 ( R eference T ranscript- Free F5 -TTS), which extends F5-TTS [ 6 ] by replacing its text-based reference conditioning with self-supervised speech representations, eliminating the need for a reference transcript at inference time.

### F009 · F5-TTS

- work：F5-TTS
- citing_title：PFluxTTS: Hybrid Flow-Matching TTS with Robust Cross-Lingual Voice Cloning and Inference-Time Model Fusion
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：2.1 Overall architecture；version：https://arxiv.org/html/2602.04160
- identity：partial / Dmitrii Vypirailenko / — / —

> Following F5-TTS [ 4 ] , we use a DiT-style conditional decoder and expand the phoneme sequence with learned filler tokens to match the acoustic length T T and predict the mel with CFM without a duration module.

### F010 · F5-TTS

- work：F5-TTS
- citing_title：LEMAS: Large A 150K-Hour Large-scale Extensible Multilingual Audio Suite with Generative Speech Models
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2601.04233
- identity：partial / Yu Li / — / —

> Without language-specific alignment regularization, flow-matching models suffer from alignment drift that degrades intelligibility in low-resource languages, as well as accent leakage that replaces target prosody with that of higher-resource languages [ 9 ] , ultimately undermining zero-shot cross-lingual fidelity. To address these challenges, we extend the F5-TTS [ 9 ] architecture with language-aware stabilization mechanisms.

### F011 · F5-TTS

- work：F5-TTS
- citing_title：EZ-VC: Easy Zero-shot Any-to-Any Voice Conversion
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3.2 Units-to-Speech；version：https://arxiv.org/html/2505.16691
- identity：partial / S. Umesh / — / —

> We choose the F5-TTS Chen et al. (2024b) architecture for our speech generation system. Building upon the work of E2-TTS Eskimez et al. (2024) and Voicebox, F5-TTS manages to alleviate several of their shortcomings such as duration modelling, phoneme alignment and slow convergence.

### F012 · F5-TTS

- work：F5-TTS
- citing_title：VoiceDesigner: Text-to-Voice Generation and Editing via Unified Diffusion Modeling and Data Augmentation
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：V-D 1 Architecture Comparison；version：https://arxiv.org/html/2608.13613
- identity：partial / Ze-Yu Jin / — / —

> Under the voice cloning setting, for CapSpeech-NAR and VD-DiT-v1, we follow the speaker conditioning strategy adopted in F5-TTS [ 1 ] and E2-TTS [ 3 ] , where speaker embeddings are concatenated with the noisy latent along the channel dimension and masked regions are filled with empty tokens. For VD-DiT-v1 and VD-DiT-v2, speaker condition tokens are assigned a flow-matching time step of 1, such that Gaussian noise is not injected into these tokens, while diffusion noise is applied to all remaining generation tokens.

### F013 · F5-TTS

- work：F5-TTS
- citing_title：Towards Real-world Environment-aware Zero-shot Text-to-speech Synthesis via Disentangled Audio Infilling
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：III-A System Overview；version：https://arxiv.org/html/2608.03011
- identity：partial / J. Yamagishi / — / —

> Built upon F5-TTS [ 8 ] , a flow-matching-based zero-shot TTS framework that operates in the mel-spectrogram domain via masked audio infilling [ 7 ] , the system introduces two core components to enable environment-aware generation: an SES module (Fig. 3 ) for disentangling speaker and environment information and environment conditioning mechanism in the TTS module (Fig. 2 ) for controllable recombination.

### F014 · F5-TTS

- work：F5-TTS
- citing_title：MegaTTS 3: Sparse Alignment Enhanced Latent Diffusion Transformer for Zero-Shot Speech Synthesis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：Evaluation Baselines.；version：https://arxiv.org/html/2502.18924
- identity：partial / Zhou Zhao / — / —

> We compare the zero-shot speech synthesis performance of MegaTTS 3 with 11 strong baselines, including: 1) VALL-E 2 ( Chen et al., 2024a ) ; 2) VoiceBox ( Matthew et al., 2023 ) ; 3) DiTTo-TTS ( Lee et al., 2024a ) ; 4) NaturalSpeech 3 ( Ju et al., 2024 ) ; 5) CosyVoice ( Du et al., 2024 ) ; 6) MaskGCT ( Wang et al., 2024 ) ; 7) F5-TTS ( Chen et al., 2024b ) ; 8) E2 TTS ( Eskimez et al., 2024 ) .

### F015 · F5-TTS

- work：F5-TTS
- citing_title：Sparse Alignment Enhanced Latent Diffusion Transformer for Zero-Shot Speech Synthesis
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3. Then, we provide detailed explanations of the；version：https://arxiv.org/pdf/2502.18924v4
- identity：partial / Zhou Zhao / — / —

> We also conduct the experiments on the LibriSpeech-PC test-clean set provided by F5-TTS and the results are shown in Table 2, which also demonstrates that our method achieves state-of-the- art performance in terms of speaker similarity and speech intelligibility.

### F016 · F5-TTS

- work：F5-TTS
- citing_title：AffectDF: The Most Comprehensive Benchmark for Speech Deepfake Detection against Emotionally Expressive Attacks
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.3 Acted vs. Spontaneous Emotional Speech；version：https://arxiv.org/html/2608.05507
- identity：partial / Berrak Şişman / — / —

> We use generation models, GenVC Cai et al. (2025) , StyleTTS2 Li et al. (2023) , and F5-TTS Chen et al. (2025) , to generate both acted and spontaneous speech conditions.

### F017 · F5-TTS

- work：F5-TTS
- citing_title：Cross-Lingual F5-TTS: Towards Language-Agnostic Voice Cloning and Speech Synthesis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3.3 Model Setup；version：https://arxiv.org/html/2509.14579
- identity：partial / Xie Chen / — / —

> Our baseline is open-sourced F5-TTS-Base [ 9 ] , which employs a diffusion transformer (DiT) architecture with 22 layers, 16 attention heads, and 1024 dimensional embeddings.

### F018 · F5-TTS

- work：F5-TTS
- citing_title：Seeing What You Say: Expressive Image Generation from Speech
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Appendix A VoxEmoset；version：https://arxiv.org/html/2511.03423
- identity：partial / Soo-Whan Chung / — / —

> For speech generation, we use state-of-the-art F5-TTS [ 6 ] , where the vocoder is trained on 24kHz.

### F019 · F5-TTS

- work：F5-TTS
- citing_title：What Makes a Good Audio Prompt for Zero-Shot TTS? Learning Prompt Selection from Synthesis Outcomes
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：TTS models and outcomes.；version：https://arxiv.org/html/2610.40372
- identity：partial / Yossi Adi / — / —

> We use four open zero-shot TTS models from three families with their default inference settings: Qwen3-TTS ( Hu et al., 2026 ) (0.6B and 1.7B parameters), an autoregressive codec language model that continues the prompt and reads its transcript; F5-TTS ( Chen et al., 2025 ) (0.3B), a non-autoregressive flow-matching model that also reads the prompt transcript; and Chatterbox ( Resemble AI, 2025 ) (0.5B), which conditions on the prompt audio only.

### F020 · F5-TTS

- work：F5-TTS
- citing_title：Best-of-N TTS Evaluation is Confounded by ASR Family Alignment
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3 Setup；version：https://arxiv.org/html/2607.08256
- identity：partial / Seongjae Kang / — / —

> We use the publicly released F5-TTS base model ( Chen et al., 2025 ) with its default inference recipe: 32 32 ODE solver steps, CFG ( Ho and Salimans, 2021 ) scale 2.0 2.0 , and sway sampling.

### F021 · F5-TTS

- work：F5-TTS
- citing_title：SenSE: Semantic-Aware High-Fidelity Universal Speech Enhancement
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：II-B Semantic-Guided Speech Enhancement with Flow Matching；version：https://arxiv.org/html/2509.24708
- identity：partial / Lei Xie / — / —

> Dual-path masked conditional training As illustrated in Fig. 2 , the second-stage flow matching model is trained on a conditioned speech infilling task using a DiT [ 17 ] backbone. We adopt DiT blocks following the F5-TTS design [ 2 ] , with a zero-initialized adaptive Layer Normalization (adaLN-zero) module as the final modulation mechanism.

### F022 · F5-TTS

- work：F5-TTS
- citing_title：Quantifying the Generation Modality Gap in Speech-Text Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：IV-A Datasets；version：https://arxiv.org/html/2609.14743
- identity：partial / K. Livescu / — / —

> For C4, we use F5-TTS [ 25 ] to synthesize sampled sentences ( ∼ \sim 2M).

### F023 · F5-TTS

- work：F5-TTS
- citing_title：CineBrain: A Large-Scale Multi-Modal Brain Dataset During Naturalistic Audiovisual Narrative Processing
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2.3 Diffusion Models；version：https://arxiv.org/html/2503.06940
- identity：partial / Yan-Wei Fu / — / —

> Consequently, DiT has been effectively applied across multiple modalities, including text-to-image generation [ 32 , 10 , 21 ] , text-to-video generation [ 48 , 18 , 4 ] , and text-to-audio generation [ 6 , 9 ] .

### F024 · F5-TTS

- work：F5-TTS
- citing_title：VoiceTTA: Enhancing Zero-Shot Text-to-Speech via Reinforcement Learning-Based Test-Time Adaptation
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3.1 Experimental Settings；version：https://arxiv.org/html/2606.26534
- identity：partial / Li Liu / — / —

> We use F5-TTS [ 21 ] as our backbone and the baseline.

### F025 · F5-TTS

- work：F5-TTS
- citing_title：EZ-Ar-VC: Robust Arabic Voice Anonymization with Generalization across Dialects and Code-Switching
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：3.2 Voice Conversion Models；version：https://arxiv.org/html/2611.01268
- identity：partial / S. Umesh / — / —

> In both settings, we use F5-TTS [ 10 ] as the backbone and extend its vocabulary with the corresponding discrete units, initializing their embeddings by randomly sampling from the existing F5-TTS vocabulary to facilitate faster convergence. Starting from the F5-TTS model pretrained on 100K hours of speech, we fine-tune the two unit-to-speech models for 150K steps.

### F026 · F5-TTS

- work：F5-TTS
- citing_title：Sidon: Fast and Robust Open-Source Multilingual Speech Restoration for Large-scale Dataset Cleansing
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.3 TTS evaluation using cleansed in-the-wild ASR dataset；version：https://arxiv.org/html/2509.17052
- identity：partial / H. Saruwatari / — / —

> For TTS model, we used F5-TTS [ 45 ] , which is a zero-shot TTS model based on flow matching [ 46 ] .

### F027 · F5-TTS

- work：F5-TTS
- citing_title：Lost in Phonation: Voice Quality Variation as an Evaluation Dimension for Speech Foundation Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2.1.2 Target voice synthesis；version：https://arxiv.org/html/2510.25577
- identity：partial / E. Szekely / — / —

> We used F5-TTS [ 22 ] , a state-of-the-art zero-shot TTS system to synthesize the prompts.

### F028 · F5-TTS

- work：F5-TTS
- citing_title：P-MUSE: Prompt-MIDI-Optional Model for Unified Instrumental Music Synthesis and Editing
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Ablation on Tail-Drop Strategy；version：https://arxiv.org/html/2608.01920
- identity：partial / Zhi-Zheng Wu / — / —

> To evaluate the generalizability of the Tail-Drop strategy across Transcription-to-Audio systems, we assess its performance on both MTM using P-MUSE and TTS using F5-TTS ( Chen et al. 2025 ) .

### F029 · F5-TTS

- work：F5-TTS
- citing_title：UniAVGen: Unified Audio and Video Generation with Asymmetric Cross-Modal Interactions
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.2 Comparison with previous methods；version：https://arxiv.org/html/2511.03334
- identity：partial / Limin Wang / — / —

> We select representative methods from two categories of paradigms for comparison: (1) Two-stage Generation : Since we focus on human=centric joint audio-video generation, we first generate audio using F5-TTS [ 4 ] , then generate video from audio with state-of-the-art OmniAvatar [ 17 ] and Wan-S2V [ 18 ] .

### F030 · F5-TTS

- work：F5-TTS
- citing_title：Zero-Shot Lombard Speech Synthesis with Controllable Style Embeddings
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：III Methodology；version：https://arxiv.org/html/2601.12966
- identity：partial / Alexander H. Waibel / — / —

> We adopt F5-TTS [ 7 ] as the baseline for controllable Lombard speech synthesis due to its high synthesis quality and built-in duration control. F5-TTS is a flow-matching-based TTS model that, during training, receives masked mel-spectrograms together with noisy mel-spectrograms and text embeddings.

### F031 · F5-TTS

- work：F5-TTS
- citing_title：Hi-Reco: High-Fidelity Real-Time Conversational Digital Humans
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.2 Text-to-Speech；version：https://arxiv.org/html/2511.12662
- identity：partial / Zeyu Wang / — / —

> We compared our model against CosyVoice [ 4 ] and F5-TTS [ 3 ] , using both objective and subjective evaluations.

### F032 · F5-TTS

- work：F5-TTS
- citing_title：F5R-TTS: Improving Flow-Matching based Text-to-Speech with Group Relative Policy Optimization
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2504.02407
- identity：partial / Bao-Xun Wang / — / —

> In this paper, we introduce F5R-TTS which is a novel TTS system adapting GRPO to flow-matching models through two key innovations. First, we reformulate the deterministic outputs of a flow-matching based model into probabilistic sequences, where F5-TTS [ 7 ] is adopted as the backbone for our modifications.

### F033 · F5-TTS

- work：F5-TTS
- citing_title：Semantic-VAE: Semantic-Alignment Latent Representation for Better Speech Synthesis
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：3.2 Zero-shot TTS Model Setup；version：https://arxiv.org/html/2509.22167
- identity：partial / Xie Chen / — / —

> We use the F5-TTS [ 9 ] as the baseline and adopt its training setup.

### F034 · F5-TTS

- work：F5-TTS
- citing_title：UltraEdit: Text-Guided Editing with Adaptive Coupling
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Generalization to other models, modalities, and tasks.；version：https://arxiv.org/html/2611.35262
- identity：partial / Lin Zhao / — / —

> On the audio and speech generators TangoFlux [ 17 ] and F5-TTS [ 9 ] , we test whether the attention region matters by comparing with the same code run with an empty region ( μ ≡ 0 \mu\equiv 0 ): tempo and rhythm edits pass on 10/14 runs against 2/14, and word edits on 43/44 against 19/44.

### F035 · F5-TTS

- work：F5-TTS
- citing_title：Synthetic Audio Generation Framework for Air Traffic Control Speech Recognition
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2.2 Synthetic data generation；version：https://arxiv.org/html/2606.21340
- identity：partial / Emmanuel Vincent / — / —

> For this, we chose the F5-TTS model [ 27 ] which is a flow-matching diffusion Transformer.

### F036 · F5-TTS

- work：F5-TTS
- citing_title：Improving Contextual Biasing in Chinese ASR via Multimodal Large Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：paywalled
- identity：partial / J. Jang / — / —

> For TTS model selection, we adopt the F5-TTS model [53].

### F037 · F5-TTS

- work：F5-TTS
- citing_title：Improved Intelligibility of Dysarthric Speech using Conditional Flow Matching
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.1 Data Generation；version：https://arxiv.org/html/2506.16127
- identity：partial / S. Umesh / — / —

> For data generation, we employ the F5-TTS [ 1 ] architecture, a Diffusion Transformer-based model trained using the flow-matching technique. Unlike traditional TTS models, F5-TTS eliminates the need for a complex alignment mechanism, such as a duration predictor.

### F038 · F5-TTS

- work：F5-TTS
- citing_title：DeepDubber-V1: Towards High Quality and Dialogue, Narration, Monologue Adaptive Movie Dubbing Via Multi-Modal Chain-of-Thoughts Reasoning Guidance
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3.3.1 Speech Generation Foundation Pre-Training；version：https://arxiv.org/html/2503.23660
- identity：partial / Xinhan Di / — / —

> We adopt the same architecture as F5-TTS [ 9 ] , which employs a diffusion transformer (DiT) as the backbone.

### F039 · F5-TTS

- work：F5-TTS
- citing_title：NormToken: Speaker- and Duration-Normalized Semantic Speech Tokens via Iterative S2U-T2U Refinement
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3.3 Token-Conditioned Speech Synthesis；version：https://arxiv.org/html/2608.16235
- identity：partial / Lin-Qi Song / — / —

> We adopt the CA-F5-TTS de-tokenizer used in Speech-Omni-Lite [ 26 , 6 ] .

### F040 · F5-TTS

- work：F5-TTS
- citing_title：MM-MovieDubber: Towards Multi-Modal Learning for Multi-Modal Movie Dubbing
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：2.3.1 Stage 2.1: Speech Generation Foundation Pre-Training；version：https://arxiv.org/html/2505.16279
- identity：partial / Xinhan Di / — / —

> We use the same architecture as F5-TTS [ 16 ] , which employs a diffusion transformer (DiT) as the backbone and is trained to output a vector field v τ v_{\tau} with the conditional flow-matching objective ℒ C ​ F ​ M \mathcal{L}_{CFM} [ 17 ] .

### F041 · F5-TTS

- work：F5-TTS
- citing_title：Fish Audio Drama 3 Technical Report
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.3.1 Cloning from Multiple References；version：https://arxiv.org/html/2610.18010
- identity：partial / Xiang-Yu Zhang / — / —

> No public benchmark reports multi-reference cloning, so we extend the LibriSpeech-PC ( Meister et al., 2023 ) test-clean list of F5-TTS ( Chen et al., 2025 ) , 1,127 sentences from 39 speakers, with two more clips of each target speaker that never include the target sentence.

### F042 · F5-TTS

- work：F5-TTS
- citing_title：DiTReducio: A Training-Free Acceleration for DiT-Based TTS via Progressive Calibration
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Model；version：https://arxiv.org/html/2509.09748
- identity：partial / Zhou Zhao / — / —

> We evaluate DiTReducio on F5-TTS Chen et al. (2024b) and MegaTTS 3 Jiang et al. (2025) , both of which employ DiT for conditional flow matching.

### F043 · F5-TTS

- work：F5-TTS
- citing_title：Habibi: Laying the Open-Source Foundation of Unified-Dialectal Arabic Speech Synthesis
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：2.4. Linguistically-Informed Curriculum Learning；version：https://arxiv.org/html/2601.13802
- identity：partial / Xie Chen / — / —

> In the first stage, we initialize from F5-TTS ( Chen et al., 2025b ) , pre-trained on approximately 95K hours of Chinese and English data (§ 3.1 ).

### F044 · F5-TTS

- work：F5-TTS
- citing_title：Beyond Sentence-level Labels: Integrating Conversational Context and Personal Experience for Natural Emotional Expression
- polarity：neutral；impact_type：background_mention；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Yan-Min Qian / — / —

> Following the evaluation protocol of F5-TTS (Chen et al., 2025), we employ traditional objective metrics, including Character Error Rate (CER) and Speaker Similarity (SIM), on the Seed-TTS test-zh dataset (Anastassiou et al., 2024).

### F045 · F5-TTS

- work：F5-TTS
- citing_title：DELTA-TTS: Adapting Autoregressive Model into Diffusion Language Model for Text-to-Speech
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1.3 Baselines；version：https://arxiv.org/html/2607.04140
- identity：partial / Kyuhong Shim / — / —

> For LibriSpeech-PC Subset B, baseline numbers are taken from F5-TTS [ 7 ] and DiTAR [ 23 ] where available, or measured by us using the released official checkpoints.

### F046 · F5-TTS

- work：F5-TTS
- citing_title：FC-TTS: Style and Timbre Control in Zero-Shot Text-to-Speech with Disentangled Speech Representations
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1.4 Baselines；version：https://arxiv.org/html/2605.24618
- identity：partial / Jinkyu Lee / — / —

> Specifically, we include NaturalSpeech 3 ( 13 ) , which represents one of the strongest FACodec-based models, F5-TTS ( 3 ) , which we retrain on LibriHeavy with a configuration comparable in size to ours, and reported results for CLaM-TTS ( 19 ) and DiTTo-TTS ( 22 ) , representing recent advances in zero-shot speech synthesis.

### F047 · F5-TTS

- work：F5-TTS
- citing_title：Data Augmentation for Spoken Grammatical Error Correction
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2.3 TTS module；version：https://arxiv.org/html/2507.19374
- identity：partial / K. Knill / — / —

> Our chosen TTS is a pretrained F5-TTS model [ 20 ] , a flow-matching non-autoregressive TTS system based on Diffusion Transformer [ 21 ] . Trained on a 100 ​ K 100K hours multilingual dataset, F5-TTS demonstrates natural and expressive zero-shot capabilities and offers faster inference compared to other diffusion-based models.

### F048 · F5-TTS

- work：F5-TTS
- citing_title：Learning task-specific subspaces via interventional post-training of speech foundation models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3 Synthetic Interventional Dataset；version：https://arxiv.org/html/2606.17967
- identity：partial / J. Barker / — / —

> To obtain interventional data over these variables, we synthesise speech using a zero-shot tts model, F5-TTS [ 24 ] .

### F049 · F5-TTS

- work：F5-TTS
- citing_title：Dialospeech: Dual-Speaker Dialogue Generation with LLM and Flow Matching
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：3.3.1 Conditional Flow Matching；version：https://arxiv.org/html/2510.08373
- identity：partial / Lei Xie / — / —

> Our reconstruction module uses a CFM framework built upon an F5-TTS [ 20 ] architecture.

### F050 · F5-TTS

- work：F5-TTS
- citing_title：SCDF: A Speaker Characteristics DeepFake Speech Dataset for Bias Analysis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：III Speaker Characteristics DeepFake Dataset (SCDF): A Novel Deepfake Speech Dataset for Bias Analysis；version：https://arxiv.org/html/2508.07944
- identity：partial / K. Malinka / — / —

> We employed two TTS models (XTTSv2 [ 6 ] , F5-TTS [ 7 ] ) and two VC models (Open Voice v2 [ 8 ] , DDDM-VC [ 9 ] ).

### F051 · F5-TTS

- work：F5-TTS
- citing_title：Certas Palavras: A 1980s-90s Brazilian Radio Corpus to Test TTS Models in Noisy Multi-Speaker Dialogues
- polarity：neutral；impact_type：background_mention；text_status：context_only
- section：—；version：—
- identity：partial / S. Aluísio / — / —

> F5-TTS implements a non-autoregressive TTS system via Conditional Flow Matching with Optimal Transport, regressing vector fields to transform Gaussian noise into log-mel spectrograms through ODE integration, enabling parallel generation across all frames without sequential au-toregression.

### F052 · F5-TTS

- work：F5-TTS
- citing_title：Time-Layer Adaptive Alignment for Speaker Similarity in Flow-Matching Based Zero-Shot TTS
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.3 Performance on different model structures；version：https://arxiv.org/html/2511.09995
- identity：partial / Kai Yu / — / —

> To evaluate the structural generalization of TLA-SA, we conduct experiments on both LM-based (e.g., CosyVoice [ 3 ] ) and LM-free (e.g., F5-TTS [ 7 ] ) FM-based TTS decoders.

### F053 · F5-TTS

- work：F5-TTS
- citing_title：MM-Sonate: Multimodal Controllable Audio-Video Generation with Zero-Shot Voice Cloning
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：6.2 Compared Method；version：https://arxiv.org/html/2601.01568
- identity：partial / Yuxin Guo / — / —

> For TTS task, we compare against MaskGCT Wang et al. (2024b) , E2-TTS Eskimez et al. (2024) , F5-TTS Chen et al. (2024) , ZipVoice Zhu et al. (2025) , M3-TTS Wang et al. (2025e) , and CosyVoice2 Du et al. (2024b) .

### F054 · F5-TTS

- work：F5-TTS
- citing_title：Toward Human-Aligned Judgement of Speech Emotion Similarity
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.2 Data Construction；version：https://arxiv.org/html/2609.32504
- identity：partial / Hung-Yi Lee / — / —

> We generate TTS candidates using CosyVoice 3 [ 8 ] , Step-Audio-EditX [ 26 ] , F5-TTS [ 6 ] , and IndexTTS2 [ 29 ] , and VC candidates using AdaptVC [ 14 ] , EZ-VC [ 13 ] , Vevo2 [ 28 ] , and FreeVC [ 15 ] . The TTS systems include autoregressive and non-autoregressive models, while the VC systems include VITS-based and flow-matching architectures.

### F055 · F5-TTS

- work：F5-TTS
- citing_title：Multi-Backbone Self-Supervised Ensembles for Audio Deepfake Detection and a Cross-Track Analysis of Generation-Detection Asymmetry
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3.2 Four-Model TTS Hybrid Strategy；version：https://arxiv.org/html/2608.01796
- identity：partial / Ji-myung Woo / — / —

> We selected four text-to-speech systems — GLM-TTS, F5-TTS v1 Chen et al. (2024) , XTTS v2 Casanova and others (2024) , and CosyVoice 3 Du et al. (2024) — with distinct vocoder families and distributed the 16 16 target speakers across them, with the intent of forcing any opposing detector to recognize four vocoder fingerprints simultaneously rather than one (Insight C, § 5.2 ).

### F056 · F5-TTS

- work：F5-TTS
- citing_title：SafeSpeech: Robust and Universal Voice Protection Against Malicious Speech Synthesis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：6.3 Defense against Zero-Shot Voice Cloning；version：https://arxiv.org/html/2504.09839
- identity：partial / Yixian Yang / — / —

> In this section, we utilize five advanced SOTA TTS models, i.e., TorToise-TTS [ 7 ] , XTTS [ 8 ] , OpenVoice [ 45 ] , FishSpeech [ 37 ] , and F5-TTS [ 12 ] , with outstanding zero-shot capability to evaluate the synthesis on both clean and protected samples.

### F057 · F5-TTS

- work：F5-TTS
- citing_title：Ovi: Twin Backbone Cross-Modal Fusion for Audio-Video Generation
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5.2 Compared Methods；version：https://arxiv.org/html/2510.01284
- identity：partial / Calder Katyal / — / —

> For text-to-speech (TTS), we evaluate against Fish Speech ( Liao et al., 2024 ) and F5-TTS ( Chen et al., 2024b ) , CosyVoice ( Du et al., 2024 ) , FireRedTTS ( Guo et al., 2024 ) .

### F058 · F5-TTS

- work：F5-TTS
- citing_title：Local Diagnostics of Continuous Normalizing Flow for Out-of-Distribution Detection
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.2.1 Experimental Settings；version：https://arxiv.org/html/2606.00684
- identity：partial / Giampiero Salvi / — / —

> We use a publicly available pretrained model for TTS called F5-TTS [ 6 ] . This is a CNF-based model trained with flow-matching with optimal-transport path on roughly 100,000 hours of diverse speech data (details in Appendix A ).

### F059 · F5-TTS

- work：F5-TTS
- citing_title：JoyVoice: Long-Context Conditioning for Anthropomorphic Multi-Speaker Conversational Synthesis
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：4.2 Model Configuration；version：https://arxiv.org/html/2512.19090
- identity：partial / Xin Wang / — / —

> For the Flow Matching component, we employ the Diffusion Transformer (DiT) architecture from F5-TTS [ 3 ] , comprising approximately 300 million parameters.

### F060 · F5-TTS

- work：F5-TTS
- citing_title：Flow2GAN: Hybrid Flow Matching and GAN with Multi-Resolution Network for Few-step High-Fidelity Audio Generation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：5.1 Experimental Setup；version：https://arxiv.org/html/2512.23278
- identity：partial / D. Povey / — / —

> To evaluate Flow2GAN as a vocoder in Mel-based TTS systems, we combine it with F5-TTS Base ( Chen et al., 2025 ) , a recent zero-shot TTS model, and compare against various state-of-the-art vocoders. Note that F5-TTS provides two official checkpoints corresponding to librosa and torchaudio mel-spectrogram implementations 2 2 2 https://github.com/SWivid/F5-TTS .

### F061 · F5-TTS

- work：F5-TTS
- citing_title：Beyond Utterance-Level Speaker Similarity: Perception-Aligned Segmental Evaluation of Accent in Speech Generation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1 Subjective Listening Tests；version：https://arxiv.org/html/2610.37912
- identity：partial / Korin Richmond / — / —

> For synthesis, we select two representative SOTAZS-TTSsystems: MaskGCT [ 20 ] and F5-TTS [ 3 ] , representing two-stage and one-stage acoustic modelling, respectively.

### F062 · F5-TTS

- work：F5-TTS
- citing_title：Adaptive Elderly Health Management via Joint Optimization of Voice Cloning and Domain-Specific Large Language Models
- polarity：positive；impact_type：method_adoption；text_status：context_only
- section：—；version：paywalled
- identity：partial / Chen Xu / — / —

> After a comprehensive assessment, we select two open-source voice cloning tools: Fish-Speech [8] and F5-TTS [9], and conduct a systematic analysis of them in Table 1.

### F063 · F5-TTS

- work：F5-TTS
- citing_title：SyncSpeech: Low-Latency and Efficient Dual-Stream Text-to-Speech based on Temporal Masked Transformer
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Zhen-Hua Ling / — / —

> Additionally, we compared the open-sourced TTS model MaskGCT (Wang et al., 2024), F5-TTS (Chen et al., 2024b), and VALL-E (Wang et al., 2023), which were trained on large-scale data.

### F064 · F5-TTS

- work：F5-TTS
- citing_title：TTS-Q: Speaker-Aware Post-Training Quantization of Text-to-Speech Diffusion Transformers
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Models and data.；version：https://arxiv.org/html/2610.12474
- identity：partial / Lin Chen / — / —

> We evaluate LongCat-AudioDiT-1B and -3.5B ( Xin et al., 2026 ) , which generate waveform latents, and F5-TTS ( Chen et al., 2025b ) , which generates mel-spectrograms.

### F065 · F5-TTS

- work：F5-TTS
- citing_title：Zero-Shot TTS with Enhanced Audio Prompts: BSC Submission for the 2026 WildSpoof Challenge TTS Track
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2602.05770
- identity：partial / C. España-Bonet / — / —

> To address these challenges, our approach combines: (1) speech enhancement to improve training data quality, (2) non-autoregressive architectures (F5-TTS [ 1 ] and StyleTTS2 [ 9 ] ) with flexible duration modeling, and (3) systematic analysis of inference parameters (prompt quality and length) to maximize audio quality and intelligibility.

### F066 · F5-TTS

- work：F5-TTS
- citing_title：ZipL-Dialog: Memory-Efficient Long-Form Spoken Dialog Synthesis via Latent Flow Matching
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.7 Ablation Study: Latent Types, Auxiliary Loss, and Downsampling；version：https://arxiv.org/html/2607.12496
- identity：partial / N. Kim / — / —

> For a single-speaker zero-shot TTS evaluation, we follow the F5-TTS protocol [ 22 ] and report WER, SIM-o, and UTMOS on the LibriSpeech-PC test-clean set [ 23 ] .

### F067 · F5-TTS

- work：F5-TTS
- citing_title：Spoken question answering for visual queries
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.2 Speech and images datasets；version：https://arxiv.org/html/2505.23308
- identity：partial / Assaf Arbelle / — / —

> First, we use two different high-quality zero-shot TTS systems: StyleTTS2 [ 5 ] and F5-TTS [ 35 ] .

### F068 · F5-TTS

- work：F5-TTS
- citing_title：Few-Shot Speech Deepfake Detection Adaptation with Gaussian Processes
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.1 Datasets Generation；version：https://arxiv.org/html/2505.23619
- identity：partial / Ethan Fetaya / — / —

> We used: (i) yourTTS [ 3 ] , (ii) Whisper-Speech [ 29 ] , (iii) Vall-e-x [ 30 ] , (iv) F5-TTS [ 4 ] , and (v) 11Labs.

### F069 · F5-TTS

- work：F5-TTS
- citing_title：Streaming Sequence-to-Sequence Learning with Delayed Streams Modeling
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.4.1 TTS Results；version：https://arxiv.org/html/2509.08753
- identity：partial / Alexandre Défossez / — / —

> We provide the results in Tables 7 and 8 , with comparisons to F5-TTS ( Chen et al., 2024b ) and CosyVoice3-1.5B (RL) ( Du et al., 2025 ) .

### F070 · F5-TTS

- work：F5-TTS
- citing_title：Tacit-TTS: From Autoregressive Decoding to Masked Prediction for Efficient Transcript-Free Voice Cloning
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1 Experiment Setup；version：https://arxiv.org/html/2609.38658
- identity：partial / M. Vinton / — / —

> We compare against the open zero-shot systems evaluated by IndexTTS2—CosyVoice2 ( Du et al., 2024b ) , SparkTTS ( Wang et al., 2025a ) , MaskGCT ( Wang et al., 2025b ) , and F5-TTS ( Chen et al., 2025 ) —and against IndexTTS2 itself, our distillation teacher, shown together with its w/o-latent ablation as a reference upper bound rather than as a competitor.

### F071 · F5-TTS

- work：F5-TTS
- citing_title：The State Of TTS: A Case Study with Human Fooling Rates
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：3 Evaluation of State-of-the-Art TTS；version：https://arxiv.org/html/2508.04179
- identity：partial / Mitesh M. Khapra / — / —

> Based on these criteria, we select the following open-source models: StyleTTS2 [ 8 ] , XTTS [ 9 ] , GPT-SoVITS [ 10 ] , F5-TTS [ 11 ] , and VoiceCraft [ 12 ] .

### F072 · F5-TTS

- work：F5-TTS
- citing_title：Probabilistic Verification of Voice Anti-Spoofing Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.2 Parametric transformations and speech generation models；version：https://arxiv.org/html/2603.10713
- identity：partial / O. Rogov / — / —

> To evaluate the efficiency of the method against TTS and VC methods, we generated data using the following open-source generative models: Vosk 1 1 1 https://pypi.org/project/vosk-tts , Silero 2 2 2 https://pypi.org/project/silero-tts , Coqui XTTS-v2 3 3 3 https://huggingface.co/coqui/XTTS-v2 [ 1 ] , f5-TTS [ 52 ] , CosyVoice 4 4 4 https://github.com/FunAudioLLM/CosyVoice , and proprietary models of ElevenLabs 5 5 5 https://elevenlabs.io and Finevoice 6 6 6 https://finevoice.ai .

### F073 · F5-TTS

- work：F5-TTS
- citing_title：TwinShift: Benchmarking Audio Deepfake Detection across Synthesizer and Speaker Shifts
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2.1 Experimental Setup；version：https://arxiv.org/html/2510.23096
- identity：partial / H. Cho / — / —

> Axis 1 (Synthesis model): We select 2 different synthesis models when generating the spoof dataset: HierSpeech++ [ 20 ] and F5-TTS [ 21 ] . These models reflect fundamentally different paradigms, with HierSpeech++ based on hierarchical latent factorization [ 22 ] and F5-TTS on flow-matching transport [ 23 ] .

### F074 · F5-TTS

- work：F5-TTS
- citing_title：PilotTTS: A Disciplined Modular Recipe for Competitive Speech Synthesis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2605.27258
- identity：partial / Yue Liu / — / —

> In total, we compare against eight systems spanning diverse architectures and training scales: Seed-TTS [ seed-tts ] , F5-TTS [ f5tts ] , FireRedTTS-2 [ fireredtts2 ] , CosyVoice-3-0.5B [ cosyvoice3 ] , VoxCPM-0.5B [ voxcpm ] , Qwen3-TTS-25Hz-0.6B [ qwen3tts ] , MiniMax-Speech [ minimax-speech ] , and VibeVoice-1.5B [ vibevoice ] .

### F075 · F5-TTS

- work：F5-TTS
- citing_title：Speech Quality-Based Localization of Low-Quality Speech and Text-to-Speech Synthesis Artefacts
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1 Analyzed data；version：https://arxiv.org/html/2601.21886
- identity：partial / R. Haeb-Umbach / — / —

> We choose two state-of-the-art systems that showed to produce very human-like sounding speech [ 19 ] : F5-TTS [ 3 ] and StyleTTS2 [ 13 ] .

### F076 · F5-TTS

- work：F5-TTS
- citing_title：MRSAudio: A Large-Scale Multimodal Recorded Spatial Audio Dataset with Refined Annotations
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.2 Spatial Text to Speech；version：https://arxiv.org/html/2510.10396
- identity：partial / Zhou Zhao / — / —

> Additionally, we compare with cascaded pipelines that combine monaural TTS models (CosyVoice ( Du et al., 2024 ) and F5-TTS ( Chen et al., 2024 ) ) with the audio spatialization module.

### F077 · F5-TTS

- work：F5-TTS
- citing_title：FlexSpeech: Towards Stable, Controllable and Expressive Text-to-Speech
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：3.1. Acoustic Model；version：https://arxiv.org/html/2505.05159
- identity：partial / Lei Xie / — / —

> To achieve better decoupling and controllability, we employ reference speaker embedding for timbre modeling rather than an in-context learning approach like F5-TTS ( Chen et al., 2024c ) .

### F078 · F5-TTS

- work：F5-TTS
- citing_title：A Scalable Pipeline for Enabling Non-Verbal Speech Generation and Understanding
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：Implementation Details；version：https://arxiv.org/html/2508.05385
- identity：partial / Zhi-Yong Wu / — / —

> In the non-verbal speech generation task, we use F5-TTS ( Chen et al. 2024 ) as the base model. It is a fully non-autoregressive speech synthesis model that adopts a flow-matching method combined with a transformer architecture.

### F079 · F5-TTS

- work：F5-TTS
- citing_title：TTS-CtrlNet: Time varying emotion aligned text-to-speech generation with ControlNet
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.4 Comparisons；version：https://arxiv.org/html/2507.04349
- identity：partial / Youngjung Uh / — / —

> We compare TTS-CtrlNet with flow-matching based zero-shot TTS models: VoiceBox [ 3 ] , ELaTE [ 4 ] , EmoCtrl-TTS [ 21 ] , F5-TTS [ 6 ] .

### F080 · F5-TTS

- work：F5-TTS
- citing_title：When Text-to-Speech Speaks in Your Voice: A Study on Public Perception
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：paywalled
- identity：partial / S. King / — / —

> Based on the benchmarks, we chose three models trained on the same multilingual, diverse, and open-source Emilia [28] dataset: MaskGCT [63], F5-TTS [17], and Vevo [68].

### F081 · F5-TTS

- work：F5-TTS
- citing_title：MovieBench: A Hierarchical Movie Level Dataset for Long Video Generation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：7.2 Baseline and Analysis；version：https://arxiv.org/html/2411.15262
- identity：partial / M. Shou / — / —

> The four audio customization methods—YourTTS [ 9 ] , xTTS [ 10 ] , VALL-E-X [ 70 ] , and F5-TTS [ 13 ] were used in MovieBench for evaluation. We performed direct zero-shot testing without any additional training, with F5-TTS achieving the best performance, as shown in Table 7 .

### F082 · F5-TTS

- work：F5-TTS
- citing_title：LIUM Submission for IWSLT 2026 Low-resource Speech Translation Track
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：0.9. Hallucinations in ˆTs or ˆTt are detected us-；version：https://aclanthology.org/2026.iwslt-1.15.pdf
- identity：partial / Marie Tahon / — / —

> 5 TTS+MT pipeline We fine-tuned three mono-speaker Central Kurdish TTS systems based on F5-TTS (Chen et al., 2025), one for each dataset: audiobook-M (10h51min, 6044 utterances), audiobook-F (10h54min, 5572 utterances), and studio-M (13h35min, 6055 utter- ances).

### F083 · F5-TTS

- work：F5-TTS
- citing_title：Scoring L2 Pronunciation Without Synthesis: Counterfactual Velocity Contrast in Frozen Flow-Matching TTS
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3 Experimental Setup；version：https://arxiv.org/html/2611.29985
- identity：partial / Ze-Han Liu / — / —

> Four frozen models are tested with M = 8 M{=}8 and fixed seeds: F5-TTS v1 and v0 (336M, DiT, 100k h Emilia [ 15 , 21 ] ) and E2-TTS (336M [ 14 ] ) on t ∈ [ 0.05 , 0.14 ] t\in[0.05,0.14] , and ZipVoice trained on 585 h LibriTTS only (123M [ 16 , 22 ] ) on the mapped window.

### F084 · F5-TTS

- work：F5-TTS
- citing_title：MADBench: A Benchmark for Modality-Aware Audio Deepfake Detection
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Speech synthesis.；version：https://arxiv.org/html/2608.09593
- identity：partial / Ting Dang / — / —

> F5-TTS ( Chen et al. 2025 ) and IndexTTS2 ( Zhou et al. 2026 ) are used for this branch.

### F085 · F5-TTS

- work：F5-TTS
- citing_title：SARA: A Dual-Stream VAE for High-Fidelity Speech Generation via Integrating Semantic and Acoustic Representations
- polarity：unclear；impact_type：unclear；text_status：fulltext_located
- section：3.1 Datasets and Metrics；version：https://arxiv.org/html/2606.11611
- identity：partial / Lin Li / — / —

> • Downstream Zero-Shot TTS : We assess the zero-shot synthesis performance on the LibriSpeech-PC test-clean set [ 24 , 12 , 27 ] .

### F086 · F5-TTS

- work：F5-TTS
- citing_title：DEFINE: Exemplar-Guided Accent Control for Zero-Shot TTS
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：3.1 Backbone and accent injection；version：https://arxiv.org/html/2609.32777
- identity：partial / Dorien Herremans / — / —

> We build on F5-TTS [ 4 ] (Figure 1 ), a non-autoregressive text-to-speech model trained with conditional flow matching [ 16 ] on mel spectrograms.

### F087 · F5-TTS

- work：F5-TTS
- citing_title：SNAP: Speaker Nulling for Artifact Projection in Speech Deepfake Detection
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.4 Robustness in Unseen TTS Scenarios；version：https://ar5iv.labs.arxiv.org/html/2603.20686
- identity：partial / Cheonbok Park / — / —

> By using original audio as prompts and identical transcripts for CosyVoice2 (Du et al., 2024 ) and F5-TTS (Chen et al., 2024 ) , we generate synthetic data preserving speaker and linguistic content.

### F088 · F5-TTS

- work：F5-TTS
- citing_title：VoXtream2: Full-stream TTS with dynamic speaking rate control
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.4 Evaluation；version：https://arxiv.org/html/2603.13518
- identity：partial / G. Skantze / — / —

> The first is the LibriSpeech-PC [ 58 ] test-clean subset, where we follow the cross-sentence protocol introduced in F5-TTS [ 27 ] .

### F089 · F5-TTS

- work：F5-TTS
- citing_title：Nord-Parl-TTS: Finnish and Swedish TTS Dataset from Parliament Speech
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4 Experiments；version：https://arxiv.org/html/2509.17988
- identity：partial / M. Kurimo / — / —

> To validate the effectiveness of our Nord-Parl-TTS , we train two non-autoregressive (NAR) TTS models, Matcha-TTS [ 18 ] and F5-TTS [ 5 ] , in the monolingual setting.

### F090 · F5-TTS

- work：F5-TTS
- citing_title：CAST-TTS: A Simple Cross-Attention Framework for Unified Timbre Control in TTS
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1 Generation Performance；version：https://arxiv.org/html/2603.16280
- identity：partial / Xue-Nan Xu / — / —

> For the speech-prompted synthesis task, we benchmark our CAST-TTS against several leading models: F5-TTS-v1 [ 1 ] , MaskGCT [ 3 ] , and the LibriTTS-trained version of ZipVoice (denoted as ZipVoice-L) [ 4 ] .

### F091 · F5-TTS

- work：F5-TTS
- citing_title：Erasing Your Voice Before It's Heard: Training-free Speaker Unlearning for Zero-shot Text-to-Speech
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：2.1 Motivation and problem formulation；version：https://arxiv.org/html/2601.20481
- identity：partial / Jiyoung Lee / — / —

> Given a TTS model G ⁡ ( x , u ) G(x,u) that generates speech from text x x conditioned on a reference utterance u u , our objective is to control the generated speech based on whether u u belongs to 𝒪 \mathcal{O} . Our TruS is built upon the recent fabulous TTS model, F5-TTS [ 6 ] .

### F092 · F5-TTS

- work：F5-TTS
- citing_title：DMOSpeech 2: Reinforcement Learning for Duration Prediction in Metric-Optimized Speech Synthesis
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2507.14988
- identity：partial / N. Mesgarani / — / —

> Training For our teacher model, we adopt F5-TTS [ 27 ] with approximately 300M parameters, trained for 2M steps on the Emilia dataset. We maintain the same hyperparameter configuration as in the original F5-TTS, with a batch size of 307,200 audio frames (0.91 hours), using the AdamW optimizer [ 47 ] with a peak learning rate of 7.5e-5, linear warmup for 20K updates, and linear decay afterwards.

### F093 · F5-TTS

- work：F5-TTS
- citing_title：Region-Aware Masking for Accent-Robust Cross-Lingual Text-to-Speech
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2610.07524
- identity：partial / Ying-Hong Lan / — / —

> Building on F5-TTS [ 10 ] , we construct pseudo-bilingual examples by concatenating utterances from two distinct languages, optionally guided by speaker-embedding similarity.

### F094 · F5-TTS

- work：F5-TTS
- citing_title：OmniVoice: Towards Omnilingual Zero-Shot Text-to-Speech with Diffusion Language Models
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：4.1 Evaluation on English and Chinese；version：https://arxiv.org/html/2604.00688
- identity：partial / D. Povey / — / —

> OmniVoice-Emilia surpasses all NAR baselines (F5-TTS [ 14 ] , ZipVoice [ 16 ] , MaskGCT [ 19 ] ) trained on the same Emilia corpus, verifying the effectiveness of our proposed architecture.

### F095 · F5-TTS

- work：F5-TTS
- citing_title：ReaFlow-TTS: Realization-Conditioned Flow Matching for High-Quality and Controllable Speech Synthesis
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：4.1.1 Datasets.；version：https://arxiv.org/html/2609.28906
- identity：partial / Chang-Sheng Ma / — / —

> Synthesis quality was evaluated on 1,127 same-speaker, cross-sentence pairs from F5-TTS [ 1 ] (LibriSpeech-PC test-clean [ 14 ] ).

### F096 · F5-TTS

- work：F5-TTS
- citing_title：Scaling phoneme-based TTS augmentation for ASR: A unified pipeline and controlled study
- polarity：positive；impact_type：method_adoption；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Wei Liang / — / —

> We train a shared phoneme-based TTS model from scratch with the F5-TTS architecture [2] on naturally recorded Arabic, French, Italian, and Portuguese speech.

### F097 · F5-TTS

- work：F5-TTS
- citing_title：ReStyle-TTS: Relative and Continuous Style Control for Zero-Shot Speech Synthesis
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：4.1 Experimental Setup；version：https://arxiv.org/html/2601.03632
- identity：partial / Xie Chen / — / —

> Instead of training the TTS model from scratch, we fine-tune the well-known F5-TTS ( Chen et al., 2024a ) .

### F098 · F5-TTS

- work：F5-TTS
- citing_title：InstructAudio: Unified speech and music generation with natural language instruction
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3.2 Compared Method and Evaluation Metrics；version：https://arxiv.org/html/2511.18487
- identity：partial / J. Dang / — / —

> For TTS, we benchmark fundamental capabilities against MaskGCT [ 31 ] , E2-TTS [ 10 ] , F5-TTS [ 5 ] , ZipVoice [ 37 ] , CosyVoice1 [ 8 ] , and CosyVoice2 [ 9 ] (Table 1 ), and instruction-based TTS performance against the current SOTA model CosyVoice2 (Table 2 ).

### F099 · F5-TTS

- work：F5-TTS
- citing_title：VISAGENT: An Agent-Based End-to-End Voice Interaction System
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5.3 Speech Synthesis Quality；version：https://arxiv.org/html/2610.26168
- identity：partial / Shi-Guo Lian / — / —

> Speech synthesis quality is evaluated on SEEDTTS test-zh by comparing the VISAGENT synthesis component with GPT-SoVITS, F5-TTS, fish-speech, and CosyVoice 2 ( RVC-Boss, 2023 ; Chen et al., 2024 ; Liao et al., 2024 ; Du et al., 2024 ) .

### F100 · F5-TTS

- work：F5-TTS
- citing_title：SV++’s Vietnamese Spoofing-Aware Speaker Verification Systems for VLSP 2025
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：context_only
- section：—；version：—
- identity：partial / Khanh / — / —

> For TTS augmentation, we utilized the pre-trained F5-TTS-Vietnamese-100h model [15], released on Hugging Face.

### F101 · F5-TTS

- work：F5-TTS
- citing_title：On the Distillation Loss Functions of Speech VAE for Unified Reconstruction, Understanding, and Generation
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3 Experimental Setup；version：https://arxiv.org/html/2604.12383
- identity：partial / Yan-Min Qian / — / —

> A small F5-TTS [ 15 ] model is trained on LibriTTS [ 28 ] with a per-GPU batch size of 6400 over 8 GPUs and a learning rate of 10 − 4 10^{-4} (For Encodec, gradient explosion would occur under the same learning rate, so we train F5-TTS under this representation with a learning rate of 10 − 5 10^{-5} .).

### F102 · F5-TTS

- work：F5-TTS
- citing_title：Phir Hera Fairy: An English Fairytaler is a Strong Faker of Fluent Speech in Low-Resource Indian Languages
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2505.20693
- identity：partial / Mitesh M. Khapra / — / —

> For instance, the F5-TTS [ 10 ] model has been trained on 100K hours of speech data, requiring massive computational resources.

### F103 · F5-TTS

- work：F5-TTS
- citing_title：Towards Emotionally Consistent Text-Based Speech Editing: Introducing EmoCorrector and The ECD-TSE Dataset
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：2 Dataset: ECD-TSE；version：https://arxiv.org/html/2505.20341
- identity：partial / Hai-Zhou Li / — / —

> Emotional Speech Generation: For emotional speech generation, we utilize three advanced expressive TTS systems, that are Microsoft Azure [ 16 ] , CosyVoice2 [ 17 ] , and F5-TTS [ 18 ] , as the synthesizer.

### F104 · F5-TTS

- work：F5-TTS
- citing_title：Listening Between the Frames: Bridging Temporal Gaps in Large Audio-Language Models
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：Timeline Speech Summarization.；version：https://arxiv.org/html/2511.11039
- identity：partial / Xiang-Dong Wang / — / —

> We utilize F5-TTS ( Chen et al. 2024 ) to synthesize speech from CNN/DailyMail summarization ( Nallapati et al. 2016 ) , with 43018 samples.

### F105 · F5-TTS

- work：F5-TTS
- citing_title：ILT-Iterative LoRA Training through Focus-Feedback-Fix for Multilingual Speech Recognition
- polarity：positive；impact_type：dataset_or_resource_reuse；text_status：fulltext_located
- section：3.2.2 Audio Augmentation Strategy；version：https://arxiv.org/html/2507.08477
- identity：partial / Qing Zhao / — / —

> For English dialects, F5-TTS [ 26 ] and Spark-TTS [ 27 ] are employed to synthesize additional training samples.

### F106 · F5-TTS

- work：F5-TTS
- citing_title：X-Voice: Enabling Everyone to Speak 30 Languages via Zero-Shot Cross-Lingual Voice Cloning
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：3.1 Preliminaries: Flow-matching based DiT；version：https://arxiv.org/html/2605.05611
- identity：partial / Xie Chen / — / —

> X-Voice is built upon F5-TTS ( Chen et al., 2025b ) , a Flow Matching model using Diffusion Transformer (DiT) ( Peebles and Xie, 2023 ) architecture, trained on the text-guided speech-infilling task.

### very-deep-CNN · Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition

- 证据数：0；located：0；positive：0
- E 编号：—

### LGESQL · LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations

- 证据数：12；located：9；positive：2
- E 编号：F107, F108, F109, F110, F111, F112, F113, F114, F115, F116, F117, F118

### F107 · LGESQL

- work：LGESQL
- citing_title：STAR: SQL Guided Pre-Training for Context-dependent Text-to-SQL Parsing
- polarity：positive；impact_type：method_extension；text_status：fulltext_located
- section：5.2 Model Comparison on Downstream Tasks；version：https://arxiv.org/html/2210.11888
- identity：partial / Yong-Bin Li / — / —

> In the experiments, we choose LGESQL Cao et al. (2021) as our base model given its superior performance. Since LGESQL is originally developed for single-turn setting, we extend LGESQL to context-dependent setting by taking as input the concatenation of historical and current utterances.

### F108 · LGESQL

- work：LGESQL
- citing_title：Assessing the utility of text-to-SQL approaches for satisfying software developer information needs
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：15 Page 4 of 48；version：https://link.springer.com/content/pdf/10.1007/s10664-023-10374-z.pdf
- identity：partial / Patrick Mäder / — / —

> Eventually, we selected the following five approaches for comparative evaluation: SQLNet (Xu et al. 2017), RatSQL (Wang et al. 2020), LGESQL (Cao et al. 2021), SmBoP+GraPPa (Rubin and Berant 2021), and T5 + PICARD (Scholak et al. 2021). Fig. 1 An example from the SEOSS-Queries dataset (Tomova et al. 2022) to illustrate the text-to-SQL task, in which the inputs to a text-to-SQL model are a DB schema and an utterance and the output is supposed to be a correctly predicted SQL query.

### F109 · LGESQL

- work：LGESQL
- citing_title：G³R: A Graph-Guided Generate-and-Rerank Framework for Complex and Cross-domain Text-to-SQL Generation
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：—
- identity：partial / De-Yu Zhou / — / —

> Regarding baseline models, LGESQL achieves the best performance and our proposed G3R clearly outperforms it by a substantial margin which shows the superiority of our approach.

### F110 · LGESQL

- work：LGESQL
- citing_title：TP-Link: Fine-grained Pre-Training for Text-to-SQL Parsing with Linking Information
- polarity：positive；impact_type：method_adoption；text_status：fulltext_located
- section：Implementation Details；version：http://www.lrec-conf.org/proceedings/lrec-coling-2024/pdf/2024.main-1.1451.pdf
- identity：partial / Min Yang / — / —

> In the downstream phase, we choose the LGESQL (Cao et al., 2021) as the downstream 16691 Model SParC CoSQL QM(%) IM(%) QM(%) IM(%) Previous Parsing Systems.

### F111 · LGESQL

- work：LGESQL
- citing_title：SIGMA: A Dataset for Text-to-Code Semantic Parsing with Statistical Analysis
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：1 Introduction；version：https://arxiv.org/html/2504.04301
- identity：partial / Liqiang Wang / — / —

> To evaluate the quality and diversity of this dataset, we conducted experiments using three semantic parsing models: LGESQL [ 3 ] , SLSQL [ 9 ] , and SmBoP [ 17 ] . Our experimental findings indicate that the LGESQL model delivers the highest performance in structural accuracy, while the SmBoP model attains good results in execution accuracy.

### F112 · LGESQL

- work：LGESQL
- citing_title：Proton: Probing Schema Linking Information from Pre-trained Language Models for Text-to-SQL Parsing
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5.2. Schema Linking Performance Analysis；version：https://arxiv.org/html/2206.14017
- identity：partial / Yong-Bin Li / — / —

> However, previous methods with PLMs still fail to capture these reference linking ( Lei et al., 2020 ; Wang et al., 2020b ; Cao et al., 2021 ) .

### F113 · LGESQL

- work：LGESQL
- citing_title：xDBTagger: explainable natural language interface to databases using keyword mappings and schema graph
- polarity：unclear；impact_type：unclear；text_status：not_cited
- section：—；version：https://arxiv.org/html/2210.03768
- identity：partial / Ö. Ulusoy / — / —

> （not_cited：目标文献未被正文引用）

### F114 · LGESQL

- work：LGESQL
- citing_title：SeSQL: Yet Another Large-scale Session-level Chinese Text-to-SQL Dataset
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：Appendix A Benchmark Approaches；version：https://arxiv.org/html/2208.12711
- identity：partial / Min Zhang / — / —

> In the context-independent setting, we use a widely-used approach RATSQL Wang et al. (2020a) and a SOTA approach LGESQL Cao et al. (2021) as the benchmark approaches to understand the characteristics of our dataset. We evaluate RATSQL and LGESQL on all context-independent pairs.

### F115 · LGESQL

- work：LGESQL
- citing_title：Few-shot Text-to-SQL Translation using Structure and Content Prompt Learning
- polarity：neutral；impact_type：baseline_comparison；text_status：context_only
- section：—；version：paywalled
- identity：partial / Xiaoyong Du / — / —

> 5 - - - LGESQL + ELECTRA-Large [3] 38.

### F116 · LGESQL

- work：LGESQL
- citing_title：FGCSQL: A Three-Stage Pipeline for Large Language Model-Driven Chinese Text-to-SQL
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：5.1. Results on CSpider；version：https://mdpi-res.com/d_attachment/electronics/electronics-14-01214/article_deploy/electronics-14-01214.pdf?version=1742395978
- identity：partial / Wei Li / — / —

> We compared our proposed method with the following methods: RAT-SQL [4], LGESQL [39], FastRAT [40], ChatGPT [9], Heterogeneous Graph + Relative Position Attention [21], RESDSQL [3], and Auto-SQL-Correction [33].

### F117 · LGESQL

- work：LGESQL
- citing_title：CSS: A Large-scale Cross-schema Chinese Text-to-SQL Medical Dataset
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：5.2 Syntactic Role Prediction；version：https://arxiv.org/html/2305.15891
- identity：partial / Kai Yu / — / —

> Following Cao et al. (2021) , we raise a similar auxiliary task named syntactic role prediction (SRP).

### F118 · LGESQL

- work：LGESQL
- citing_title：S^2SQL: Injecting Syntax to Question-Schema Interaction Graph Encoder for Text-to-SQL Parsers
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：3.3 Baseline Models.；version：https://arxiv.org/html/2203.06958
- identity：partial / Yong-Bin Li / — / —

> • LGESQL Cao et al. (2021) a line graph enhanced Text-to-SQL model to mine the underlying relational features without constructing metapaths.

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

### estimation 证据明细（仅作覆盖）

### C001 · F5-TTS · coverage

- work：F5-TTS；层：coverage
- citing_title：VoiceCraft-X: Unifying Multilingual, Voice-Cloning Speech Synthesis and Speech Editing
- polarity：neutral；impact_type：baseline_comparison；text_status：fulltext_located
- section：Baselines.；version：https://arxiv.org/html/2511.12347
- identity：partial / David F. Harwath / — / —

> For the English and Chinese Zero-shot TTS tasks, we compared our model with FireRedTTS ( Guo et al., 2024 ) , MaskGCT ( Wang et al., 2024 ) , F5-TTS ( Chen et al., 2024b ) , CosyVoice ( Du et al., 2024b ) , and CosyVoice 2 ( Du et al., 2024c ) .

### C002 · F5-TTS · random

- work：F5-TTS；层：random
- citing_title：Traceable TTS: Toward Watermark-Free TTS with Strong Traceability
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1. Introduction；version：https://arxiv.org/html/2507.03887
- identity：partial / Xie Chen / — / —

> In recent years, the rapid development of Text-To-Speech (TTS) technology ( Tan et al., 2021 ) , exemplified by models such as VALL-E ( Wang et al., 2023 ) , CosyVoice ( Du et al., 2024a ) , CosyVoice 2 ( Du et al., 2024b ) , F5-TTS ( Chen et al., 2024 ) , and Spark-TTS ( Wang et al., 2025 ) , has significantly improved the quality of synthesized speech, making it more fluent and natural.

### C004 · very-deep-CNN · coverage

- work：very-deep-CNN；层：coverage
- citing_title：Linguistic Search Optimization for Deep Learning Based LVCSR
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：1 Motivation and General Ideas；version：https://arxiv.org/html/1808.00687
- identity：partial / Zhe-Huai Chen / — / —

> Recent advances in more potent neural networks enable stronger modeling effects in the context and the history of the sequential modeling [ 11 , 12 , 13 , 14 , 15 ] .

### C006 · very-deep-CNN · coverage

- work：very-deep-CNN；层：coverage
- citing_title：Exploring sequence transformation in magnetic resonance imaging via deep learning using data from a single asymptomatic patient
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：（未识别章节）；version：https://iopscience.iop.org/article/10.1088/2399-6528/ac24d8/pdf
- identity：partial / B. Mills / — / —

> These algorithms are of interest owing to their ability to carry out identification [16, 17], whether it be in sound waves, such as for voice recognition [18] or bird audio classification [19, 20], or image processing for facial recognition [21, 22], large-scale video classification [23], OPEN ACCESS RECEIVED

### C008 · very-deep-CNN · coverage

- work：very-deep-CNN；层：coverage
- citing_title：A Review on Deep Learning Architectures for Speech Recognition
- polarity：neutral；impact_type：background_mention；text_status：context_only
- section：—；version：Crossref-only
- identity：partial / Z. Tufekci / — / —

> Qian et al. (2016) proposed a very deep CNN model for noise robust speech recognition and investigated best configurations for proposed deep CNN model for noise robust speech recognition.

### C011 · LGESQL · coverage

- work：LGESQL；层：coverage
- citing_title：A comprehensive evaluation of ChatGPT's zero-shot Text-to-SQL capability
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：4 Related Work；version：https://arxiv.org/html/2303.13547
- identity：partial / Philip S. Yu / — / —

> On the classic Spider dataset Yu et al. (2018) , many classic works such as RatSQL Wang et al. (2019) and LGESQL Cao et al. (2021) have achieved excellent results. Since Text-to-SQL is a very complex task involving both user input questions and database structure, the robustness of the model is crucial.

### C012 · LGESQL · random

- work：LGESQL；层：random
- citing_title：Self-Correcting Text-to-SQL Agent with Error Feedback: A Reproducible Closed-Loop Evaluation on Compact Executable SQLite Benchmarks
- polarity：neutral；impact_type：background_mention；text_status：fulltext_located
- section：2 Software Engineering, UC Irvine, CA, USA；version：https://scipublication.com/index.php/JACS/article/download/396/364
- identity：partial / Jacob Ma / — / —

> RAT-SQL, LGESQL, and related graph encoders improve schema linking by encoding database structure directly [15], [22].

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
- G1 不是 human gold：positive 标签来自规则 + 审计员候选标签，不能当独立人工 gold；报告同时保留 finding 与 estimation 的原始计数。
- 样本量：selected 130 条，证据行 125 条（finding 118 + estimation 7）。finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。
- 别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 done，命中 0。候选 784 人，T1 0 / T2 0 / T3 0。T1/T2 本次 0 命中。通用词被黑名单挡住，社区昵称可能漏掉；roster 覆盖不足不等于没有高声誉引用。

## 9. 复现

```text
PYTHONUTF8=1 python run_input_only.py --input configs/input_kaiyu.json --out-dir out/phaseG_llm/kaiyu --offline
PYTHONUTF8=1 python run_input_only.py --out-dir out/phaseG_llm/kaiyu --render-only
```

| 项 | 值 |
|---|---|
| 输入 | configs/input_kaiyu.json |
| 输出目录 | out/phaseG_llm/kaiyu |
| run_id | 20261212-142841-phase4 |
| spec | 2.8.1 |
| 产物 | report.md / report.html / evidence_finding.json / evidence_estimation.json / run_manifest.json / run_log.jsonl / fulltext_sources.json |
| pipeline 原始报告 | out/phaseG_llm/kaiyu/report_pipeline.md（保留，不拼进本报告） |

复现命令只读缓存（`--offline`）；`--render-only` 只重渲染报告，不改 evidence / frames / screen_rows。
