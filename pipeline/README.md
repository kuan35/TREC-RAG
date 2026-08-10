# TREC RAG 2026 — 整合 Pipeline

**把全隊五個人的方法統整成一條 pipeline，八個版本，從最基礎到最強。**

一個資料夾裝完：程式、規格、評分器、分析工具。

截止日 **2026-08-08**。官方 119 題正式繳交結果在 `submission_official/`。

> 這份 pipeline 原本是獨立資料夾，現在整合進 `kuan35/TREC-RAG` repo 底下成為
> `pipeline/` 子目錄。文件裡凡是寫 `data/...`、`docs/PROJECT_STATUS.md`、
> `docs/ROADMAP.md` 這類路徑，指的是**上一層 repo 根目錄**（`../data/`、
> `../docs/`），不是 `pipeline/` 自己底下；`fusion_scores.json`、
> `metrics.json`、`submission_variable_k.trec` 這類則是跑起來後才產生的
> 執行期輸出檔，不是版控裡的靜態檔案。

> **實際採用去交官方 119 題的版本，不是下面表格裡的 V0–V7**——那八版是
> 早期的整合階段。R 用的是 `versions/VFs.ts` 的檢索設定（`VF` 原封繼承，
> 只用 `R_ONLY=1` 跑檢索、不碰它的生成設定）+ 深尾 CE 重排；RAG 用的是
> `W5c` 有界代理迴圈，程式在 `.w5fork/`，用 `.w5fork/scripts/w5c_official119.sh`
> 啟動。完整選版依據見 `VERSIONS.md` §2.5–2.6（R）與 §3.6（RAG）；
> dev22 最終數字見 repo 根目錄 `README.md`。

---

## 快速開始

```bash
npm install
cp <你的 .env.local> .                # 需要 NCHC_API_KEY、PYSERINI_API_TOKEN

bash scripts/run_ladder.sh V0 --limit-topics 1   # 單題 smoke
bash scripts/run_ladder.sh V0                    # 全 22 題
R_ONLY=1 bash scripts/run_ladder.sh V1           # 只跑檢索，跳過生成
```

輸出在 `runs/ladder/<版本>/`，跑完就凍結不要回頭改。

想快一點就分片平行跑。**片數不要超過手上的 Pyserini token 數**——限流是綁 token 的
（實測：同一瞬間 token A 被擋、token B 仍回 200；亂填 token 是 401）。

```bash
PYSERINI_TOKENS="$TOK_A,$TOK_B" bash scripts/run_ladder_par.sh V4 2   # 跑一趟
PYSERINI_TOKENS="$TOK" bash scripts/run_until_done.sh S1 2            # 反覆補到全完成
```

429 有兩種、對策相反，`retryDelay()` 同時處理：**偶發撞車**靠隨機抖動錯開（沒有抖動的話
兩片會同步睡、同步醒、再撞一次），**持續飽和**靠指數退避把總容忍撐到約 150 秒。S1 這種每題
搜幾十次的版本，一個 token 撐兩片還是會飽和到掉題——掉題不會毀掉整跑，用
`run_until_done.sh` 一輪一輪補就會收斂（剩的題越少，壓力越小）。

---

## 八個版本

每支是一個**可直接執行的完整系統**，同時產出兩個官方繳交檔
（`submission_variable_k.trec` + `rag_output_trec_rag_2026.jsonl`）。
用 `...上一版` 繼承，所以 **V7 ⊃ V6 ⊃ V5 ⊃ V4 ⊃ V3 ⊃ V2 ⊃ V1 ⊃ V0**，diff 就是版本的定義。

