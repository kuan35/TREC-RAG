/**
 * V5 — 證據讀取升級（⑦ 讀證據）
 *
 * 檢索與寫作都不動，只改「怎麼取得證據」。
 *
 * 這一階被前面幾版嚴重低估。V0–V4 讀文件的方式是：
 *     每篇只取前 200 行，固定讀 12 篇。
 * ClimbMix 的文件很長，關鍵證據若出現在文件深處就永遠拿不到 ——
 * 這不是排序問題，是「證據根本沒進到 prompt 裡」。
 *
 * 兩個改動：
 *
 * 1) find_in_document —— 在文件「內部」定位段落
 *    讀進 2000 行後，用題目 + 面向當查詢，找出最相關的 6 段送進 prompt。
 *    exact（字面片語 ×10）/ lexical（詞彙重疊）/ hybrid（兩者相加，預設）。
 *    原始設計是 agent 主動呼叫（每篇最多 3 次、每次 10 段）；
 *    本專案是程式控制迴圈，所以改成讀文件時自動套用。
 *    另一條線也獨立踩過同一個坑（M1：固定 300 字前綴 → BM25 打分的
 *    512 詞 chunk，實測選到 offset 33908、87134 的段落）——兩條線各自發現同一件事。
 *
 * 2) 自適應預算 —— 依面向數決定讀幾篇
 *    實測分佈：≤3 個必答子問題 → 2 輪 / 12 篇；4–6 → 3 輪 / 20 篇；≥7 → 4 輪 / 30 篇
 *    （dev22 是 8 / 13 / 1 題）。取代現行固定 3 輪 / 12 篇 —— 複雜題目本來就該多讀。
 *
 * 副作用：面向分解被提前到「讀文件之前」（原本在 answer() 裡才做），
 * 因為它同時是段落定位的查詢、也是預算的依據。answer() 會重用，不會多打一次 LLM。
 *
 * 預期：證據品質提升 → 涵蓋上升。讀更多文件也可能拉高引用的雜訊，要看 FS 有沒有掉。
 * ⚠️ 有個反例：實測「讀更多文件」在密集寫作上是無效的（0.408 → 0.379）。
 *    但那改的是「讀更多篇」，這一版改的是「每篇讀對地方」——機制不同，值得單獨量。
 *
 * 規格：docs/specs/V5.md（待補）｜候選清單：docs/BAKEOFF.md 階段 ⑦
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "V5-find-in-document-adaptive-budget",

  // ⑦ 文件內段落定位
  find_in_document: true,
  find_mode: "hybrid",
  find_max_passages: 6,
  find_window_chars: 1200,
  find_scan_limit: 200000,
  find_read_lines: 2000,   // 先讀夠多才有東西可定位（原本是 200）

  // ⑦ 依面向數自適應預算（12 / 20 / 30 篇）
  adaptive_budget: true,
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
