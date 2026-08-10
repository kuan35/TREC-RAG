/**
 * V7 — 全整合最強版 🏁
 *
 * V6 的全部 + 通過驗收的側翼模組。
 *
 * ⚠️ V5 的實際內容取決於側翼實驗結果。每個側翼都有獨立門檻，沒過就維持 false ——
 *    所以 V7 保證 ≥ V6，不會因為塞了壞模組而倒退。
 *    四個側翼全沒過的話 V7 就等於 V6，那也是誠實的結論。
 *
 * 側翼與門檻（規格見 specs/S1.md .. S4.md）：
 *
 *   S1 尾段重選   CE 對 rank 201–5000 重排，選 800 篇填 201–1000
 *                 門檻：R@1000 相對 V6 +0.02 以上，且前 200 名不變
 *                 依據：（ recall funnel —— internal 5000 的 R=0.4752 掉到
 *                       官方 1000 的 R=0.2972，−0.178 是整條管線最大單點損失，
 *                       而目前 201–1000 只是 RRF 分數排序，沒有模型看過 1001–5000
 *                 ⚠️ 成本陷阱：必須用 search snippet 而非全文，
 *                    否則 119 題 × 4800 篇的抓取會被 rate limit 打死
 *
 *   S2 自評補洞   nugget_loop（程式已存在，只要開旗標）
 *                 門檻：V_strict 相對 V6 +2pp 以上
 *                 ⚠️ 可能層飽和 —— 你的 +8.9pp 是在「答案還短、有空間補」時取得的；
 *                    V3 之後已寫到 900–1010 詞貼近上限，補了可能被 max_answer_words 裁掉。
 *                    的缺口補寫疊在密集寫作上是無效的（0.408→0.393）。
 *                    要看 gen_trace.json 的 nuggets.gap_count 是否趨近 0。
 *
 *   S3 evidence ledger   引用逐字對應曝光文字 + claim 等於句子
 *                 門檻：FS 不掉，且讓 S4 可行
 *                 ⚠️ V3 用 Sol 已經 FS 96.4%（比 （ 89.6% 還高），
 *                    S3 單獨看可能沒有提升空間。它真正的目的是當 S4 的保護。
 *                 實作見 src/trec-rag-2026/retrieval/find_in_document.ts
 *
 *   S4 列舉式句型  一句點名一個維度裡的每個成員（25–40 字）
 *                 門檻：涵蓋 +3pp 以上，且 hard 支持掉幅 < 3pp（兩個條件同時滿足）
 *                 依據：B3 單獨用時涵蓋(嚴) 25.6% → 32.5%，但 hard 支持 89.5% → 56.3%
 *                 硬性前置：必須先過 S3（沒有 ledger 保護就用列舉式太危險）
 *
 * 依賴：S4 依賴 S3。S1、S2 各自獨立。
 * 時間不夠時的優先序：S2 → S1 → S3 → S4（S2 最便宜且程式已在；S4 最貴風險最高）
 *
 * run_desc 要誠實反映實際納入的側翼 —— 改下面的旗標時記得同步改 retrieval_policy。
 *
 * 規格：specs/V7.md
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V6 } from "./V6";

export const POLICY: PolicyOverride = {
  ...V6,
  retrieval_policy: "V7-full",

  // ---- 側翼：跑完各自的驗收才改成 true ----
  // S2 自評補洞（程式已存在於 nugget_loop.ts，只要開旗標）
  nugget_loop: false,

  // S1 尾段重選 / S3 evidence ledger / S4 列舉式句型 —— 模組尚未實作，
  // 見 specs/S1.md、S3.md、S4.md。實作後在這裡加對應旗標。
};

// V3 起寫手與查詢生成改走 Codex sidecar（ChatGPT 訂閱額度，API $0）。
// judge / 面向分解 / nugget 這些高頻角色留在免費的 NCHC。
// V3 把 per-aspect 關掉改單次密集寫作後，每題 Sol 呼叫從 ~95 掉到 ~5，這才用得起。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
