/**
 * V5b — 讀證據的替代做法：Official Fixed-Depth Top-20
 *
 * 與 V5 的差別：證據從哪裡來。
 *
 *   V5  find_in_document   讀 agentic 迴圈挑到的文件，在每篇「內部」定位最相關的段落
 *   V5b fixed Top-20       直接拿最終排序的前 20 篇當證據，不管迴圈讀過什麼
 *
 * 設計理由：讓證據品質與排序品質**直接掛鉤**。
 * 迴圈「剛好讀到」的文件不一定是排序認為最好的；固定取 Top-20 就把
 * 「檢索做得好」直接傳導到「生成看到的東西」。
 *
 * 實測（同 generator / prompt / temperature / 深度 / schema / evaluator）：
 *   相對 capped-citation legacy：Citation Support +0.189、Unsupported −0.196、
 *                                Weighted Coverage +0.049、Strict Coverage +0.043
 *   相對 BM25 Top-20（只換成 CE 重排後的 Top-20）：四個指標全升
 *   → 這是全隊唯一一組「檢索改善傳導到生成」的受控證據
 *
 * 也測過更激進的版本並自己否決：Adaptive Facet-Aware（壓到 8 篇）
 * 引用 +0.090 但涵蓋 −0.030，判定 PASS but NOT SELECTED —— 壓縮太多會漏 nugget。
 *
 * 這是 A/B 變體，不是階梯的一階：跑完和 V5 比，贏的那個進 V6。
 * 也可以兩個都開（Top-20 選文件、find_in_document 選段落）—— 那是第三種組合。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "V5b-fixed-top20-evidence",

  // ⑦ 證據 = 最終排序的前 20 篇（不是迴圈剛好讀到的）。
  // 它會清空 readDocs 改讀排序前 20，所以 per-aspect 寫作吃到的證據也跟著換。
  fixed_topk_evidence: 20,
  // ⚠️ 原本這裡還有 dense_evidence_docs: 20，2026-08-01 移除 ——
  // 那個旗標只有 dense_writing 或 ledger_v2 會讀，而 V3 改版後兩者在正線都關著，
  // 設了不會生效（chain_check 現在會抓這種無效設定）。
  // 要一起量「密集寫作吃 20 篇」的話，那屬於 V6b 那條線，不是這一版。

  // 不開 find_in_document —— 這一版要單獨量「固定 Top-20」本身的效果
  find_in_document: false,
  adaptive_budget: false,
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
