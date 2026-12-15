# v3 Input-Only 最终结果（Phase G：LLM 直出）

> 交付口径：只给 `scholar + scope`；代表作、别名、field keywords、roster 候选全部自动生成；人工配置项 = 0。
> 主路径：marker-first + LLM 逐条判定（一行看全部候选原句与所在段落），规则只作失败回退。
> 数据源：`out/phaseG_llm/`、`out/phaseG_llm/run_summary.json`。`out/phaseF_final/` 保留为审计合并对照，不是系统最终输出。

## 0. 最终直出结果（三位老师）

| 学者 | selected | evidence | located | LLM 正向 | 高置信确认 | context_only 正向 |
|---|---:|---:|---:|---:|---:|---:|
| 陈露 | 30 | 27 | 22 | 5 | 5 | 0 |
| 俞凯 | 130 | 125 | 113 | 74 | 71 | 4 |
| 王瑞 | 73 | 69 | 60 | 55 | 53 | 6 |
| **合计** | **233** | **221** | **195** | **134** | **129** | **10** |

- 定位率 195/233 = **83.7%**；LLM 正向 134 条，其中高置信 129 条、medium 5 条。
- 与审计合并版对照：候选同为 134，高置信 129 vs 128；集合重叠 126/133，系统少 7 条、多 8 条。差异集中在 F5-TTS 的“方法采用 vs 资源复用”边界。
- 每条证据保留 `nature_judgments[0]` 的 relation、impact_type、polarity、span、rationale、confidence、guard_signals；`llm_mode=fallback` 的行不计入高置信。


> 以下第 1–5 节保留 Phase E/F 历史记录；最终口径以 §0 与 `out/phaseG_llm/` 为准。

## 1. 四位学者

| 学者 | 领域 | selected | evidence | located | positive | located/selected | paywalled | crash |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 陈露 | NLP/Text-to-SQL | 21 | 19 | 15 | 4 | 71.4% | 0 | 0 |
| 俞凯 | Speech/TTS/ASR | 21 | 19 | 13 | 7 | 61.9% | 0 | 0 |
| 王瑞 | LLM reasoning | 21 | 17 | 17 | 7 | 81.0% | 0 | 0 |
| 郑伟龙 | BCI/EEG | 21 | 8 | 6 | 5 | 28.6% | 8 | 0 |
| **合计** | — | **84** | **63** | **51** | **23** | **60.7%** | **8** | **0** |

- 4/4 跑通；人工配置项 **0**；崩溃 **0**。
- 23 条正向行对应 **22 篇唯一施引论文**：郑伟龙 F002/F005 是同一篇施引论文（跨 ICFBAC 与 EmotionMeter），报告 §3 自动标注，不重复计为独立支持。
- CS 三位 located/selected：71.4% / 61.9% / 81.0%；BCI 28.6%。
- BCI 差距主因是 IEEE/ACM/T&F 付费墙（7 篇 status=paywalled、6 篇只有 Crossref 元数据；按来源计 8 篇命中出版社付费墙），不是定位算法；一旦拿到全文，BCI located/evidence = 6/8 = 75%。

### 1.1 课程报告口径（只含三位授课老师）

| 学者 | selected | evidence | located | positive |
|---|---:|---:|---:|---:|
| 陈露 | 21 | 19 | 15 | 4 |
| 俞凯 | 21 | 19 | 13 | 7 |
| 王瑞 | 21 | 17 | 17 | 7 |
| **合计** | **63** | **55** | **45** | **18** |

- located/selected = 45/63 = **71.4%**；18 条正向对应 18 篇唯一施引论文（三位老师内部没有跨代表作重复）。
- 审计（同一批标签，只取三位老师）：28 confirmed；固定旧 gold **17 TP / 1 FP = 94.4%**，recall 100%；重定位后 **18/18 = 100%**；quote **20/20**；location **26/27 = 96.3%**（唯一失败 wangrui:F009）；identity **9/9**。
- 郑伟龙只作为迁移测试，**不进课程报告正文**；系统级 4 位学者的数字保留在本文件前面，供内部核对。

### 1.2 Phase F：每篇 12 条（当前报告候选口径）

| 学者 | selected | evidence | located | positive（系统） | 审计确认 |
|---|---:|---:|---:|---:|---:|
| 陈露 | 36 | 32 | 28 | 8 | 6 |
| 俞凯 | 36 | 33 | 22 | 10 | 9 |
| 王瑞 | 36 | 33 | 32 | 12 | 9 |
| **合计** | **108** | **98** | **82** | **30** | **24** |

