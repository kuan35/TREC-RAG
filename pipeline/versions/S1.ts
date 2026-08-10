/**
 * S1 — 尾段重選（側翼，基準 = V4）
 *
 * 只改一件事：rank 201–1000 由誰決定。
 *
 *   V4   201–1000 = facet 池的 RRF 分數排序（沒有任何模型看過那些文件）
 *   S1   201–1000 = CrossEncoder 真的讀過 201–5000 全部 4800 篇之後選出來的前 800 篇
 *
 * 要攻擊的是整條管線最大的單點損失（recall funnel，22 題 × 三份 qrels，rel≥2）：
 *
 *   raw query union   8299 篇   R = 0.4841
 *   internal pool     5000 篇   R = 0.4752   （−0.0089，幾乎不損失）
 *   砍到 1000         1000 篇   R = 0.2972   ← −0.1781
 *
 * 前 200 名逐字凍結，所以 nDCG@10 / @20 / @100 與 V4 完全相同 —— 這是驗收條件。
 * 團隊 W2/W3 那次「深池 top-500 重排回 top-100，位移 74.73% 原本的相關候選」失敗的實驗
 * 動的是頭部；S1 數學上動不到頭部，這也是它必須排在 V4（建立保護機制）之後的原因。
 *
 * 成本（實測，不是估的）：
 *   文件抓取   0 次     —— Pyserini search 回應本來就附 doc 全文（平均 12,148 字元），
 *                          原本被 search() 丟掉，現在 tail_reselect 打開時才接住
 *   CE 推論    ~20 分鐘 —— 89 pairs/s（單執行緒未批次，tools/ce_bench.ts 量的），
 *                          dev22 共 22 × 4800 = 105,600 pairs
 *
 * 驗收（specs/S1.md）：
 *   1. 前 200 名 docid 序列與 V4 逐字相同（硬性；每題的 tail_reselect.json 有 head_unchanged）
 *   2. nDCG@10 / @20 / @100 與 V4 完全相同
 *   3. Recall@1000 相對 V4 提升 ≥ 0.02   ← 主門檻
 *   4. 提交檔（變深度）的指標不下降
 *
 * 沒過就不進 V7。特別是若 Recall 提升 < 0.02，結論「CE 在只有前 2000 字元的條件下
 * 分不出深層文件的好壞」本身就值得寫進報告。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "S1-tail-reselect-ce-201-5000",
  tail_reselect: true,
  tail_reselect_head_keep: 200,    // 與 V4 的 splice_head_keep 一致
  tail_reselect_pool_depth: 5000,  // 重排範圍 201–5000
  tail_reselect_fill: 800,         // 填滿 201–1000
  tail_reselect_text_chars: 2000,  // CE 只吃前 512 token，2000 字元綽綽有餘
};

export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
