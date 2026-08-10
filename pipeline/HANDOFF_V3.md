# V3 交接說明（給曹君寬）

> ## ⚠️ 2026-08-01：V3 的內容變了，跑之前先看這段
>
> **原本的 V3 是「你的密集寫作取代 per-aspect」。我們用免費模型量過了，那個組合在
> 這條線上輸掉 —— 所以 V3 重寫了，現在不含密集寫作。**
>
> |                                     |         V_strict |     答案中位字數 |
> | ----------------------------------- | ---------------: | ---------------: |
> | V2（per-aspect + breadth-first）    | **0.4729** | **994 詞** |
> | 舊 V3（密集寫作，單次生成吃 12 篇） |           0.2824 |           683 詞 |
>
> 差 −0.1905，22 題輸 20 題。同判官（`nchc:gpt-oss-120b`）、同 nuggets、
> 兩邊寫手都是 gpt-oss-120b，所以不是模型差異。
>
> **這不是說你的方法不好，是前提不同。** 密集寫作在你那邊是把 245 詞拉到 693 詞、
> 把 0.262 拉到 0.414 的方法。這條線的 V2 走 per-aspect（每個面向各自 BM25 +
> 各自讀 4 篇 × 3 輪 + breadth-first 分配字數）已經寫到 994 詞、0.4729 ——
> 密集寫作接上來反而寫**短**了，也少了 per-aspect 的證據量。⑧ 的兩個做法不疊加。
>
> **你真正獨有、而且沒被取代的那半留下來了**：引用品質（FS 48.3% → 96.4%、
> NS 12.5% → 0.3%）。那來自 ⑨ 逐句驗證改寫 + ⑩ Sol 寫手，跟「怎麼寫」無關。
> **新的 V3 就是只拿這兩個，疊在 V2 上。**
>
> 所以你要跑的話，跑的是新版 —— 指令沒變（`bash scripts/run_ladder.sh V3`），
> 但 `versions/V3.ts` 的內容換了。下面這份文件其餘部分描述的是舊版，僅供對照。

**新 V3 = V2（per-aspect 生成）+ ⑨ 逐句驗證改寫 + 修好的 grounded revision + ⑩ Sol 寫手。**

這是整合階梯的第四階，前面三階（V0 基準 / V1 檢索全開 / V2 生成全開）都在同一個資料夾裡。

**順帶一提，我們在你的配置裡挖到一個坑，對你自己的 pipeline 可能也有用**：
`revise_max_tokens` 的預設值 3000 對「禁刪句 + 900 詞答案」根本不夠
（約 60 句要全部重吐一次）。爆掉之後 `groundedReviseAnswer` 回 null、靜靜退回
re-attribution，**log 上一行錯誤都不會有**。我們的 V2 22 題全部中招，
也就是說 0.4729 是在少一個模組的情況下拿到的。調到 16384 之後 22 題有 18 題真的走這條路。

---

## 路徑

```
/tmp2/intern/wei/team-copies/integrated-pipeline/
```

版本程式在最上層的 `versions/`，V3 就是 `versions/V3.ts`。

---

## 怎麼跑

**直接在主資料夾跑，不用複製** —— 你跟這邊是同一個 `intern` 帳號，寫得進來。
這樣結果就在同一個地方，不必事後搬檔（也不會漏搬）。

```bash
cd /tmp2/intern/wei/team-copies/integrated-pipeline

# 1. 先跑單題 smoke，確認 Codex sidecar 通了
LLM_WRITER_MODEL=codex:gpt-5.6-sol \
LLM_QUERY_MODEL=codex:gpt-5.6-sol \
OUTPUT_DIR=$PWD/runs/ladder/V3-smoke RUN_ID=V3-smoke \
bash scripts/run_ladder.sh V3 --limit-topics 1

# 2. smoke 過了再跑全 22 題（約半小時）
LLM_WRITER_MODEL=codex:gpt-5.6-sol \
LLM_QUERY_MODEL=codex:gpt-5.6-sol \
bash scripts/run_ladder.sh V3

# 3. 評分（判官固定，這支會自己找 venv 並併進比較表）
bash scripts/eval_ladder.sh V3
```

`npm install` 與 `.env.local`（NCHC_API_KEY + PYSERINI_API_TOKEN）都已經備好了，不用再弄。
開發資料（topics / qrels）腳本會自動往上找 `team-copies/kuan/TREC-RAG/data`。

輸出在 `runs/ladder/V3/`，評分結果在 `eval/results/V3.nchc-gpt-oss-120b.*`。

**三個不要動的地方**：

- 不要動 `runs/ladder/` 底下 V0 / V1 / V2 的資料夾 —— 那是已經凍結的基準
- 不要改 `eval/` 底下的評分器或判官設定 —— 換判官整個階梯就失去可比性
- 要改 `versions/V3.ts` 之外的共用程式前先講一聲 —— 那是所有版本共用的

