/**
 * V3 — 引用品質層（⑨ 逐句驗證改寫 + grounded revision 修好）× Sol 寫手（⑩）
 *
 * ⚠️ 這一版 2026-08-01 重寫過。舊版是「密集寫作取代 per-aspect」，實測輸掉，見下。
 *
 * ── 為什麼不再做密集寫作（V3-free 的實測，同判官同 nuggets、模型兩邊都是 gpt-oss-120b）──
 *
 *   V2（per-aspect + breadth-first）  V_strict 0.4729   答案中位 994 詞
 *   V3 舊版（密集寫作取代 per-aspect） V_strict 0.2824   答案中位 683 詞
 *   → 差 −0.1905，22 題輸 20 題。平均 A 同步掉 0.19。
 *
 *   原因不是移植錯，是**前提不成立**。密集寫作在原作者那邊是把 245 詞的答案拉到 693 詞的
 *   方法，起點 V_strict 0.262。我們的 V2 用另一條路（per-aspect 各自搜尋 + breadth-first
 *   預算分配）已經寫到 994 詞、0.4729 —— 密集寫作套上來反而把答案寫**短**了，
 *   而且砍掉了 per-aspect「每個面向各自 BM25 + 讀 4 篇 × 3 輪」帶來的證據量。
 *   ⑧ 的兩個候選不疊加，在我們這條線上我們的贏。
 *
 * ── 那他的貢獻還剩什麼 ──
 *
 *   他真正獨有、而且沒有被 V2 取代的，是**引用品質**：FS 48.3% → 96.4%、NS 12.5% → 0.3%。
 *   那來自兩個東西，跟「怎麼寫」無關，可以單獨搬過來疊在 V2 上：
 *     ⑨ verify_revise（逐句比對證據，過度宣稱就縮回範圍，20 句/批）
 *     ⑩ Sol 當寫手
 *   這一版就是只拿這兩個。
 *
 * ── 順便修好一個 V2 一直沒生效的東西 ──
 *
 *   V2 開了 llm_revise（grounded revision + 禁刪句），但 22 題**全部**退回 reattribute ——
 *   revise_max_tokens 的 BASE 預設是 3000，而 V2 的答案有 994 詞約 60 句，禁刪句要求
 *   把每一句都重吐一次，3000 必爆。爆了 groundedReviseAnswer 回 null，靜靜換路，
 *   llm_trace 上完全看不出來（那條路徑沒有 recordAttempt）。
 *   所以 V2 的 0.4729 是在「grounded revision 從未作用」的情況下拿到的。
 *
 * ── Sol 的呼叫量（這是能用 Sol 的關鍵）──
 *
 *   per-aspect 生成走的是 **base** client（generatePerAspectAnswer 收的是 a.llm），
 *   writer client 只被 dense_writing / ledger_v2 / groundedRevision / verify_revise 用到。
 *   這一版前兩者都關著，所以 Sol 每題只有 ~5 次（revision 1 + verify 3–4），
 *   22 題約 110 次 —— 和舊版 V3 同一個量級，訂閱額度撐得住。
 *   高頻角色（judge、面向分解、per-aspect 寫作）全部留在免費的 gpt-oss-120b。
 *
 * ── 兩個已證偽方向，不要重做 ──
 *   缺口補寫疊在長答案上 0.408→0.393（層飽和）｜讀更多文件 0.408→0.379
 *
 * 驗收：V_strict ≥ V2 的 0.4729（引用層不該傷涵蓋）、FS 顯著高於 V2、
 *       gen_trace 的 verify.mode 要是 llm_revise 而不是 reattribute
 *       （出現 reattribute 就是 revision 又失敗了，回頭查 token 額度）
 *
 * 規格：docs/specs/V3.md
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V3-citation-quality-sol",

  // ⑦⑧ 完全承 V2：per_aspect_generation / comprehensive_answer / reflection / breadth_first
  //     都保持開著。dense_writing 保持關閉 —— 見檔頭的實測。

  // ⑨ 逐句驗證改寫 —— 這是 FS 96.4% 的關鍵一環，不是可有可無的後處理。
  // weaken 模式：沒支持的句子改寫成較弱但有證據的說法，而不是刪掉（recall 型指標下
  // 刪句 = 刪掉它帶的 nugget）。工程坑：一次送 70 句會失敗 → 20 句/批。
  verify_revise: true,
  verify_mode: "weaken",
  verify_batch: 20,

  // ⚠️ 三個 token 額度。BASE 的預設值是照「200 詞答案」訂的，
  // 對 V2 這種 994 詞、約 60 句的答案全部不夠，而且失敗是**靜默**的。
  // 實測依據見 tools/dense_budget_probe.ts：
  //   revise 3000  → 禁刪句重吐 ~60 句必爆 → 靜靜退回 reattribute（V2 22/22 中招）
  //   verify 8192  → 20 句/批的改寫吃緊
  //   answer 8192  → 長 JSON 被截斷（推理模型的 reasoning token 也吃這個額度）
  // 額度開大不花錢（沒生成就不算），開小賠掉整輪跑。
  revise_max_tokens: 16384,
  verify_max_tokens: 16384,
  answer_max_tokens: 24576,

  // 側翼 S2，不在這一版
  nugget_loop: false,
};

// ⑩ 寫手換 Sol。因為 per-aspect 走 base client，Sol 只承接 revision 與 verify_revise，
// 每題約 5 次、22 題約 110 次。judge / 面向分解 / per-aspect 寫作留在免費的 NCHC。
// 查詢生成也給 Sol（實測 R@1000 0.309 vs 0.296）。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
