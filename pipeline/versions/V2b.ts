/**
 * V2b（A/B 變體）— 原子句：一句一事實、一句一來源（⑧ 句型）
 *
 * 檢索、證據、預算分配全部與 V2 相同。**只改一件事：句子的粒度。**
 *
 * ── 為什麼要試 ──
 *
 * V2 的 FS 只有 18.4%（一百個引用只有十八個完全站得住），拆開看原因很機械：
 *
 *   V2        30 句 × 33.2 詞，每句平均引用 **1.7 篇**  → V_strict 0.4729 / FS 18.4%
 *   密集寫作  44 句 × 15.7 詞，每句平均引用 **1.0 篇**  → V_strict 0.2825 / FS 71.5%
 *
 * 一句話混了兩篇文件的內容，判官逐句檢查時沒有任何一篇能單獨支持它 → 判 partial。
 * 這不是模型寫得爛，是 prompt 刻意調成這樣的 —— 現行 per-aspect prompt 明寫
 * 「Write DENSE, ENUMERATIVE sentences … 25-40 words per sentence is normal and good」、
 * 「Each sentence may cite at most three references」，是往涵蓋率調的設計。
 *
 * 本版把那兩條反過來：≤18 詞、**每句只引 1 篇**、用句數而不是句長換廣度
 * （每面向 6 句 × 8–12 面向 ≈ 55–65 句，總字數仍在 1000 詞附近）。
 *
 * ── ⚠️ 這不是穩贏的改動 ──
 *
 * 團隊在另一條線上量過同一個取捨（PIPELINE_INVENTORY §2-B，wei 的 B 系列）：
 *
 *   B2 完整度優先 15–25 字（≈ 本版）   涵蓋(嚴) 25.6%   hard 支持 **89.5%**
 *   B3 列舉式 25–40 字（≈ 現行 V2）    涵蓋(嚴) **32.5%**  hard 支持 56.3%
 *
 * 也就是說既有證據預測**涵蓋會掉、支持會升**，跟「拆短是雙贏」的直覺相反。
 * 仍然要跑，理由有三：
 *   1. 那是 wei 自己的判官量的，跨線數字不可直接比（同一份答案換判官差 3pp）
 *   2. 起點不同 —— 我們的 V2 是 0.4729，B3 是 32.5%（不同口徑）
 *   3. **真正沒人測過的是組合**：V3 的 verify_revise 疊在原子句上會不會就不必砍字數。
 *      V3-cite 實測 verify_revise 把答案從 994 詞削到 792 詞（−20%），削掉的正是
 *      具體數字與實體清單。原因是 V2 的長句本來就不適合逐句歸因，驗證層只能砍內容。
 *      句子若本來就是一句一來源，理論上驗證不需要砍就能通過。
 *
 * ── 贏了之後怎麼接 ──
 *
 * 只要改 `V3.ts` 的 `import { POLICY as V2 } from "./V2"` 為 `"./V2b"`，
 * V4–V7 因為都是 `...上一版` 繼承會自動跟著走，不需要重編號、不動任何文件結構。
 *
 * ── 模型 ──
 *
 * 全部 `gpt-oss-120b`，與 V2 相同。**刻意不用 Sol**：
 *   1. per-aspect 生成收的是 base client（`generatePerAspectAnswer(…llm:a.llm…)`），
 *      writer client 只做 revision 與 verify_revise —— Sol 根本碰不到本版改的東西
 *   2. 要跟 V2 的 0.4729 做乾淨對照，同時換句型又換模型會讓增益無法歸因
 *
 * 驗收：
 *   主要 —— V_strict ≥ 0.4729（守住 V2）且 FS 顯著高於 18.4%
 *   次要 —— 句數中位 ≥ 50、每句引用數中位 = 1.0、總字數仍在 900–1010
 *           （句數沒上去就是 prompt 沒生效，不是方法沒用，先查再下結論）
 *   退回 —— V_strict 掉超過 3pp 且 FS 沒有明顯改善 → 原子句在本線無效，停在 V2
 *
 * 規格：docs/specs/V2.md 的 ⑧ 候選｜候選清單：docs/BAKEOFF.md 階段 ⑧
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2b-atomic-sentences",

  // ⑧ 句型：一句一事實、一句一來源
  atomic_sentences: true,
  atomic_max_words: 18,              // 現行實測是 33.2 詞
  atomic_per_aspect_sentences: 6,    // 8–12 面向 × 6 ≈ 55–65 句（現行 30 句）

  // 順帶把 revision 的額度修好 —— V2 因為 revise_max_tokens:3000 而 22/22 靜默失敗，
  // 這一版句子更多（~60 句），不修的話同樣的坑會再踩一次，而且比 V2 更嚴重。
  revise_max_tokens: 16384,
};

// 與 V2 相同的全免費配置。理由見檔頭「模型」一節。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