**如果你想要完全隔離**（例如要改共用程式做實驗），再複製一份出去跑：

```bash
rsync -a --exclude node_modules --exclude runs \
  /tmp2/intern/wei/team-copies/integrated-pipeline/ \
  <你的路徑>/integrated-pipeline/
cd <你的路徑>/integrated-pipeline && npm install
```

那種情況跑完要把 `runs/ladder/V3/` 和 `eval/results/V3.nchc-gpt-oss-120b.*`
兩份都 rsync 回主資料夾，**第二份漏了 V3 就不會出現在比較表上**。

---

## V3 到底改了什麼

`versions/V3.ts` 全部內容就是這幾行（其餘 `...V2` 繼承）：

```ts
export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V3-citation-quality-sol",

  // ⑦⑧ 完全承 V2：per_aspect_generation / comprehensive_answer / reflection /
  //     breadth_first 都保持開著。dense_writing 保持關閉（實測輸 0.19）。

  // ⑨ 逐句驗證改寫 —— FS 96.4% 的關鍵一環
  verify_revise: true,
  verify_mode: "weaken",        // 沒支持的句子改寫成較弱說法，不是刪掉
  verify_batch: 20,             // 一次送 70 句會失敗

  // ⚠️ 三個 token 額度 —— BASE 的預設是照「200 詞答案」訂的，對 994 詞的答案全部不夠，
  //    而且失敗是**靜默**的。實測依據見 tools/dense_budget_probe.ts。
  //    走 Sol 的話這三個值無效（codex_llm 不送 maxTokens），只影響用 NCHC 的角色。
  revise_max_tokens: 16384,     // 3000 → 禁刪句要把 ~60 句全部重吐（V2 22/22 中招）
  verify_max_tokens: 16384,     // 8192 → 20 句/批的改寫
  answer_max_tokens: 24576,     // 8192 → 長 JSON 被截斷

  nugget_loop: false,           // 側翼 S2，不在這一版
};
```

**你的 `buildVerifyRevisePrompt` 原封搬過來**，`codex_llm.ts` / `openai_llm.ts` 也是你的原檔。
`buildDenseAnswerGenerationPrompt` 也在（35/35 條字串逐字相同），
只是正線不再用它 —— `dense_writing:true` 就能叫出來。

模型字串格式：`codex:<model>` = 本機 sidecar｜`openai:<model>` = 走 API｜不加前綴 = NCHC。
sidecar 位址用 `SIDECAR_URL` 覆寫（預設 `http://127.0.0.1:8765`）。

---

## 跑完要檢查什麼

| 檢查         | 門檻                                       | 怎麼看                                  |
| ------------ | ------------------------------------------ | --------------------------------------- |
| 完成度       | 22/22                                      | `validation.json` 的 `ok: true`     |
| 詞數         | 850–1010，**沒有任何一題超過 1024** | 見下面的指令                            |
| 寫手         | 真的是 Sol                                 | `config.json` 的 `llm_writer.model` |
| 檢索沒被動到 | 與 V2 差異 < 0.005                         | `metrics.json`                        |

```bash
# 詞數分布
python3 -c "
import json
w=[sum(len(s['text'].split()) for s in json.loads(l)['answer']) for l in open('runs/ladder/V3/rag_output_trec_rag_2026.jsonl')]
print(f'題數 {len(w)}  平均 {sum(w)/len(w):.0f}  最少 {min(w)}  最多 {max(w)}')
print('超過 1024 的題數:', sum(1 for x in w if x>1024))"

# 答案品質（統一評分器，判官固定 nchc:gpt-oss-120b —— 就是你原本那套）
# 這支會自己找到 TREC-RAG/.venv 的 python，也會把結果併進比較表，不用手動跑兩步
bash scripts/eval_ladder.sh V3
```

跑一次約 20 分鐘（22 題）。可中斷續跑 —— evaluator 會讀既有的
`.coverage.jsonl` / `.support.jsonl` 跳過已評過的部分。

---

## 跑完要做的最後一件事

在主資料夾跑就不用搬檔，`eval_ladder.sh` 已經把 V3 併進統一比較表了。
剩下的是寫一份 `runs/ladder/V3/VERDICT.md`：一句話結論 + 四個數字
（nDCG@k / R@1000 / V_strict / FS）+ **註明這一版不可完全重現**（Codex 橋沒有 temperature）。
**沒過驗收也要寫** —— 負面結果對報告一樣有價值。

**預期**：V_strict ≥ **0.4729**（V2 的水準，引用層不該傷涵蓋）、FS 顯著高於 V2。
另外看 `gen_trace.json` 的 `verify.mode` —— 要是 `llm_revise`，出現 `reattribute`
就代表 grounded revision 又靜默失敗了，回頭查 token 額度。

