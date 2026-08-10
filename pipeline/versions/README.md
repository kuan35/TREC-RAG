# 整合階梯：一個版本一支程式

本目錄在 `integrated-pipeline/versions/`。每支 `V*.ts` 是一個**可直接執行的完整版本**，宣告自己的 POLICY 覆寫後呼叫共用的 runner。

```bash
bash scripts/run_ladder.sh V0                     # 全 22 題
bash scripts/run_ladder.sh V1 --limit-topics 1    # 單題 smoke
R_ONLY=1 bash scripts/run_ladder.sh V1            # 只跑檢索，跳過生成
```

輸出凍結在 `runs/ladder/<版本>/`，跑完不要回頭改。

---

## 為什麼是「覆寫」不是「複製整份 runner」

每個版本檔只寫**它自己要定案的那幾個旗標**，其餘 `...上一版` 繼承：

```ts
// V1.ts
import { POLICY as V0 } from "./V0";
export const POLICY: PolicyOverride = {
  ...V0,
  output_depth: 5000,   // ② 池深
  q2d_enabled: true,    // ① 查詢
  rerank_depth: 100,    // ④ head 重排
  fusion_dense: true,
};
```

好處：
- **一眼看出這一版改了什麼** —— diff 就是版本的定義
- **V5 ⊃ V4 ⊃ … ⊃ V0 由型別保證**，不會漏帶上一版的設定
- runner 有 bug 只要修一處，不用改六份

`runIterativeAgenticRag()` 開頭做 `POLICY = {...BASE_POLICY, ...o.policy}`，
一個 process 只跑一個版本，所以不會互相污染。
不傳 `policy` 就是 `BASE_POLICY`（最新全開狀態），舊的 `run_iterative_entry.ts` 行為不變。

---

## 版本

| 檔案 | 定哪個階段 | 相對上一版改了什麼 |
|---|---|---|
| `V0.ts` | 基準 | 全部可選模組關閉，重現共用 baseline |
| `V1.ts` | ④ + ①②⑥ | `output_depth` 1000→5000、`q2d_enabled`、`rerank_depth` 0→100、`fusion_dense` |
| `V2.ts` | ⑦⑧⑨ | `per_aspect_generation`、`reflection`、`breadth_first`、`llm_revise`、`reattribute` |
| `V3.ts` | ⑨⑩ | `verify_revise`（weaken, 20 句/批）、`revise_max_tokens` 3000→16384（修好 V2 從未生效的 grounded revision）、`verify` 16384、`answer` 24576、寫手換 Sol。**⑧ 維持 V2 的 per-aspect** —— 密集寫作實測輸 0.19 |
| `V4.ts` | ①⑤ | `facet_queries`、`splice_head_keep: 200` |
| `V5.ts` | ⑦ | `find_in_document`、`adaptive_budget`、`find_read_lines: 2000` |
| `V6.ts` | ⑨ | `evidence_ledger`、`ledger_min_support: 0.45`（事後檢核，保住 per-aspect）|
| `V7.ts` | 側翼 🏁 | 依 S1/S2/S4 驗收結果開旗標 |

**A/B 變體**（同階段的另一種做法，不在 ⊃ 鏈上）

| 檔案 | 階段 | 差別 |
|---|---|---|
| `V1b.ts` | ④ | 雙軌 BM25+CE、深度 300（正線是三軌、深度 100） |
| `V2b.ts` | ⑧ | `atomic_sentences`：一句一事實、**每句只引 1 篇**、≤18 詞、每面向 6 句（正線是列舉式 25–40 詞、最多引 3 篇）|
| `V4b.ts` | ⑤ | `splice_head_keep: 900`（正線 200） |
| `V5b.ts` | ⑦ | `fixed_topk_evidence: 20`（正線是篇內定位段落） |
| `V6b.ts` | ⑨ | `ledger_v2`：生成時強制、逐字引文（忠實移植自 annie/peiju）。正線 V6 是事後檢核 —— 差別是機制不是參數 |

**側翼**（先單獨跑、過門檻才把旗標加進 V7）

| 檔案 | 階段 | 做什麼 | 門檻 |
|---|---|---|---|
| `S1.ts` | ⑤ | `tail_reselect`：CE 讀過 rank 201–5000 全部 4800 篇後選 800 篇填 201–1000（前 200 逐字凍結）| R@1000 +0.02 且前 200 不變 |
| `S4.ts` | ⑧ | `enumerative_style`：句型從「一句一事實」換成「一句點名一個維度裡的每個成員」（25–40 詞），靠 ledger 擋掉沒證據的成員。**基準是 V6b 不是 V6** —— 這個旗標只進 dense/ledger 兩支 prompt，掛在走 per-aspect 的 V6 上不會有任何作用 | V_strict +3pp 且 hard 支持掉 <3pp（同時滿足）|

