# 實作規格：V0 → V7 版本階梯

每個版本一個檔案，**照順序做**，每版只改一個地方。
V7 ⊃ V6 ⊃ V5 ⊃ V4 ⊃ V3 ⊃ V2 ⊃ V1 ⊃ V0。

A/B 變體（同階段的另一種做法，不在包含鏈上）：V1b、V2b、V4b、V5b、V6b。

配套：[../PIPELINE_INVENTORY.md](../PIPELINE_INVENTORY.md)（模組來源與原始數據）｜[../INTEGRATION_LADDER.md](../INTEGRATION_LADDER.md)（策略層說明）｜[../eval/](../eval/)（統一評分器）

---

## 讀原始碼之後的三個修正

寫這批規格之前實際讀了 `iterative_runner.ts`（237 行）與  的對應檔，
修正了策略層文件裡的兩個錯誤，也發現了一個讓實作變簡單很多的事實。

### ① 「CE 頭部重排」和「三軌融合」是同一個機制，不是兩階

`rerankTopOfRanking()` 已經是：

```ts
const head = ranking.slice(0, depth);   // depth = POLICY.rerank_depth = 100
const tail = ranking.slice(depth);      // 101-5000 原封不動
...
return [...newHead, ...tail]
```

**這就是的 fixed-candidate head reranking**（只排 top-100、保留 101–1000、Recall 依設計不變）。
你的版本只是訊號更多：BM25 名次 + CE 名次 + dense 名次三軌 RRF，她是單一 CE。
所以兩者合併成一階，不拆。

### ② 很多模組你已經寫好了，只是沒被單獨量測過

| 模組                          | 狀態                                                                              |
| ----------------------------- | --------------------------------------------------------------------------------- |
| Top-5000 深池                 | ✅`POLICY.output_depth = 5000`，`search()` 深度也是 5000                      |
| 三軌融合 head 重排            | ✅`rerankTopOfRanking()`                                                        |
| Query2Doc                     | ✅`POLICY.q2d_enabled`，`generateQuery2Doc()`                                 |
| 變深度提交                    | ✅`writeVariableKSubmission()`，`vark_threshold:0.5, min:4, max:15`           |
| **自評補洞（側翼 S2）** | ✅`POLICY.nugget_loop`，`predictNuggets()` / `findNuggetGaps()`             |
| breadth-first 預算            | ✅`POLICY.breadth_first`                                                        |
| 禁止刪句                      | ✅`POLICY.revise_never_drop`                                                    |
| `metadata.run_desc`         | ✅ 已寫入（`run_desc: POLICY.retrieval_policy`）—— **你的輸出是合規的** |
| 字數上限事後複查              | ✅ runner 尾端重新套用`max_answer_words`                                        |

**所以大部分版本只是 POLICY diff，不用改架構。**

### ③ 移植方向：把  的生成端搬進你的 repo

兩邊互補，且搬運量差很多：

|               | 你的 repo                                                   |  的 repo                                                                 |
| ------------- | ----------------------------------------------------------- | ---------------------------------------------------------------------------- |
| LLM providers | 只有`nchc_llm.ts`                                         | **`codex_llm.ts` + `openai_llm.ts`**（Sol 橋）                     |
| 生成 prompt   | per-aspect / comprehensive / reflection / grounded-revision | **`buildDenseAnswerGenerationPrompt` + `buildVerifyRevisePrompt`** |
| 檢索          | Q2D、Top-5000、三軌融合、變深度、CE、dense                  | 只有 BM25 + weighted RRF（`output_depth:1000`）                            |

搬  → 你：**2 個 LLM 檔 + 2 個 prompt builder**。
反向搬要移植整個檢索層。**方向確定：整合基地 = 你的 repo。**

---

## 版本總表

| 版本 | 定哪個階段 | 內容 | 實作方式 |
|---|---|---|---|
| [V0](V0.md) | — | 全部模組關閉 ≈ 共用 baseline | POLICY diff |
| [V1](V1.md) | ④ + ①②⑥ | Q2D + Top-5000 + 三軌 head 重排 + 變深度 | POLICY diff（程式已存在） |
| [V2](V2.md) | ⑦⑧⑨ | per-aspect + breadth-first + 禁刪句 + revision | POLICY diff |
| [V3](V3.md) | ⑨⑩ | 逐句驗證改寫 + 修好 grounded revision × gpt-5.6-sol（**⑧ 維持 V2 的 per-aspect** —— 密集寫作實測輸 0.19）| 移植 + POLICY |
| [V4](V4.md) | ①⑤ | Core Facet 多查詢 + splice-200 前段保護 | 新模組 `facet_queries.ts` |
| [V5](V5.md) | ⑦ | 文件內段落定位 + 自適應預算 | 新模組 `find_in_document.ts` |
| [V6](V6.md) | ⑨ | Evidence Ledger **事後檢核**（生成時強制版在 V6b）| 新模組 `evidence_ledger.ts` |
| [V7](V7.md) | 側翼併入 🏁 | 通過驗收的側翼 | POLICY |

### A/B 變體（同階段的另一種做法）

