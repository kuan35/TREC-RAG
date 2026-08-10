/**
 * V2-e — V2 + 面向帶 expected_facts（照原作者 checklist 的格式補上）
 *
 * ── 為什麼 ──
 *
 * 逐項比對原作者的方法之後，我們的面向分解跟他的 checklist 只剩一個結構性差異：
 *
 *     他   {"title": "Athlete Compensation Structures",
 *           "importance": "vital",
 *           "expected_facts": ["NIL 讓大學運動員可以從姓名肖像獲利", ...]}
 *     我們 "Athlete compensation in sports"                    ← 只有標題
 *
 * 面向標題只告訴寫手「要寫這個主題」；expected_facts 告訴它「要講到什麼」——
 * 而 V_strict 量的正是後者（nugget 是具體事實，不是主題）。
 * 他的文件也說 gap-fill 層之所以是 no-op，是「once the writer organizes by checklist」,
 * 意思是 checklist 本身就已經把該補的洞補掉了。
 *
 * 這也是「同樣的 prompt、同樣的形狀，分數差 0.19」剩下的少數可解釋差異之一：
 * 我們的 V4d-p 加了段落證據後從 0.2175 升到 0.2651（配對 15–6–1，CI 不含 0），
 * 補回三分之一；剩下 0.14 還沒有著落。
 *
 * ── 風險：這條路很容易製造無憑據宣稱 ──
 *
 * expected_facts 是分解階段**只看敘述、沒有任何證據**猜出來的。如果寫手把它們
 * 當成事實直接寫進答案，涵蓋會漂亮但 NS 會爆掉 —— 那是最糟的失敗模式，
 * 因為它在主指標上看起來是進步。
 *
 * 所以 prompt 把它們定位成「要在證據裡找什麼的清單」，而且明寫：
 *   "Only write those of the above that the evidence actually supports"
 *   "NEVER state one of them just because it is listed here"
 *
 * ── 驗收（兩個都要看，缺一不可）──
 *
 *   V_strict 上升   而且   NS 沒有跟著上升（V2 是 25.9%）
 *   若 V_strict 升、NS 也升 → 模型在照抄 expected_facts，這條路要退回
 *   只看 V_strict 會被騙
 *
 * 成本：全部走免費的 gpt-oss-120b。面向分解的 JSON 變長（每個面向多 2–4 句），
 * 所以 aspect_decompose_max_tokens 要一起放大，否則會重演「JSON 被截斷 → 三次重試
 * 全掛 → 這題退回單次生成」。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2e-v2-with-expected-facts",

  // ⑦ 面向分解多吐 expected_facts，per-aspect 寫作把它當「要找什麼」的清單
  aspect_expected_facts: true,
  // 每個面向多 2–4 句，JSON 長很多 —— 不放大會被截斷
  aspect_decompose_max_tokens: 8192,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
