/**
 * V6b（A/B 變體）— Evidence Ledger v2：生成時強制（忠實移植）
 *
 * **本版是忠實移植，不是重寫。** 規則逐字取自 annie/peiju 的 agentic-research：
 *   src/trec-rag-2026/agentic-research/finalize_research.ts   （四條執法規則）
 *   src/trec-rag-2026/agentic-research/session_state.ts       （EvidenceRecord、覆蓋深度）
 *   src/trec-rag-2026/agentic-research/schemas.ts             （record_evidence 參數）
 *   tests/trec-rag-2026/agentic_rag_v2.test.ts                （record_evidence 的行為）
 * 移植後的程式在 `src/trec-rag-2026/agentic-rag/evidence_ledger_v2.ts`。
 *
 * ⚠️ 2026-08-01 與 V6 對調：本版從主幹降為變體。理由是**結構風險，不是移植品質** ——
 *    見下面。她的方法本身一行都沒有簡化。
 *
 * 四條硬規則（違反任何一條 → 整份答案被拒，帶著錯誤訊息重新生成）：
 *   1. 每句都要有 evidence record
 *   2. `exact_quote` 必須逐字出現在曝光過的文件文字裡（≥20 字元）
 *   3. `claim` 必須**等於**最終句子 —— 不能寫完再補引文
 *   4. 第一個 citation 對應第一筆 record；每個 citation 都要有 record，反之亦然
 *      （搜尋 snippet 不算證據，必須真的讀過）
 *
 * 外加覆蓋深度（`evidence-ledger-v2` 才有）：每個 required 子問題都要有夠多的、
 * 有證據撐的句子代表它 —— 解釋型（how/why/effects）至少 2 句，
 * 原子事實型（who/where/when/how many）1 句即可。判斷式也是逐字移植的。
 *
 * 原實作實測：weighted support 0.9402｜FS 89.6%｜PS 8.1%｜NS 2.4% —— 全隊引用最強。
 *
 * ── 為什麼降為變體 ──
 *
 *   生成時強制的代價是它**取代 per-aspect 生成**：單次生成、只吃 12 篇固定證據包。
 *   同樣的結構我們已經量過一次：
 *
 *     V2（per-aspect + breadth-first）      V_strict 0.4729   答案中位 994 詞
 *     密集寫作（單次生成吃 12 篇證據）        V_strict 0.2824   答案中位 683 詞
 *     → 差 −0.1905，22 題輸 20 題
 *
 *   輸的原因是結構：單次生成只吃 agentic 迴圈那 12 篇，per-aspect 則是每個面向
 *   各自 BM25 + 各自讀 4 篇 × 3 輪，證據量差一個量級。ledger_v2 走同一條路。
 *   所以主幹改走事後檢核（V6），本版單獨量。
 *
 *   **這一版仍然要跑**：她的機制拿到的是 exact_quote 等級的引用保證，
 *   事後檢核的 supportScore 門檻做不到。如果 V6b 的 NS 遠低於 V6、而 V_strict
 *   沒掉太多，結論就會反過來 —— 這正是這一版要量的東西。
 *
 * ── 與 V6 的差別是機制，不是參數 ──
 *   V6   事後檢查   句子先寫完，再用 supportScore ≥ 0.45 改指或拿掉引用（保 per-aspect）
 *   V6b  生成時強制 模型交不出逐字引文就整份重來（取代 per-aspect）
 *
 * 已知的移植落差（要寫進 VERDICT）：
 *   - 她的 `record_evidence.ts` 在原 repo 是 untracked、沒進版控，複本裡也沒有 ——
 *     本版照 schema + 測試斷言重建
 *   - 她是 tool-calling agent（邊讀邊 record_evidence），我們是單次生成
 *     （句子與引文在同一份 JSON 裡交出）。規則相同，互動方式不同。
 *
 * 驗收：NS 顯著低於 V5、V_strict 不低於 V6 − 3pp、
 *       gen_trace 的 `ledger_v2.attempts` 中位數 ≤ 2（太高代表規則對模型太難）
 *
 * 規格：docs/specs/V6.md｜候選清單：docs/BAKEOFF.md 階段 ⑨
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V5 } from "./V5";

export const POLICY: PolicyOverride = {
  ...V5,
  retrieval_policy: "V6b-evidence-ledger-v2-ported",

  ledger_v2: true,
  ledger_v2_policy: "evidence-ledger-v2",
  ledger_v2_max_retries: 3,

  // ledger 的輸出 = 答案句 + 每句的逐字引文 + claim，嚴格多於密集寫作本身。
  // 密集寫作實測單次 output 到過 10205 token（見 V3.ts 的註解），所以這裡要再往上開。
  // 不夠的話是靜默退回下一條生成路徑，會誤判成「ledger 沒效果」。
  ledger_v2_max_tokens: 32768,

  evidence_ledger: false,   // 事後檢核版在 V6（兩者互斥，runner 開頭有 assertion）
};

// 模型分工同 V3。注意本版的 writer 還要承接 ledger 生成本身（每題 1–3 次），
// 不像 V6 只有 revision 與 verify_revise。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
