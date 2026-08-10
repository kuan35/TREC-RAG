/**
 * V2s — 單一來源生成（⑫）：一次只餵一篇文件，引用正確 by construction
 *
 * 檢索、面向分解、預算分配、證據廣度全部與 V2 相同。
 * **只改一件事：生成時模型一次只看得到一篇文件。**
 *
 * ── 為什麼要這樣做 ──
 *
 * FS 的天花板是**結構性的，不是 prompt 沒寫清楚**。今天用五種方式撞過同一面牆
 * （22 題、同判官 nchc:gpt-oss-120b、同免費模型 gpt-oss-120b）：
 *
 *   手段                      FS       涵蓋率代價
 *   拆句（V2d-split）        37.1%     0（甚至 +0.024）
 *   重新歸屬（V2-r2）        38.0%     −0.039
 *   evidence ledger          27.7%     0（文字不變，但引用反而更差）
 *   drop 刪句（V2-v）        55.3%     −0.086   CI[+0.048,+0.123] p=0.000
 *   weaken 改寫（V3）        76.7%     −0.101
 *
 * 前三個是事後手術，全部失敗。原因是 V2 的句子**讀 4-6 篇綜合而成**，
 * 判官逐句對單篇驗證時，沒有任何一篇能獨力支持它 —— 事後怎麼切、怎麼改指都救不回來。
 * 後兩個有效，但都是拿涵蓋率換的，而涵蓋率是主要指標。
 *
 * V2b 已經在 prompt 裡明寫「每句只引一篇、找不到單篇支持就重寫」，FS 也只到 76.8%
 * （而且涵蓋率掉 0.14）。**因為六篇一起餵進去，模型腦子裡早就混了，做不到。**
 *
 * ── 這一版怎麼解 ──
 *
 * 不靠 prompt 拜託，靠**輸入端物理隔離**：每個面向的每一篇文件各自呼叫一次生成，
 * 引用一律強制指向那一篇。模型沒有別的來源可以引 —— 引用正確不是靠自律，是 by construction。
 *
 * 這是 integrated-v1（senior-repro）的 record_evidence 精神接到我們的架構上：
 * 她要求「引文必須逐字出自某篇曝光文字」，我們要求「句子必須生自單一文件」。
 * **但保住我們的證據廣度** —— 仍然每題讀 86 篇，不像 integrated-v1 只讀 5.5 篇
 * （她簡報第 7 頁：median 5.5, range 3-11）。廣度是涵蓋率的來源，不能丟。
 *
 * ── 這不是穩贏的改動 ──
 *
 * 真正的風險是**涵蓋率**，有兩個機制會扣分：
 *   1. 一篇文件寫得出的句子比六篇少，同樣的句數上限下可能寫不滿 1024 詞預算
 *   2. 跨文件才看得出來的關係（A 說原因、B 說結果）沒有任何一次呼叫看得到
 * 第 2 點無解，是這個做法的本質代價。第 1 點靠 aspect_target_sentences 拉高補償。
 *
 * 已知的反向證據：nugget 缺口補寫疊在長答案上 0.408→0.393（層飽和）。
 * 但那是**加句子**，本版是**換句子的來源**，總句數不變，不該觸發同樣的飽和。
 *
 * 驗收：FS ≥ 85%（低於這個數字代表連物理隔離都擋不住幻覺引用，那整個方向錯了）
 *       且 V_strict ≥ 0.45。
 * 退回條件：V_strict < 0.45 → 這條線放棄，提交案回到 V2d-split（0.4967 / FS 37.1%）。
 *
 * 成本：LLM 呼叫從「每輪 1 次」變成「每輪 aspect_docs 次」（4 倍）。免費模型，只是時間。
 *
 * 規格：docs/specs/V2.md｜前次嘗試：versions/V2b.ts（prompt 層，失敗）
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V2 } from "./V2";

export const POLICY: PolicyOverride = {
  ...V2,
  retrieval_policy: "V2s-single-source-generation",

  single_source: true,
  single_source_sentences: 2,        // 每篇文件寫 2 句
  atomic_sentences: true,            // 搭配原子句：一句一事實
  atomic_max_words: 35,              // 照 V2k 的修正值，不是 V2b 的 18（18 詞會丟具名實體）
  aspect_target_sentences: 10,       // V2 是 5；來源變窄，要靠句數補回涵蓋率

  revise_max_tokens: 16384,          // 句子數會變多，V2 的 3000 會靜默失敗（V2b 踩過）
};

// 與 V2 相同的全免費配置 —— 本版驗的是「物理隔離能不能取代付費寫手」，
// 換模型會讓結論無法歸因。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
