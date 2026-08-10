# TREC RAG 2026 — 全隊 Pipeline 清冊

整理日期：2026-07-31｜資料來源：W3/W4/W5 週報 + 各 repo 的 README / ROADMAP / PROJECT_STATUS / versions / runs
截止日：**2026-08-08**

> ⚠️ **跨人數字不可直接比較**。生成模型、判官模型、涵蓋指標定義、證據深度、qrels relevance threshold 都不同。
> 每張表都標了出處，只在「同一出處內」的比較才成立。詳見 §6。

---

## 目錄

- [§0 共用底座（L0 Baseline）](#0-共用底座l0-baseline)
- [§1 R 端 Pipeline 清單](#1-r-端-pipeline-清單)
- [§2 RAG 端 Pipeline 清單](#2-rag-端-pipeline-清單)
- [§3 模組庫（可插拔零件）](#3-模組庫可插拔零件)
- [§4 已否決 / 已killed 的方法](#4-已否決--已-killed-的方法)
- [§5 分層 Pipeline 建議（P0 → P5）](#5-分層-pipeline-建議p0--p5)
- [§6 為什麼數字不能直接比](#6-為什麼數字不能直接比)
- [§7 提交前的硬性待辦](#7-提交前的硬性待辦)

---

## §0 共用底座（L0 Baseline）

**擁有者**：｜**路徑**：`/peiju/`、各人的 `trec-rag-2026-agentic-rag-baseline-minimal-20260724T170610Z/`

```text
topic narrative
  → raw query BM25 search top-1000（climbmix-400b, hosted Pyserini REST）
  → 讀前 5 篇
  → NCHC LLM judge：證據夠了嗎？+ 產生 1–3 條 follow-up query
  → query checker（4–12 tokens、去重、禁 code-like、禁 broad/instruction 詞）
  → 每條 follow-up 各跑 BM25 top-1000
  → weighted RRF（raw 1.0 / follow-up 0.25, rrf_k=60, depth 1000）
  → 讀 4 篇未讀過的
  → 迴圈（最多 3 輪 / 12 篇 / 每篇 200 行）
  → stop: enough / max_iterations / max_documents_read / no_valid_followup / judge fallback
  → 生成逐句引用答案 → TREC RAG 2026 JSONL
```

| 預設值 | |
|---|---|
| `initial_docs` | 5 |
| `docs_per_iteration` | 4 |
| `max_documents_read` | 12 |
| `max_iterations` | 3 |
| `document_read_limit` | 200 |
| `llm_model` | gpt-oss-120b |
| raw / follow-up weight | 1.0 / 0.25 |

**性質**：**不是** free-form tool-calling agent。TypeScript runner 掌控迴圈、預算、查詢驗證、檢索呼叫、融合、停止邏輯；LLM 只回答受限的 JSON 請求。
**已知限制**：只有 BM25 + weighted RRF，**無 reranker**；每題最多讀 12 篇。

---

## §1 R 端 Pipeline 清單

### 1-A 靜態錨點與 baseline

| ID | 擁有者 | 說明 | nDCG@10 | R@100 | R@1000 | MAP | MRR | 出處 |
|---|---|---|---:|---:|---:|---:|---:|---|
| **R-L0a** | 共用 | Static BM25 Top-1000（無 agent） | 0.6328 | 0.0997 | 0.2506 | 0.1386 | 0.9243 |  W5 /  M0 |
| **R-L0b** |  | Agentic baseline（BM25 + weighted RRF） | 0.6453 | 0.0975 | 0.2561 | 0.1386 | 0.8990 |  merged M1 |
| R-L0b′ |  | 同上，wei 端獨立量測 | 0.6411 | 0.0982 | 0.2631 | 0.1435 | 0.9003 | wei `versions/README.md` |

> R-L0a 與 R-L0b 的差距（+0.013 nDCG@10）就是 agentic follow-up 的原始貢獻——**很小**。

### 1-B 重排型（只換順序，候選集合不變）

| ID | 擁有者 | 說明 | nDCG@10 | R@100 | R@1000 | MAP | 出處 |
|---|---|---|---:|---:|---:|---:|---|
| **R-CE** |  | Agent + Cross-Encoder fusion | 0.7204 | 0.0954 | 0.2561 | 0.1448 | merged-v1 M3 |
| **R-SPLADE** |  | Agent + SPLADE fusion | 0.7179 | 0.0947 | 0.2561 | 0.1447 | merged-v1 M4 |
| **R-HEAD** |  | **Fixed-Candidate CE head 重排**（只排 top-100、fusion weight 0.5、101–1000 原封不動） | **0.7505** | 0.0947 | 0.2561 | 0.1445 |  W5 |
| R-RRF-QW | （W2/W3 團隊回報） | qwen3.6:35b 當輔助排序訊號，weighted RRF（b0=0.50, k=60）重排固定 top-100 | 0.7062 | 不變 | — | — |  PROJECT_STATUS |

> **共同性質**：重排只改順序，Recall 依設計完全不變（0.0947 / 0.2561 三列一模一樣）。風險最低。

### 1-C 候選池擴張型（改變集合，追 Recall）

| ID | 擁有者 | 說明 | nDCG@10 | R@100 | R@1000 | R@5000 | MAP | 出處 |
|---|---|---|---:|---:|---:|---:|---:|---|
| R-SLOT |  | Slot-matched：同一原題拉深到 5000+2000C | 0.6328 | 0.0997 | 0.2506 | 0.4412 | 0.0784* |  W5 |
| **R-FACET1** |  | **Core One-shot**：122 個 Core Facet 各發 Initial Query Top-1000，plain RRF | 0.6530 | 0.0710 | 0.2974 | 0.5153 | 0.0484* |  W5 |
| **R-BLIND** |  | **Observation-blind**：+ 第二輪 query（不看搜尋結果） | 0.6455 | 0.0708 | **0.3052** | **0.5317** | 0.0482* |  W5 |
| R-COND |  | Retrieval-conditioned：讀固定 8 篇再發第二輪 query | 0.5929 | 0.0666 | 0.2928 | 0.5188 | 0.0422* |  W5 |

\* MAP@100

> **關鍵 trade-off**：Facet RRF 把深層 recall 大幅拉高（R@5000 0.441→0.532），但**前段被犧牲**——MAP@100 從 0.0784 掉到 0.048、nDCG@100 從 0.633 掉到 0.47。
> **Topic-paired 勝負**：Core One-shot vs Original **22–0**；Blind vs One-shot **22–0**；Conditioned vs Blind **8–14（負）**。

### 1-D 整合型（前段保護 + 後段補召回）

| ID | 擁有者 | 說明 | nDCG@10 | R@100 | R@1000 | MAP | MRR | 出處 |
|---|---|---|---:|---:|---:|---:|---:|---|
| **R-TAIL** |  | R-HEAD + **structured-logical tail expansion（只換 rank 901–1000）** | 0.7505 | 0.0947 | 0.2638 | 0.1459 | 0.9716 |  W5 |
| **R-SPLICE** |  | 現行提交版 + **splice-200**（前 200 照舊 + 後段接 15 條查詢新池） | **0.7435** | — | **0.3109** | — | — |  W5 |
| -15q |  | 純 15 條查詢新池（1 原題 + 4 改寫 + 10 子面向）不拼接 | 0.6835 | — | 0.3092 | — | — |  W5 |
| -cur |  | 拼接前的現行提交版 | 0.7435 | — | 0.2489 | — | — |  W5 |
| **R-Q2D3** | wei | **Query2Doc + Top-5000 + 三軌融合（BM25 + CE + dense）** — A 版 | 0.7475 | 0.0956 | 0.2906 | 0.1960 | 0.9452 | wei `versions/` |
| **R-Q2D3-B2** | wei | 同上，B2 快照（生成端改動，R 端未動） | **0.7526** | 0.0953 | **0.2919** | **0.1990** | **0.9703** | wei `versions/` |
| **R-PI** |  | Pi agent + quality gate + LateOn head-50 重排 | 0.7323 | 0.0899 | 0.2972 | 0.1590 | 0.9508 |  W5 |
| R-ROUTEB | wei | Route B：自由 tool-calling agent 自己搜 | 0.2002 | 0.0233 | 0.0290 | 0.0082 | 0.4401 | wei W5 |

### 1-E R 端提交格式

| ID | 擁有者 | 說明 | P@k | R@k | nDCG@k | 未判定率 |
|---|---|---|---:|---:|---:|---:|
| **變深度提交** | wei | 每題自訂 k（4–15，平均 k≈12.5），`ce_calibrated≥0.5` | 0.8919 | 0.0168 | 0.7521 | 3.1% |
| 對照 top-5 | wei | 同一排序改固定深度 | 0.9182 | 0.0070 | 0.7607 | 3.6% |
| 對照 top-10 | wei | 同上 | 0.8970 | 0.0136 | 0.7528 | 3.6% |
| 對照 top-20 | wei | 同上 | 0.8614 | 0.0257 | 0.7313 | 4.5% |
| 對照 top-50 | wei | 同上 | 0.7876 | 0.0570 | 0.6884 | 7.5% |

> **官方 2026 新規**：Retrieval 提交必須用**變動的 per-narrative k**，不得補滿固定深度（10/100）。
> 實測結論：變深度**不會加分**（約等同固定 top-10），價值在**合規**。目前只有 wei 有 `submission_variable_k.trec`。

### 1-F Recall 天花板診斷

| 階段 | 最大深度 | Recall | 變化 | 診斷 |
|---|---:|---:|---:|---|
| Raw query union | 8,299 | 0.4841 | — | 查詢生成 / BM25 天花板 |
| Internal candidate pool | 5,000 | 0.4752 | −0.0089 | 幾乎不損失 |
| **官方 R 提交** | 1,000 | 0.2972 | **−0.1781** | **最大損失點：相關尾巴進不了 top-1000** |

> 的資料獨立佐證：R@5000 最高可到 0.5317（Blind），代表「找得到」的天花板還有很大空間，
> **瓶頸不在搜尋，在於怎麼把 5000 重排進 1000**。

---

## §2 RAG 端 Pipeline 清單

### 2-A  線（判官：gpt-oss-120b + RAGDoll 官方 prompt + 官方 dev nuggets）

| ID | 說明 | 詞數 | V_strict | A | FS | NS |
|---|---|---:|---:|---:|---:|---:|
| **G-L0** | 共用 baseline 基準 | 245 | 0.262 | 0.320 | 48.3% | 12.5% |
| G-W4 | W4 四層版（引用先解決） | 217 | 0.232 | 0.287 | 75.2% | 2.5% |
| **G-DENSE** | **+ 密集寫作 prompt**（900–1010 詞、一句一事實 ≤35 詞、按子面向分段 80–120 詞、禁廢話；證據 6×1000 → 12×2500 字），寫手 gpt-oss | 693 | **0.408** | 0.472 | 67.0% | 5.9% |
| G-SOL | 密集寫作 × **gpt-5.6-sol** 寫手 | 880 | 0.395 | 0.475 | **97.4%** | 0.6% |
| **G-W5FINAL** | **+ 「寫最具體的事實」**（凍結版） | 924 | **0.414** | **0.483** | 96.4% | 0.3% |

指標：V_strict = 嚴格涵蓋（只算 vital nugget）｜A = 全部 nugget 涵蓋｜FS = 引用完全支持｜NS = 引用無支持（越低越好）

**工程修正（必要）**：maxTokens 4096→**24576**（8192 仍會截斷 —— 用 gpt-oss-120b 實測，見 `tools/dense_budget_probe.ts`）、驗證改 20 句/批（70 句一次會失敗）、輸出後自動裁尾到 ≤1020 詞。

### 2-B wei 線（generator: Llama-3.3-70B，自有判官）

| ID | 說明 | 涵蓋(寬) | 涵蓋(嚴) | 加權支持 | hard 支持 |
|---|---|---:|---:|---:|---:|
| **G-A** | per-aspect 生成 + ④ LLM grounded revision + 自訂提交份數(4–15) | 21.9% | 16.0% | 83.1% | 70.3% |
| **G-B1** | + 面向**輪流分配**字數預算、禁止截斷、禁止刪句 | 26.1% | 16.7% | 93.0% | **90.5%** |
| **G-B2** | + 完整度優先(15–25 字) + **自評補洞**（每題預測 ~49 nugget → 批改草稿 → 對 ~14 個沒中的定向補寫）+ 字數上限事後複查 | 34.2% | **25.6%** | 92.7% | 89.5% |
| **G-B3** | + **列舉式長句**(25–40 字，一句點名一個維度裡的每個成員) 取代「一句一事實」 | 41.1% | **32.5%** | 75.3% | **56.3%** ⚠️ |
| G-ROUTEB | 自由 tool-calling agent 自己收尾 | 23.6% | 17.1% | 92.3% | 86.9% |

**診斷鏈（每一步由上一步的實測數據指出）**：
- A → B1：句數(28) 遠低於每題 vital nugget 中位數(41)，且 22 題裡有 3 題只寫 1 句（涵蓋 0%，字數被前面面向吃光後整段截斷）
- B1 → B2：涵蓋幾乎沒動，但 `not_support` 72.2%→64.5% 轉成了 `partial_support` 11.8%→18.8% 而非 `support`——短句碰到 nugget 但沒講完整
- B2 → B3：gold nugget 本身是**無數字的主題性短句，且成家族出現** → 改列舉式
- **B3 代價**：長句比短句更容易夾帶沒被完整支持的細節，hard 支持 89.5%→56.3%（**未解，待修**）

### 2-C 線（同一 evaluator contract，同 generator/prompt/temperature/深度）

| ID | 說明 | Weighted Coverage | Strict Coverage | Citation Support | Unsupported | FS |
|---|---|---:|---:|---:|---:|---:|
| 依 M1 weighted fusion 證據 | 早期路線 | 0.3526 | 0.2502 | 0.4507 | — | — |
| 依 M3 CE 證據 | | 0.3777 | 0.2837 | 0.5556 | — | — |
| 依 M4 SPLADE 證據 | | 0.3928 | 0.2845 | 0.5847 | — | — |
| G-LEGACY | Previous Capped-Citation Legacy | 0.3518 | 0.2495 | 0.5032 | 0.4326 | — |
| **G-TOP20** | **Official Fixed-Depth Top-20 答案生成**（選定） | **0.4010** | **0.2922** | **0.6922** | **0.2361** | — |
| G-TOP20-BASE | Baseline Top-20 證據 | 0.4016 | 0.2900 | 0.5627 | 0.3147 | 0.4514 |
| **G-TOP20-HEAD** | **Head-Reranked Top-20 證據**（同 generator/prompt/temp/深度/schema/evaluator） | **0.4584** | **0.3422** | **0.5954** | 0.2875 | 0.4879 |

> ⚠️ 這裡有兩組 Top-20 對照，baseline 值 0.401555 / 0.401012 幾乎相同但來自不同 run，
> W5 deck 的「Final Architecture」引用的是 legacy→official 的 delta（+0.0492 / +0.1889）。**需向確認哪一組是最終選定條件。**

> ✅ **全隊唯一的「檢索改善 → 生成改善」受控證據**：G-TOP20-BASE → G-TOP20-HEAD，
> 只換證據來源（BM25 Top-20 → CE head-reranked Top-20），其他全部固定，四個指標全升。

### 2-D  線（判官：gpt-5.4-mini via RAGDoll）

| 指標 | 值 | | 判定分布 | 數量 | 佔比 |
|---|---:|---|---|---:|---:|
| Weighted support, all citations | **0.9402** | | Full Support | 189 | **89.6%** |
| Weighted support, first citation | 0.9391 | | Partial Support | 17 | 8.1% |
| Hard precision / recall | 0.8980 | | No Support | 5 | 2.4% |
| Sentence–citation judgments | 211 | | | | |

**機制：Evidence-ledger-v2**（全隊引用品質最高的結構性原因）
- 引用必須**逐字出現**在 `read_document` / `find_in_document` 曝光的文字裡
- Evidence claim 必須**等於**最終句子
- 每個 citation 都要有對應的 evidence record；第一個 citation 對應第一筆 evidence
- 每個子問題標記 `covered` / `weak` / `conflicting` / `search-exhausted` / `not answerable`；非 covered 必須寫明 limitation；conflict 需至少兩個來源
- **搜尋 snippet 本身不算證據**

**未報涵蓋率指標** — 這是她這條線目前的空白。
最弱的題（hard recall）：topic 219 = 0.5000、topic 233 = 0.7778、topic 37 = 0.7500、topic 72 = 0.7857。

### 2-E 的變深度證據實驗（PASS but NOT SELECTED）

| 指標 | Official Fixed-Depth Top-20 | Adaptive Facet-Aware Pack (8 篇) | Delta | W/T/L |
|---|---:|---:|---:|---:|
| Weighted Coverage | 0.4010 | 0.3714 | **−0.0297** | 7/3/12 |
| Strict Coverage | 0.2922 | 0.2670 | −0.0252 | 7/3/12 |
| Citation Support | 0.6922 | **0.7822** | **+0.0901** | 14/0/8 |
| Unsupported | 0.2361 | 0.2178 | −0.0183 | 13/0/9 |

> **trade-off 診斷**：文件少 → 干擾少 → 引用乾淨；但文件少 → 細節少 → 漏 nugget → 涵蓋掉。
> 進一步歸因：**壓縮才是問題，不是換更深的文件**——有用 Top-100 替換的題組只掉 −0.0009 weighted，
> 純壓縮到 8 篇的題組掉 −0.0536。判定：Engineering PASS / Research workflow PASS / **Primary coverage gate FAIL**。

---

## §3 模組庫（可插拔零件）

### R 端

| 模組 | 擁有者 | 作用 | 實測增益 | 風險 |
|---|---|---|---|---|
| Query2Doc 假文件擴展 | wei | LLM 先生成假設答案（含具名實體/日期）擴展查詢 | 併入三軌版 nDCG@10 0.7475 | 低 |
| Core Facet 分解 |  | narrative → 122 個 Core Facet（平均 5.55，範圍 4–7），22/22 qualification PASS 後凍結 | R@1000 +0.047（22–0 全勝） | 傷前段 MAP@100 |
| 15 條查詢配方 |  | 1 原題 + 4 改寫 + 10 子面向 | R@1000 0.251→0.309 | 傷 nDCG@10（0.7435→0.6835） |
| Blind 第二輪 query |  | 不看搜尋結果，只從題目結構推測下一個 gap | R@1000 +0.008 / R@5000 +0.016（22–0） | 低 |
| Top-5000 深池 | kuan / wei /  | 提高候選天花板 | R@1000 0.266→R@5000 0.462 | 需重排才能用 |
| **Cross-Encoder head 重排** |  / wei | 只排 top-100，fusion weight 0.5 | **nDCG@10 +0.033，Recall 完全不變** | **最低** |
| 三軌 RRF（BM25+CE+dense bge-m3） | wei | top-100 內三個名次融合，集合固定 | nDCG@10 0.7526（全隊最高） | 有單軌否決 bug（見 §7） |
| LateOn head-50 重排 |  | 本地 lightonai/LateOn，fusion 0.75，只動前 50 | 併入 R-PI nDCG@10 0.7323 | 低 |
| **前段保護 + 後段拼接** | （splice-200）/ （901–1000）/ （gate 進 1000） | 前段凍結，只在尾段換人 | R@1000 +25%/ +0.0078 | **最低，全隊共識** |
| Follow-up quality gate |  | provenance / topic grounding / result agreement / novel coverage 四檢查才准進官方 1000 | — | 低 |
| 變深度 k 選擇 | wei（ce_calibrated≥0.5）/ （τ=0.3）| 每題自訂 4–15 篇 | 不加分，**但官方硬性要求** | 需校準 |

### RAG 端

| 模組 | 擁有者 | 作用 | 實測增益 |
|---|---|---|---|
| 密集寫作 prompt |  | 900–1010 詞、按子面向分段、實體數字照抄、禁廢話 | 原線 **V_strict +17.6pp（全隊最大單一增益）**，但**不跨線轉移** —— 本線起點已是 994 詞 / 0.4729，套上去反而 0.2824 |
| 證據包加倍 |  | 6 篇×1000 字 → 12 篇×2500 字 | 併入上項 |
| per-aspect 輪流分配預算 | wei B1 | 每面向先拿一輪再輪第二輪，禁止截斷 | hard 支持 +20.2pp |
| **自評補洞迴圈** | wei B2 | 預測 nugget → 批改草稿 → 定向補洞 | **涵蓋(嚴) +8.9pp，支持度不掉** |
| 列舉式句型 | wei B3 | 一句點名一個維度裡的每個成員 | 涵蓋 +6.9pp，**但 hard 支持 −33.2pp** |
| **Evidence ledger** |  | 引用逐字對應曝光文字 + claim 等於句子 + 覆蓋標籤 | FS 89.6% / weighted 0.9402 |
| 官方固定深度 Top-20 證據 |  | 固定 20 篇證據 | Citation Support +0.189 |
| 逐句驗證 20 句/批 |  | 避免 70 句一次驗證失敗 | 工程必要 |
| 引用按支持強度排序 |  | 官方 v0.6.0 新規，用 sidecar `sentence_evidence` 分數自動排 | 合規 |
| 字數裁切 ≤1020 |  | 驗證後再裁一次（改寫可能推超過 1024） | 合規 |
| Coverage gate（拒絕 finish_answer） |  TREC-RAG M2 | vital item 未寫完前不准收尾 | 見 §4 註記 |

### 寫手模型

| 模型 | 擁有者 | 涵蓋 | 引用 | 成本 | 判定 |
|---|---|---|---|---|---|
| **gpt-5.6-sol** |  | V_strict 0.414 | FS 96.4% / NS 0.3% | **Codex 訂閱額度，API $0** | ✅ 採用（與官方範例 Piika 同模型） |
| gpt-oss-120b | 共用 | V_strict 0.408 | FS 67.0% | NCHC 免費 | 涵蓋接近但引用差很多 |
| Llama-3.3-70B | wei | 涵蓋(嚴) 32.5% | hard 56.3% | — | 支持度不穩 |
| gpt-5.4-mini |  | 未報 | FS 89.6% | OpenAI API | 引用強 |
| Claude Fable 5 |  pilot | V_strict −5.2pp | FS 100% | — | ❌ 未過門檻（3 題 pilot 只贏 1 題） |
| Nemotron-3-Super-120B |  TREC-RAG M4 | 64.7%→64.2% | 39% | — | ❌ 2/4 criteria，未採用 |

---

## §4 已否決 / 已 killed 的方法

**這節最重要——避免重做別人已經證偽的東西。**

| 方法 | 誰試的 | 結果 | 教訓 |
|---|---|---|---|
| **Ettin-150m 重排** |  | 排行榜宣稱 +9pp，實測 0.58 vs 0.74（**反輸 17pp**） | 排行榜成績不一定適用自己的資料 |
| **子面向保留名額（quota）** |  | nDCG@10 崩到 **0.19** | 強制配額會摧毀前段排序 |
| 缺口補寫 |  | 0.408 → 0.393 | 層飽和，密集寫作已吃掉這個收益 |
| 讀更多文件 |  | 0.408 → 0.379 | **瓶頸在「怎麼寫」，不在資料量** |
| **Read-8 feedback（讀了再決定第二輪查詢）** |  | vs Blind ∆ = **−0.0038**，8–14 輸 | **文件回饋沒有淨增益，甚至讓排序訊號變差** |
| Retrieval-conditioned 整條 |  | nDCG@10 0.5929（五條裡最差），MRR/MAP/nDCG 全隊最弱 | 同上 |
| **深池 top-500 重排回 top-100** | 團隊 W2/W3 | 位移了 74.73% 原 top-100 的相關候選，分數變差 | **擴大候選池不是提升 Recall@100 的安全做法** |
| 三個 query rewriting/decomposition 實驗 | 團隊 W2/W3 | 全部因 judged@100 覆蓋率縮小而退步 | R 任務要慎用查詢改寫 |
| **Unprotected agentic candidate expansion** |  | Recall instability，收益難歸因 | 導致「縮小 agent 權限」的架構轉向 |
| Human-Like Document Find-and-Read |  | 3/8 pilot 完成 | 穩定性不足 |
| Sentence-Level Citation Re-attribution |  | 0/8 完成（contract failure） | 未評估，非否決 |
| Adaptive SPLADE Candidate Acquisition |  | 檢索有增益但引用掉 | Not selected |
| Adaptive Facet-Aware Variable-Depth |  | 引用 +0.090，**涵蓋 −0.030**，coverage gate FAIL | PASS but not selected |
| **Route B 自由 tool-calling agent** | wei | R nDCG@10 **0.2002**、R@1000 0.029（已排除實作缺陷：修過重試 bug、22 題重算三次一致） | agent 自搜的池太淺，**排序建構深度遠不及結構化 pipeline**；但生成端幾乎追平 |
| CE-only（不做 RRF） |  | 已淘汰 | RRF+CE 才有用 |
| Nemotron controller |  TREC-RAG | 2/4 pre-committed criteria | 維持 gpt-oss-120b |
| Claude Fable 5 寫手 |  | V_strict −5.2pp | 維持 Sol |

> ⚠️ **一個容易被誤讀的正面結果**： 的 TREC-RAG repo M2「coverage gate +18pp」被他自己查出
> **大部分來自 gate/scorer coupling**（用要被評分的清單去 gate）。改用 LLM 生成 checklist 後
> 誠實的 test-topic 期望值約 **+5pp**，不是 +18pp。

---

## §5 分層 Pipeline 建議（P0 → P5）

按「基本 → 優化」分層，每層都是**可獨立提交的完整系統**，風險與工作量遞增。

### P0 — 原始 baseline（對照組）
```
共用 agentic baseline 原封未改
```
- R：nDCG@10 0.6453 / R@1000 0.2561｜RAG：V_strict 0.262 / FS 48.3%
- 用途：所有 delta 的分母。**不建議提交**（缺 `run_desc`、固定深度，不合規）。

### P1 — 最小合規版
```
P0 + metadata.run_desc + 變深度 k + 引用按支持強度排序 + 字數裁切 ≤1020
```
- 分數不變，但**通過官方格式檢查**。這是保底提交。
- 工作量：小。**必做**。

### P2 — 穩健重排版（低風險，高 CP）
```
P1 + Cross-Encoder head 重排（只排 top-100，fusion 0.5，101–1000 原封）
```
- R：nDCG@10 **0.72 → 0.75**，Recall 依設計**完全不變**（0.0947 / 0.2561）
- RAG：證據換成 head-reranked Top-20 → Coverage +0.057、Strict +0.052、FS +0.036（受控實驗）
- **全隊唯一有「R 改善傳導到 RAG」受控證據的路線。風險最低，建議作為主提交的底盤。**

### P3 — 召回增強版
```
P2 + Query2Doc / Core Facet 多查詢建 Top-5000 深池
     + 【前段保護】前 200~900 名凍結
     + 【後段補召回】splice / tail expansion
```
- R：nDCG@10 維持 ~0.74–0.75，R@1000 **0.25 → 0.31（+25%）**
- 三種實作可選（ splice-200 /  901–1000 /  quality gate），**需先做 A/B 決定用哪個**
- 風險：中。必須驗證前段真的沒動。

### P4 — 生成最佳版
```
P2 或 P3 的檢索 +
  官方 nugget / LLM 檢查表分解 7–8 子面向
  → 讀 12 篇 × 2500 字
  → 【per-aspect + breadth-first】各面向各自搜尋、輪流分配字數（本線 0.4729 / 中位 994 詞）
  → 【自評補洞】預測 nugget → 批改 → 定向補洞（+8.9pp）
  → 【evidence ledger】引用逐字對應曝光文字
  → 逐句驗證 20 句/批 → 引用排序 → 裁切
  寫手：gpt-5.6-sol
```
- RAG：V_strict **0.262 → 0.414**、FS **48.3% → 96.4%**、NS 12.5% → 0.3%
- ** 已凍結此配置（W5Final），是目前唯一同時做到高涵蓋 + 高引用的版本**
- 待驗證：wei B2 的自評補洞疊在  的密集寫作之上是否還有增益（可能層飽和，如同  的「缺口補寫」）

### P5 — 全整合
```
P3 檢索 × P4 生成
```
- 需要先解 §7 的所有待辦。**時間可能不夠，P2×P4 應該是務實目標。**

---

## §6 為什麼數字不能直接比

| 維度 |  | wei |  |  |  |
|---|---|---|---|---|---|
| 生成模型 | gpt-5.6-sol | Llama-3.3-70B | 未載明 | gpt-5.4-mini | — |
| 判官模型 | gpt-oss-120b | 自有 | 「同一 evaluator contract」 | gpt-5.4-mini | — |
| 判官 prompt | RAGDoll 官方 | 自有 | RAGDoll | RAGDoll | — |
| 涵蓋指標 | V_strict（只算 vital） | 涵蓋(嚴) | Strict Coverage | **未報** | — |
| 證據深度 | 12 篇 × 2500 字 | per-aspect | 固定 Top-20 | median 5.5 篇 | — |
| qrels threshold | rel≥2（深度表） | 未載明 | 未載明 | rel≥2 | rel≥2（binary）/ graded（nDCG） |
| R 評的是什麼 | 提交檔 | **候選池**（非提交檔） | 候選池 | 官方 1000 | Top-5000 |

**具體後果**：
- wei 的 nDCG@10 0.7526 評的是完整重排候選池， 的 0.7435 評的是提交版——**不同東西**
- wei 的「涵蓋(嚴) 32.5%」與  的「V_strict 0.414」用不同判官、不同生成模型，**不能說  比較好**
-  完全沒有涵蓋數字，**無法納入生成端排名**
- 的 nDCG 用 graded grades（不加 `-l 2`），Recall 用 `-l 2` binary——他自己有明確分開，但別人不一定

> **建議**：統整前先跑一輪「統一 evaluator 重評」——用  那套（RAGDoll 官方 prompt × gpt-oss-120b × 官方 dev nuggets）
> 把所有人的答案檔重跑一次。這是所有跨人比較的前提。

---

## §7 提交前的硬性待辦

| # | 問題 | 誰發現 | 狀態 | 影響 |
|---|---|---|---|---|
| 1 | **`metadata.run_desc` 缺漏** — 共用 baseline 輸出缺此欄，官方 v0.6.0 要求 |  |  已補，**其他人未補** | 🔴 **全隊繳交檔目前不合規** |
| 2 | **變深度 per-narrative k** — 官方明令不得補滿固定深度 | （W3 查證 PR #13） | 只有 wei 有 `submission_variable_k.trec` | 🔴 R 任務退件風險 |
| 3 | **三軌融合單軌否決 bug** — topic 515 有 414 篇相關文件，BM25 #0 的正確文件被 CE(#58) + dense(#51) 兩票否決 → 融合後 #24 → 該題交出的 4 篇全落空。A/B1/B2 三版同一失敗（三角驗證，非雜訊） | wei | **未修** | 🔴 變深度提交整題歸零 |
| 4 | **B3 支持度回退** — 涵蓋 32.5%（Llama 線最高）但 hard 支持 56.3% | wei | **未修**。 的資料顯示這可能是**寫手模型問題不是寫法問題**（Sol 同樣寫長能維持 96.4%） | 🟡 B3 不能直接用 |
| 5 | **統一 evaluator** — 五個人五套判官 | — | 未做 | 🔴 無法決定用誰的 |
| 6 | **119 題正式跑** — 需先為 119 題產生檢查表（無官方 nuggets） |  | 已規劃（gpt-oss 產檢查表，免費；Sol 正式跑，API ≈$0） | 🟡 |
| 7 |  Top-20 兩組對照的最終選定條件不明確 | 本清冊 | 待確認 | 🟡 |
| 8 |  線無涵蓋率數字 | 本清冊 | 待補 | 🟡 |

---

## 附錄：路徑索引

| 內容 | 路徑 |
|---|---|
| 共用 baseline | `/peiju/`、`*/trec-rag-2026-agentic-rag-baseline-minimal-20260724T170610Z/` |
|  主 repo（Pi + integrated v1） | `/peiju/`，runs 在 `runs/trec-rag-2026/agentic-rag-integrated-v1-gpt54mini-dev22/` |
|  baseline 說明 | `/peiju/docs/agentic_rag_baseline.md` |
| 主實驗 | `andy/shaohuawu/trec-rag-2026/experiments/pi-serini-harness-agentic-rag/` |
| 專案地圖 | `andy/shaohuawu/trec-rag-2026/PROJECT_MAP.md`、`README.md` |
|  RAG 主線（W5Final） | `//team-stack-w4/`，配置在 `runs/ladder/W5Final` |
|  評估結果 | `//team-stack-w4/runs/eval/*.summary.json` |
|  檢查表 | `//team-stack-w4/checklist-dev22.jsonl` |
|  獨立 repo（tracing/coverage/M0–M5） | `/TREC-RAG/`，狀態見 `docs/PROJECT_STATUS.md` / `docs/ROADMAP.md` |
|  W5 交接 | `/decks/W5_CODEX_HANDOFF.md` |
| wei 各版本快照 | `wei/trec-rag-2026-agentic/versions/{A-official,B1-breadth,B2-nugget-loop,B3-enumerative,C-freeform-agent}/` |
| wei 版本對照表 | `wei/trec-rag-2026-agentic/versions/README.md` |
| wei 四模組版（Maverick 線，較舊） | `wei/trec-rag-2026-q2d-max/` |
|  merged v1 | `yizhen-merged-v1/merged-agentic-rag-v1/`，摘要在 `results/summary.md` |
|  baseline scaffold | `yizhen-baseline/trec-rag-baseline/` |
| 週報 | `Week 3 (7-13~7-17)/`、`Week 4 (7-20~7-24)/`、`Week 5 (7-27~7-31)/` |

---

*本清冊只做整理與對照，不下「誰比較好」的結論——因為 §6 的不可比性尚未解決。*