- located/selected = 82/108 = **75.9%**。
- 30 条正向对应 **27 篇唯一施引论文**：陈露与俞凯都把 LGESQL 列为代表作，STAR / TP-Link / SIGMA 三篇被两边各记一次；审计后 24 条对应 **22 篇唯一施引**。
- 审计（`out/phaseE12/audit/positive_labels.json`，审计员标签、不是 human gold）：30 条 quote 全部在本地全文核到；**6 条判 not_positive**（基线对比 2、背景/错引 4），precision **80.0%**。降级理由逐条可查。
- roster（新样本）：陈露 T2 Pascale Fung（C009，审计判背景）；俞凯 T3 3；王瑞 0。上一轮的 Jordan 因抽样变化未进入本轮，**T2×正向仍为 0**。

### 1.3 Phase F2：cue 全读（最终报告口径）

| 学者 | selected | evidence | located | positive（系统） | 审计成立 |
|---|---:|---:|---:|---:|---:|
| 陈露 | 30 | 27 | 22 | 5 | 4 |
| 俞凯 | 130 | 125 | 113 | 51 | 41 |
| 王瑞 | 73 | 69 | 60 | 35 | 35 |
| **合计** | **233** | **221** | **195** | **91** | **80** |

- 规则：每篇代表作把 cue 命中候选**全部读完**（上限 200）；cue 不足 8 条时用覆盖样本补到 8；finding 不再用任意论文 top-up。
- located/selected = 195/233 = **83.7%**。
- 审计（`out/phaseF/audit/positive_labels.json`，审计员标签，不是 human gold）：**80/91 = 87.9%**；confirmed 77；10 条降级、1 条存疑。分学者：王瑞 35/35，陈露 4/5，俞凯 41/51（误判集中在「把 F5-TTS 当被评测对象/baseline」）。
- 80 条正向对应 **78 篇唯一施引论文**：STAR、TP-Link 同时出现在陈露与俞凯名下（LGESQL 是两人的共同代表作）。
- 陈露在 12 条/篇口径下有 8 条正向，cue 全读只有 5 条：SciEval 的 cue 池只有 4 条，另外 2 条正向来自非 cue 样本，属抽样方差；这条写进局限。
- roster（Phase F）：陈露 183 人，T2 Hanna Hajishirzi（C004，`unclear/not_cited`）；俞凯 784 人、王瑞 435 人，T1/T2/T3 均 0。**T2×正向仍为 0**。

---

## 2. 准确（审计员候选标签，不是 human gold）

| 指标 | 数值 | 说明 |
|---|---:|---|
| positive precision（固定旧 gold） | **87.0%** | 20 TP / 3 FP；3 FP 是 changed quote 重定位后的旧标签 |
| positive precision（changed rows 重审） | **100.0%** | 23 TP / 0 FP；只重审 3 条变化行，不能当独立 gold |
| positive recall | **100.0%** | 20/20（36 confirmed 上）；13 条 needs_human + 7 条 not_assessable 不进分母 |
| quote fidelity | **100.0%** | 32/32（有 located quote 且有 cache 的审计行） |
| location precision | **97.0%** | 32/33（有可判 location 的审计行）；F009 仍 location 错 |
| identity verified precision | **100.0%** | 9/9；只覆盖施引论文最后作者，不防 location 错配 |

**报告必须同时写 87.0% 和 100%**：87.0% 是保守、预注册旧 gold；100% 是 changed rows 重审，不是独立人工 gold。

---

## 3. 可迁移

- 4/4 学者只给输入跑通；0 人工配置。
- 自动代表作：
  - 陈露：LGESQL / SciEval / SMDST；
  - 俞凯：F5-TTS / VDCNN / LGESQL；
  - 王瑞：Do NOT Think / DeepMath-103K / EHTS；
  - 郑伟龙：ICFBAC / EmotionMeter / Stable Patterns。
- 自动别名/field keywords 均由标题/摘要/缩写生成；`VGG` 等通用词被黑名单挡住。
- 结论：**input-only 结构成立**；跨领域质量取决于全文覆盖。

---

## 4. 鲁棒

| 项 | 数值/状态 |
|---|---|
| 崩溃 | 0/4 |
| `frame_empty` | 0 |
| `not_cited` | 3 |
| `alias_fallback` | 2（只接受正文 block） |
| `reference_only` | 2（reference list 不再判 fulltext_located） |
| `needs_review` | 21 |
| `paywalled` 选中 | 8（郑伟龙 IEEE/ACM/T&F） |
| 429 强制刷新 | 已实现；本次 4 位未真实触发，只有单测/代码路径 |
| 403/404/DNS | 记录 `request_failed`，不绕过、不崩溃 |