| 變體 | 階段 | 與正線的差別 |
|---|---|---|
| [V1b](V1b.md) | ④ | 雙軌（BM25+CE）深度 300，而非三軌深度 100 |
| [V2b](V2b.md) | ⑧ | 原子句：一句一事實、**每句只引 1 篇**、≤18 詞，而非列舉式長句（33 詞、1.7 篇）|
| [V4b](V4b.md) | ⑤ | 前 900 凍結只換 901–1000，而非前 200 凍結 |
| [V5b](V5b.md) | ⑦ | 固定取排序前 20 篇，而非篇內定位段落 |
| [V6b](V6.md) | ⑨ | **生成時強制**逐字引文（忠實移植 annie/peiju），而非事後檢核。代價是取代 per-aspect |

### 側翼實驗（過門檻才進 V7）

[S1](S1.md) 尾段重選｜[S2](S2.md) 自評補洞｜~~S3~~（已升格為 [V6](V6.md)）｜[S4](S4.md) 列舉式句型（基準是 **V6b**）

**排序理由**：V1/V2 是免費的（程式已存在，只改 POLICY），先做並取得乾淨的歸因；
V3 要移植；V4–V6 要新寫模組。由便宜到貴、由已驗證到未驗證。

---

## 模型角色分配

**不要全部換成同一個模型。** 依角色分配，理由是呼叫量與證據。

| 角色                                 | 建議模型                                  |     呼叫量/題 | 理由                                                                      |
| ------------------------------------ | ----------------------------------------- | ------------: | ------------------------------------------------------------------------- |
| **寫手（revision + 逐句驗證）** | **`codex:gpt-5.6-sol`**          | 4–5（V3 起） |  實測 FS 67% →**97.4%**、NS 5.9% → **0.6%**，決定性。<br>⚠️ 答案本體由 per-aspect 產生、走 base client，writer 只做改寫層 |
| **Query2Doc / facet 查詢生成** | **`codex:gpt-5.6-sol`**           |          1–2 |  實測「Sol 產生的查詢比 gpt-oss 好」，**R@1000 0.309 vs 0.296** |
| judge（證據夠不夠 + follow-up）      | `nchc:gpt-oss-120b`                     |  3（最壞 15） | 任務受限（回 JSON、4–12 token 關鍵字），免費，量大                       |
| 面向分解 / nugget 預測               | `nchc:gpt-oss-120b`                     |          1–2 | 量大；可另測 Sol 是否更好                                                 |
| per-aspect 句子生成（V2）            | `nchc:gpt-oss-120b`                     | **~36** | 量太大，見下                                                              |
| nugget 補洞（S2）                    | `nchc:gpt-oss-120b`                     | **~47** | 同上                                                                      |
| **評分判官**                   | **`nchc:gpt-oss-120b`（不可改）** |            — | 見下                                                                      |

### 為什麼不能全用 Sol：呼叫量

Codex 橋是 **HTTP sidecar**（`POST {baseUrl}/llm`，body 只有 `{prompt, model}`），
每次呼叫 shell 出一個 Codex CLI 行程，約 15s/次，timeout 320s。

**sidecar 不是序列化的** —— `ThreadingHTTPServer`，`_codex_lock` 只護計數器，
`subprocess.run` 在鎖外面。實測（假 CLI，單發 4s）3 發併發總耗時 **4.1s**，
序列化會是 12s。真正一次只做一件事的是 **runner**：一題一題、一次呼叫接一次呼叫。
所以「全用 Sol 要 8.7 小時」是 runner 的序列時間，不是橋的吞吐上限 ——
**兩個獨立的 run 可以同時打同一個 sidecar**，那時的瓶頸是訂閱額度與 rate limit。
（`/rerank` 的 `_encoder_lock` 才是真序列化，兩個 run 同時重排會排隊。）

每題 LLM 呼叫數（從 `iterative_runner.ts` 數出來）：

| 版本                                          |      每題呼叫數 |         dev22 總計 |       若全用 Sol（15s/次） |
| --------------------------------------------- | --------------: | -----------------: | -------------------------: |
| V2 全開（per-aspect + reflection）            |             ~95 |              ~2100 |      **8.7 小時** ❌ |
| V2 + S2（加 nugget_loop）                     |            ~142 |              ~3100 |       **13 小時** ❌ |
| **V3（per-aspect 保留，但走 base client）** | **~5** | **~110** | **0.5 小時** ✅ |

**V3 的 per-aspect 生成收的是 base client**（`generatePerAspectAnswer(…llm:a.llm…)`），
writer 只承接 grounded revision 與 verify_revise，所以 Sol 的呼叫數掉一個數量級 ——
這就是為什麼  用得起 Sol，也是為什麼 Sol 應該從 V3 才全面進場。

### Codex 橋的三個限制（實作時要處理）

| 限制                                   | 影響                                    | 對策                                                                                           |
| -------------------------------------- | --------------------------------------- | ---------------------------------------------------------------------------------------------- |
| **沒有 JSON mode**               | `responseFormat:"json_object"` 被忽略 | 靠現有的`extractObjectCandidate()` 文字後備；解析失敗率會上升，把 `maxRequestRetries` 調高 |
| **沒有 temperature / maxTokens** | 失去`temperature:0` 的可重現性        | 接受；在 VERDICT 註明該版不可完全重現                                                          |
| **慢**（每次 shell 出 CLI）      | 高頻角色會拖垮整跑                      | 高頻角色留給`nchc:gpt-oss-120b`                                                              |

