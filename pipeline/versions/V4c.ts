/**
 * V4c（A/B 變體）— per-aspect 收證據 × Sol 一次寫完（⑦⑧ 混合）
 *
 * 這是整張表上唯一沒被填過的格子。
 *
 * ── 為什麼值得試 ──
 *
 * 把已經量到的四種組合排開，會發現兩邊的優勢來源根本不同：
 *
 *   檢索        寫作            寫手     V_strict   FS      每題讀幾篇
 *   我們的      單次寫完        免費      0.2825   71.5%      12
 *   他的(較弱)  單次寫完        Sol       0.4137   96.4%      12
 *   我們的      per-aspect      免費     **0.4729** 18.4%     88
 *   我們的      per-aspect      Sol       0.4031   75.4%      88   ← V4
 *   我們的      單次寫完        Sol         ?        ?        88   ← 本版
 *
 * **V2 的涵蓋贏在證據量，不是贏在寫手。** per-aspect 讓每個面向各自 BM25、
 * 各自讀 4 篇 × 3 輪，實測每題讀到 88 篇；單次寫完只吃 agentic 迴圈那 12 篇。
 * 差 7 倍的資訊量，這才是 0.4729 的來源。
 *
 * 反過來，**引用品質贏在「一次讀完統一寫」**：一個模型看著全部證據寫，
 * 每句話都能對齊它真正看過的那一篇；per-aspect 是十個獨立分支各寫各的，
 * 事後才拼起來，句子與來源的對應本來就鬆。
 *
 * 兩個優勢來源不衝突，所以可以疊：
 *
 *   per-aspect 只負責【收證據】(走免費模型，不花 Sol)
 *              ↓  readDocs 從 ~12 篇長到 ~88 篇
 *   Sol 一次讀完全部，寫一篇 900–1010 詞
 *
 * ── 成本 ──
 *
 * 每題 Sol 呼叫：**1 次寫作 + 1 次 revision + 2–4 次逐句驗證 ≈ 5 次**，
 * 跟 V3/V4 同一個量級（V4 實測 65 次 / 22 題）。per-aspect 那輪的 ~25 次呼叫
 * 走免費的 gpt-oss-120b，它的答案直接丟掉，只留讀進來的文件。
 *
 * ── 風險 ──
 *
 * 1. **context 塞不下**：40 篇 × 2500 字 = 10 萬字元 ≈ 25k token。Sol 應該吃得下，
 *    吃不下就調 dense_evidence_docs。88 篇全給是 22 萬字元，太多，所以取前 40 篇
 *    （已按最終排序，前面的品質較高）。
 * 2. **證據多不代表寫得進去**：1024 詞的上限沒變，40 篇的資訊塞不進一篇的機率很高。
 *    真正該比的是「同樣 1000 詞，內容是從 12 篇挑的還是從 40 篇挑的」。
 * 3. per-aspect 收證據那輪仍然會花約 25 次免費呼叫與 10 次 BM25，時間成本跟 V4 一樣。
 *
 * ── 驗收 ──
 *
 *   主要：V_strict ≥ 0.4031（V4）。碰到 0.4729（V2）就是重大突破。
 *   次要：FS ≥ 70%（維持 V4 的引用水準）；答案字數 900–1010；
 *         gen_trace 的 per_aspect.docs_after ≈ 80–90（沒到就是證據沒收齊，先查再下結論）
 *   退回：V_strict < V4 − 雜訊 → 證據量餵不進單次寫作，⑧ 維持 per-aspect
 *
 * 規格：docs/specs/V4c.md｜候選清單：docs/BAKEOFF.md 階段 ⑦⑧
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "V4c-aspect-evidence-dense-write",

  // ⑦ per-aspect 只收證據，答案丟掉
  dense_after_aspect: true,
  per_aspect_generation: false,   // 上面那個已經會跑一次，不能再開（runner 有 assertion）

  // ⑧ 改成單次密集寫作，吃前 40 篇（V4 是 12 篇）
  dense_writing: true,
  dense_evidence_docs: 40,
  dense_evidence_chars: 2500,
  comprehensive_answer: false,
  reflection: false,

  // ⑨ 承 V4 不變：grounded revision + 逐句驗證改寫
};

// 模型分工同 V4。差別是這一版的 writer 多做一次「寫整篇」，所以每題 Sol 呼叫從 3 變 4–5。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
