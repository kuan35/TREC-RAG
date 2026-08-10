/**
 * V4d-p — V4d（密集寫作）+ 段落級證據
 *
 * ── 這一版是在補一個很貴的錯誤 ──
 *
 * 我們照原作者的密集寫作做了移植（V4d），拿到 **0.2175**，而他同樣的方法拿 **0.4137**。
 * 這個 0.19 的差距懸了很久，中間我還一度判斷「差別只剩 passages」——那是錯的，
 * 因為我沒去讀他自己跑過的消融梯：
 *
 *     他的版本          rerank passages checklist verify   V_strict
 *     R0-base                                              0.2623
 *     R1-rerank           ✓                                0.2860   +0.024
 *     R2-passages         ✓      ✓                         0.3045   +0.019
 *     R3-checklist        ✓      ✓        ✓                0.2726   −0.032
 *     R4-verify           ✓      ✓        ✓       ✓        0.2273   −0.045
 *     W5A-dense           ✓      ✓        ✓       ✓        0.4084   **+0.181**
 *
 * 四個 layer 疊完比 base 還低；**0.18 的跳升全部來自密集寫作**，而且用的是免費的
 * gpt-oss-120b（換 Sol 只再多 0.005）。
 *
 * ── 那為什麼我們的密集寫作只有 0.2175 ──
 *
 * 差別在**餵給寫手的證據形態**，而這是交互作用不是加法：
 *
 *     他   密集寫作 + passages（每篇抽 3 個跟題目相關的段落）   0.4084
 *     我們 密集寫作 + 12 篇各截前 2500 字                       0.2175
 *
 * passages 單獨只值 +0.019（R1→R2），但密集寫作要**塞滿 900–1010 字**，
 * 證據裡有多少個不同的事實就成了上限。餵截斷的整篇，寫手只能反覆換句話說 ——
 * 實際比對過同一題，V4d 前五句都在換句話說「NIL 是什麼」、全部引同一篇；
 * 他的則是「Michael Jordan 1984 年的 Nike 合約年薪 50 萬美元加權利金」這種具體事實。
 *
 * 排除掉的其他候選（都逐項比對過，不是猜的）：
 *   寫作形狀        他 64 句/14.7 詞/1.08 引用　V4d 62 句/14.5 詞/1.06 引用   一樣
 *   密集寫作 prompt 逐行 diff，只差一個預設關閉的 S4 分支                    一樣
 *   面向 checklist  他用檔案、我們 LLM 分解，內容幾乎逐項對應                一樣
 *   引用文件相關性  他 96% rel>=2　V4d 94% rel>=2                            一樣
 *   靜默失敗        V4d 22/22 生成、85/85 驗證，零失敗                       沒有
 *
 * ── 這一版 ──
 *
 * V4d + `find_in_document`（我們版本的段落抽取）+ `adaptive_budget`。
 * 全部走免費的 gpt-oss-120b —— 他的 0.4084 也是免費模型跑出來的，
 * 所以這一格不需要 Sol（Sol 額度到 8/8 才恢復）。
 *
 * ── 驗收 ──
 *
 *   V_strict ≈ 0.40 → 移植成功，差的就是證據形態，這條路通了
 *   仍然 ~0.22    → 段落化不是原因，那 0.19 另有出處，回頭重找
 *   注意一起看：句子是否變具體（帶數字與實體），而不只是看分數
 */
import { pathToFileURL } from "node:url";
import { runIterativeAgenticRag, type PolicyOverride } from "../src/trec-rag-2026/agentic-rag/iterative_runner";
import { parse, applyVersionModels } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { POLICY as V4d } from "./V4d";

export const POLICY: PolicyOverride = {
  ...V4d,
  retrieval_policy: "V4dp-dense-writing-with-passage-evidence",

  // ⑦ 段落級證據 —— 這是與 V4d 的唯一差異
  find_in_document: true,
  adaptive_budget: true,
};

// 他的 0.4084 就是免費模型跑的，這一版跟著走免費，順便避開 Sol 額度問題。
export const MODELS = { base: "gpt-oss-120b" };

async function main() {
  const opts = applyVersionModels(parse(process.argv.slice(2)), MODELS);
  console.log(JSON.stringify(await runIterativeAgenticRag({ ...opts, policy: POLICY }), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
}
