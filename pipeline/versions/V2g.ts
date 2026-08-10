/**
 * V2g — 強制覆蓋閘（⑪，移植自 integrated-v1 的 finalize_research）
 *
 * 檢索、證據、句型全部與 V2 相同。**只改一件事：面向覆蓋不足時，強制回頭再寫。**
 *
 * ── 移植來源與它真正的差異 ──
 *
 * integrated-v1（學姊，pi-serini @ ea88904a）的 finalize_research 是**結構性閘門**：
 * 每個 required subquestion 都必須標成 covered / weak / conflicting /
 * search_exhausted / not_answerable_by_retrieval，非 covered 的必須附上 limitation，
 * 否則 finalize 直接失敗、逼 agent 繼續找。
 *
 * 我們的對應物是 reflection —— 但它是**建議性**的：問模型「還缺什麼」，回 0-2 個 gap，
 * 模型說夠了就結束。差別不在有沒有檢查，在**檢查說不行的時候會不會強制繼續**。
 *
 * 本版把判定改成**確定性規則**：某個面向寫出的句子數 < coverage_gate_min_sentences
 * 就判定 weak，直接重跑那個面向（answerOneAspect 每輪讀更深一批文件，所以會看到新證據），
 * 最多 coverage_gate_max_passes 輪。不再多花一次呼叫問模型「夠了嗎」——
 * 模型自評「夠了」正是 reflection 會提早收工的原因。
 *
 * ── limitation 沒有移植，這是刻意的 ──
 *
 * 我原本以為明寫「這一點證據不足」至少會碰到該 nugget 的主題，對涵蓋率是加分。
 * 查了 integrated-v1 的 schema 之後發現**她根本沒這樣做**：limitation 只存在研究狀態裡
 * 供 finalize 驗證，答案來自 answer_plan（每句 1-3 個 docid 引用），
 * **limitation 不會變成任何一句答案**。
 * 而且官方 schema 要求每句都要有引用 —— 一句「證據不足」沒有文件可以引，
 * 硬掛一個引用就是製造 NS。所以這條不搬。
 *
 * ── 為什麼值得跑 ──
 *
 * 我們量到的機制是「**證據廣度決定 V_strict**」：V4d 用 12 篇文件寫 959 詞得 0.2175，
 * 和 V0 用 12 篇寫 225 詞一樣 —— 字數不是關鍵，讀到幾篇才是。
 * 寫不出句子的面向 = 那個面向的證據沒撈到，而那正是漏掉的 nugget 所在。
 * 現行流程對這種面向只是**跳過**，本版逼它回頭再撈一次。
 *
 * ── 這不是穩贏的改動 ──
 *
 * 反例是 nugget 缺口補寫：疊在長答案上 0.408 → 0.393（層飽和 —— 答案已經寫滿
 * 1024 詞預算時，補進來的句子會把原本的句子擠掉，等於零和）。
 * 本版有同樣的風險：max_answer_words 的截斷發生在最後，補寫太多會砍掉尾段。
 * 差別是本版只補**真的空的面向**（句數 < 3），不是全面補寫，擠壓應該小得多。
 *
 * 驗收：V_strict > V2 的 0.4729；gen_trace 的 per_aspect 要看得到 gate_passes
 *       與 coverage_status，若 22 題都沒觸發代表門檻太鬆，調高 min_sentences 再跑。
 * 退回條件：V_strict < 0.4729 − 0.0244（同設定重跑的已知雜訊）→ 判定層飽和，放棄。
 *
 * 規格：docs/specs/V2.md｜來源：senior-repro/.../agentic-research/finalize_research.ts
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2g-coverage-gate",

  coverage_gate: true,
  coverage_gate_min_sentences: 3,   // 現行每面向目標 5 句；低於 3 句視為這個面向沒撈到證據
  coverage_gate_max_passes: 2,      // 上限 2 輪，避免在真的沒有證據的面向上空轉
};

// 與 V2 相同的全免費配置 —— 本版驗的是流程控制，換模型會讓結論無法歸因。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