---

## 5. 高价值证据（roster / T2）

> 2026-12-12 补跑：对 phaseE 的 frames 重跑 `roster_bootstrap.py`，产物在 `out/phaseE/<scholar>/roster/`，并已写进各报告 §8。

| 学者 | 候选 | T1 / T2 / T3 | 命中证据行 | T2 名单 |
|---|---:|---|---:|---|
| 陈露 | 153 | 0 / 1 / 1 | 1 | Hanna Hajishirzi（ACL Fellow，C005） |
| 俞凯 | 296 | 0 / 0 / 2 | 0 | — |
| 王瑞 | 159 | 0 / 1 / 3 | 3 | Michael I. Jordan（AAAI Fellow，C001） |
| 郑伟龙 | 33 | 0 / 0 / 0 | 0 | — |

- 两位 T2 都落在 estimation 行，且都没有形成正向证据：
  - 陈露 C005（SciRIFF）：全文 0 次出现 `SciEval`，S2 引文框声称引用但正文与参考文献都未确认，系统判 `not_cited`；
  - 王瑞 C001：目标只在参考文献出现，正文无实质使用，判 `unclear/fulltext_located`。
- 结论：**T2 × 正向 = 0**。两条 T2 是「候选作者命中」，不是「高声望正向引用」；这比「T2 命中 2」准确。
- **没有 T2 L2**：没有拿到「T2 第一/最后作者 + 团队使用」的组合。
- PS001（Bansal / WebSRC / L2）是 **manual supplement**，不是 input-only 结果；报告里必须单独标。
- T1=0：本轮可用官方名单 ACL 112 / AAAI 303 / CAS 113 / CAE 968 条，IEEE/ACM/Turing 名单 403 或 0 条；T1=0 是名单与姓名匹配的结果，不等于「没有院士引用」。

---

## 6. BCI 案例：0 → 5 正向

Phase D 的 BCI 是 0 正向；Phase E 的 marker-aware 分类把：

- `SEED [21]` → ICFBAC；
- `SEED (Zheng and Lu 2015)` → ICFBAC；
- `SEED [10]` → ICFBAC；
- `SEED-IV [20]` → EmotionMeter；
- `SEED [30,31]` → ICFBAC；

判为 `dataset_or_resource_reuse / positive`。仍有 15/21 选中无合法全文，5 条不能外推为全部 21 条的正向率。

---

## 7. 仍存错误

| 项 | 现状 | 原因 |
|---|---|---|
| `wangrui:F009` | location_ok=false | quote 讲 MAPS，不是 EHTS；author-year 同名未消歧 |
| `zhengweilong:F007` | 无 evidence 行 | reference 拼接 + marker [870] 越界；v2.7 拒绝定位 |
| `zhengweilong:F008` | unclear | `SEED Emotional Dataset [22]` 对象关系需人工确认 |
| 3 条 fixed-old-gold FP | 重审为 positive | 主 quote 被重新定位到带 marker 的数据集复用句 |
| 15/21 BCI 无全文 | located 6/21 | IEEE/ACM/T&F 付费墙 + Crossref-only |

---

## 8. 测试与复现

```bash
cd C:/Users/25716/Default-Workspace/scholar_cite_agent_v3
PYTHONUTF8=1 python -m unittest discover -s tests -q
# Ran 511 tests ... OK

PYTHONUTF8=1 python run_input_only.py --input configs/input_chenlu.json --out-dir out/phaseE/chenlu --offline
PYTHONUTF8=1 python run_input_only.py --input configs/input_kaiyu.json --out-dir out/phaseE/kaiyu --offline
PYTHONUTF8=1 python run_input_only.py --input configs/input_wangrui.json --out-dir out/phaseE/wangrui --offline
PYTHONUTF8=1 python run_input_only.py --input configs/input_zhengweilong.json --out-dir out/phaseE/zhengweilong --offline
PYTHONUTF8=1 python -m eval.phaseE_metrics
```

---

## 9. 一句话结论

**input-only 成立：4/4 学者、0 人工配置、0 崩溃、511 测试；但准确是 87%（保守）/100%（重审）、BCI 全文覆盖 28.6%、自动 roster 没有 T2 L2。** 这些是报告里必须主动写的边界，不是要藏起来的失败。
