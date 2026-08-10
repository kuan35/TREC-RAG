/**
 * V6 — Evidence Ledger 事後檢核（⑨ 結構性引用約束，保住 per-aspect 生成）
 *
 * ⚠️ 2026-08-01 與 V6b 對調過。原本主幹是「生成時強制」的忠實移植版（現在是 V6b），
 *    對調的理由是實測，不是偏好 —— 見下面。
 *
 * ── 為什麼主幹不放生成時強制版 ──
 *
 *   ledger_v2 是**單次生成吃 12 篇固定證據包**，會整個取代 per-aspect 生成。
 *   同樣的結構我們已經量過一次了：
 *
 *     V2（per-aspect + breadth-first）      V_strict 0.4729   答案中位 994 詞
 *     密集寫作（單次生成吃 12 篇）           V_strict 0.2824   答案中位 683 詞
 *     → 差 −0.1905，22 題輸 20 題
 *
 *   輸的原因是結構本身：單次生成只吃 agentic 迴圈那 12 篇，而 per-aspect 是
 *   **每個面向各自 BM25 + 各自讀 4 篇 × 3 輪**，證據量差一個量級，答案也寫得更長。
 *   ledger_v2 走同一條路，沒有理由預期它會逃過同樣的代價。
 *
 *   ⑨ 想解決的問題（V2 實測 NS 25.9% —— 四分之一的引用完全沒有證據支持）
 *   本來就不需要靠換掉生成方式來解。事後檢核一樣能把沒支持的引用清掉，
 *   而且不動涵蓋率。所以主幹走事後檢核，忠實版留在 V6b 單獨量。
 *
 * ── 這一版做什麼 ──
 *
 *   句子照 V2 的 per-aspect 寫完之後，在 llm_revise / reattribute **之前**
 *   先過一道結構性檢核：每句與它引用的文件比對 supportScore，
 *   低於 `ledger_min_support` 的引用改指或拿掉，句子留著（刪句 = 刪掉它帶的 nugget）。
 *
 * ── 與 V6b 的差別是機制，不是參數 ──
 *   V6   事後檢查   句子先寫完，再用 supportScore ≥ 0.45 改指或拿掉引用（保 per-aspect）
 *   V6b  生成時強制 模型交不出逐字引文就整份重來（取代 per-aspect，忠實移植 annie/peiju）
 *
 * 驗收：NS 顯著低於 V5、V_strict 不低於 V5 − 1pp（事後檢核不該傷涵蓋，
 *       若掉超過 1pp 代表 ledger_min_support 太嚴，先調門檻再下結論）
 *
 * 規格：docs/specs/V6.md｜候選清單：docs/BAKEOFF.md 階段 ⑨
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V5 } from "./V5";

export const POLICY: PolicyOverride = {
  ...V5,
  retrieval_policy: "V6-evidence-ledger-post-hoc",

  // ⑨ 結構性引用約束（排在 llm_revise / reattribute 之前）
  evidence_ledger: true,
  ledger_min_support: 0.45,

  ledger_v2: false,   // 生成時強制版在 V6b（兩者互斥，runner 開頭有 assertion）
};

// 模型分工同 V3：writer 只承接 revision 與 verify_revise，per-aspect 生成走 base。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
