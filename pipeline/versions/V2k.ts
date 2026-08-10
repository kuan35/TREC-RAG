/**
 * V2k — 我們的檢索 × 對照線的原子寫手（⑧ 句型，第二次嘗試）
 *
 * 檢索、證據蒐集、預算分配全部與 V2 相同。**只改寫作階段的句型規則。**
 *
 * ── 為什麼要再試一次（V2b 已經失敗過）──
 *
 * 22 題、同一個判官 nchc:gpt-oss-120b、同一顆免費寫手 gpt-oss-120b：
 *
 *   V2         29 句 × 33 詞  1.7 引用/句   V_strict 0.4729   FS 18.3%
 *   V2b        62 句 × 12 詞  1.1 引用/句   V_strict 0.3311   FS 76.8%
 *   V2d-split  58 句 × 16 詞  1.1 引用/句   V_strict 0.4967   FS 37.1%
 *
 * V2 vs V2b 配對差 +0.1417，CI [+0.0916, +0.1919]，20 勝 2 敗，p = 0.000 —— 原子句
 * 確實把 FS 從 18% 拉到 77%，但涵蓋率崩了 0.14。表面結論是「兩者不可兼得」。
 *
 * **但對照線的同一個取捨沒有這麼慘**：一樣是原子句、一樣是 gpt-oss-120b，
 * W5A-dense 拿到 V_strict 0.4084 / FS 67.0% —— 涵蓋率比我們的 V2b 高 0.077。
 * 差距不在檢索（我們的 V2 0.4729 反而比他的 0.4084 高），只可能在 prompt。
 *
 * ── 診斷：V2b 的 prompt 自相矛盾 ──
 *
 * buildAspectAnswerPrompt 在 atomic 開啟時，仍然照樣送出「集合列舉」那一段。
 * 於是同一份 prompt 裡出現：
 *
 *   原子段：「五個群體要寫五句，不要寫成一句列完五個」
 *           Bad: 'Inclusion remains a challenge across race, gender, social class, sexuality, and disability.'
 *   列舉段：「只要證據列出一組成員，就在一句話裡把每個成員都點名」
 *           Good: 'Inclusion remains a challenge across race, gender, social class, sexuality, and disability.'
 *
 * **同一個句子，一邊標 Good 一邊標 Bad。** 實際輸出顯示原子指令壓過了列舉指令，
 * 而被壓掉的正是涵蓋率的主要來源 —— 官方 nugget 是「X 是個挑戰」這種同族短陳述，
 * 分數來自把集合的每個成員都點名，成員掉了分數就掉了。
 *
 * 對照線的 prompt 沒有這個矛盾：它只說「一句一 claim、**上限 ~35 詞**、盡量具體」，
 * 沒有塞進集合列舉那一段。而我們的 V2b 還把上限壓到 18 詞 —— 更擠。
 *
 * ── 這一版改三件事 ──
 *
 *   1. prompts.ts 的集合列舉段改成隨模式切換：目標（每個成員都要點名）不變，
 *      **載體隨模式走** —— 列舉式放同一句，原子式放連續數句。不再自相矛盾。
 *   2. atomic_max_words 18 → 35。對照他的實測值；18 詞逼模型丟修飾語，
 *      而被丟掉的往往就是具名實體，等於直接砍涵蓋率。
 *   3. 每面向句數 6 → 8。上限放寬到 35 詞後單句更長，句數要補回來才填得滿 1024 詞預算。
 *
 * ── 預期與退回條件 ──
 *
 * 目標：V_strict ≥ 0.45 且 FS ≥ 70%，同時贏過 V2d-split（0.4967 / 37.1%）
 * 與對照線的 W5Final（0.4137 / 96.4%）。
 *
 * **這不是穩贏的改動。** 真正沒被排除的可能是「原子化本身就要付涵蓋率」，
 * 那樣的話 V2k 會落在 V2b 和 V2 之間，仍然贏不了 V2d-split。
 * 退回條件：V_strict < 0.45 → 放棄這條線，提交案在 V2d-split 與 W5Final 之間二選一。
 *
 * 規格：docs/specs/V2.md 的 ⑧ 候選｜前一次嘗試：versions/V2b.ts
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2k-atomic-wide",

  // ⑧ 句型：一句一事實、一句一來源，但**不擠字數**
  atomic_sentences: true,
  atomic_max_words: 35,              // V2b 是 18（太擠，丟具名實體）；對照線用 ~35
  atomic_per_aspect_sentences: 8,    // V2b 是 6；句子變長後要更多句才填滿 1024 詞

  // V2b 已經踩過的坑，照搬：V2 的 revise_max_tokens:3000 在 ~60 句時 22/22 靜默失敗。
  revise_max_tokens: 16384,
};

// 與 V2 相同的全免費配置 —— 這一版的整個論點就是「不靠付費模型也能拿到高 FS」，
// 換寫手會讓結論無法歸因。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
