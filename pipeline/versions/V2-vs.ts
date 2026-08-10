/**
 * V2-vs — V2-v 的**驗證那一步改走 Sol**，其餘全部維持免費模型
 *
 * ── 為什麼只換這一步 ──
 *
 * runner 裡 `verify_revise` 走的是 **writer client**，per-aspect 生成走 base client。
 * 所以把 writer 換成 Sol＝「答案照樣由免費模型寫，只有引用驗證交給 Sol」。
 * 這正好對上原作者 W5Final 的配置，也正好避開已知的坑：
 * **Sol 寫作會掉涵蓋**（三組獨立資料：0.408→0.395、0.3936→0.3719、0.4729→0.3939），
 * 但 Sol 做「判斷這句有沒有被證據支持」是不是比較準，從來沒人測過。
 *
 * ── 為什麼這一格值得花額度 ──
 *
 * 他的 W5Final 是**整條跑在 Sol 上**的，包括 verify。所以他的 FS 96.4% 裡，
 * 有多少來自 `drop` 模式、有多少來自「Sol 驗證比較準」，**目前分不出來**。
 *   V2-v   drop + 免費模型驗證   → 回答「drop 這個方向對不對」
 *   V2-vs  drop + Sol 驗證       → 回答「剩下的差距是不是模型能力」
 * 兩者相減就是模型能力那一項的貢獻。
 *
 * ── 成本很低，這是它值得跑的關鍵 ──
 *
 * verify 每題約 3 批 × 20 句，22 題約 **66 次 Sol**。
 * 對比 VFs 的 602 次（per-aspect 全交給 Sol）差了快十倍 ——
 * 就算只是「可能有用」也划得來。
 *
 * ── 可能的反效果 ──
 *
 * Sol 一貫比較保守。在 drop 模式下「比較保守」意味著**刪掉更多句子**，
 * 那會直接扣涵蓋。所以這一版不是穩贏：FS 應該會更高，V_strict 可能更低。
 *
 * ── 驗收 ──
 *
 *   FS 明顯高於 V2-v 且 V_strict 沒掉超過雜訊門檻（0.043）→ 驗證交給 Sol 值得
 *   FS 差不多 → 差距來自 drop 而非模型，繳交用免費的 V2-v，額度省下來
 *   V_strict 掉很多 → Sol 在 drop 模式下刪過頭，用 V2-v
 *
 * ⚠️ 需要有額度的 Codex 帳號。共用的那個到 2026-08-08 23:08 才恢復，
 *    要用自己的帳號請務必指定獨立的 CODEX_HOME，不要蓋掉 ~/.codex/auth.json。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2v } from "./V2-v";

export const POLICY: PolicyOverride = {
  ...V2v,
  retrieval_policy: "V2vs-v2-verify-drop-on-sol",

  // ⑨ 引用驗證：只刪完全沒支持的句子，不改寫任何句子
  verify_revise: true,
  verify_mode: "drop",

  // BASE 的額度對「整批重吐句子」來說一定不夠 —— V2 的 llm_revise 就是這樣
  // 22/22 靜默失敗的（3000 對上約 60 句）。這裡一併補足，見 V3.ts 的實測。
  verify_max_tokens: 16384,
  revise_max_tokens: 16384,
};

export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
