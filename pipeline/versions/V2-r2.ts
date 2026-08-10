/**
 * V2-r2 — V2 + 引用驗證，模式用 `reattribute`：**一個字都不改，只改引用**
 *
 * ── 這一版是三種模式裡唯一不用拿涵蓋去換的 ──
 *
 *   weaken       改寫成更弱的說法   動的是「過度延伸但有部分支持」的句子 —— 這類很多，
 *                                  而且它們**正在涵蓋 nugget**。實測扣涵蓋 8–10pp（V3 0.3719）
 *   drop         刪掉完全沒支持的   刪的是模型憑空生的句子，本來就配不到 nugget，傷得比 weaken 小
 *   reattribute  只改引用           文字不動 → nugget 是拿整篇文字比對的 → **涵蓋不可能掉**
 *
 * ── 依據 ──
 *
 * 純後處理版（`tools/split_citations.py --reattribute`，用詞彙重疊猜歸屬）已經量過：
 *
 *   V2         V_strict 0.4729   FS 18.3%
 *   V2split3   V_strict 0.4867   FS 37.6%     ← 涵蓋不減反增
 *
 * 那還只是「詞彙重疊」的粗糙做法。這一版把同一件事交給模型：它看得到完整的證據原文，
 * 判斷「這句到底被哪一篇支持」會準得多，FS 應該能推得更高。
 *
 * ── prompt 上的關鍵約束 ──
 *
 * reattribute 模式下連「過度延伸」都不准改寫 —— 一開放改寫，涵蓋就開始流失，
 * 那就退化成 weaken 了。所以 prompt 裡加了一條硬規則：
 *   "you may not add, delete, reorder or reword a single word of any sentence you keep.
 *    Your only edit is the citations array."
 *
 * ── 驗收 ──
 *
 *   V_strict ≥ 0.4729（不該掉，掉了就代表模型偷改字）且 FS 明顯高於 37.6% → 這就是要的版本
 *   V_strict 掉了 → 模型沒遵守「不准改字」，要加後處理驗證把改過的句子還原
 *   FS 沒比後處理版高 → 模型判斷不比詞彙重疊好，用便宜的後處理就好
 *
 * 成本：全部走免費的 gpt-oss-120b。每題約 3 批 × 20 句。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2r2-v2-with-verify-reattribute",

  // ⑨ 引用驗證：只刪完全沒支持的句子，不改寫任何句子
  verify_revise: true,
  verify_mode: "reattribute",

  // BASE 的額度對「整批重吐句子」來說一定不夠 —— V2 的 llm_revise 就是這樣
  // 22/22 靜默失敗的（3000 對上約 60 句）。這裡一併補足，見 V3.ts 的實測。
  verify_max_tokens: 16384,
  revise_max_tokens: 16384,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