| 版本         | 定哪個階段 | 內容                                                              | 狀態                                                                    |
| ------------ | ---------- | ----------------------------------------------------------------- | ----------------------------------------------------------------------- |
| **V0** | 基準       | baseline + 合規                                                   | 完成（提交檔 nDCG@k 0.6507 / V_strict 0.2274）                       |
| **V1** | ④+①②⑥  | Q2D + Top-5000 + 三軌 head 重排                                   | 完成（提交檔 nDCG@k 0.7436 / V_strict 0.2426）                       |
| **V2** | ⑦⑧⑨     | per-aspect + breadth-first                                        | 完成（提交檔 nDCG@k 0.7493 /**V_strict 0.4729**，但 NS 25.9%） |
| **V3** | ⑨⑩       | 引用品質層（逐句驗證改寫 + 修好 grounded revision）× gpt-5.6-sol | 已重寫（原密集寫作版實測輸 V2 0.19，見下）                              |
| **V4** | ①⑤       | Core Facet 多查詢 + splice-200                                    | 已寫                                                                    |
| **V5** | ⑦         | 文件內段落定位 + 自適應預算                                       | 已寫                                                                    |
| **V6** | ⑨         | Evidence Ledger 事後檢核（保住 per-aspect 生成）                  | 已寫                                                                    |
| **V7** | 側翼    | 全整合                                                            | 已寫                                                                    |

A/B 變體：`V1b`（雙軌深度300）、**`V2b`（原子句：一句一事實一來源）**、`V4b`（tail-901）、`V5b`（固定 Top-20）、`V6b`（ledger 生成時強制，忠實移植）
側翼：`S1`（尾段重選）、`S4`（列舉式句型）—— 已寫好未跑

程式：**`versions/`**（就在最上層，另見該目錄的 README）
規格：`docs/specs/V0.md` … `V7.md`｜架構圖：`docs/ARCHITECTURE.md`

### 已驗證的行為差異（單題 smoke，topic 14）

|                        | V0                      | V1                          |
| ---------------------- | ----------------------- | --------------------------- |
| 候選池深度             | 1000                    | **5000**              |
| `fusion_scores.json` | 不存在（重排關閉）      | **100 篇**            |
| Query2Doc              | —                      | **ok=true**           |
| 變深度模式             | `relative_score`      | **`ce_calibrated`** |
| 答案                   | 10 句 / 216 詞 / 5 refs | 7 句 / 161 詞 / 6 refs      |

V0 的 216 詞 / 5 refs 對照  baseline 實測的 **209.9 詞 / 5.1 refs** —— 成功重現。

---

## 這是怎麼統整出來的

把 pipeline 拆成 **10 個階段**，每個階段列出全隊所有人的做法當候選，比出贏家，再串成版本序列。
完整候選清單（含各自實測數字與來源）在 **`docs/BAKEOFF.md`**。

已定案的階段：

| 階段    | 贏家                                                                                | 依據                                                                                                                                                                                                                                                                                                                                        |
| ------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ⑧ 寫作 | **per-aspect + breadth-first**（V2 那套）**句型仍在對決中（V2b）** | 本線實測 V_strict**0.4729**（答案中位 994 詞）vs 密集寫作 **0.2824**（683 詞），22 題贏 20 題。密集寫作是把 245 詞拉到 693 詞的方法，我們的線本來就已經寫得更長更廣。但 V2 的 **FS 只有 18.4%** —— 30 句 × 33 詞、每句引 1.7 篇，沒有單一文件能支持一個混來源的句子。`V2b` 測相反的句型（60 句 × 16 詞、每句 1 篇） |
| ⑩ 寫手 | **gpt-5.6-sol**                                                               | FS 67% → 96.4%、NS 5.9% → 0.3%，且 API $0                                                                                                                                                                                                                                                                                                 |
| ① 查詢 | **Q2D + Core Facet 多查詢**（每 Core 一條 initial query + blind 第二輪）      | facet 22–0 全勝；blind 第二輪 R@1000 0.2506 → 0.3052；Sol 產的查詢 0.309 vs 0.296                                                                                                                                                                                                                                                         |
| ⑤ 尾段 | **splice-200**                                                                | R@1000 +25%，nDCG@10 完全不變                                                                                                                                                                                                                                                                                                               |

待對決的階段：④ head 重排（7 候選）、⑦ 讀證據（6 候選）、⑨ 引用驗證（5 候選）。

**④⑤⑥ 可以離線比，幾乎免費** —— 都只是「對同一個候選池重新排序」，
凍結池子後可離線重算 + 評分，不重跑檢索、不打 LLM。`tools/sweep_fusion_fix.py` 已證明這條路可行。

---

## 目錄

```
integrated-pipeline/
├── README.md               本檔
├── versions/          ★★ 八個版本 + 四個變體 + 兩個側翼，一版一支程式 —— 從這裡看起
│   ├── README.md            版本說明與已驗證的行為差異
│   ├── V0.ts                基準 + 合規
│   ├── V1.ts                + 檢索全開
│   ├── V2.ts                + 生成全開
│   ├── V3.ts                + 逐句驗證改寫 + 修好 revision × Sol
│   ├── V4.ts                + Core Facet + splice-200
│   ├── V5.ts                + 篇內段落定位 + 自適應預算
│   ├── V6.ts                + Evidence Ledger 事後檢核
│   ├── V7.ts                + 側翼
│   ├── V1b/V2b/V4b/V5b/V6b.ts  A/B 變體
│   └── S1.ts / S4.ts        側翼
├── scripts/
│   ├── run_ladder.sh   ★    bash scripts/run_ladder.sh V0
│   └── eval_submission.ts   變深度提交檔的指標
├── eval/               ★    統一評分器（判官固定，不可改）
├── tools/
│   ├── sweep_fusion_fix.py ★ 融合修法離線掃描
│   ├── ablate_tracks.py    ★ 三軌融合消融（離線，0.6 秒）
│   ├── ledger_v2_check.ts    ledger 移植的斷言檢查
│   └── ce_bench.ts           CrossEncoder 吞吐量測
├── docs/
│   ├── BAKEOFF.md      ★    10 階段 × 全隊候選對決表
│   ├── INTEGRATION_LADDER.md  版本序列的策略說明
│   ├── PIPELINE_INVENTORY.md  全隊模組清冊與原始數據
│   └── specs/               每個版本與側翼的實作規格
└── src/                     共用程式（版本檔呼叫的東西）
    ├── llm/                 NCHC / OpenAI / Codex sidecar 三個 provider
    └── trec-rag-2026/
        ├── agentic-rag/
        │   ├── iterative_runner.ts  主 runner（POLICY 由版本檔注入）
        │   ├── nugget_loop.ts       自評補洞（側翼 S2，程式已在）
        │   └── citation_*.ts        引用驗證與 re-attribution
        └── retrieval/
            ├── query2doc.ts         Query2Doc 查詢擴展
            ├── find_in_document.ts  篇內段落定位（V5，移植自 peiju）
            ├── facet_queries.ts     Core Facet 多查詢（V4，忠實移植自 dynamic-core）
            ├── dynamic_core/        surface_query / unicode_order / case-folding（逐字複製）
            └── cross_encoder_rerank.ts / dense_rerank.ts
```

---

## 兩條硬性規則

### 1. 評分判官固定 `nchc:gpt-oss-120b`，不可改

生成端愛用什麼模型都行，但**量尺必須固定**。判官差異是實際量到的：

| 同一份`R0-base` 答案     |         V_strict |
| -------------------------- | ---------------: |
| `codex:gpt-5.5` 判官     |           0.2326 |
| `nchc:gpt-oss-120b` 判官 | **0.2623** |

**差 3.0pp** —— 比階梯上好幾階的增益還大。而且同一份答案光是換分數定義
（`strict_vital` / `strict_all` / `vital` / `all`）就差 **8.6pp**。

`//team-stack-w4/runs/eval/` 已有 15 份用這個判官評好的 run，`eval/collect_table.py` 直接沿用。

### 2. 模型依角色分配，不要全換 Sol

Codex 橋是 HTTP sidecar，每次呼叫 shell 出一個 Codex CLI 行程，很慢（約 15s/次）。
**sidecar 本身是真併發**（`ThreadingHTTPServer`，鎖只護計數器 —— 實測 3 發併發 4.1s，
序列化會是 12s）；會排隊的是 runner，一題一題、一次呼叫接一次呼叫。
所以下表的時數是 runner 的序列時間，不是橋的上限 ——
**兩個獨立的 run 可以同時打同一個 sidecar**，瓶頸在訂閱額度不在橋。

| 版本                                              |                              每題 LLM 呼叫 |     dev22 總計 |    全用 Sol（15s/次） |
| ------------------------------------------------- | -----------------------------------------: | -------------: | --------------------: |
| V2 全開                                           |                                        ~95 |          ~2100 | **8.7 小時** |
| **V3**（per-aspect 保留，但走 base client） | **~5**（Sol 只做 revision + verify） | **~110** | **0.5 小時** |

所以只有**寫手**和**查詢生成**走 Sol，judge / 面向分解 / nugget 這些高頻角色留給 `gpt-oss-120b`。

```bash
LLM_WRITER_MODEL=codex:gpt-5.6-sol LLM_QUERY_MODEL=codex:gpt-5.6-sol \
  bash scripts/run_ladder.sh V3
```

模型字串：`codex:<model>`（本機 sidecar）/ `openai:<model>`（走 API）/ 不加前綴 = NCHC。

---

## 每一版跑完要做的事

```bash
# 1. 檢索指標（runner 自動產生，三份 qrels 算術平均）
python3 -c "import json;print(json.load(open('runs/ladder/V1/metrics.json'))['arithmetic_mean_across_qrels'])"

# 2. 提交檔指標（變深度，這才是 R 任務實際被評的）
npx tsx scripts/eval_submission.ts runs/ladder/V1/submission_variable_k.trec

# 3. 答案品質（統一評分器）
python3 eval/ragdoll_evaluate.py "$PWD/runs/ladder/V1/rag_output_trec_rag_2026.jsonl" \
  --out "$PWD/eval/results/V1.nchc-gpt-oss-120b" --judge nchc:gpt-oss-120b

# 4. 併進比較表
python3 eval/collect_table.py
```

寫一份 `runs/ladder/<版本>/VERDICT.md`：一句話結論 + 四個數字
（nDCG@k / R@1000 / V_strict / FS）。**沒過驗收也要寫** —— 負面結果對報告一樣有價值。

---

## 已證偽的方向（不要重做）

| 方法                                    | 誰試的         | 結果                                                        |
| --------------------------------------- | -------------- | ----------------------------------------------------------- |
| Ettin-150m 重排                         |                | 排行榜宣稱 +9pp，**實測 0.58 vs 0.74，反輸 17pp**     |
| 子面向保留名額（quota）                 |                | nDCG@10**崩到 0.19**                                  |
| 缺口補寫 / 讀更多文件                   |                | 0.408 → 0.393 / 0.379 —— 瓶頸在「怎麼寫」不在資料量      |
| Read-8 feedback（讀了再決定第二輪查詢） |                | vs Blind**−0.0038，8–14 輸**，無淨增益              |
| 深池 top-500 重排回 top-100             | 團隊 W2/W3     | 位移**74.73%** 原 top-100 的相關候選                  |
| 三軌融合的「每軌保底」/ 降低 RRF k      | 本專案離線實測 | 動 21/22 題、提交檔 nDCG@k**−0.0113**；降 k 單調變差 |
| Route B 自由 tool-calling agent         | wei            | R nDCG@10**0.2002**（結構化版 0.75）                  |

完整清單（18 條）見 `docs/PIPELINE_INVENTORY.md` §4。

---

## 原始實作的來源與落差

**28 支共用程式裡，22 支與原檔逐字相同**（0 行差異）：三個 LLM provider、cross-encoder /
dense 重排、Query2Doc、citation_verify / reattribute、nugget_loop、評分器。
`prompts.ts` 的密集寫作 prompt 也是 35/35 條字串逐字相同（雖然實測後正線改用 per-aspect，prompt 本身仍原封留著，`dense_writing:true` 就能叫出來）。

以下是**實作與原版不同**的部分 —— 這張表在 2026-08-01 重新查證過，先前的版本有兩處記錯：

| 階段                 | 原實作在哪                                                                                                                                     | 我們的狀況                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ⑨ evidence ledger   | `annie/peiju/src/trec-rag-2026/agentic-research/`（`finalize_research.ts` + `session_state.ts` + `schemas.ts`）                        | **已忠實移植** → `evidence_ledger_v2.ts`。2026-08-01 起放在 **V6b** 而不是主幹 V6 —— 不是移植品質問題，是它「單次生成吃 12 篇固定證據包」的結構會取代 per-aspect，而那個結構實測輸 0.19。主幹 V6 改走事後檢核，忠實版單獨量。她的 `record_evidence.ts` 在原 repo 是 untracked、沒進版控 —— 照 schema + 測試斷言重建                                                                                                                                                                                                                                                                                  |
| ⑦ 篇內段落定位      | `annie/peiju/.../agentic-research/find_in_document.ts`（79 行）`/tmp2/intern/kuan/TREC-RAG/src/passages.py`（136 行，512 詞 chunk + BM25） | **已忠實移植** → `find_impl:"lines"`（V5 預設）。原本自建的字元視窗版保留成 `find_impl:"windows"`，切旗標就能比。kuan 的 Python 版是第三種做法，尚未移植                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| ① Core Facet 多查詢 | `andy/shaohuawu/.../worktrees/pi-serini-dynamic-core/`                                                                                       | **已忠實移植** → `facet_queries.ts`。**逐字複製（md5 相同）**：9 支 prompt、15 支 schema、`src/lib/json_validation.ts`（他的 `compileJsonValidator`，相依 typebox）、`surface_query.ts` / `unicode_order.ts` / `unicode_case_folding.ts` + Unicode 17.0 case-folding 對照表。流程照他的四段走：拆解 → 確定性檢查 + 語意驗證 → repair → **repair 後再驗一次** → 每 Core 一條 initial query（8 條確定性檢查）→ **`blind_reformulation` 第二輪**（他實測最佳：R@1000 **0.3052**）。沒搬的只有可重現性機具（DurableArtifactStore / JCS / preflight / planned calls），與方法無關 |

**三個階段現在都是原作者的方法**，我們自建的只剩下不屬於任何人的整合層
（POLICY 覆寫機制、版本檔、splice 前段保護、離線分析工具）。

### 仍然缺的產物（只有程式或數字，沒有中間檔）

| 缺口                                           | 影響                                                                                                                                                                                                                                           |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W5 的 protected-head / Top-20 答案檔不在複本裡 | ④ 的傳導效應數字來自週報投影片，非可驗證產物                                                                                                                                                                                                  |
| 122 個 Core Facet 的凍結 inventory 不在複本裡  | andy 的 run（`runs/dynamic-core-stage1-formal-1116627-22topics/`）只留下 `trec-eval-v1/` 的指標，`topics/` 與 `runtime/` 都是空的。他的 22 題實測仍可引用：R@1000 original_bm25 **0.2506** → observation_blind **0.3052** |
| Codex sidecar 是常駐服務，不在複本裡           | V3 起需自行啟動；退路見上                                                                                                                                                                                                                      |
