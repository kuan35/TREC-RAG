/**
 * VD — 密集寫作 × Sol × 讀 60 篇 × 我們的 5000 深池子
 *
 * 這一版不是新方法，是**把 kuan 的生成端接到我們的檢索端**。
 * 兩邊各自量出來最好的那一半，第一次組合。
 *
 * ── 為什麼是這個組合 ──
 *
 * kuan 的 W5deep（22 題、同判官）：V_strict 0.4748 / A 0.5548 / FS 94.7% / NS 0.2%
 * 我們最好的 V2-d2：                V_strict 0.5020 / A 0.5535 / FS 17.1% / NS 21.3%
 *
 * **A 幾乎一樣，FS 差 77 個百分點。** 而他的檢索比我們差：池深 1000（我們 5000），
 * Recall 0.2528（我們 0.4895）。所以「他的寫法 + 我們的池子」沒人試過。
 *
 * 他的組合是三件事一起：
 *   1. **單次密集寫作** —— 一次看 60 篇寫完 57 句，不是我們的 per-aspect 8-12 分支
 *   2. **Sol 全程**（judge / answer_generation / verify_revise 都是 gpt-5.6-sol）
 *   3. **verify_revise 開著**
 *
 * 第 2 點我一開始看漏了，以為他用免費模型 —— 查 llm_trace 才發現 284 次全是 Sol。
 *
 * ── 為什麼不是「我們早就否決過密集寫作」 ──
 *
 * 我們否決密集寫作的證據是 V0/V4d 那條線（0.2174-0.2825），當時的診斷是
 * **「密集寫作只讀 12 篇，證據廣度不夠」**。而 kuan 的 W5rep 讀 12 篇也只有 0.4145，
 * 讀 60 篇（W5deep）就跳到 0.4748 —— **配對差 +0.0522，CI [+0.0167,+0.0877]，14 勝 3 敗，
 * 而且 FS 完全不動（94.8%→94.7%）**。他自己記為「唯一一個沒有取捨的改動」。
 *
 * 所以這一版真正在驗的是：**我們當初否決密集寫作，是方法爛還是只讀 12 篇。**
 *   讀 60 篇後 V_strict 上得來 → 是讀太少，密集寫作可用，而且它自帶 FS 95%
 *   還是很低                  → 密集寫作在我們的管線上就是不行，這條線關掉
 *
 * ── W5deep2 的教訓：輸出上限一定要留餘裕 ──
 *
 * kuan 把讀取量從 60 拉到 140（W5deep2），V_strict 崩到 0.2328。
 * 但那**不是飽和，是靜默失敗**：22 題裡 17 題只寫了 3-9 句、不到 200 詞，
 * 而 W5deep 每題寫滿 990 詞，`failed_topics` 卻是空的 —— 流程以為自己成功了。
 * W5deep 每題輸出 10815 字元，逼近 8192 token 上限。
 * 所以本版 answer_max_tokens 直接開到 16384，不用 V2 的 8192。
 * （我們自己在 V2b 踩過同一個坑：revise_max_tokens 太小 → 22/22 靜默失敗、log 零錯誤。）
 *
 * ── 這不是穩贏 ──
 *
 * 已知的反向證據有兩組：
 *   1. 密集寫作在**我們的**管線上量過三次，全部 0.2174-0.2825
 *   2. Sol 當寫手在 per-aspect 上（VFs）：FS 68.6% 但 V_strict 只有 0.3939
 * 第 2 點特別值得注意 —— **Sol 不是萬靈丹**，它在證據少的小分支裡照樣外推。
 * 本版賭的是「一次看 60 篇」給了它足夠上下文貼著文件寫。
 *
 * 另外 verify_revise 我們自己量過**扣涵蓋率 8-10pp**（V3 → VF 就是為此關掉的）。
 * 本版跟著 kuan 開著，是為了先忠實複製他的組合；如果 V_strict 差一點點沒過線，
 * 下一步就是關掉它再跑一次（VD-nv）。
 *
 * ── 驗收（先寫死，不事後搬門檻）──
 *
 *   V_strict ≥ 0.45 且 FS ≥ 85%  → 成功，這是我們第一個「兩邊都好」的版本
 *   V_strict < 0.45              → 密集寫作在我們的管線上不行，與讀取量無關，關掉這條線
 *   FS < 85%                     → Sol + 密集寫作不可轉移，問題在別處
 *
 * 對照組：V2-d2（0.5020 / 17.1%）、W5deep（0.4748 / 94.7%）
 * 重跑雜訊：V_strict 0.0224（V2-d vs V2-d2 同設定重跑實測）
 *
 * ── ⚠️ 執行時必須帶四個旗標，只設 dense_evidence_docs 沒有用 ──
 *
 * 讀幾篇是 CLI 旗標控制的，不是 policy。kuan 踩過這個坑（scripts/w5_deep_evidence.sh）：
 * W5d24 只把 --max-documents-read 12→24，**實際讀取量完全沒變**（12→13 篇），
 * 因為卡住的東西變成 --max-iterations 3：初始 5 篇 + 每輪 4 篇 × 3 輪 = 天花板 17 篇。
 *
 * 所以要這樣跑（天花板 12+10×6=72 篇）：
 *   INITIAL_DOCS=12 DOCS_PER_ITER=10 MAX_ITERS=6 MAX_DOCS=60 \
 *     bash scripts/run_dev22.sh VD
 *
 * ⚠️ 看分數之前先看側寫：iteration_trace 的讀取篇數沒有明顯上升就是旗標沒生效，
 *    那時候分數的任何變化都只是重跑雜訊（實測 0.0224）。
 *
 * ── 成本 ──
 *
 * 每題約 13 次 Sol、22 題約 284 次、約 90 分鐘（依 W5deep 的實測）。
 * 比 VFs 便宜七倍（那版 550 次、7 小時），因為密集寫作一次寫完、不是每個面向各叫一次。
 *
 * 規格：docs/specs/V2.md｜來源：../kuan/kuan/team-stack-w4/docs/W6_FINDINGS.md
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "VD-dense-sol-60docs-on-deep-pool",

  // ── 生成端：換成 kuan 的組合 ──
  per_aspect_generation: false,      // 關掉我們的 per-aspect
  dense_writing: true,               // 單次密集寫作
  dense_evidence_docs: 60,           // 寫手一次看 60 篇（W5deep 的設定；我們原本 12）
  dense_evidence_chars: 2500,
  verify_revise: true,               // 跟著 kuan 開著（我們自己量過扣 8-10pp，見檔頭）

  // ⚠️ 輸出上限：W5deep2 崩掉就是這裡 —— W5deep 每題輸出 10815 字元，8192 token 不夠
  answer_max_tokens: 16384,
  revise_max_tokens: 16384,
  verify_max_tokens: 16384,

  // ── 檢索端：完全保持我們的（這是本版與 W5deep 的差異來源）──
  // output_depth 5000（他 1000）、Q2D、三軌重排、變動 k —— 全部沿用 V2
};

// judge / 寫作 / 驗證全走 Sol，跟 W5deep 一致（他的 llm_trace：284 次全是 gpt-5.6-sol）
export const MODELS = { base: "codex:gpt-5.6-sol", writer: "codex:gpt-5.6-sol", query: "codex:gpt-5.6-sol" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
