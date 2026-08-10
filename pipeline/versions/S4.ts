/**
 * S4 — 列舉式句型（側翼，基準 = V6b）
 *
 * ⚠️ 2026-08-01 基準從 V6 改成 V6b。原因：enumerative_style 只會進
 *    buildDenseAnswerGenerationPrompt / buildLedgerAnswerPrompt 兩支 prompt，
 *    而新版 V6 走的是 per-aspect + 事後檢核，兩條路徑都不經過 —— 掛在 V6 上會
 *    完全沒作用而且不報錯。ledger_v2 在 V6b，所以基準跟著搬過去。
 *
 * 只改 prompt，不改架構。把密集寫作的句型規則從「一句一事實」換成
 * 「一句點名一個維度裡的每個成員」。
 *
 *   V6b（原子句）  15–25 詞  一句一個完整事實
 *   S4（列舉式）   25–40 詞  一句點名一個維度裡的每個成員
 *
 * 為什麼有效：gold nugget 本身就是無數字的主題性短句，而且會成家族出現。
 * 一句話點名整個維度的所有成員，比一句一個事實更容易同時命中一整組 nugget。
 * 另一線的實測裡這是單一改動裡進步最多的一次（涵蓋 25.6% → 32.5%，+6.9pp / +27%）。
 *
 * 為什麼危險：長句更容易夾帶沒被支持的成員 —— 列舉 5 個成員，3 個有證據、
 * 2 個是模型自己補的，整句就變成 partial 或 not supported。
 * 同一組實測的 hard 支持 89.5% → 56.3%（**−33.2pp，階梯裡最大的單一退步**）。
 *
 * 賭注：evidence ledger（V6b）是逐字比對的結構性約束，理論上與句型無關 ——
 * 沒證據的成員找不到逐字對應，該 citation 會被 rewire 或拿掉，但**句子本身不刪**。
 * 於是拿到列舉式的涵蓋，不付它的支持度代價。
 *
 * ❗ 這兩個模組從未組合過，是整份規格裡最投機的一項。所以：
 *   - `enumerative_style` 沒有 `evidence_ledger` 會直接拋錯（runner 開頭的 assertion）
 *   - prompt 裡也先擋一次：「只列出證據裡真的有的成員，不要為了湊數而補」
 *     —— 不要全靠 ledger 事後補救
 *
 * 驗收（specs/S4.md，**兩個條件必須同時滿足**）：
 *   1. V_strict 相對 V6b 提升 ≥ +3pp        ← 做 S4 的唯一理由
 *   2. hard 支持相對 V6b 掉幅 < 3pp          ← 硬性門檻
 *   3. 平均句長落在 25–40 詞                 ← 每題 gen_trace.json 的 style 欄位
 *   4. 詞數仍 ≤ 1024
 *
 * 只有涵蓋升但支持崩 → 就是那次 −33.2pp 的重演，不進 V7。
 *
 * 建議先跑 3 題 pilot：hard 支持若掉超過 10pp 就直接放棄，不用跑全 22 題。
 *   bash scripts/run_ladder.sh S4 --limit-topics 3
 *
 * 不管過不過都要把數字記完整 —— 它回答的是一個有研究價值的問題：
 * 「結構性引用約束能不能讓我們安全地使用高涵蓋的寫作風格？」
 * 過了是方法論貢獻；沒過就證明這個 trade-off 在長句上是本質的，ledger 也救不回來。
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V6b } from "./V6b";

export const POLICY: PolicyOverride = {
  ...V6b,
  retrieval_policy: "S4-enumerative-style-ledger-protected",
  enumerative_style: true,
  enumerative_words_min: 25,
  enumerative_words_max: 40,
  // ledger 的保護由 V6b 繼承而來（`ledger_v2: true`）—— **不要**在這裡再寫 `evidence_ledger: true`：
  // 那是舊的近似版，兩者互斥，同時開啟 runner 開頭的 assertion 會直接拋錯。
  // runner 的前置檢查接受 evidence_ledger 或 ledger_v2 任一，所以 S4 已經受保護。
};

export const MODELS = { base: "gpt-oss-120b", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
