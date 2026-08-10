/**
 * V2-v — V2 + 引用驗證，但用 `drop` 而不是 `weaken`
 *
 * ── 這是方法層的融合，不是輸出層的拼湊 ──
 *
 * ⑨ 這一階我們跟原作者用的是同一份程式、同一個 prompt，但**模式參數不同**，
 * 而那個參數決定了「句子撐不住的時候要怎麼辦」：
 *
 *   weaken（我們 V3）  把過度延伸的句子**改寫成更弱的說法**，直到證據撐得住
 *   drop  （他）       只把**完全沒有支持**的句子整句刪掉，其餘不動
 *
 * 兩邊同一階段的實測差距非常大：
 *
 *   我們 V3（weaken）    V_strict 0.3719   FS 76.7%
 *   他  W5Final（drop）  V_strict 0.4137   FS 96.4%     ← 兩個指標都贏
 *
 * ── 為什麼 drop 反而比較不傷涵蓋 ──
 *
 * 直覺會覺得「刪句」比「改寫」更狠，但作用的對象完全不同：
 *
 *   weaken 動的是**過度延伸但有部分支持**的句子 —— 這類很多，而且它們**正在涵蓋 nugget**。
 *          把「X 導致 Y，幅度達 30%」改寫成「X 可能與 Y 有關」，引用是合格了，
 *          但那個 nugget 就配不上了。涵蓋是這樣一句一句流失的。
 *   drop   動的是**完全沒有支持**的句子 —— 那是模型憑空生出來的內容，
 *          本來就配不到任何 nugget，刪掉幾乎不損失涵蓋，卻直接清掉一批 NS。
 *
 * 也就是說 weaken 拿「正在得分的句子」去換引用，drop 拿「本來就不得分的句子」去換。
 *
 * ── 為什麼掛在 V2 而不是 V3 ──
 *
 * V3 = V2 + verify_revise(weaken)。要單獨量出 drop 的價值，就必須跟 V2 比，
 * 而不是跟 V3 比 —— 否則會把 weaken 的傷害算進 drop 的功勞裡。
 * 這一版與 V3 只差 `verify_mode` 一個值，兩者相減就是「weaken vs drop」的乾淨對照。
 *
 * ── 驗收 ──
 *
 *   FS 大幅上升（V2 是 18.3%，目標 70%+）且 V_strict ≥ 0.4729 − 0.043 → drop 值得納入
 *   FS 上升但 V_strict 掉超過門檻 → 連 drop 都太貴，⑨ 這一階整個放棄，改用拆句法
 *   FS 沒上去 → 我們的 verify 實作跟他的有別的差異，回頭再找
 *
 * 成本：全部走免費的 gpt-oss-120b（Sol 額度 8/8 才恢復）。
 * 每題約 3 批 × 20 句的驗證呼叫。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2v-v2-with-verify-drop",

  // ⑨ 引用驗證：只刪完全沒支持的句子，不改寫任何句子
  verify_revise: true,
  verify_mode: "drop",

  // BASE 的額度對「整批重吐句子」來說一定不夠 —— V2 的 llm_revise 就是這樣
  // 22/22 靜默失敗的（3000 對上約 60 句）。這裡一併補足，見 V3.ts 的實測。
  verify_max_tokens: 16384,
  revise_max_tokens: 16384,
};

export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