### ⚠️ 評分判官不可更改

**`nchc:gpt-oss-120b` 是硬性約定。**

 已有 **15 份** run 用這個判官評好（`//team-stack-w4/runs/eval/`），
`eval/collect_table.py` 直接沿用。換判官等於全部作廢。

而且判官差異是**實際量到的**，不是理論疑慮 —— 同一份 `R0-base` 答案：

| 判官                  |         V_strict |
| --------------------- | ---------------: |
| `codex:gpt-5.5`     |           0.2326 |
| `nchc:gpt-oss-120b` | **0.2623** |

**差 3.0pp** —— 比階梯上好幾階的增益還大。

生成端愛用什麼模型都可以，但量尺必須固定。

---

## 共用約定

### 目錄與命名

```
runs/ladder/<版本>/            # 每版一個目錄，跑完就凍結不再改
  config.json                  # runner 自動寫，含完整 POLICY 快照
  candidate_pool_top5000.trec  # 候選池（診斷用）
  submission_variable_k.trec   # ← R 任務實際繳交檔
  rag_output_trec_rag_2026.jsonl  # ← RAG 任務實際繳交檔
  metrics.json                 # 三份 qrels 的檢索指標
  topics/<qid>.*               # 逐題 trace
```

`RUN_ID` 用版本名，例如 `V1`、`V3`、`V4`。

### 執行

```bash
cd wei/trec-rag-2026-agentic
TOPICS_PATH=<rag25-topics-dev.tsv> QRELS_DIR=<rag25-dev-umbrela-qrels/> \
  OUTPUT_DIR=runs/ladder/V1 RUN_ID=V1 bash scripts/run_dev22.sh
```

R 任務快速迭代（跳過生成）可加 `R_ONLY=1`。

### 驗收流程（每版跑完都要做）

```bash
# 1. 檢索指標（runner 自動產生，三份 qrels 算術平均）
python3 -c "import json;print(json.load(open('runs/ladder/V1/metrics.json'))['arithmetic_mean_across_qrels'])"

# 2. 提交檔指標（變深度，不是候選池）
npx tsx scripts/eval_submission.ts runs/ladder/V1/submission_variable_k.trec

# 3. 答案品質（統一評分器）
cd <team-copies>
/TREC-RAG/.venv/bin/python3 eval/ragdoll_evaluate.py \
  "$PWD/wei/trec-rag-2026-agentic/runs/ladder/V1/rag_output_trec_rag_2026.jsonl" \
  --out "$PWD/eval/results/V1.nchc-gpt-oss-120b" --judge nchc:gpt-oss-120b

# 4. 併進比較表
python3 eval/collect_table.py
```

**主指標**：R 看 `submission_variable_k.trec` 的 nDCG@k 與候選池的 Recall@1000；
RAG 看 `strict_vital_score`（V_strict）與 `FS_rate`。

### 凍結原則

跑完一版就把 `runs/ladder/<版本>/` 整個保留，**不回頭改**。
下一版新開目錄。這樣任何時候都能回去比對，也隨時能拿最後一版去繳交。

### 沒過驗收怎麼辦

每個規格檔都有「退回條件」。掉超過門檻就**停在上一版**，不要硬推。
把失敗的結果也寫進 `runs/ladder/<版本>/VERDICT.md`（一句話結論 + 數字），
這是負面結果，對報告一樣有價值。

---

## 已知資料缺口

寫這批規格時讀不到、但不影響實作的東西，列出來避免以為漏看：

| 缺口                                                                   | 影響                                                                                                                                                                                                 |
| ---------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ** W5 的 protected-head / 官方 Top-20 答案檔不在這份複本裡** | 只有`yizhen-merged-v1`（W4 時期）。所以 V1 引用的「傳導效應」數字來自她的週報投影片，不是我能驗證的產物                                                                                            |
| ** W5 integrated-v1 的答案檔不在該目錄頂層**                | `agentic-rag-integrated-v1-gpt54mini-dev22/` 底下只有 `topics/`、`ragdoll/`、`r-materialization/`，沒有 `rag_output_*.jsonl`。她的 evidence ledger（S3）要實作時得先問她拿實際的產物或程式 |
| ** 的 sidecar 服務本身**                                     | `codex_llm.ts` 在複本裡，但 sidecar 是跑在他機器上的常駐服務（tmux `sidecar`）。V3 實作前要先確認怎麼起                                                                                          |
| **Core Facet 的凍結 inventory**                                       | 週報說 122 個 facets 已凍結，但複本裡的 run 目錄只留下 `trec-eval-v1/` 的指標，`topics/` 與 `runtime/` 都是空的。**影響已降低**：9 支 prompt 與 15 支 schema 都逐字搬過來了，是用原規格重產而不是重新設計。他的 22 題實測仍可引用（R@1000 0.2506 → 0.3052） |
