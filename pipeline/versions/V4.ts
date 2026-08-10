/**
 * V4 — Core Facet 多查詢建池 + splice-200 前段保護（① 查詢 + ⑤ 尾段召回）
 *
 * 生成端與 V3 完全相同。檢索端加一個「另建池子只補後段」的階段。
 *
 * 為什麼這兩個模組必須一起做 —— 它們單獨都有問題，合起來才成立：
 *
 *   facet 多查詢：R@5000 0.441 → 0.532（topic-paired 22–0 全勝）
 *                        但前段崩壞：MAP@100 0.078→0.048、nDCG@100 0.633→0.47
 *   splice-200： R@1000 0.2489 → 0.3109（+25%），nDCG@10 0.7435 完全不變
 *                        但需要一個「新池」才有東西可接
 *
 * 原始結論是「現在找得到更多，但前段排得不夠準」。
 * splice 就是把排不準的部分關進後段，讓它只能貢獻 Recall、不能破壞前段。
 * 四個人獨立收斂到同一原則（splice / tail-901 / quality gate / 深度實測資料佐證）。
 *
 * 預期：nDCG@10 完全不變（設計保證）｜R@1000 ~0.29 → ~0.33–0.36
 * ⚠️ 的 +25% 是在他自己 pipeline（起點 0.2489）上測的。疊在 V3（起點 ~0.29，
 *    已經有 Q2D + 三軌）之上未必還有 25% —— 部分文件可能已被 Q2D 撈到。這正是要量的。
 *
 * 三個已證偽的做法，不要嘗試：
 *   子面向保留名額（quota）→ nDCG@10 崩到 0.19
 *   Ettin-150m 重排 → 排行榜宣稱 +9pp，實測 0.58 vs 0.74，反輸 17pp
 *   深池 top-500 重排回 top-100 → 位移 74.73% 原 top-100 的相關候選
 *
 * 另一個硬結論：第二輪查詢要 Blind（不看搜尋結果）。
 * Retrieval-conditioned（讀 8 篇再決定）vs Blind = −0.0038，8–14 輸。
 * 所以 facet_queries.ts 不做 conditioned 版本。
 *
 * 硬性驗收：前 200 名的 docid 序列必須與 V3 逐字相同。用 topics/<qid>.splice.json 對帳。
 *
 * 規格：specs/V4.md
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V3 } from "./V3";

export const POLICY: PolicyOverride = {
  ...V3,
  retrieval_policy: "V4-facet-multiquery-splice200",

  // ① 查詢建構：原題 + Q2D（V1 就有）+ 4 條改寫 + 10 條 Core Facet 查詢
  facet_queries: true,
  // facet_rewrites / facet_subaspects 已停用 —— Core 的數量由 andy 原版的
  // core_decomposition 自己決定（實測 4–7 個/題，上限 20），不再由參數指定。
  facet_depth: 1000,

  // ⑤ 尾段召回：前 200 名凍結，201–5000 換成 facet 池
  splice_head_keep: 200,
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
