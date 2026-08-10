/**
 * V2-i — 加上第二層引用（answer integration，移植 CFDA 2025）
 *
 * ── 搬的是什麼 ──
 *
 * 去年 CFDA 的 AG pipeline 是**兩層**引用，我們只有第一層：
 *
 *   第一層  每個 sub-query s_i 只用它自己的證據池 T_i 寫出子答案 a_i
 *   第二層  整合 LLM 產出 y = F(q, {[i]: a_i})，**每句標記它取自哪幾個 a_i**
 *   然後    每句的候選證據 = 它標記到的那些 T_i 的聯集，再逐句驗證支持
 *
 * 我們原本是把各面向的句子直接接起來（breadth-first 輪流取），沒有整合層。
 *
 * ── 為什麼這一格值得做：它直接對著 FS 的天花板 ──
 *
 * 我們量到一個很硬的限制：**已經只引一篇的句子，FS 也只有 39%**（V2split3）。
 * 所以 FS 低不是「一句引太多篇」造成的，拆句拆不掉 ——
 * 是因為 per-aspect 讀 4–6 篇再寫一句，模型把多篇的資訊揉在一起，
 * 那種句子**沒有任何單一文件說得出來**，怎麼切、怎麼標都拿不到 FS。
 *
 * 第二層引用的機制正好處理這件事：每句的出處被**收斂回它真正取材的那個面向**，
 * 而不是全題的證據池。這是目前唯一有機制依據、可能突破 39% 的做法。
 *
 * ── 已知風險：它會重寫文字 ──
 *
 * 這跟 `verify_revise(weaken)` 是同一類操作 —— 而 weaken 實測扣涵蓋 8–10pp，
 * 因為改寫時把具體事實抹平，nugget 就配不上了。整合層有同樣的失敗模式。
 *
 * 程式裡設了兩道退回條件（見 iterative_runner.ts 的 integration 區塊）：
 *   * 整合後句數少於原本一半，或
 *   * 整合後總詞數少於原本的 75%
 * 任一觸發就**退回未整合版**，並在 log 印出縮水幅度。寧可不整合，也不要靜默掉涵蓋。
 *
 * ── 另一個附帶好處 ──
 *
 * 現在的答案是「各面向句子輪流排」，讀起來是清單不是文章（同一主題散在四處）。
 * 整合層會把相關的句子聚在一起並加銜接 —— V_strict 與 FS 都不看通順度，
 * 但那是人會讀的東西。
 *
 * ── 驗收 ──
 *
 *   FS 明顯高於 37.6%（V2split3 的水準）且 V_strict 不低於 0.4729 − 0.043 → 成功
 *   FS 沒動 → 出處收斂沒有用，FS 天花板另有原因
 *   V_strict 掉很多 → 整合層跟 weaken 一樣會抹平事實，退回條件要收更緊
 *   log 裡出現大量「integration 縮水」→ 模型在摘要而不是整合，prompt 要再壓
 *
 * 成本：每題多 1 次 LLM 呼叫（整合），全程免費模型。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2i-second-level-citation-integration",

  // 第二層引用：各面向子答案 → 整合成一篇，每句標記取自哪些面向
  integrate_answer: true,
  integrate_max_tokens: 24576,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
