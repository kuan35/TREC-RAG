# 統一評分器（Unified Evaluator）

**給全隊用的同一把尺。** 讓不同人的 RAG 答案檔可以互相比較。

`ragdoll_evaluate.py` 的 docstring 標題就是 "Unified group-comparable evaluator for RAG runs"。
本目錄把它搬進共用樹並參數化路徑，讓任何位置都能執行。

---

## 為什麼需要這個

R 任務的 nDCG / Recall 是 `trec_eval` 標準算法，本來就可比。
**但 RAG 任務的「涵蓋率」不是算出來的，是 LLM 判官逐條判出來的** —— 量測裝置的每個零件都會改變分數。

三個實際發生過的例子：

**① 同一份答案、同一個判官、同一份 nuggets，光是換分數定義就差 8.6pp**

```json
"coverage": {
  "strict_vital_score": 0.4137,   ← W5Final 報的 V_strict
  "strict_all_score":   0.4058,
  "vital_score":        0.4922,
  "all_score":          0.4826    ← W5Final 報的 A
}
```

**② 同一份答案，只換判官就差 3pp**

| run | 判官 | V_strict |
|---|---|---|
| R0-base | `codex:gpt-5.5` | 0.2326 |
| R0-base | `nchc:gpt-oss-120b` | **0.2623** |

**③ 同一批答案，只換 matcher，結論會翻**
 把 coverage matcher 從 keyword 改成 semantic embedding 後重評，
v1 從 48.6% → 46.3%，每題圖像從「20/22 進步」變成「15/22 進步、7/22 退步」。

所以不統一裝置的話，「誰的方法比較好」這個問題根本沒有答案。

---

## 這把尺釘死了什麼

| 零件 | 固定成 |
|---|---|
| 引用支持 prompt | RAGDoll `SUPPORT_EVAL_PROMPT`（verbatim import，非自寫） |
| 涵蓋 prompt | RAGDoll `NUGGET_ASSIGNER_SYSTEM` + `render_assign_prompt` |
| nugget 來源 | **官方 dev nuggets**（`data/nuggets/rag25-dev-nuggets.jsonl`，22 題共 1255 條，中位 53 條/題） |
| window | 10（RAGDoll `DEFAULT_WINDOW_SIZE`） |
| assign_mode | `support-grade-3` |
| 分數計算 | RAGDoll 自己的 `calculate_scores` |
| 判官 | 參數化，**預設 `nchc:gpt-oss-120b`（免費）** |
| 判官 temperature | 0.0 |

**主指標約定**：`strict_vital_score`（= V_strict，只算 vital nugget）為主，`all_score`（= A）為副。
引用看 `FS_rate`（完全支持，越高越好）與 `NS_rate`（無支持，越低越好）。

> ⚠️ **只適用 dev22**。119 題正式題目沒有官方 nuggets，`--coverage` 會跳過。
> 正式題目要另外產檢查表（見 INTEGRATION_LADDER.md 的 D7）。

---

## 怎麼用

### 重評 manifest 裡的全部
```bash
cd /path/to/team-copies
bash eval/score_all.sh
```

### 只重評指定幾個
```bash
bash eval/score_all.sh wei-B2 wei-B3
```

### 換判官（看判官敏感度）
```bash
JUDGE=codex:gpt-5.5 bash eval/score_all.sh wei-B2
```

### 單獨評一份不在 manifest 裡的檔
```bash
# 路徑必須是絕對路徑 —— evaluator 在 import 時會 chdir 到 TREC-RAG
/TREC-RAG/.venv/bin/python3 eval/ragdoll_evaluate.py \
  "$PWD/path/to/rag_output_trec_rag_2026.jsonl" \
  --out "$PWD/eval/results/my-run.nchc-gpt-oss-120b" \
  --judge nchc:gpt-oss-120b
```

### 看合併後的比較表
```bash
python3 eval/collect_table.py                 # 預設判官
python3 eval/collect_table.py --judge all     # 看判官之間的差異
python3 eval/collect_table.py --tsv table.tsv
```

`collect_table.py` 會同時讀兩處，兩者都是同一套 harness 產生的：
- `eval/results/` —— 本次重評的
- `//team-stack-w4/runs/eval/` ——  先前已評過的 15 份

---

## 輸入格式要求

答案檔必須是**官方 schema** 的 JSONL，每行至少：

```json
{
  "metadata": { "narrative_id": "14", ... },
  "answer":   [ { "text": "...", "citations": [0, 2] }, ... ],
  "references": ["docid1", "docid2", ...]
}
```

evaluator 讀 `metadata.narrative_id` / `answer[].text` / `answer[].citations` / `references`。
（已確認全隊現有的 dev22 答案檔都符合，不需 adapter。）

---

## 輸出

每份 run 產生三個檔，前綴為 `<label>.<judgetag>`：

| 檔案 | 內容 |
|---|---|
| `.summary.json` | 彙總（coverage / support / refs_metrics / judge_usage） |
| `.coverage.jsonl` | 逐題逐 nugget 的判定標籤 |
| `.support.jsonl` | 逐 (句, 文件) 對的 FS/PS/NS 判定 |

**可續跑**：中斷後直接重跑同一指令，evaluator 會讀既有的 `.coverage.jsonl` /
`.support.jsonl` 跳過已評過的部分。要完全重評就先刪掉那些檔。

---

## 成本與時間

判官用 NCHC `gpt-oss-120b`，**免費**，成本只有時間。

呼叫數 ≈ 引用 pair 數 + 134（涵蓋的呼叫數固定，因為 nugget 數固定）。
每次呼叫之間有 2 秒 pause（避免 rate limit），所以大致是 `呼叫數 × 2 秒`。

實測參考：W5Final（22 題、63 句/題、1507 個引用 pair）用了 1624 次呼叫、159 萬 prompt tokens、約 0.9 小時。

支持度判定需要抓文件全文（Pyserini `fetch_doc`），所以也要 `PYSERINI_API_TOKEN`。

---

## 環境需求

沿用 `/TREC-RAG` 的 venv 與 `.env.local`（需 `NCHC_API_KEY` 與 `PYSERINI_API_TOKEN`）。

路徑可用環境變數覆寫，預設指向本複本內：

| 變數 | 預設 |
|---|---|
| `TREC_RAG_DIR` | `<team-copies>//TREC-RAG` |
| `RAGDOLL_SRC` | `<team-copies>//RAGDoll/src` |
| `PY` | `<team-copies>//TREC-RAG/.venv/bin/python3` |
| `JUDGE` | `nchc:gpt-oss-120b` |
| `CODEX_BIN` |  codex-cli（只有 `--judge codex:*` 才會用到） |

換到別的機器時只要覆寫前兩個即可：

```bash
TREC_RAG_DIR=/my/TREC-RAG RAGDOLL_SRC=/my/RAGDoll/src bash eval/score_all.sh
```

---

## 檔案

| 檔案 | 用途 |
|---|---|
| `ragdoll_evaluate.py` | 評分器本體（ 原作，本目錄參數化路徑） |
| `manifest.tsv` | 要重評的答案檔清單，順序 = 執行優先序 |
| `score_all.sh` | 依 manifest 批次重評的驅動腳本 |
| `collect_table.py` | 合併所有 summary 成一張比較表 |
| `results/` | 重評輸出 |
