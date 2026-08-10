/**
 * V2-p — V2 + 段落級證據（`find_in_document` + 自適應預算）
 *
 * ── 為什麼這一格是空的，而且最值得填 ──
 *
 * 我們把「他的方法為什麼比我們好」一路縮到只剩一個候選。逐項排除的過程：
 *
 *   寫作形狀      W5Final 64 句 / 14.7 詞 / 1.08 引用　V4d 62 句 / 14.5 詞 / 1.06 引用   一樣
 *   密集寫作 prompt   逐行 diff 過，只差一個預設關閉的 S4 分支                            一樣
 *   面向 checklist    他用 checklist-dev22.jsonl，我們 LLM 分解 —— 內容幾乎逐項對應       一樣
 *   引用文件相關性    W5Final 96% rel>=2　V4d 94% rel>=2                                  一樣
 *   有沒有靜默失敗    V4d 22/22 生成、85/85 驗證，零失敗                                   沒有
 *   **證據形態**      他 `layers.passages: true`（抽相關段落）／我們 12 篇各截 2500 字     **不一樣**
 *
 * 同樣的 prompt、同樣的面向、同樣的寫作紀律、同樣品質的文件，
 * V_strict 卻是 0.4137 vs 0.2174。剩下的差異只有「12 個證據單位裝的是什麼」。
 *
 * ── 為什麼不能拿 V5 的數字回答這件事 ──
 *
 * `find_in_document` 是我們版本的段落抽取，但它只在 V5 出現過，而
 * V5 = V4 + find_in_document + adaptive_budget，V4 又繼承 V3 的 `verify_revise` ——
 * 那個東西實測扣涵蓋 8–10pp。V5 拿 0.3928，但那裡面有一大塊是被 verify_revise 吃掉的。
 * **段落化本身好不好，從來沒有在乾淨的基礎上量過。**
 *
 * 這一版就是那個乾淨的量測：V2（目前最高的 0.4729、全免費、不碰 Sol）+ 只加段落化。
 *
 * ── 賭什麼 ──
 *
 * per-aspect 每題讀 86 篇、每篇取前 200 行。段落化改成只留跟該面向真正相關的段落，
 * 同樣的篇數下**證據的含金量變高**，寫作時比較不會寫出「NIL stands for…」這種
 * 換句話說的空泛句 —— 那正是 V4d 相對 W5Final 的病徵。
 *
 * ── 可能的反效果 ──
 *
 * 段落化會丟掉上下文。抽出來的片段若失去前後文，寫作端可能反而寫得更零碎，
 * 或把段落邊界誤讀成事實邊界。V5 那組數字沒辦法排除這個可能，所以要實測。
 *
 * ── 驗收 ──
 *
 *   V_strict > 0.4729 + 0.043（雜訊門檻）→ 段落化有效，這就是缺的那一塊
 *   落在門檻內 → 看配對比較（SE 約 0.022，能分辨約 0.045）
 *   明顯低於 V2 → 段落化在 per-aspect 上會傷涵蓋，那 W5Final 的優勢另有原因，回頭再找
 *
 * 成本：全部走免費的 gpt-oss-120b，不碰 Sol（Sol 額度到 8/8 才恢復）。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2p-v2-with-passage-evidence",

  // ⑦ 段落級證據：只留跟查詢真正相關的段落，而不是整篇截前 200 行
  find_in_document: true,
  adaptive_budget: true,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