S4 有硬性前置：`enumerative_style` 沒有 ledger 會直接拋錯 —— 長句沒有 ledger 保護就是重演
hard 支持 −33.2pp 的那次失敗。每題的 `gen_trace.json` 會記 `style`（平均/中位句長、落在目標區間的比例），
驗收條件三不用另外算；非 S4 的版本也照記，才有 baseline 可比。


實測狀態：**V0 ✅ / V1 ✅** 單題 smoke 通過並驗證行為正確；V2–V5 已寫好未跑。

規格在 `specs/V0.md` … `specs/V5.md`，階段候選清單在 `BAKEOFF.md`。

### 已驗證的行為差異（單題 smoke，topic 14）

| | V0 | V1 |
|---|---|---|
| 候選池深度 | 1000 | **5000** |
| `fusion_scores.json` | 不存在（重排關閉） | **100 篇** |
| Query2Doc | — | **ok=true** |
| 變深度模式 | `relative_score` | **`ce_calibrated`** |
| 答案 | 10 句 / 216 詞 / 5 refs | 7 句 / 161 詞 / 6 refs |

V0 的 216 詞 / 5 refs 對照  baseline 實測的 209.9 詞 / 5.1 refs —— 成功重現。

---

## V3 起需要的東西

**寫手走 Codex sidecar**（ChatGPT 訂閱額度，API $0）：

```bash
LLM_WRITER_MODEL=codex:gpt-5.6-sol \
LLM_QUERY_MODEL=codex:gpt-5.6-sol \
bash scripts/run_ladder.sh V3
```

模型字串格式：`codex:<model>`（本機 sidecar）/ `openai:<model>`（走 API）/ 不加前綴 = NCHC。
sidecar 位址用 `SIDECAR_URL` 覆寫（預設 `http://127.0.0.1:8765`）。

**sidecar 拿不到時的退路**：`LLM_WRITER_MODEL=openai:gpt-5.6`（走 API 要錢），
或先不設寫手、用 `gpt-oss-120b` 跑完整版驗證方法本身（引用品質會差，但涵蓋率可比）。

**為什麼不全部用 Sol**：每次呼叫 shell 出一個 Codex CLI 行程，約 15s/次。
（sidecar 本身是真併發，實測 3 發併發 4.1s；序列的是 runner。）
V2 全開時每題約 95 次 LLM 呼叫（dev22 共 ~2100 次）→ 全用 Sol 要 8.7 小時。
V3 保留 per-aspect（它走 base client），Sol 只承接 revision 與 verify_revise，每題 ~5 次 → 0.5 小時。
所以只有**寫手**和**查詢生成**走 Sol，judge / 面向分解 / nugget 這些高頻角色留給 `gpt-oss-120b`。

---

## 每一版跑完要做的事

```bash
# 1. 檢索指標（runner 自動產生，三份 qrels 算術平均）
python3 -c "import json;print(json.load(open('runs/ladder/V1/metrics.json'))['arithmetic_mean_across_qrels'])"

# 2. 提交檔指標（變深度，這才是 R 任務實際被評的）
npx tsx scripts/eval_submission.ts runs/ladder/V1/submission_variable_k.trec

# 3. 答案品質（統一評分器，判官固定 nchc:gpt-oss-120b）
cd <team-copies>
/TREC-RAG/.venv/bin/python3 eval/ragdoll_evaluate.py \
  "$PWD/wei/trec-rag-2026-agentic/runs/ladder/V1/rag_output_trec_rag_2026.jsonl" \
  --out "$PWD/eval/results/V1.nchc-gpt-oss-120b" --judge nchc:gpt-oss-120b

# 4. 併進比較表
python3 eval/collect_table.py
```

寫一份 `runs/ladder/<版本>/VERDICT.md`：一句話結論 + 四個數字（nDCG@k / R@1000 / V_strict / FS）。
**沒過驗收也要寫** —— 負面結果對報告一樣有價值。

---

## POLICY 裡兩個容易忽略的旗標

| 旗標 | 作用 |
|---|---|
| `ce_dead_threshold: 0.5` | 整題最高 `ce_calibrated` 都達不到門檻 → CrossEncoder 對這題沒有鑑別力 → 該題退回純 BM25 名次。dev22 只有 topic 515 觸發。設 0 停用。掃描工具 `tools/sweep_fusion_fix.py` |
| `vark_relative_frac: 0.5` | 沒有 reranker 時（`rerank_depth=0`，例如 V0）變深度 k 的替代信心指標：分數 ≥ top1×此比例的文件數。官方禁止補滿固定深度，所以即使沒有 CE 也必須產生每題不同的 k |
