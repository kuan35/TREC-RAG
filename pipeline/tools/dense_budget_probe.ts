/**
 * 密集寫作的 token 額度探針。
 *
 * V3-free 實測 9 題有 5 題的密集寫作連 5 次回空（LLM_EMPTY_ASSISTANT_MESSAGE），
 * 掉進 V0 的短 baseline 後備 —— 量到的不是密集寫作。V2 也踩過同一個坑
 * （aspect_max_tokens 1500 → 4096，失敗率 75% → 0%）。
 *
 * 這支不猜：用真實的證據包（從已跑過的 run 撈 read_docids，再向 Pyserini 取回原文）
 * 組出真正的 buildDenseAnswerGenerationPrompt，掃 maxTokens，找出「不再回空、
 * 而且寫得到 900 詞」的最小額度。同時印出 prompt 長度，好分辨失敗是輸出額度不夠
 * 還是輸入太長。
 *
 *   npx tsx tools/dense_budget_probe.ts
 *   QIDS=14,31,58,144 BUDGETS=8192,16384,32768 npx tsx tools/dense_budget_probe.ts
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { buildDenseAnswerGenerationPrompt } from "../src/trec-rag-2026/agentic-rag-baseline/prompts";
import { createLlmClient } from "../src/llm/create";
import { llmCfg } from "../src/trec-rag-2026/agentic-rag/run_iterative_entry";
import { readTrecRag2026Topics } from "../src/trec-rag-2026/retrieval/topics";

const RUN = process.env.RUN_DIR ?? "runs/ladder/V3-free";
const BUDGETS = (process.env.BUDGETS ?? "8192,16384,24576,32768").split(",").map(Number);
const MODEL = process.env.PROBE_MODEL ?? "gpt-oss-120b";
const DENSE_DOCS = Number(process.env.DENSE_DOCS ?? 12);
const DENSE_CHARS = Number(process.env.DENSE_CHARS ?? 2500);
// 預設挑 V3-free 裡失敗的 3 題（14/31/161）與成功的 1 題（144）—— 才看得出門檻是不是題目相依的。
const QIDS = (process.env.QIDS ?? "14,31,161,144").split(",").filter(Boolean);

const BASE = process.env.PYSERINI_BASE_URL ?? "http://api.castorini.uwaterloo.ca";
const INDEX = process.env.PYSERINI_INDEX ?? "climbmix-400b";
const TOKEN = process.env.PYSERINI_API_TOKEN?.trim();
const READ_LIMIT = 200;   // 與 runner 的 --document-read-limit 一致

const sleep = (ms: number) => new Promise(r => setTimeout(r, ms));

function extractText(doc: any): string {
  if (typeof doc === "string") return doc;
  if (doc && typeof doc === "object") {
    for (const k of ["contents", "text", "body", "raw"]) if (typeof doc[k] === "string") return doc[k];
  }
  return String(doc ?? "");
}

// 與 iterative_runner.readDoc 同樣的取法（含前 200 行截斷），才拿得到一樣的證據包。
async function readDoc(docid: string): Promise<string> {
  const url = `${BASE.replace(/\/+$/, "")}/v1/${INDEX}/doc/${encodeURIComponent(docid)}`;
  for (let a = 1; a <= 6; a++) {
    try {
      const r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} });
      if (r.status === 404) return "";
      if (r.ok) return extractText((await r.json() as any).doc).split(/\r?\n/).slice(0, READ_LIMIT).join("\n");
      if (![429, 500, 502, 503, 504].includes(r.status)) return "";
    } catch { /* 重試 */ }
    await sleep(Math.max(1000, 600 * 2 ** a));
  }
  return "";
}

async function main() {
  const topicsPath = process.env.TOPICS_PATH
    ?? "/tmp2/intern/wei/team-copies/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv";
  const topics = new Map((await readTrecRag2026Topics(topicsPath)).map(t => [String((t as any).topicId ?? (t as any).qid), t]));
  const llm = createLlmClient(llmCfg(MODEL, process.env) as any, process.env);

  console.log(`模型 ${MODEL}｜證據包 ${DENSE_DOCS} 篇 × ${DENSE_CHARS} 字｜額度 ${BUDGETS.join(", ")}\n`);
  const grid: Record<string, Record<number, string>> = {};

  for (const qid of QIDS) {
    const topic = topics.get(qid);
    if (!topic) { console.log(`qid ${qid} 不在 topics 檔裡，跳過`); continue; }
    const trace = JSON.parse(readFileSync(join(RUN, "topics", `${qid}.final_read_docs_trace.json`), "utf8"));
    const docids: string[] = (trace.read_docids ?? []).slice(0, DENSE_DOCS);
    const docs: { docid: string; text: string }[] = [];
    for (const docid of docids) {
      const text = await readDoc(docid);
      if (text) docs.push({ docid, text: text.slice(0, DENSE_CHARS) });
    }
    if (!docs.length) { console.log(`qid ${qid} 取不到文件，跳過`); continue; }

    const prompt = buildDenseAnswerGenerationPrompt({ topic: topic as any, documents: docs });
    console.log(`qid ${qid}｜${docs.length} 篇｜prompt ${prompt.length} 字元（約 ${Math.round(prompt.length / 4)} token）`);
    grid[qid] = {};
    for (const maxTokens of BUDGETS) {
      const t0 = Date.now();
      let cell: string;
      try {
        const r = await llm.generate({ messages: [{ role: "user", content: prompt }], temperature: 0, maxTokens });
        const text = r.text ?? "";
        const out = r.usage?.outputTokens;
        if (!text) cell = `空回應(out=${out ?? "?"})`;
        else {
          try {
            const j = JSON.parse(text.replace(/^```(?:json)?\s*|\s*```$/g, ""));
            const words = (j.answer ?? []).reduce((s: number, x: any) => s + String(x.text ?? "").trim().split(/\s+/).length, 0);
            cell = `${words}詞(out=${out ?? "?"})`;
          } catch { cell = `JSON壞(${text.length}字元)`; }   // 多半是被截斷
        }
      } catch (e) {
        cell = `錯誤:${(e instanceof Error ? e.message : String(e)).slice(0, 36)}`;
      }
      grid[qid][maxTokens] = cell;
      console.log(`   ${String(maxTokens).padStart(6)} → ${cell.padEnd(18)} ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
    console.log("");
  }

  console.log("=== 總表（欄 = maxTokens）===");
  console.log(["qid".padEnd(6), ...BUDGETS.map(b => String(b).padStart(16))].join(""));
  for (const [qid, row] of Object.entries(grid)) {
    console.log([qid.padEnd(6), ...BUDGETS.map(b => (row[b] ?? "-").padStart(16))].join(""));
  }
  console.log("\n目標：整欄都沒有「空回應」，且詞數接近 900–1010。");
}
main().catch(e => { console.error(e instanceof Error ? e.message : String(e)); process.exitCode = 1; });
