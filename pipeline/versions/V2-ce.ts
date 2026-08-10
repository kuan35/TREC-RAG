/**
 * V2-ce — A2 每個面向的證據先用 CrossEncoder 重排再讀（移植 CFDA 2025 的做法）
 *
 * ── 搬的是什麼 ──
 *
 * CFDA 在 TREC 2025 的 AG pipeline，每個 sub-query 的證據池是這樣建的：
 *
 *   T_i = TopK_{d∈D_q} f(s_i, d)      f = ms-marco-MiniLM-L-6-v2 cross-encoder
 *
 * 也就是**先用 CE 對候選重排，再取 top-K 當該 sub-query 的證據**，而不是直接吃 BM25 排序。
 * 我們原本是「面向 → BM25 → 直接讀前 4 篇」。
 *
 * **我們用的是同一顆模型**（`Xenova/ms-marco-MiniLM-L-6-v2`，見
 * `src/trec-rag-2026/retrieval/cross_encoder_rerank.ts`），所以這是忠實移植不是近似。
 *
 * ── 為什麼值得試 ──
 *
 * A2 的證據品質已經被證明會影響分數：V2-d 只是把每面向讀的篇數 4→6，
 * V_strict 就從 0.4729 升到 0.4796，而且每題讀取量 86→131。
 *
 * 這一版**不加量、只換品質**：同樣讀 `aspect_docs` 篇，但讀的是 CE 認為最相關的那幾篇。
 * BM25 是詞彙匹配，而面向敘述通常是自然語言短句（"Athlete compensation in sports"），
 * 兩者不匹配時 BM25 前 4 名可能都不是真的在講這個面向 —— CE 看的是語意相關性。
 *
 * ── 代價 ──
 *
 * 要餵 CE 就得先把候選抓回來，所以每個面向會多讀 `aspect_ce_pool` 篇文件（預設 20）。
 * **這是 Pyserini 取文件量上升，不是 LLM 呼叫上升** —— 全程免費模型，但跑得比較慢，
 * 而且分片跑要注意 429（見 scripts/run_until_done.sh）。
 *
 * ── 驗收 ──
 *
 *   V_strict > 0.4729 + 0.043 → CE 選證據明顯有效
 *   落在門檻內 → 看配對比較（SE 約 0.022）
 *   低於 V2 → CE 對「面向敘述 vs 文件」這種配對沒有鑑別力，BM25 就夠了
 *
 * 一起看**引用文件數**：CE 有效的話，同樣讀 4 篇但被寫進答案的比例應該上升。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2ce-per-aspect-cross-encoder-evidence",

  // A2：每個面向先把 BM25 前 20 名跑 CE 重排，再讀前 aspect_docs 篇
  aspect_ce_rerank: true,
  aspect_ce_pool: 20,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
