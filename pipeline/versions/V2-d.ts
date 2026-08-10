/**
 * 為什麼基準是 V2 而不是 VF
 * ------------------------
 * 原本這三版是掛在 VF 上的。VF 作廢了 —— Codex/Sol 額度在 2026-08-03 凌晨用盡
 * （伺服器回「try again at Aug 8th, 2026 11:08 PM」，比截止日還晚），
 * 所以 VF 跑的時候：
 *   ① Core Facet 多查詢  facet_queries.json 全是 {"ok": false, "facets": []}
 *   ⑨ grounded revision  22 題全掛，0/66 次成功
 * 也就是 VF 根本沒跑成「V2 生成 × V4 檢索」，只是「V2 少了引用修正」。
 * 拿它當基準做單變因比較，比的是壞掉的東西。
 *
 * V2 全程走免費的 gpt-oss-120b，不碰 Sol，而且是目前 V_strict 最高的版本
 * （0.4729，高於所有用過 Sol 的版本）。額度沒了反而讓基準變乾淨。
 */
/**
 * V2-d — V2 + 每個面向讀 4 篇 → 6 篇（deeper：同樣的面向、挖更深）
 *
 * ── 跟 VF-w 是對照組，不是替代 ──
 *
 * 兩版都在推證據廣度，但推的方向正交：
 *
 *   VF-w   面向 12 → 20     多開幾條查詢     風險：面向切太細會重複
 *   VF-d   每面向 4 → 6 篇  同樣的查詢挖深   風險：第 5、6 篇本來就排比較後面，相關性較差
 *
 * 一起跑才知道 86 篇這個數字**是被面向數卡住，還是被每面向篇數卡住**。
 * 只跑一個而它沒動，會分不清是「廣度已飽和」還是「推錯方向」。
 *
 * ── 為什麼值得推 ──
 *
 * V2 每題讀 86 篇、引用 27 篇 —— 也就是**讀進來的東西有 69% 沒被引用**。
 * 這個比例意味著瓶頸未必在「讀得夠不夠多」，但也可能是「讀進來的品質不夠好，
 * 所以寫的時候用不上」。加深每個面向讀的篇數，撈到的是**跟該面向直接相關**的文件
 * （面向自己那條 BM25 查詢的第 5、6 名），比迭代輪次撈到的泛化文件更可能被用上。
 *
 * ── 驗收 ──
 *
 *   主要看 V_strict，但一定要一起看**引用文件數**（V2 是 27）：
 *   引用數上升而 V_strict 沒動 → 多讀的被寫進去了但不含 nugget，廣度不是瓶頸
 *   引用數也沒動 → 多讀的根本沒被採用，寫作端才是瓶頸
 *
 * 成本：全部走免費的 gpt-oss-120b。每題多讀約 24 篇文件，Pyserini 取文件量 +50%。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2d-v2-deeper-per-aspect",

  // ⑦ 同樣的面向，每個多讀 2 篇
  aspect_docs: 6,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