---

## 三個要注意的地方

**1. Codex 額度是共用的。** sidecar 是你的（`python3 -m src.sidecar`，127.0.0.1:8765，
`/health` 回 `{"ok": true, "model_loaded": true}`）。V3 跑全 22 題約 110–176 次 Sol 呼叫，
會和你自己的 run 競爭同一份額度。如果出現 rate limit 或空回應，大概是這個原因。

**2. 為什麼不是所有角色都用 Sol。** 每次呼叫 shell 出一個 Codex CLI 行程，約 15s/次。
（sidecar 本身是真併發，實測 3 發併發 4.1s；序列的是 runner 一題一題跑。）
V2 全開時每題約 95 次 LLM 呼叫（dev22 共 ~2100 次）→ 全用 Sol 要 8.7 小時。
新版 V3 保留 per-aspect（它走 base client，不是 writer），Sol 只承接 revision 與
verify_revise，每題 ~5 次 → 0.5 小時。
所以只有**寫手**和**查詢生成**走 Sol，judge / 面向分解留給 `gpt-oss-120b`。

**3. Codex 橋沒有 JSON mode 也沒有 temperature。**
`responseFormat:"json_object"` 會被忽略，靠 runner 既有的文字後備解析；
`temperature:0` 也沒生效，所以這一版**不可完全重現**。跑完在 VERDICT 註明。

---

## 這一版在整體裡的位置

| 版本         | 內容                                               | 狀態（7/31 22:00）                                                                                                         |
| ------------ | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| V0           | 基準 + 合規                                        | ✅**完整 dev22 跑完並評分** —— 提交檔 nDCG@k 0.6507 / V_strict 0.2274                                              |
| V1           | + Q2D + Top-5000 + 三軌 head 重排 + 變深度         | ✅**完整 dev22 跑完** —— 提交檔 nDCG@k **0.7436**（+9.3pp），生成端評分中                                    |
| V2           | + per-aspect + breadth-first + 禁刪句 + revision   | ✅**完整 dev22 跑完** —— 提交檔 nDCG@k **0.7493**、答案平均 **988 詞 / 29 句 / 28 refs**，生成端評分中 |
| **V3** | **+ 逐句驗證改寫 + 修好的 revision × Sol**  | **← 你跑這個**                                                                                                      |
| V4–V7       | + Core Facet / 讀證據升級 / evidence ledger / 側翼 | 已寫，未跑                                                                                                                 |
| S1、S4       | 側翼（尾段重選、列舉式句型）                       | 已寫，未跑                                                                                                                 |

V0 / V1 / V2 是**已經跑完整 dev22 的三份基準**，你的 V3 結果可以直接跟它們並排比。

你最需要對照的是 **V2**，因為新版 V3 就是 V2 再加一層引用品質：

|               |     V1 |               V2 |                             你的 V3 預期 |
| ------------- | -----: | ---------------: | ---------------------------------------: |
| 平均詞數      |    198 |              988 |                 與 V2 相當（不靠寫更長） |
| 平均句數      |     10 |               29 |                                       — |
| 平均 refs     |      6 |               28 |                                       — |
| 每題 Sol 呼叫 |     — |               — | **~5**（revision 1 + verify 3–4） |
| V_strict      | 0.2426 | **0.4729** |                      **≥ 0.4729** |
| NS            |     — |  **25.9%** |           顯著更低 ← 這才是這一版要打的 |

V2 已經把 1024 詞的預算用到 96%，所以 **V3 要贏 V2 靠的不是「寫更長」，是引用品質**。
V2 量到的痛點是 NS 25.9% —— 四分之一的引用完全沒有證據支持。
你的逐句驗證 + Sol 寫手在原線上把 NS 壓到 0.3%，那正是這裡缺的東西。

### 你接手前這邊剛修掉的東西（會影響你）

1. **`aspect_max_tokens` 1500 → 4096**（在 `V2.ts`，V3 繼承）。
   1500 在 gpt-oss-120b 上會讓 **75% 的生成呼叫回空**（`LLM_EMPTY_ASSISTANT_MESSAGE`）——
   它是推理模型，推理 token 也吃這個額度。V3 把 per-aspect 關掉了所以用不到這個參數，
   但你如果為了對照去開 per-aspect，記得這個坑。
2. **`run_ladder.sh` 最後一行的引號沒閉合**，會讓腳本在產物都寫完之後才報
   `unexpected EOF`、把成功的 run 標成失敗。19:15 已修，你複製到的是修好的版本。
3. 每題的 `gen_trace.json` 多了 `style` 欄位（句數、平均/中位句長、詞數）——
   你要檢查詞數分布可以直接讀它，不用自己算。

背景與完整設計：`README.md`、`docs/BAKEOFF.md`（10 階段 × 全隊候選對決表）、`docs/specs/V3.md`。
