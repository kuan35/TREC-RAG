/**
 * V4d（A/B 變體）— 把 W5Final 的生成端配置搬到我們的檢索上（⑧⑩）
 *
 * 這一版不是新想法，是**複製一個已經驗證過的配置，換一個更好的檢索**。
 *
 * ── 為什麼 ──
 *
 * 同一個判官（`nchc:gpt-oss-120b`）、同一套評分器下：
 *
 *   我們 V2      V_strict **0.4729**   FS 18.4%   NS 25.9%
 *   W5Final      V_strict **0.4137**   FS **96.4%**  NS 0.3%
 *   我們 V4      V_strict   0.4031   FS 75.4%   NS 0.3%
 *   我們 V3      V_strict   0.3719   FS 76.5%   NS 0.6%
 *
 * **W5Final 在涵蓋與引用上都贏我們的 V4** —— 而且它的檢索比我們弱
 * （R@1000 0.2489，我們 V4 是 0.3005）。也就是說他的生成端配置
 * （密集寫作 + Sol 寫手 + 「寫最具體的事實」）比我們 V4 的
 * （per-aspect + Sol + 逐句驗證）更有效率。
 *
 * 而我們從來沒有把他的完整配置跑在我們的檢索上。跑過的三格是：
 *
 *   他的寫作 + **免費模型** + 我們的檢索  = 0.2825   （V3 舊版）
 *   我們 per-aspect + **Sol** + 我們的檢索 = 0.4031   （V4）
 *   他的寫作 + **Sol** + **他的**檢索      = 0.4137   （W5Final）
 *   他的寫作 + **Sol** + **我們的**檢索    = **?**    ← 本版
 *
 * 他在較弱的檢索上做到 0.4137，配上我們的檢索（facet 多查詢 + splice + 三軌重排）
 * 應該只會更高。這是本階梯上**風險最低、期望值最明確**的一跑。
 *
 * ── 與 V4c 的分工 ──
 *
 *   V4d（本版）= 複製已驗證的配置，換更好的檢索。低風險，先跑。
 *   V4c        = 新假設（per-aspect 收 88 篇證據 + Sol 一次寫完）。高風險高上限，後跑。
 *
 * 兩者都是 ⑧ 的候選，都走單次密集寫作，差別只在**證據從哪來、給幾篇**：
 *   V4d  agentic 迴圈的 12 篇（照 W5Final 原樣）
 *   V4c  per-aspect 收集的 ~88 篇取前 40
 *
 * ── ⚠️ 一個已知的口徑差異 ──
 *
 * 他的 0.4137 含「寫最具體的事實」那一條 prompt 規則（他實測 +1.9pp）。
 * 我們移植過來的 `buildDenseAnswerGenerationPrompt` 是 35/35 條字串逐字相同，
 * 所以那條規則應該在裡面 —— 但沒有逐條核對過。若跑出來明顯低於 0.4137，
 * 第一個要查的就是 prompt 是不是他的最終版而不是中間版。
 *
 * ── 驗收 ──
 *
 *   主要：V_strict ≥ 0.4137（W5Final 的水準）。低於就是檢索的優勢沒轉化，要查原因。
 *   次要：FS ≥ 90%（他是 96.4%）；答案字數 900–1010（他是 924）
 *   突破：碰到 0.4729（V2）就代表這條路可以取代 per-aspect
 *   退回：V_strict < 0.4031（V4）→ 密集寫作在我們的線上就是不如 per-aspect，⑧ 維持 V2 的做法
 *
 * 規格：docs/specs/V4d.md｜候選清單：docs/BAKEOFF.md 階段 ⑧
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4 } from "./V4";

export const POLICY: PolicyOverride = {
  ...V4,
  retrieval_policy: "V4d-w5final-writing-on-our-retrieval",

  // ⑧ 換成他的單次密集寫作，關掉 per-aspect（⑧ 的兩個候選不疊加）
  dense_writing: true,
  per_aspect_generation: false,
  comprehensive_answer: false,
  reflection: false,

  // ⑦ 證據包照他的原樣：12 篇 × 2500 字（V4c 是 40 篇，那是另一個假設）
  dense_evidence_docs: 12,
  dense_evidence_chars: 2500,
  dense_after_aspect: false,

  // ⑨ 承 V4 不變：grounded revision + 逐句驗證改寫（他的 W5Final 也有逐句驗證）
};

// 模型分工同 V4：寫手與查詢生成走 Sol，其餘留在免費的 NCHC。
export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
