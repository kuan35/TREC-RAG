/**
 * 為什麼基準是 V2 而不是 VF
 * ------------------------
 * 原本這三版是掛在 VF 上的。VF 作廢了 —— Codex/Sol 額度在 2026-08-03 凌晨用盡
 * （伺服器回「try again at Aug 8th, 2026 11:08 PM」，比截止日還晚），
 * 所以 VF 跑的時候：
 *   ① Core Facet 多查詢  facet_queries.json 全是 {"ok": false, "facets": []}
 *   ⑨ grounded revision  22 題全掛，0/66 次成功
 * 也就是 VF 根本沒跑成「V2 生成 × V4 檢索」，只是「V2 少了引用修正」。
 * 拿它當基準做單變因比較，比的是壞掉的東西。
 *
 * V2 全程走免費的 gpt-oss-120b，不碰 Sol，而且是目前 V_strict 最高的版本
 * （0.4729，高於所有用過 Sol 的版本）。額度沒了反而讓基準變乾淨。
 */
/**
 * V2-w — V2 + 面向數上限 12 → 20（wider：更多獨立查詢）
 *
 * ── 賭什麼 ──
 *
 * per-aspect 的結構是：面向分解 → **每個面向自己發一條 BM25 查詢** → 讀那條查詢的前幾篇。
 * 所以面向數是證據廣度的**正上游**：面向多一個，就多一條獨立查詢、多一批沒被其他
 * 面向撈到的文件。而今晚證實決定 V_strict 的就是廣度（V4d 讀 12 篇寫 959 字，
 * 分數跟讀 12 篇寫 225 字的 V0 一樣）。
 *
 * `aspect_max` 是 BASE_POLICY 定的 12，從 V0 一路沿用到現在，**沒有任何一次實驗動過它**。
 * 它是個沒有依據的預設值，不是量出來的最佳點。
 *
 * ── 可能的反效果（所以要量，不要直接寫進最終版）──
 *
 * 1. 面向切太細會開始重複 —— 第 13–20 個面向可能只是前 12 個的換句話說，
 *    查詢重複 → 撈到同一批文件 → 白花時間，廣度沒增加。
 * 2. 字數上限是固定的 1024 詞。面向多了，每個面向分到的句子變少，
 *    可能變成「什麼都提一句、每個都不夠深」，反而讓 nugget 判定不算涵蓋。
 * 3. 面向分解是**單次 LLM 呼叫**要吐 20 個面向的 JSON，比 12 個更容易被截斷 ——
 *    這條路今天已經因為 JSON 截斷掛過一次。`aspect_decompose_max_tokens` 要一起看。
 *
 * 2 跟 1 是相反方向的風險，所以這一版的結果不論哪邊都有資訊：
 * 升了代表廣度還沒飽和，降了代表 12 已經在或超過最佳點、該往 VF-d 那條路走。
 *
 * ── 驗收 ──
 *
 *   看 V_strict，同時看 final_read_docs_trace 的每題讀取篇數：
 *   若篇數沒有跟著上升 → 面向重複了，是風險 1，不是廣度不夠
 *   若篇數上升但 V_strict 沒動 → 廣度已飽和，證據不是瓶頸
 *
 * 成本：全部走免費的 gpt-oss-120b。Pyserini 查詢量會增加約 60%，分片跑要注意 429。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2w-v2-wider-aspects",

  // ⑦ 更多面向 = 更多獨立 BM25 查詢 = 更廣的證據
  aspect_max: 20,
  // 20 個面向的 JSON 比 12 個長，分解那次呼叫的額度要一起放大，
  // 否則會重演「面向分解 JSON 被截斷 → 三次重試全掛 → 這題退回單次生成」。
  aspect_decompose_max_tokens: 8192,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
