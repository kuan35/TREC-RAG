/**
 * V1b — 雙軌融合的替代做法（A/B 變體）
 *
 * 與 V1 的差別只有融合設定，不是不同的模型 ——
 * 兩者的 cross-encoder 都是 `Xenova/ms-marco-MiniLM-L-6-v2`。
 *
 *   V1   BM25 + CE + dense = 三軌 RRF，只排 top-100
 *   V1b  BM25 + CE         = 雙軌 RRF，排到 top-300
 *
 * 兩種設定各自的實測（不同 pipeline、不可直接比）：
 *   三軌 top-100   nDCG@10 0.7526
 *   雙軌（另一線） nDCG@10 0.7404（dual-track 口徑）
 *
 * 值得測的理由：dense 那一軌要多打一次 embedding API，若移除後分數沒差，
 * 就少一個外部相依、也少一個失敗點（現行程式在 dense 失敗時是 fail-open 退回雙軌，
 * 代表雙軌本來就是可用路徑，只是沒被單獨量過）。
 * 加深到 300 則是另一個變因：重排範圍越大，越有機會把深處的好文件拉上來，
 * 但也越容易把雜訊拉上來 —— 所以兩個變因要分開測（見下方 sweep）。
 *
 * ⚠️ 這一版同時改了兩個東西（軌數 + 深度），嚴格說不可歸因。
 *    要拆的話跑三次：{三軌/100} {雙軌/100} {雙軌/300}。
 *    但④的候選離線就能比 —— 用 tools/sweep_fusion_fix.py 對凍結的候選池重算，
 *    不必重跑檢索。優先走那條路，這支只在需要完整 end-to-end 產物時才跑。
 *
 * 這是 A/B 變體，不是階梯的一階：贏的那個設定回頭改 V1。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V1 } from "./V1";

export const POLICY: PolicyOverride = {
  ...V1,
  retrieval_policy: "V1b-dualtrack-bm25-ce-depth300",
  fusion_dense: false,   // 移除 dense 那一軌
  rerank_depth: 300,     // 重排範圍 100 → 300
};

// 檢索端的實驗，寫手維持免費的 NCHC（與 V1 一致，才能單獨比檢索）。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
