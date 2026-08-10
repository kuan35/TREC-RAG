/**
 * V2-sol — 按階段分工：**生成留給免費模型，判斷與查詢交給 Sol**
 *
 * ── 為什麼是這個分工 ──
 *
 * 模型是按角色指定的，不是整條一個模型。三個角色承接的階段：
 *
 *   base    面向分解、SETR、judge        → 這三個都靠**嚴格 JSON** 拿結果
 *   writer  per-aspect 生成、verify、grounded revision、ledger
 *   query   facet 查詢生成、query2doc
 *
 * 依據實測，各角色該給誰很清楚：
 *
 *   base   **必須留免費**。Codex 橋送出去只有 `prompt` + `model` 兩個欄位，
 *          `responseFormat:"json_object"` 直接被忽略，只能靠文字後備解析 ——
 *          面向分解就因為 JSON 被截斷而三次重試全掛過。
 *   query  **給 Sol**。原作者實測 Sol 產的 facet 查詢 R@1000 0.309 vs 0.296。
 *          我們這邊從來沒真正測到（VF 那次 Sol 額度已盡，facet 全是 {"ok": false}）。
 *   writer **給 Sol，但 per-aspect 必須留在 base**（`aspect_writer: false`）。
 *          writer 這一格同時管生成和驗證，而兩者的證據方向相反：
 *            Sol 寫作 → 涵蓋掉（三組獨立資料：0.408→0.395、0.3936→0.3719、0.4729→0.3939）
 *            Sol 驗證 → 沒測過，而原作者 FS 96.4% 正是 Sol 驗證做出來的
 *          VFs 就是把 aspect_writer 打開才慘的（0.3939）。這一版不重蹈覆轍。
 *
 * ── 這一版同時吃掉兩個空格 ──
 *
 *   ① facet 查詢交給 Sol 能不能推 R@1000
 *   ⑨ verify 交給 Sol 能不能把 FS 推到免費模型達不到的地方
 *
 * 分不開沒關係 —— 兩者作用在不同任務（R 與 AG），看各自的指標就分得出來。
 *
 * ── 成本 ──
 *
 * facet 每題約 2 次、verify 每題約 3 批，22 題合計約 **110 次 Sol**。
 * 對比 VFs 的 602 次便宜五倍以上。
 *
 * ⚠️ 需要有額度的 Codex 帳號。共用的那個到 2026-08-08 23:08 才恢復；
 *    用自己的帳號務必指定獨立 CODEX_HOME，不要蓋掉 ~/.codex/auth.json。
 *
 * ── 驗收 ──
 *
 *   R@1000 > 0.2866 + 0.016（雜訊）→ Sol 查詢有效
 *   FS 明顯高於 V2-v（免費 drop 版）且 V_strict 沒掉超過 0.043 → Sol 驗證有效
 *   兩個都沒動 → Sol 在生成端以外也沒有優勢，整條走免費，額度留著
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2v } from "./V2-v";

export const POLICY: PolicyOverride = {
  ...V2v,
  retrieval_policy: "V2sol-free-writing-sol-judging-and-queries",

  // ① facet 查詢建池（走 query client = Sol）
  facet_queries: true,
  facet_depth: 1000,

  // ⑩ 關鍵：per-aspect 生成留在 base（免費）。打開就會重演 VFs 的 0.3939。
  aspect_writer: false,
};

export const MODELS = {
  base: "gpt-oss-120b",          // 面向分解 / SETR / judge —— 需要嚴格 JSON，不能換
  writer: "codex:gpt-5.6-sol",   // verify —— per-aspect 不走這裡（aspect_writer:false）
  query: "codex:gpt-5.6-sol",    // facet 查詢
};

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
