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
 * V2-n — V2 + 打開 nugget_loop（側翼 S2「補洞」）
 *
 * ── 為什麼是這一版最值得跑 ──
 *
 * 今晚量出來最硬的一條結論是：**決定 V_strict 的是證據廣度，不是字數也不是寫手。**
 *
 *   版本   每題讀   引用文件   詞數   V_strict
 *   V2       86       27       994    0.4729
 *   V4d      12       10       959    0.2174   ← 寫 959 字，分數跟寫 225 字的 V0 一樣
 *   V0       12        6       225    0.2274
 *
 * 而 V_strict 的定義就是「官方 nugget 有幾個被答案涵蓋」。`nugget_loop` 這一階做的正是：
 * 從證據預測 nugget → 比對答案已經寫到哪些 → **針對沒被涵蓋的補寫**。
 * 沒有任何其他旗標是直接對著主指標的定義做事的。
 *
 * ── 為什麼之前是關著的 ──
 *
 * BASE_POLICY 裡 `nugget_loop` 本來是 true，V2 明確把它關掉，理由寫在 V2.ts：
 * 「缺口補寫」疊在**密集寫作**上實測無效（0.408→0.393），所以先關掉保持歸因乾淨。
 *
 * 但那組數字是在密集寫作上量的 —— 密集寫作只讀 12 篇，補洞時根本沒有新證據可補，
 * 補了也只是把同一批文件再榨一次。**per-aspect 每題讀 86 篇**，補洞才有東西可撈。
 * 這一格從來沒人測過，而且兩者的前提差很多，不能直接沿用那個負面結果。
 *
 * ── 驗收 ──
 *
 *   V_strict > V2 + 0.043（雜訊門檻）→ 補洞在 per-aspect 上有效，納入最終版
 *   落在門檻內 → 用配對比較再看一次；配對 SE 約 0.022，能分辨的差約 0.045
 *   低於 V2 → 補洞會稀釋答案（多寫的句子引用品質差、擠掉好句子），確定放棄 S2
 *
 * 成本：全部走免費的 gpt-oss-120b，每題多約 2–3 次呼叫。不動 Sol 額度（Sol 已無額度，本版完全不需要）。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2n-v2-with-nugget-loop",

  // ⑪ 補洞：預測 nugget → 找沒被涵蓋的 → 補寫
  nugget_loop: true,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
