/**
 * V4b — 尾段保護的替代做法：tail-901
 *
 * 與 V4 的差別只有一個參數：前段凍結多少名。
 *
 *   V4  splice_head_keep = 200   前 200 凍結，201–5000 換成 facet 池
 *   V4b splice_head_keep = 900   前 900 凍結，只換 901–1000
 *
 * 兩人各自的實測：
 *   splice-200  R@1000 0.2489 → 0.3109（+25%），nDCG@10 完全不變
 *   tail-901    R@1000 0.2561 → 0.2638（+0.0078）
 *                       新增 judged-relevant 310 / 被擠掉 157 / 淨 +153，22/22 題都有新增
 *
 * 取捨很清楚：splice-200 增益大但動的範圍大（799 個名次）；
 * tail-901 增益小但幾乎零風險（只動 100 個名次，Top-900 完全不變）。
 * 設計理由是「把 agent 的權限縮小到低風險的尾巴區域」——
 * 她先前的 unprotected expansion 出現 recall instability，才轉向這個保守做法。
 *
 * 這是 A/B 變體，不是階梯的一階：跑完和 V4 比，贏的那個進 V5。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "V4b-tail901-protected-head",
  splice_head_keep: 900,   // ← 唯一的差別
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
